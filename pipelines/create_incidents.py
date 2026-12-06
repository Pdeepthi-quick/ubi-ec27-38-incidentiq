"""Group anomaly windows into incidents.

Several templates often spike at the same time because of one underlying
problem, so windows of the same service that start within GROUP_GAP of
the previous window's end become one incident. Only anomalies that are not
yet part of an incident are grouped, so running this twice creates no
duplicate incidents.

Each new incident gets:
  - created_at = start of its first window (when a live system would have
    raised it), and created_by = NULL (made by the detector, not a person)
  - a severity from its highest anomaly score and whether any of its
    templates is a warning (see severity_for)
  - a title naming the service and the template with the highest score

Run from the project folder, with the database running:
  python3 -m pipelines.create_incidents
"""

from datetime import timedelta

import psycopg
from psycopg.rows import dict_row

from pipelines.db import connect

GROUP_GAP = timedelta(minutes=30)

UNGROUPED_SQL = """
    SELECT a.id, t.service, t.template, t.level, a.window_start, a.window_end, a.score
    FROM anomalies AS a
    JOIN log_templates AS t ON t.id = a.template_id
    WHERE a.incident_id IS NULL
    ORDER BY t.service, a.window_start
"""

INSERT_INCIDENT_SQL = """
    INSERT INTO incidents (title, service, severity, created_at)
    VALUES (%s, %s, %s, %s)
    RETURNING id
"""

LINK_ANOMALIES_SQL = "UPDATE anomalies SET incident_id = %s WHERE id = ANY(%s)"


def severity_for(max_score: float, has_warning: bool) -> str:
    """Rate an incident from P1 (worst) to P4.

    A spike in WARN/ERROR messages is more serious than a burst of normal
    (INFO) messages, which usually means the system is busy, not broken.
    Within each kind, a very unusual spike (score 200 or more) ranks higher.
    """
    very_unusual = max_score >= 200
    if has_warning:
        return "P1" if very_unusual else "P2"
    return "P3" if very_unusual else "P4"


def group_windows(windows: list[dict], gap: timedelta = GROUP_GAP) -> list[list[dict]]:
    """Split windows (sorted by service, then start) into incident groups."""
    groups: list[list[dict]] = []
    group_end = None
    for window in windows:
        same_group = (
            groups
            and groups[-1][0]["service"] == window["service"]
            and window["window_start"] <= group_end + gap
        )
        if same_group:
            groups[-1].append(window)
            group_end = max(group_end, window["window_end"])
        else:
            groups.append([window])
            group_end = window["window_end"]
    return groups


def title_for(group: list[dict]) -> str:
    """Name the service and the template of the highest-scoring window."""
    top = max(group, key=lambda w: w["score"])
    template = top["template"]
    if len(template) > 60:
        template = template[:57] + "..."
    return f"{top['service'].upper()}: unusual activity in '{template}'"


def create_incidents(conn: psycopg.Connection) -> int:
    """Group all ungrouped anomalies into new incidents; return how many."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(UNGROUPED_SQL)
        windows = cur.fetchall()
        groups = group_windows(windows)
        for group in groups:
            cur.execute(
                INSERT_INCIDENT_SQL,
                (
                    title_for(group),
                    group[0]["service"],
                    severity_for(
                        max(w["score"] for w in group),
                        any(w["level"] in ("WARN", "ERROR") for w in group),
                    ),
                    group[0]["window_start"],
                ),
            )
            incident_id = cur.fetchone()["id"]
            cur.execute(LINK_ANOMALIES_SQL, (incident_id, [w["id"] for w in group]))
    conn.commit()
    return len(groups)


def main() -> None:
    with connect() as conn:
        created = create_incidents(conn)
        print(f"Created {created:,} incidents")
        rows = conn.execute(
            "SELECT service, severity, count(*) FROM incidents "
            "GROUP BY service, severity ORDER BY service, severity"
        ).fetchall()
        print("Incidents now in the database (service, severity, count):")
        for service, severity, count in rows:
            print(f"  {service}  {severity}  {count}")


if __name__ == "__main__":
    main()