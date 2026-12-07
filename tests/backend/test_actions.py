"""Tests for remediation actions and the approval gate (AC-04), with a real DB."""

import pytest

from tests.backend.conftest import TEST_PASSWORDS, login


@pytest.fixture
def incident_id(client, db_conn):
    new_id = db_conn.execute(
        "INSERT INTO incidents (title, service, severity)"
        " VALUES ('HDFS block errors', 'hdfs', 'P2') RETURNING id"
    ).fetchone()["id"]
    db_conn.commit()
    return new_id


@pytest.fixture
def engineer(client):
    return login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])


@pytest.fixture
def manager(client):
    return login(client, "manager", TEST_PASSWORDS["SEED_APPROVER_PASSWORD"])


def propose(client, incident_id, headers, description="Restart the DataNode"):
    response = client.post(
        f"/incidents/{incident_id}/actions",
        json={"action_type": "restart_service", "description": description},
        headers=headers,
    )
    return response.json()["id"]


def audit_actions(db_conn, action_id):
    rows = db_conn.execute(
        "SELECT action FROM audit_log"
        " WHERE entity_type = 'remediation_action' AND entity_id = %s ORDER BY id",
        (action_id,),
    ).fetchall()
    return [row["action"] for row in rows]


def test_an_engineer_can_propose_an_action(client, db_conn, incident_id, engineer):
    response = client.post(
        f"/incidents/{incident_id}/actions",
        json={"action_type": "restart_service", "description": "Restart the DataNode"},
        headers=engineer,
    )

    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert audit_actions(db_conn, response.json()["id"]) == ["propose"]


def test_proposing_for_an_unknown_incident_gives_404(client, engineer):
    response = client.post(
        "/incidents/999999/actions",
        json={"action_type": "rollback", "description": "Roll back the release"},
        headers=engineer,
    )

    assert response.status_code == 404


def test_an_engineer_cannot_approve(client, db_conn, incident_id, engineer):
    action_id = propose(client, incident_id, engineer)

    response = client.post(f"/actions/{action_id}/approve", headers=engineer)

    assert response.status_code == 403
    assert audit_actions(db_conn, action_id) == ["propose"]
    still = client.get(f"/incidents/{incident_id}/actions", headers=engineer).json()
    assert still["items"][0]["status"] == "pending"


def test_an_approver_can_approve_and_it_is_audited(
    client, db_conn, incident_id, engineer, manager
):
    action_id = propose(client, incident_id, engineer)

    response = client.post(f"/actions/{action_id}/approve", headers=manager)

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["decided_by_name"] == "manager"
    assert audit_actions(db_conn, action_id) == ["propose", "approve"]


def test_every_approved_action_has_an_audit_record(
    client, db_conn, incident_id, engineer, manager
):
    for number in range(3):
        action_id = propose(client, incident_id, engineer, f"Fix number {number}")
        client.post(f"/actions/{action_id}/approve", headers=manager)

    missing = db_conn.execute(
        "SELECT count(*) AS n FROM remediation_actions AS r"
        " WHERE r.status IN ('approved', 'executed_simulated') AND NOT EXISTS ("
        "   SELECT 1 FROM audit_log AS a WHERE a.entity_type = 'remediation_action'"
        "   AND a.entity_id = r.id AND a.action = 'approve')"
    ).fetchone()["n"]
    assert missing == 0


def test_a_rejection_keeps_the_reason(client, db_conn, incident_id, engineer, manager):
    action_id = propose(client, incident_id, engineer)

    response = client.post(
        f"/actions/{action_id}/reject",
        json={"reason": "Too risky during business hours"},
        headers=manager,
    )

    assert response.json()["status"] == "rejected"
    reason = db_conn.execute(
        "SELECT new_value->>'reason' AS reason FROM audit_log"
        " WHERE entity_id = %s AND action = 'reject'",
        (action_id,),
    ).fetchone()["reason"]
    assert reason == "Too risky during business hours"


def test_an_action_cannot_be_decided_twice(client, incident_id, engineer, manager):
    action_id = propose(client, incident_id, engineer)
    client.post(f"/actions/{action_id}/approve", headers=manager)

    response = client.post(f"/actions/{action_id}/reject", headers=manager)

    assert response.status_code == 409


def test_execute_needs_approval_first(client, incident_id, engineer, manager):
    action_id = propose(client, incident_id, engineer)

    too_early = client.post(f"/actions/{action_id}/execute", headers=engineer)
    client.post(f"/actions/{action_id}/approve", headers=manager)
    executed = client.post(f"/actions/{action_id}/execute", headers=engineer)

    assert too_early.status_code == 409
    assert executed.status_code == 200
    assert executed.json()["status"] == "executed_simulated"
    assert executed.json()["decided_by_name"] == "manager"


def test_the_approval_queue_shows_only_pending(client, incident_id, engineer, manager):
    first = propose(client, incident_id, engineer, "Restart the NameNode")
    second = propose(client, incident_id, engineer, "Restart the DataNode")
    client.post(f"/actions/{first}/approve", headers=manager)

    queue = client.get("/actions?status=pending", headers=manager).json()

    assert queue["total"] == 1
    assert [a["id"] for a in queue["items"]] == [second]


def test_approving_an_unknown_action_gives_404(client, manager):
    assert client.post("/actions/999999/approve", headers=manager).status_code == 404