"""Fixtures for the backend tests.

`client` is a test version of the API whose database connection is the
temporary test schema from db_conn, already holding the two demo users.
"""

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.db import get_conn
from app.main import app
from app.seed import seed_users

TEST_PASSWORDS = {
    "SEED_ENGINEER_PASSWORD": "engineer-test-password",
    "SEED_APPROVER_PASSWORD": "manager-test-password",
}


@pytest.fixture
def client(db_conn):
    db_conn.row_factory = dict_row
    seed_users(db_conn, TEST_PASSWORDS)

    def test_conn():
        yield db_conn

    app.dependency_overrides[get_conn] = test_conn
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(client, username, password):
    """Log in and return the Authorization header for later requests."""
    response = client.post(
        "/auth/token", data={"username": username, "password": password}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}