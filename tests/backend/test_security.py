"""Tests for app/security.py (no database needed)."""

import jwt
import pytest

from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_a_password_is_stored_as_a_hash_that_still_verifies():
    stored = hash_password("correct horse")

    assert stored != "correct horse"
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong guess", stored)


def test_a_token_carries_the_username_and_role():
    claims = decode_access_token(create_access_token("manager", "approver"))

    assert claims["sub"] == "manager"
    assert claims["role"] == "approver"


def test_a_changed_token_is_rejected():
    token = create_access_token("engineer", "engineer")
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered)