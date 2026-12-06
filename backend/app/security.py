"""Password hashing and JWT access tokens.

Passwords are stored only as Argon2 hashes, a slow one-way function, so a
leaked database does not reveal them. After login the user gets a JWT: a
signed token saying who they are and their role. The signature (made with
JWT_SECRET) lets the API detect any change to the token.
"""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import ACCESS_TOKEN_MINUTES, JWT_ALGORITHM, JWT_SECRET

password_hasher = PasswordHash.recommended()  # Argon2


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(username: str, role: str) -> str:
    """Make a signed token that expires after ACCESS_TOKEN_MINUTES."""
    expires = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    claims = {"sub": username, "role": role, "exp": expires}
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Return the token's claims; raises jwt.InvalidTokenError if bad or expired."""
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])