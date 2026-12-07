"""Tests for the shared error format, request IDs and JSON request logs.

None of these need a database, so they also run on a laptop without one.
"""

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.errors import register_error_handlers
from app.logging_config import JsonFormatter
from app.main import app
from app.middleware import pick_request_id, request_context


@pytest.fixture
def api():
    return TestClient(app)


@pytest.fixture
def small_api():
    """A tiny app with the same error handling, plus routes that fail."""
    small = FastAPI()
    small.middleware("http")(request_context)
    register_error_handlers(small)

    @small.get("/numbers/{number}")
    def number(number: int) -> dict:
        return {"number": number}

    @small.get("/crash")
    def crash() -> dict:
        raise RuntimeError("database password is secret123")

    return TestClient(small, raise_server_exceptions=False)


def test_every_response_gets_a_request_id(api):
    response = api.get("/health")

    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) == 32


def test_a_safe_incoming_request_id_is_kept(api):
    response = api.get("/health", headers={"X-Request-ID": "demo-123"})

    assert response.headers["X-Request-ID"] == "demo-123"


def test_an_unsafe_request_id_is_replaced():
    assert pick_request_id("bad id\nfake log line") != "bad id\nfake log line"
    assert pick_request_id("x" * 65) != "x" * 65
    assert pick_request_id(None)


def test_unknown_url_uses_the_error_format(api):
    response = api.get("/no-such-page", headers={"X-Request-ID": "abc"})

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Not Found", "request_id": "abc"}
    }


def test_401_uses_the_error_format_and_keeps_the_bearer_header(api):
    response = api.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_422_lists_each_wrong_field(small_api):
    response = small_api.get("/numbers/abc")

    error = response.json()["error"]
    assert response.status_code == 422
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == "path.number"


def test_500_hides_the_details_from_the_caller(small_api):
    response = small_api.get("/crash")

    error = response.json()["error"]
    assert response.status_code == 500
    assert error["code"] == "internal_error"
    assert "secret123" not in response.text
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_each_request_is_logged_with_status_and_duration(api, caplog):
    with caplog.at_level(logging.INFO, logger="incidentiq.requests"):
        api.get("/health", headers={"X-Request-ID": "log-test"})

    record = caplog.records[-1]
    assert record.path == "/health"
    assert record.status == 200
    assert record.duration_ms >= 0


def test_log_lines_are_json_with_the_request_id(api, caplog):
    with caplog.at_level(logging.INFO, logger="incidentiq.requests"):
        api.get("/health", headers={"X-Request-ID": "json-test"})

    line = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert line["message"] == "request finished"
    assert line["request_id"] == "json-test"
    assert line["status"] == 200