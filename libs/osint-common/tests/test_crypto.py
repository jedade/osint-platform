"""Tests for AES-GCM field cipher + HKDF + helpers."""

from __future__ import annotations

import secrets

import pytest

from osint_common.crypto import (
    FieldCipher,
    constant_time_compare,
    derive_field_key,
    sha256_hex,
)


def test_field_cipher_roundtrip() -> None:
    key = secrets.token_bytes(32)
    cipher = FieldCipher(key)
    pt = b"super secret value"
    ct = cipher.encrypt(pt, associated_data=b"user:42:oauth_access_token")
    assert cipher.decrypt(ct, associated_data=b"user:42:oauth_access_token") == pt


def test_field_cipher_rejects_wrong_aad() -> None:
    cipher = FieldCipher(secrets.token_bytes(32))
    ct = cipher.encrypt(b"hello", associated_data=b"context-a")
    with pytest.raises(Exception):  # noqa: B017 — cryptography raises InvalidTag
        cipher.decrypt(ct, associated_data=b"context-b")


def test_field_cipher_rejects_short_key() -> None:
    with pytest.raises(ValueError):
        FieldCipher(b"too-short")


def test_hkdf_deterministic_per_purpose() -> None:
    master = secrets.token_bytes(32)
    k1 = derive_field_key(master, "oauth_access_token")
    k2 = derive_field_key(master, "oauth_access_token")
    k3 = derive_field_key(master, "oauth_refresh_token")
    assert k1 == k2
    assert k1 != k3


def test_constant_time_compare() -> None:
    assert constant_time_compare("abc", "abc")
    assert not constant_time_compare("abc", "abd")
    assert constant_time_compare(b"abc", b"abc")


def test_sha256_hex_stable() -> None:
    assert sha256_hex("hello") == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
