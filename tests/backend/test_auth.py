"""Tests for login and the 401/403 rules (AC-11), against a real database."""

from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.auth import require_approver
from app.main import app
from tests.backend.conftest import TEST_PASSWORDS, login


def test_login_with_the_right_password_returns_a_token(client):
    response = client.post(
        "/auth/token",
        data={"username": "engineer", "password": "engineer-test-password"},
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


def test_login_with_a_wrong_password_is_refused(client):
    response = client.post(
        "/auth/token", data={"username": "engineer", "password": "wrong"}
    )

    assert response.status_code == 401


def test_me_returns_the_logged_in_user(client):
    headers = login(client, "manager", TEST_PASSWORDS["SEED_APPROVER_PASSWORD"])

    response = client.get("/auth/me", headers=headers)

    assert response.json()["username"] == "manager"
    assert response.json()["role"] == "approver"


def test_no_token_gives_401(client):
    assert client.get("/auth/me").status_code == 401


def test_a_bad_token_gives_401(client):
    headers = {"Authorization": "Bearer not-a-real-token"}

    assert client.get("/auth/me", headers=headers).status_code == 401


@pytest.fixture
def approver_only_client(client):
    """The API plus one extra test endpoint that only approvers may call."""

    @app.get("/test-approver-only")
    def approver_only(user: Annotated[dict, Depends(require_approver)]) -> dict:
        return {"ok": True}

    yield client
    app.router.routes.pop()


def test_wrong_role_gives_403_and_right_role_passes(approver_only_client):
    engineer = login(
        approver_only_client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"]
    )
    manager = login(
        approver_only_client, "manager", TEST_PASSWORDS["SEED_APPROVER_PASSWORD"]
    )

    engineer_call = approver_only_client.get("/test-approver-only", headers=engineer)
    manager_call = approver_only_client.get("/test-approver-only", headers=manager)

    assert engineer_call.status_code == 403
    assert manager_call.status_code == 200


def test_health_still_needs_no_login():
    assert TestClient(app).get("/health").status_code == 200