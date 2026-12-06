"""FastAPI dependencies that check who is calling and what they may do.

Every protected endpoint asks for one of these:
  - get_current_user: any logged-in user, otherwise 401 Unauthorized
  - require_approver: only the approver role, otherwise 403 Forbidden
"""

from typing import Annotated

import jwt
import psycopg
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.db import get_conn
from app.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

USER_BY_NAME_SQL = "SELECT id, username, role FROM users WHERE username = %s"


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
) -> dict:
    """Return the user named in a valid token, or answer 401."""
    not_authenticated = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = decode_access_token(token)
    except jwt.InvalidTokenError:
        raise not_authenticated from None
    user = conn.execute(USER_BY_NAME_SQL, (claims.get("sub"),)).fetchone()
    if user is None:
        raise not_authenticated
    return user


def require_approver(user: Annotated[dict, Depends(get_current_user)]) -> dict:
    """Allow only users with the approver role, otherwise answer 403."""
    if user["role"] != "approver":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action needs the approver role",
        )
    return user