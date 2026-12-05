"""Data-quality checks on the Silver and Gold output of one service.

Each check records the measured value, the threshold it must meet and
whether it passed. Results are saved to
data/gold/<service>/quality_results.parquet, with the same columns as the
data_quality_results table, so they can be loaded and shown in the app.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.templates import has_fixed_words

MIN_PARSE_RATE = 0.99  # Section 6.4: timestamp parse rate of at least 99%
MIN_TEMPLATE_COVERAGE = 0.95  # AC-01: parsing coverage above 95% of lines

RESULT_SCHEMA = pa.schema(
    [
        ("run_id", pa.string()),
        ("service", pa.string()),
        ("check_name", pa.string()),
        ("metric_value", pa.float64()),
        ("threshold", pa.float64()),
        ("passed", pa.bool_()),
        ("checked_at", pa.timestamp("ms", tz="UTC")),
    ]
)

SILVER_SQL = """
    SELECT count(*) AS total_rows,
           count(*) FILTER (
               WHERE timestamp IS NULL OR level IS NULL OR template_id IS NULL
           ) AS rows_with_missing_fields
    FROM read_parquet(?)
"""

GOLD_SQL = """
    SELECT coalesce(sum(event_count), 0) AS total_events,
           count(*) FILTER (WHERE event_count < 0) AS negative_counts
    FROM read_parquet(?)
"""

DUPLICATE_KEYS_SQL = """
    SELECT count(*) FROM (
        SELECT template_id, minute
        FROM read_parquet(?)
        GROUP BY template_id, minute
        HAVING count(*) > 1
    )
"""


def run_quality_checks(
    service: str, silver_stats: dict, silver_root: Path, gold_root: Path
) -> list[dict]:
    """Run all checks for one service, save the results and return them."""
    silver_events = str(silver_root / service / "date=*" / "events.parquet")
    gold_counts = str(gold_root / service / "date=*" / "template_minute_counts.parquet")
    templates = pq.read_table(gold_root / service / "templates.parquet").to_pylist()

    con = duckdb.connect()
    silver_rows, missing_fields = con.execute(SILVER_SQL, [silver_events]).fetchone()
    gold_events, negative_counts = con.execute(GOLD_SQL, [gold_counts]).fetchone()
    duplicate_keys = con.execute(DUPLICATE_KEYS_SQL, [gold_counts]).fetchone()[0]
    con.close()

    parse_rate = silver_stats["parsed_lines"] / silver_stats["total_lines"]
    template_lines = sum(t["line_count"] for t in templates)
    covered_lines = sum(
        t["line_count"] for t in templates if has_fixed_words(t["template"])
    )
    coverage = covered_lines / template_lines

    # (check name, measured value, threshold, passed?)
    checks = [
        (
            "timestamp_parse_rate",
            parse_rate,
            MIN_PARSE_RATE,
            parse_rate >= MIN_PARSE_RATE,
        ),
        (
            "template_coverage",
            coverage,
            MIN_TEMPLATE_COVERAGE,
            coverage >= MIN_TEMPLATE_COVERAGE,
        ),
        ("rows_with_missing_fields", missing_fields, 0, missing_fields == 0),
        ("negative_counts", negative_counts, 0, negative_counts == 0),
        ("duplicate_gold_keys", duplicate_keys, 0, duplicate_keys == 0),
        (
            "gold_minus_silver_rows",
            gold_events - silver_rows,
            0,
            gold_events == silver_rows,
        ),
    ]

    run_id = str(uuid.uuid4())
    checked_at = datetime.now(UTC)
    results = [
        {
            "run_id": run_id,
            "service": service,
            "check_name": name,
            "metric_value": float(value),
            "threshold": float(threshold),
            "passed": bool(passed),
            "checked_at": checked_at,
        }
        for name, value, threshold, passed in checks
    ]
    pq.write_table(
        pa.Table.from_pylist(results, RESULT_SCHEMA),
        gold_root / service / "quality_results.parquet",
    )
    return results