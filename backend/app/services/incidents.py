"""Business logic for incidents and anomalies (the service layer).

Routers handle HTTP; this module holds the rules and the SQL, so the same
logic can be reused (for example by the Diagnosis Agent's tools).
"""

import psycopg

from app.services import audit

# Which status may follow which. Anything else is refused with 409.
ALLOWED_STATUS_CHANGES = {
    "open": {"investigating", "resolved"},
    "investigating": {"open", "resolved"},
    "resolved": {"investigating", "closed"},
    "closed": set(),
}

INCIDENT_COLUMNS = """
    i.id, i.title, i.service, i.severity, i.status, i.created_by,
    i.created_at, i.resolved_at,
    (SELECT count(*) FROM anomalies AS a WHERE a.incident_id = i.id) AS anomaly_count
"""

ANOMALY_COLUMNS = """
    a.id, a.incident_id, a.template_id, t.service, t.template, t.level,
    a.window_start, a.window_end, a.observed_count, a.expected_count, a.score
"""

SAMPLES_SQL = """
    SELECT anomaly_id, line_no, logged_at, level, component, message
    FROM log_samples WHERE anomaly_id = ANY(%s)
    ORDER BY anomaly_id, line_no
"""


class NotFoundError(Exception):
    """The requested record does not exist."""


class InvalidStatusChangeError(Exception):
    """The requested status change is not allowed."""


def list_incidents(
    conn: psycopg.Connection,
    *,
    status: str | None,
    service: str | None,
    severity: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """Return one page of incidents matching the filters, and the total count."""
    conditions, params = [], []
    for column, value in (
        ("status", status),
        ("service", service),
        ("severity", severity),
    ):
        if value is not None:
            conditions.append(f"i.{column} = %s")
            params.append(value)
    if search:
        conditions.append("i.title ILIKE %s")
        params.append(f"%{search}%")
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    # Only fixed column names are pasted into the SQL; values stay parameters.
    total = conn.execute(f"SELECT count(*) AS n FROM incidents AS i {where}", params)
    total = total.fetchone()["n"]
    rows = conn.execute(
        f"SELECT {INCIDENT_COLUMNS} FROM incidents AS i {where}"
        " ORDER BY i.created_at DESC, i.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return rows, total


def get_incident(conn: psycopg.Connection, incident_id: int) -> dict:
    """Return one incident with its anomalies, or raise NotFoundError."""
    incident = conn.execute(
        f"SELECT {INCIDENT_COLUMNS} FROM incidents AS i WHERE i.id = %s",
        (incident_id,),
    ).fetchone()
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found")
    incident["anomalies"] = conn.execute(
        f"SELECT {ANOMALY_COLUMNS} FROM anomalies AS a"
        " JOIN log_templates AS t ON t.id = a.template_id"
        " WHERE a.incident_id = %s ORDER BY a.window_start",
        (incident_id,),
    ).fetchall()
    attach_samples(conn, incident["anomalies"])
    return incident


def attach_samples(conn: psycopg.Connection, anomalies: list[dict]) -> None:
    """Add each anomaly's real log lines (its log evidence) as "samples"."""
    samples = {anomaly["id"]: [] for anomaly in anomalies}
    for row in conn.execute(SAMPLES_SQL, (list(samples),)).fetchall():
        samples[row["anomaly_id"]].append(row)
    for anomaly in anomalies:
        anomaly["samples"] = samples[anomaly["id"]]


def create_incident(
    conn: psycopg.Connection, user_id: int, title: str, service: str, severity: str
) -> dict:
    """Create an incident by hand and record it in the audit log."""
    new_id = conn.execute(
        "INSERT INTO incidents (title, service, severity, created_by)"
        " VALUES (%s, %s, %s, %s) RETURNING id",
        (title, service, severity, user_id),
    ).fetchone()["id"]
    audit.record(
        conn,
        user_id,
        "create",
        "incident",
        new_id,
        new_value={"title": title, "service": service, "severity": severity},
    )
    conn.commit()
    return get_incident(conn, new_id)


def change_status(
    conn: psycopg.Connection, user_id: int, incident_id: int, new_status: str
) -> dict:
    """Move an incident to a new status, if allowed, and audit the change."""
    current = conn.execute(
        "SELECT status FROM incidents WHERE id = %s FOR UPDATE", (incident_id,)
    ).fetchone()
    if current is None:
        raise NotFoundError(f"Incident {incident_id} not found")
    old_status = current["status"]
    if new_status not in ALLOWED_STATUS_CHANGES[old_status]:
        raise InvalidStatusChangeError(
            f"Cannot change status from {old_status} to {new_status}"
        )
    # Resolving stamps resolved_at; reopening (back to open or investigating)
    # clears it, so an open incident never shows an old resolved time; closing
    # keeps it. The audit log still holds every earlier change.
    conn.execute(
        "UPDATE incidents SET status = %(status)s,"
        " resolved_at = CASE"
        "   WHEN %(status)s = 'resolved' THEN now()"
        "   WHEN %(status)s IN ('open', 'investigating') THEN NULL"
        "   ELSE resolved_at"
        " END"
        " WHERE id = %(id)s",
        {"status": new_status, "id": incident_id},
    )
    audit.record(
        conn,
        user_id,
        "status_change",
        "incident",
        incident_id,
        old_value={"status": old_status},
        new_value={"status": new_status},
    )
    conn.commit()
    return get_incident(conn, incident_id)


def list_anomalies(
    conn: psycopg.Connection, *, service: str | None, page: int, page_size: int
) -> tuple[list[dict], int]:
    """Return one page of anomaly windows (newest first) and the total count."""
    where, params = "", []
    if service is not None:
        where, params = "WHERE t.service = %s", [service]
    base = (
        f"FROM anomalies AS a JOIN log_templates AS t ON t.id = a.template_id {where}"
    )
    total = conn.execute(f"SELECT count(*) AS n {base}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {ANOMALY_COLUMNS} {base}"
        " ORDER BY a.window_start DESC, a.id DESC LIMIT %s OFFSET %s",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return rows, total
