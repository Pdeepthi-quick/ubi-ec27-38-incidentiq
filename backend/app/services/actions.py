"""Business logic for remediation actions and the approval gate (AC-04).

An action is a proposed fix for an incident (for example "restart the
DataNode"). Its life cycle is:

    pending --approve--> approved --execute--> executed_simulated
    pending --reject---> rejected

Only an approver may approve or reject (the router checks the role), and
nothing can be executed before it is approved. Every step is written to
the audit log in the same transaction as the change, so an approved action
without an audit record cannot exist. The Diagnosis Agent will call
propose_action too, passing its agent_run_id.
"""

import psycopg

from app.services import audit
from app.services.incidents import NotFoundError

# decision -> (status it must have now, status it gets)
TRANSITIONS = {
    "approve": ("pending", "approved"),
    "reject": ("pending", "rejected"),
    "execute": ("approved", "executed_simulated"),
}

ACTION_COLUMNS = """
    r.id, r.incident_id, r.agent_run_id, r.action_type, r.description, r.status,
    r.decided_by, u.username AS decided_by_name, r.decided_at, r.created_at
"""
ACTION_FROM = (
    "FROM remediation_actions AS r LEFT JOIN users AS u ON u.id = r.decided_by"
)


class InvalidActionStateError(Exception):
    """The action is not in the right status for this step."""


def get_action(conn: psycopg.Connection, action_id: int) -> dict:
    """Return one action, or raise NotFoundError."""
    action = conn.execute(
        f"SELECT {ACTION_COLUMNS} {ACTION_FROM} WHERE r.id = %s", (action_id,)
    ).fetchone()
    if action is None:
        raise NotFoundError(f"Action {action_id} not found")
    return action


def propose_action(
    conn: psycopg.Connection,
    user_id: int,
    incident_id: int,
    action_type: str,
    description: str,
    agent_run_id: int | None = None,
) -> dict:
    """Add a pending action to an incident and audit who proposed it."""
    exists = conn.execute(
        "SELECT 1 FROM incidents WHERE id = %s", (incident_id,)
    ).fetchone()
    if exists is None:
        raise NotFoundError(f"Incident {incident_id} not found")
    new_id = conn.execute(
        "INSERT INTO remediation_actions"
        " (incident_id, agent_run_id, action_type, description)"
        " VALUES (%s, %s, %s, %s) RETURNING id",
        (incident_id, agent_run_id, action_type, description),
    ).fetchone()["id"]
    audit.record(
        conn,
        user_id,
        "propose",
        "remediation_action",
        new_id,
        new_value={"status": "pending", "action_type": action_type},
    )
    conn.commit()
    return get_action(conn, new_id)


def decide(
    conn: psycopg.Connection,
    user_id: int,
    action_id: int,
    decision: str,
    reason: str | None = None,
) -> dict:
    """Approve, reject or execute an action, if its status allows it."""
    current = conn.execute(
        "SELECT status FROM remediation_actions WHERE id = %s FOR UPDATE",
        (action_id,),
    ).fetchone()
    if current is None:
        raise NotFoundError(f"Action {action_id} not found")
    needed, new_status = TRANSITIONS[decision]
    if current["status"] != needed:
        raise InvalidActionStateError(
            f"Cannot {decision} an action that is {current['status']}"
        )
    if decision == "execute":
        # Keeps who approved it; the audit log records who executed it.
        conn.execute(
            "UPDATE remediation_actions SET status = %s WHERE id = %s",
            (new_status, action_id),
        )
    else:
        conn.execute(
            "UPDATE remediation_actions"
            " SET status = %s, decided_by = %s, decided_at = now() WHERE id = %s",
            (new_status, user_id, action_id),
        )
    new_value = {"status": new_status}
    if reason:
        new_value["reason"] = reason
    audit.record(
        conn,
        user_id,
        decision,
        "remediation_action",
        action_id,
        old_value={"status": current["status"]},
        new_value=new_value,
    )
    conn.commit()
    return get_action(conn, action_id)


def list_actions(
    conn: psycopg.Connection,
    *,
    incident_id: int | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """Return one page of actions (newest first) and the total count."""
    conditions, params = [], []
    if incident_id is not None:
        conditions.append("r.incident_id = %s")
        params.append(incident_id)
    if status is not None:
        conditions.append("r.status = %s")
        params.append(status)
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    total = conn.execute(
        f"SELECT count(*) AS n FROM remediation_actions AS r {where}", params
    ).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {ACTION_COLUMNS} {ACTION_FROM} {where}"
        " ORDER BY r.created_at DESC, r.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return rows, total