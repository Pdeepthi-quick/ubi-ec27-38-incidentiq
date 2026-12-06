"""Login (OAuth2 password flow) and 'who am I' endpoints."""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from app.auth import get_current_user
from app.db import get_conn
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_SQL = "SELECT username, password_hash, role FROM users WHERE username = %s"


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    username: str
    role: str


@router.post("/token")
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
) -> Token:
    """Check username and password; on success return an access token."""
    user = conn.execute(LOGIN_SQL, (form.username,)).fetchone()
    if user is None or not verify_password(form.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user["username"], user["role"]))


@router.get("/me")
def read_me(user: Annotated[dict, Depends(get_current_user)]) -> UserOut:
    """Return the logged-in user."""
    return UserOut(**user)