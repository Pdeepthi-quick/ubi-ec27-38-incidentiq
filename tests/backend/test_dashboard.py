"""Tests for the dashboard and data-quality endpoints, with a real database."""

from datetime import UTC, datetime

import pytest

from tests.backend.conftest import TEST_PASSWORDS, login


@pytest.fixture
def engineer(client):
    return login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])


@pytest.fixture
def data(client, db_conn):
    """A small, known world: 2 SSH templates, 4 minute counts, 3 incidents."""
    sql = db_conn.execute
    warn = sql(
        "INSERT INTO log_templates (service, pipeline_template_id, template, level)"
        " VALUES ('ssh', 1, 'Failed password for <*>', 'WARN') RETURNING id"
    ).fetchone()["id"]
    info = sql(
        "INSERT INTO log_templates (service, pipeline_template_id, template, level)"
        " VALUES ('ssh', 2, 'Accepted password for <*>', 'INFO') RETURNING id"
    ).fetchone()["id"]
    # Hour 14:00 -> 30 WARN of 100 lines; hour 15:00 -> 10 WARN of 20 lines.
    for template_id, minute, count in [
        (warn, "2016-01-05 14:00+00", 30),
        (info, "2016-01-05 14:00+00", 70),
        (warn, "2016-01-05 15:10+00", 10),
        (info, "2016-01-05 15:20+00", 10),
    ]:
        sql(
            "INSERT INTO log_events_agg (template_id, minute, event_count)"
            " VALUES (%s, %s, %s)",
            (template_id, minute, count),
        )
    incident = {}
    for name, service, severity, status in [
        ("first", "ssh", "P2", "open"),
        ("second", "ssh", "P4", "resolved"),
        ("third", "hdfs", "P3", "investigating"),
    ]:
        incident[name] = sql(
            "INSERT INTO incidents (title, service, severity, status, resolved_at)"
            " VALUES (%s, %s, %s, %s, CASE WHEN %s = 'resolved' THEN now() END)"
            " RETURNING id",
            (f"Incident {name}", service, severity, status, status),
        ).fetchone()["id"]
    # "first" spans 14:00-14:30 (30 min), "second" 15:00-15:10 (10 min).
    for template_id, incident_id, start, end in [
        (warn, incident["first"], "2016-01-05 14:00+00", "2016-01-05 14:05+00"),
        (warn, incident["first"], "2016-01-05 14:20+00", "2016-01-05 14:30+00"),
        (info, incident["second"], "2016-01-05 15:00+00", "2016-01-05 15:10+00"),
    ]:
        sql(
            "INSERT INTO anomalies (template_id, incident_id, window_start,"
            " window_end, observed_count, expected_count, score)"
            " VALUES (%s, %s, %s, %s, 50, 5, 60)",
            (template_id, incident_id, start, end),
        )
    sql(
        "INSERT INTO remediation_actions (incident_id, action_type, description)"
        " VALUES (%s, 'restart_service', 'Restart sshd')",
        (incident["first"],),
    )
    sql(
        "INSERT INTO remediation_actions"
        " (incident_id, action_type, description, status, decided_by, decided_at)"
        " VALUES (%s, 'other', 'Block the IP', 'rejected',"
        " (SELECT id FROM users WHERE username = 'manager'), now())",
        (incident["first"],),
    )
    # Two SSH quality runs (old one failed) and one HDFS run.
    for run_id, service, check, passed, checked_at in [
        ("00000000-0000-0000-0000-000000000001", "ssh", "old_check", False, "12-01"),
        ("00000000-0000-0000-0000-000000000002", "ssh", "parse_rate", True, "12-06"),
        ("00000000-0000-0000-0000-000000000002", "ssh", "coverage", True, "12-06"),
        ("00000000-0000-0000-0000-000000000003", "hdfs", "parse_rate", True, "12-06"),
    ]:
        sql(
            "INSERT INTO data_quality_results (run_id, service, check_name,"
            " metric_value, threshold, passed, checked_at)"
            " VALUES (%s, %s, %s, 1.0, 0.99, %s, %s)",
            (run_id, service, check, passed, f"2026-{checked_at} 10:00+00"),
        )
    db_conn.commit()


def test_summary_counts_incidents(client, data, engineer):
    summary = client.get("/dashboard/summary", headers=engineer).json()

    assert summary["incidents_total"] == 3
    assert summary["open_incidents"] == 2
    assert summary["by_status"] == {
        "open": 1,
        "investigating": 1,
        "resolved": 1,
        "closed": 0,
    }
    assert summary["by_severity"] == {"P1": 0, "P2": 1, "P3": 1, "P4": 1}
    assert summary["by_service"] == {"hdfs": 1, "ssh": 2}
    assert summary["pending_actions"] == 1


def test_mttr_is_the_mean_span_of_the_anomaly_windows(client, data, engineer):
    summary = client.get("/dashboard/summary", headers=engineer).json()

    assert summary["mttr_minutes"] == 20.0  # (30 + 10) / 2


def test_summary_shows_the_noise_reduction_numbers(client, data, engineer):
    summary = client.get("/dashboard/summary", headers=engineer).json()

    assert summary["noise_reduction"] == {
        "log_lines": 120,
        "minute_counts": 4,
        "anomaly_windows": 3,
        "incidents": 3,
    }


def test_an_empty_database_gives_zeros_and_no_mttr(client, engineer):
    summary = client.get("/dashboard/summary", headers=engineer).json()

    assert summary["incidents_total"] == 0
    assert summary["mttr_minutes"] is None


def test_error_rate_per_hour(client, data, engineer):
    points = client.get("/dashboard/error-rate?service=ssh", headers=engineer).json()

    assert [(p["total_lines"], p["error_rate"]) for p in points] == [
        (100, 0.3),
        (20, 0.5),
    ]
    first_hour = datetime.fromisoformat(points[0]["bucket_start"])
    assert first_hour == datetime(2016, 1, 5, 14, 0, tzinfo=UTC)


def test_error_rate_per_day(client, data, engineer):
    points = client.get(
        "/dashboard/error-rate?service=ssh&bucket=day", headers=engineer
    ).json()

    assert len(points) == 1
    assert points[0]["warn_error_lines"] == 40
    assert points[0]["error_rate"] == 0.3333


def test_error_rate_refuses_an_unknown_service(client, engineer):
    response = client.get("/dashboard/error-rate?service=mail", headers=engineer)

    assert response.status_code == 422


def test_data_quality_shows_only_the_newest_run(client, data, engineer):
    checks = client.get("/data-quality", headers=engineer).json()

    assert [(c["service"], c["check_name"]) for c in checks] == [
        ("hdfs", "parse_rate"),
        ("ssh", "coverage"),
        ("ssh", "parse_rate"),
    ]
    assert all(c["passed"] for c in checks)