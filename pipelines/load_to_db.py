"""Load the Gold layer into PostgreSQL.

For each service this loads templates, per-minute counts, anomaly windows,
sample log lines for each window and data-quality results. Every write is an "upsert": when a row with the
same key already exists it is updated instead of added, so loading twice
gives exactly the same database (AC-06).

Run from the project folder, with the database running:
  python3 -m pipelines.load_to_db
"""

from pathlib import Path

import psycopg
import pyarrow.parquet as pq

from pipelines.db import connect
from pipelines.gold import GOLD_ROOT

UPSERT_TEMPLATE_SQL = """
    INSERT INTO log_templates (service, pipeline_template_id, template, level)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (service, pipeline_template_id)
    DO UPDATE SET template = EXCLUDED.template, level = EXCLUDED.level
"""

TEMPLATE_IDS_SQL = """
    SELECT pipeline_template_id, id FROM log_templates WHERE service = %s
"""

UPSERT_COUNT_SQL = """
    INSERT INTO log_events_agg (template_id, minute, event_count)
    VALUES (%s, %s, %s)
    ON CONFLICT (template_id, minute)
    DO UPDATE SET event_count = EXCLUDED.event_count
"""

UPSERT_ANOMALY_SQL = """
    INSERT INTO anomalies
        (template_id, window_start, window_end, observed_count, expected_count, score)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (template_id, window_start)
    DO UPDATE SET window_end = EXCLUDED.window_end,
                  observed_count = EXCLUDED.observed_count,
                  expected_count = EXCLUDED.expected_count,
                  score = EXCLUDED.score
"""

ANOMALY_IDS_SQL = """
    SELECT a.template_id, a.window_start, a.id
    FROM anomalies AS a JOIN log_templates AS t ON t.id = a.template_id
    WHERE t.service = %s
"""

UPSERT_SAMPLE_SQL = """
    INSERT INTO log_samples
        (anomaly_id, line_no, logged_at, level, component, message)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (anomaly_id, line_no)
    DO UPDATE SET logged_at = EXCLUDED.logged_at,
                  level = EXCLUDED.level,
                  component = EXCLUDED.component,
                  message = EXCLUDED.message
"""

INSERT_QUALITY_SQL = """
    INSERT INTO data_quality_results
        (run_id, service, check_name, metric_value, threshold, passed, checked_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (run_id, service, check_name) DO NOTHING
"""


def read_rows(paths: list[Path]) -> list[dict]:
    """Read one or more Parquet files into a list of row dictionaries."""
    rows = []
    for path in paths:
        rows.extend(pq.read_table(path).to_pylist())
    return rows


def load_service(conn: psycopg.Connection, service: str, gold_root: Path) -> dict:
    """Load one service's Gold files and return how many rows of each kind."""
    gold_dir = gold_root / service
    templates = read_rows([gold_dir / "templates.parquet"])
    counts = read_rows(sorted(gold_dir.glob("date=*/template_minute_counts.parquet")))
    windows = read_rows([gold_dir / "anomaly_windows.parquet"])
    samples_file = gold_dir / "log_samples.parquet"
    samples = read_rows([samples_file]) if samples_file.exists() else []
    quality = read_rows([gold_dir / "quality_results.parquet"])

    with conn.cursor() as cur:
        cur.executemany(
            UPSERT_TEMPLATE_SQL,
            [(service, t["template_id"], t["template"], t["level"]) for t in templates],
        )
        # The database gives each template its own id; map pipeline id -> db id.
        cur.execute(TEMPLATE_IDS_SQL, (service,))
        db_id = dict(cur.fetchall())

        cur.executemany(
            UPSERT_COUNT_SQL,
            [(db_id[c["template_id"]], c["minute"], c["event_count"]) for c in counts],
        )
        cur.executemany(
            UPSERT_ANOMALY_SQL,
            [
                (
                    db_id[w["template_id"]],
                    w["window_start"],
                    w["window_end"],
                    w["observed_count"],
                    w["expected_count"],
                    w["score"],
                )
                for w in windows
            ],
        )
        # Samples belong to an anomaly: map (db template id, start) -> anomaly id.
        cur.execute(ANOMALY_IDS_SQL, (service,))
        anomaly_id = {(t, start): a for t, start, a in cur.fetchall()}
        cur.executemany(
            UPSERT_SAMPLE_SQL,
            [
                (
                    anomaly_id[(db_id[s["template_id"]], s["window_start"])],
                    s["line_no"],
                    s["logged_at"],
                    s["level"],
                    s["component"],
                    s["message"],
                )
                for s in samples
            ],
        )
        cur.executemany(
            INSERT_QUALITY_SQL,
            [
                (
                    q["run_id"],
                    q["service"],
                    q["check_name"],
                    q["metric_value"],
                    q["threshold"],
                    q["passed"],
                    q["checked_at"],
                )
                for q in quality
            ],
        )
    conn.commit()
    return {
        "templates": len(templates),
        "minute_counts": len(counts),
        "anomaly_windows": len(windows),
        "log_samples": len(samples),
        "quality_results": len(quality),
    }


def main() -> None:
    with connect() as conn:
        for service in ("hdfs", "ssh"):
            loaded = load_service(conn, service, GOLD_ROOT)
            print(
                f"{service}: loaded "
                + ", ".join(f"{v:,} {k}" for k, v in loaded.items())
            )
        with conn.cursor() as cur:
            print("Rows now in the database:")
            for table in (
                "log_templates",
                "log_events_agg",
                "anomalies",
                "log_samples",
            ):
                # The table names come from the fixed list above, not from input.
                cur.execute(f"SELECT count(*) FROM {table}")
                print(f"  {table}: {cur.fetchone()[0]:,}")


if __name__ == "__main__":
    main()
