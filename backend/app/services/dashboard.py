"""Numbers for the dashboard (FR-M05), MTTR (FR-G03) and data quality.

Every query here runs on the small tables (incidents, anomalies and the
per-minute Gold counts), never on raw log lines, so the dashboard stays
well under the 2-second limit of AC-05. The request log line of each call
shows its duration_ms as evidence.
"""

import psycopg

STATUSES = ("open", "investigating", "resolved", "closed")
SEVERITIES = ("P1", "P2", "P3", "P4")
SERVICES = ("hdfs", "ssh")

# MTTR = mean time to recovery. The logs are replayed history, so we
# measure it on the log timeline: from the start of an incident's first
# anomaly window to the end of its last one (how long the system stayed
# unhealthy). Using resolved_at would measure years between the 2008 log
# time and today, which means nothing.
MTTR_SQL = """
    SELECT round(avg(extract(epoch FROM last_end - first_start) / 60), 1) AS minutes
    FROM (
        SELECT min(window_start) AS first_start, max(window_end) AS last_end
        FROM anomalies
        WHERE incident_id IS NOT NULL
        GROUP BY incident_id
    ) AS spans
"""

NOISE_SQL = """
    SELECT
        (SELECT coalesce(sum(event_count), 0) FROM log_events_agg) AS log_lines,
        (SELECT count(*) FROM log_events_agg) AS minute_counts,
        (SELECT count(*) FROM anomalies) AS anomaly_windows,
        (SELECT count(*) FROM incidents) AS incidents
"""

# Lines per hour (or day) and the share from WARN/ERROR templates (FR-M03).
# Buckets are cut in UTC, the time zone of all our timestamps.
ERROR_RATE_SQL = """
    SELECT date_trunc(%s, e.minute, 'UTC') AS bucket_start,
           sum(e.event_count) AS total_lines,
           coalesce(sum(e.event_count)
                    FILTER (WHERE t.level IN ('WARN', 'ERROR')), 0) AS warn_error_lines
    FROM log_events_agg AS e
    JOIN log_templates AS t ON t.id = e.template_id
    WHERE t.service = %s
    GROUP BY 1
    ORDER BY 1
"""

# The newest run's results for each service.
LATEST_QUALITY_SQL = """
    SELECT q.service, q.run_id::text AS run_id, q.check_name, q.metric_value,
           q.threshold, q.passed, q.checked_at
    FROM data_quality_results AS q
    WHERE q.run_id IN (
        SELECT DISTINCT ON (service) run_id
        FROM data_quality_results
        ORDER BY service, checked_at DESC
    )
    ORDER BY q.service, q.check_name
"""


def count_by(conn: psycopg.Connection, column: str, keys: tuple) -> dict[str, int]:
    """Count incidents per value of one column, with 0 for missing values."""
    # Only our own fixed column names reach the SQL text, never user input.
    rows = conn.execute(
        f"SELECT {column} AS key, count(*) AS n FROM incidents GROUP BY {column}"
    ).fetchall()
    counts = dict.fromkeys(keys, 0)
    counts.update({row["key"]: row["n"] for row in rows})
    return counts


def summary(conn: psycopg.Connection) -> dict:
    """Headline numbers for the dashboard."""
    by_status = count_by(conn, "status", STATUSES)
    pending = conn.execute(
        "SELECT count(*) AS n FROM remediation_actions WHERE status = 'pending'"
    ).fetchone()["n"]
    return {
        "incidents_total": sum(by_status.values()),
        "open_incidents": by_status["open"] + by_status["investigating"],
        "by_status": by_status,
        "by_severity": count_by(conn, "severity", SEVERITIES),
        "by_service": count_by(conn, "service", SERVICES),
        "pending_actions": pending,
        "mttr_minutes": conn.execute(MTTR_SQL).fetchone()["minutes"],
        "noise_reduction": conn.execute(NOISE_SQL).fetchone(),
    }


def error_rate(conn: psycopg.Connection, service: str, bucket: str) -> list[dict]:
    """Error-rate time series for one service, per hour or per day."""
    rows = conn.execute(ERROR_RATE_SQL, (bucket, service)).fetchall()
    for row in rows:
        row["error_rate"] = round(row["warn_error_lines"] / row["total_lines"], 4)
    return rows


def latest_quality(conn: psycopg.Connection) -> list[dict]:
    """Results of the most recent data-quality run, for each service."""
    return conn.execute(LATEST_QUALITY_SQL).fetchall()