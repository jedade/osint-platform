"""Build the trusted header set forwarded to backends after JWT validation.

Every header sent to backends starts with `X-` and is set ONLY here, after
the gateway has stripped any client-supplied `X-*` from the inbound request.
"""

from __future__ import annotations

from typing import Any

from osint_common.auth.context import AAL


def headers_from_claims(claims: dict[str, Any]) -> dict[str, str]:
    """Produce the trust headers backends consume in `auth_context()` dep.

    All values are stringified for HTTP transport. `None` keys are omitted.
    """
    permissions = claims.get("permissions") or []
    if not isinstance(permissions, list):
        permissions = []

    aal_value = claims.get("aal") or AAL.AAL1.value
    raw_active_org = claims.get("active_org_id")
    raw_org_role = claims.get("org_role")

    out: dict[str, str] = {
        "X-User-Id": str(claims["sub"]),
        "X-User-Email": str(claims.get("email", "")),
        "X-Platform-Admin": "true" if claims.get("is_platform_admin") else "false",
        "X-AAL": aal_value,
        "X-Session-Id": str(claims["session_id"]),
        "X-Jti": str(claims["jti"]),
        "X-Permissions": ",".join(p for p in permissions if isinstance(p, str)),
    }
    if raw_active_org:
        out["X-Active-Org-Id"] = str(raw_active_org)
    if raw_org_role:
        out["X-Org-Role"] = str(raw_org_role)
    # Forward token timestamps so backends can run NIST §7.2 re-auth checks
    # (`assert_recent_full_auth`). Both are Unix seconds; the JWT carries them
    # natively so no extra session lookup is needed.
    if claims.get("iat") is not None:
        out["X-Issued-At"] = str(int(claims["iat"]))
    if claims.get("exp") is not None:
        out["X-Expires-At"] = str(int(claims["exp"]))
    return out
