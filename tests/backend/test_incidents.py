"""Tests for the incident and anomaly endpoints, against a real database."""

import pytest

from tests.backend.conftest import TEST_PASSWORDS, login


@pytest.fixture
def data(client, db_conn):
    """Two incidents (one SSH, one HDFS); the SSH one has an anomaly window."""
    template_id = db_conn.execute(
        "INSERT INTO log_templates (service, pipeline_template_id, template, level)"
        " VALUES ('ssh', 1, 'Failed password for <*> from <*>', 'WARN') RETURNING id"
    ).fetchone()["id"]
    ssh_id = db_conn.execute(
        "INSERT INTO incidents (title, service, severity, created_at)"
        " VALUES ('SSH login spike', 'ssh', 'P2', '2016-01-05 14:00+00') RETURNING id"
    ).fetchone()["id"]
    hdfs_id = db_conn.execute(
        "INSERT INTO incidents (title, service, severity, created_at)"
        " VALUES ('HDFS deletions', 'hdfs', 'P3', '2008-11-10 10:30+00') RETURNING id"
    ).fetchone()["id"]
    db_conn.execute(
        "INSERT INTO anomalies (template_id, incident_id, window_start, window_end,"
        " observed_count, expected_count, score)"
        " VALUES (%s, %s, '2016-01-05 14:00+00', '2016-01-05 14:05+00', 600, 40, 95)",
        (template_id, ssh_id),
    )
    db_conn.commit()
    return {"ssh": ssh_id, "hdfs": hdfs_id}


@pytest.fixture
def engineer(client):
    return login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])


def test_list_is_newest_first_and_can_be_filtered(client, data, engineer):
    everything = client.get("/incidents", headers=engineer).json()
    only_hdfs = client.get("/incidents?service=hdfs", headers=engineer).json()

    assert [i["title"] for i in everything["items"]] == [
        "SSH login spike",
        "HDFS deletions",
    ]
    assert everything["total"] == 2
    assert [i["id"] for i in only_hdfs["items"]] == [data["hdfs"]]


def test_list_is_split_into_pages(client, data, engineer):
    page_two = client.get("/incidents?page=2&page_size=1", headers=engineer).json()

    assert page_two["total"] == 2
    assert [i["id"] for i in page_two["items"]] == [data["hdfs"]]


def test_detail_includes_the_anomaly_windows(client, data, engineer):
    detail = client.get(f"/incidents/{data['ssh']}", headers=engineer).json()

    assert detail["anomaly_count"] == 1
    assert detail["anomalies"][0]["template"] == "Failed password for <*> from <*>"
    assert detail["anomalies"][0]["observed_count"] == 600


def test_unknown_incident_gives_404(client, data, engineer):
    assert client.get("/incidents/999999", headers=engineer).status_code == 404


def test_creating_an_incident_is_audited(client, db_conn, engineer):
    response = client.post(
        "/incidents",
        headers=engineer,
        json={"title": "Disk errors on node 7", "service": "hdfs", "severity": "P1"},
    )

    assert response.status_code == 201
    audit = db_conn.execute("SELECT action, entity_id FROM audit_log").fetchall()
    assert audit == [{"action": "create", "entity_id": response.json()["id"]}]


def test_bad_input_is_refused_with_422(client, engineer):
    response = client.post(
        "/incidents",
        headers=engineer,
        json={"title": "x", "service": "mysql", "severity": "P9"},
    )

    assert response.status_code == 422


def test_resolving_sets_resolved_at_and_is_audited(client, db_conn, data, engineer):
    url = f"/incidents/{data['ssh']}/status"

    client.patch(url, headers=engineer, json={"status": "investigating"})
    resolved = client.patch(url, headers=engineer, json={"status": "resolved"}).json()

    assert resolved["status"] == "resolved"
    assert resolved["resolved_at"] is not None
    changes = db_conn.execute(
        "SELECT new_value->>'status' AS status FROM audit_log"
        " WHERE action = 'status_change' ORDER BY id"
    ).fetchall()
    assert [c["status"] for c in changes] == ["investigating", "resolved"]


def test_reopening_clears_resolved_at_and_closing_keeps_it(client, data, engineer):
    url = f"/incidents/{data['ssh']}/status"
    client.patch(url, headers=engineer, json={"status": "resolved"})

    reopened = client.patch(
        url, headers=engineer, json={"status": "investigating"}
    ).json()
    assert reopened["resolved_at"] is None

    resolved = client.patch(url, headers=engineer, json={"status": "resolved"}).json()
    closed = client.patch(url, headers=engineer, json={"status": "closed"}).json()
    assert closed["resolved_at"] == resolved["resolved_at"]


def test_a_closed_incident_cannot_be_reopened(client, data, engineer):
    url = f"/incidents/{data['ssh']}/status"
    for step in ["resolved", "closed"]:
        client.patch(url, headers=engineer, json={"status": step})

    response = client.patch(url, headers=engineer, json={"status": "open"})

    assert response.status_code == 409


def test_anomalies_can_be_filtered_by_service(client, data, engineer):
    ssh = client.get("/anomalies?service=ssh", headers=engineer).json()
    hdfs = client.get("/anomalies?service=hdfs", headers=engineer).json()

    assert ssh["total"] == 1
    assert hdfs["total"] == 0


def test_incident_endpoints_need_a_login(client):
    assert client.get("/incidents").status_code == 401
    assert client.get("/anomalies").status_code == 401
