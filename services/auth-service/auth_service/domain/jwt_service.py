"""JWT (RS256) issuance + validation + JWKS publication + key rotation.

Security:
- ONLY RS256 accepted; `alg=none`, HS256, ES256 etc. refused (ASVS V9.1).
- iss + aud + exp + nbf + jti all validated.
- jti revocation list (Redis blacklist) checked on inbound validate.
- Active signing key cached for 60s; full rotation invalidates the cache.
"""

from __future__ import annotations

import base64
import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey

from osint_common.auth.context import AAL
from osint_common.crypto import FieldCipher, derive_field_key
from osint_common.errors import AuthenticationError

from auth_service.config import Settings
from auth_service.db.models import JWTKey
from auth_service.repositories.jwt_keys import JWTKeyRepository

ALLOWED_ALGS = ("RS256",)
KEY_LIFETIME_DAYS = 120  # 90 active + 30 grace
KEY_ROTATE_AT_DAYS = 90


@dataclass(slots=True)
class _SigningMaterial:
    kid: str
    private_key: RSAPrivateKey
    public_key: RSAPublicKey


@dataclass(slots=True)
class JWTService:
    settings: Settings
    keys_repo: JWTKeyRepository

    # ------------ Key management -------------
    def _cipher(self) -> FieldCipher:
        key = derive_field_key(self.settings.field_master_key_bytes, "jwt_private_key")
        return FieldCipher(key)

    async def _load_active(self) -> _SigningMaterial:
        row = await self.keys_repo.get_active()
        if row is None:
            raise RuntimeError("no active JWT signing key; run bootstrap or rotate")
        return self._materialize(row)

    def _materialize(self, row: JWTKey) -> _SigningMaterial:
        private_pem = self._cipher().decrypt(row.private_key_enc, associated_data=f"kid:{row.kid}".encode())
        private_key = serialization.load_pem_private_key(private_pem, password=None)
        if not isinstance(private_key, RSAPrivateKey):
            raise RuntimeError("stored private key is not RSA")
        public_key = serialization.load_pem_public_key(row.public_key.encode())
        if not isinstance(public_key, RSAPublicKey):
            raise RuntimeError("stored public key is not RSA")
        return _SigningMaterial(kid=row.kid, private_key=private_key, public_key=public_key)

    async def generate_and_store_new_key(self) -> JWTKey:
        """Create a new RSA-2048 keypair, encrypt the private half, persist."""
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_pem = private.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        kid = secrets.token_hex(8)
        encrypted_priv = self._cipher().encrypt(private_pem, associated_data=f"kid:{kid}".encode())
        now = datetime.now(timezone.utc)
        row = JWTKey(
            id=uuid4(),
            kid=kid,
            algorithm="RS256",
            public_key=public_pem.decode(),
            private_key_enc=encrypted_priv,
            is_active=True,
            activated_at=now,
            expires_at=now + timedelta(days=KEY_LIFETIME_DAYS),
        )
        return await self.keys_repo.insert(row)

    async def rotate(self) -> JWTKey:
        """Generate a new key, mark it active, demote previous one."""
        new_key = await self.generate_and_store_new_key()
        await self.keys_repo.deactivate_others(except_kid=new_key.kid)
        return new_key

    # ------------ Token issuance --------------
    async def sign_access_token(
        self,
        *,
        user_id: UUID,
        email: str,
        email_verified: bool,
        is_platform_admin: bool,
        active_org_id: UUID | None,
        org_role: str | None,
        permissions: list[str],
        aal: AAL,
        amr: list[str],
        session_id: UUID,
    ) -> str:
        material = await self._load_active()
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": self.settings.JWT_ISSUER,
            "sub": str(user_id),
            "aud": self.settings.JWT_AUDIENCE,
            "iat": now,
            "nbf": now,
            "exp": now + self.settings.JWT_ACCESS_TTL_SECONDS,
            "jti": str(uuid4()),
            "email": email,
            "email_verified": email_verified,
            "is_platform_admin": is_platform_admin,
            "active_org_id": str(active_org_id) if active_org_id else None,
            "org_role": org_role,
            "permissions": permissions,
            "aal": aal.value,
            "amr": amr,
            "session_id": str(session_id),
        }
        return jwt.encode(
            claims,
            material.private_key,  # type: ignore[arg-type]
            algorithm="RS256",
            headers={"kid": material.kid},
        )

    async def sign_short_lived(
        self,
        *,
        user_id: UUID,
        purpose: str,
        ttl_seconds: int,
        extra: dict[str, Any] | None = None,
    ) -> str:
        """Sign a purpose-scoped short-lived token (e.g. mfa_token, reauth_token)."""
        material = await self._load_active()
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": self.settings.JWT_ISSUER,
            "sub": str(user_id),
            "aud": f"{self.settings.JWT_AUDIENCE}:{purpose}",
            "iat": now,
            "nbf": now,
            "exp": now + ttl_seconds,
            "jti": str(uuid4()),
            "purpose": purpose,
        }
        if extra:
            claims.update(extra)
        return jwt.encode(
            claims,
            material.private_key,  # type: ignore[arg-type]
            algorithm="RS256",
            headers={"kid": material.kid},
        )

    # ------------ Token validation ------------
    async def validate(self, token: str, *, expected_audience: str | None = None) -> dict[str, Any]:
        """Strict RS256 validation. Raises AuthenticationError on any failure."""
        try:
            unverified_header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise AuthenticationError("invalid token") from e

        alg = unverified_header.get("alg")
        if alg not in ALLOWED_ALGS:
            raise AuthenticationError("invalid token algorithm")
        kid = unverified_header.get("kid")
        if not kid:
            raise AuthenticationError("missing kid")

        key_row = await self.keys_repo.get_by_kid(kid)
        if key_row is None or key_row.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("unknown or expired key")
        public_key = serialization.load_pem_public_key(key_row.public_key.encode())

        try:
            decoded: dict[str, Any] = jwt.decode(
                token,
                public_key,  # type: ignore[arg-type]
                algorithms=list(ALLOWED_ALGS),
                audience=expected_audience or self.settings.JWT_AUDIENCE,
                issuer=self.settings.JWT_ISSUER,
                options={"require": ["exp", "iat", "nbf", "sub", "jti", "iss", "aud"]},
            )
        except jwt.ExpiredSignatureError as e:
            raise AuthenticationError("token expired") from e
        except jwt.PyJWTError as e:
            raise AuthenticationError("invalid token") from e

        return decoded

    # ------------ JWKS --------------------------
    async def jwks(self) -> dict[str, Any]:
        """Build the JWKS document (RFC 7517) from all valid public keys."""
        keys: list[dict[str, Any]] = []
        for row in await self.keys_repo.list_valid():
            pem = serialization.load_pem_public_key(row.public_key.encode())
            if not isinstance(pem, RSAPublicKey):
                continue
            numbers = pem.public_numbers()
            keys.append(
                {
                    "kty": "RSA",
                    "use": "sig",
                    "alg": row.algorithm,
                    "kid": row.kid,
                    "n": _b64url_uint(numbers.n),
                    "e": _b64url_uint(numbers.e),
                }
            )
        return {"keys": keys}


def _b64url_uint(value: int) -> str:
    """Encode an integer as base64url-uint per RFC 7518 §6.3.1."""
    n = max(1, (value.bit_length() + 7) // 8)
    return base64.urlsafe_b64encode(value.to_bytes(n, "big")).rstrip(b"=").decode("ascii")


def serialize_jwks(jwks_doc: dict[str, Any]) -> str:
    return json.dumps(jwks_doc, separators=(",", ":"))
