"""Saving and reading Diagnosis Agent runs (the agent_runs table).

A run is saved as soon as it starts and its trace after every step, so a
run that crashes or times out still shows how far it got (AC-13).
"""

import json
from functools import partial

import psycopg
from psycopg.types.json import Jsonb

from app.services import audit
from app.services.actions import ACTION_COLUMNS, ACTION_FROM
from app.services.incidents import NotFoundError

RUN_COLUMNS = """
    id, incident_id, requested_by, status, step_count, trace, recommendation,
    citations, started_at, finished_at
"""

# Dates and numbers from the database become text inside the JSON.
dumps = partial(json.dumps, default=str)


def create_run(conn: psycopg.Connection, incident_id: int, user_id: int) -> int:
    """Start a run (status running) and audit who started it."""
    run_id = conn.execute(
        "INSERT INTO agent_runs (incident_id, requested_by) VALUES (%s, %s)"
        " RETURNING id",
        (incident_id, user_id),
    ).fetchone()["id"]
    audit.record(
        conn,
        user_id,
        "start",
        "agent_run",
        run_id,
        new_value={"incident_id": incident_id, "status": "running"},
    )
    conn.commit()
    return run_id


def save_trace(
    conn: psycopg.Connection, run_id: int, trace: list[dict], step_count: int
) -> None:
    conn.execute(
        "UPDATE agent_runs SET trace = %s, step_count = %s WHERE id = %s",
        (Jsonb(trace, dumps=dumps), step_count, run_id),
    )
    conn.commit()


def finish_run(
    conn: psycopg.Connection,
    run_id: int,
    status: str,
    trace: list[dict],
    step_count: int,
    recommendation: str | None = None,
    citations: list[dict] | None = None,
) -> None:
    conn.execute(
        "UPDATE agent_runs SET status = %s, trace = %s, step_count = %s,"
        " recommendation = %s, citations = %s, finished_at = now() WHERE id = %s",
        (
            status,
            Jsonb(trace, dumps=dumps),
            step_count,
            recommendation,
            Jsonb(citations or [], dumps=dumps),
            run_id,
        ),
    )
    conn.commit()


def get_run(conn: psycopg.Connection, run_id: int) -> dict:
    """One run with its full trace and the actions it proposed."""
    run = conn.execute(
        f"SELECT {RUN_COLUMNS} FROM agent_runs WHERE id = %s", (run_id,)
    ).fetchone()
    if run is None:
        raise NotFoundError(f"Agent run {run_id} not found")
    run["actions"] = conn.execute(
        f"SELECT {ACTION_COLUMNS} {ACTION_FROM} WHERE r.agent_run_id = %s"
        " ORDER BY r.id",
        (run_id,),
    ).fetchall()
    return run


def list_runs(conn: psycopg.Connection, incident_id: int) -> list[dict]:
    """All runs for one incident, newest first (without the long trace)."""
    return conn.execute(
        "SELECT id, incident_id, requested_by, status, step_count, recommendation,"
        " started_at, finished_at FROM agent_runs WHERE incident_id = %s"
        " ORDER BY started_at DESC, id DESC",
        (incident_id,),
    ).fetchall()
