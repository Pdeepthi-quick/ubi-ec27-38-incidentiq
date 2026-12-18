"""Gold step 3: sample log lines for every anomaly window.

Counts show that something is unusual; real log lines show what. For each
anomaly window this keeps the first SAMPLES_PER_WINDOW Silver events of
that template inside the window, in time order. The incident page shows
them as log evidence, and the Diagnosis Agent reads them with its
get_log_samples tool.

The choice is deterministic (earliest lines first, ties broken by the
message text), so running it twice writes the same file (AC-06).

Output: data/gold/<service>/log_samples.parquet
Run from the project folder (after the anomalies step):
  python3 -m pipelines.samples
  python3 -m pipelines.samples --service ssh
"""

import argparse
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.gold import GOLD_ROOT
from pipelines.silver import SILVER_ROOT

SAMPLES_PER_WINDOW = 5
MESSAGE_CHARS = 500  # longer lines are cut; the template already says the rest

SAMPLE_SCHEMA = pa.schema(
    [
        ("template_id", pa.int32()),
        ("window_start", pa.timestamp("us", tz="UTC")),
        ("line_no", pa.int16()),
        ("logged_at", pa.timestamp("us", tz="UTC")),
        ("level", pa.string()),
        ("component", pa.string()),
        ("message", pa.string()),
    ]
)

SAMPLES_SQL = """
    SELECT
        w.template_id,
        w.window_start,
        row_number() OVER (
            PARTITION BY w.template_id, w.window_start
            ORDER BY e.timestamp, e.message
        ) AS line_no,
        e.timestamp AS logged_at,
        e.level,
        e.component,
        left(e.message, $chars) AS message
    FROM read_parquet($windows) AS w
    JOIN read_parquet($events, hive_partitioning = true) AS e
      ON e.template_id = w.template_id
     AND e.timestamp >= w.window_start
     AND e.timestamp < w.window_end
    QUALIFY line_no <= $per_window
    ORDER BY w.template_id, w.window_start, line_no
"""


def build_log_samples(
    service: str,
    silver_root: Path,
    gold_root: Path,
    per_window: int = SAMPLES_PER_WINDOW,
) -> int:
    """Write the sample lines of every anomaly window; return how many."""
    windows_file = gold_root / service / "anomaly_windows.parquet"
    events_glob = str(silver_root / service / "date=*" / "events.parquet")
    rows: list[dict] = []
    if pq.read_metadata(windows_file).num_rows:
        con = duckdb.connect()
        con.execute("SET TimeZone = 'UTC'")
        rows = (
            con.sql(
                SAMPLES_SQL,
                params={
                    "windows": str(windows_file),
                    "events": events_glob,
                    "chars": MESSAGE_CHARS,
                    "per_window": per_window,
                },
            )
            .to_arrow_table()
            .to_pylist()
        )
        con.close()
    pq.write_table(
        pa.Table.from_pylist(rows, SAMPLE_SCHEMA),
        gold_root / service / "log_samples.parquet",
    )
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample log lines per anomaly.")
    parser.add_argument("--service", choices=["all", "hdfs", "ssh"], default="all")
    args = parser.parse_args()
    services = ["hdfs", "ssh"] if args.service == "all" else [args.service]
    for service in services:
        count = build_log_samples(service, SILVER_ROOT, GOLD_ROOT)
        print(f"{service}: {count:,} sample lines")


if __name__ == "__main__":
    main()
