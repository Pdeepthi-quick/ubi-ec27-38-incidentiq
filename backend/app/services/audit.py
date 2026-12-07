"""Write rows to the audit log: who did what, to which record, and when."""

import psycopg
from psycopg.types.json import Jsonb

INSERT_AUDIT_SQL = """
    INSERT INTO audit_log (actor_id, action, entity_type, entity_id, old_value, new_value)
    VALUES (%s, %s, %s, %s, %s, %s)
"""


def record(
    conn: psycopg.Connection,
    actor_id: int,
    action: str,
    entity_type: str,
    entity_id: int,
    old_value: dict | None = None,
    new_value: dict | None = None,
) -> None:
    """Add one audit row. The caller commits it together with the change."""
    conn.execute(
        INSERT_AUDIT_SQL,
        (
            actor_id,
            action,
            entity_type,
            entity_id,
            Jsonb(old_value) if old_value is not None else None,
            Jsonb(new_value) if new_value is not None else None,
        ),
    )