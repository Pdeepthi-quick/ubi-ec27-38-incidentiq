"""Create (or update) the two demo users.

Passwords come from .env (SEED_ENGINEER_PASSWORD, SEED_APPROVER_PASSWORD),
never from the code. Safe to run more than once.

Run from the backend folder, with the database running:
  python3 -m app.seed
"""

import os

import psycopg

from app.db import connect
from app.security import hash_password

# (username, role, name of the environment variable holding the password)
DEMO_USERS = [
    ("engineer", "engineer", "SEED_ENGINEER_PASSWORD"),
    ("manager", "approver", "SEED_APPROVER_PASSWORD"),
]

UPSERT_USER_SQL = """
    INSERT INTO users (username, password_hash, role)
    VALUES (%s, %s, %s)
    ON CONFLICT (username)
    DO UPDATE SET password_hash = EXCLUDED.password_hash, role = EXCLUDED.role
"""


def seed_users(conn: psycopg.Connection, passwords: dict[str, str]) -> None:
    """Upsert the demo users; passwords maps env-variable name -> password."""
    for username, role, password_variable in DEMO_USERS:
        conn.execute(
            UPSERT_USER_SQL,
            (username, hash_password(passwords[password_variable]), role),
        )
    conn.commit()


def main() -> None:
    passwords = {variable: os.environ[variable] for _, _, variable in DEMO_USERS}
    with connect() as conn:
        seed_users(conn, passwords)
    print("Demo users ready: " + ", ".join(f"{u} ({r})" for u, r, _ in DEMO_USERS))


if __name__ == "__main__":
    main()