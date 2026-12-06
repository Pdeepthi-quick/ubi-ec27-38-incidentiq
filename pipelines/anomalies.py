"""Gold step 2: find anomaly windows in the per-minute template counts.

For every template we work out how many lines it normally produces per
minute (its expected count), counting minutes with no lines as 0. Minutes
when the whole service logged nothing (gaps in the data) are left out, so
a gap is never mistaken for a drop.

Each minute then gets a score: how far the count is above normal, measured
in "typical wobbles" for that template:

    score = (count - expected) / spread
    spread = the larger of sqrt(expected) and 1.4826 * MAD

sqrt(expected) is the wobble a steady (Poisson) count would have. Busy
templates are often burstier than that, so MAD (median absolute
deviation, a robust measure of spread) is used when it is larger. A busy,
bursty template therefore needs a big jump to score high, while a rare
template (normally almost never seen) scores high as soon as it appears.
Minutes scoring at or above the threshold are flagged, and flagged minutes
next to each other become one anomaly window.

Output: data/gold/<service>/anomaly_windows.parquet

Run from the project folder:
  python3 -m pipelines.anomalies --service hdfs
  python3 -m pipelines.anomalies --service ssh --threshold 10
"""

import argparse
from datetime import timedelta
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.gold import GOLD_ROOT

# Chosen by how many windows each threshold produced on the full data
# (SSH / HDFS): 10 -> 1,739 / 610, 20 -> 361 / 355, 50 -> 72 / 140.
# Lower thresholds mostly add small windows, which would be alert noise.
DEFAULT_THRESHOLD = 50.0
ONE_MINUTE = timedelta(minutes=1)

SCORES_SQL = """
    WITH counts AS (
        SELECT template_id, minute, event_count FROM read_parquet(?)
    ),
    active_minutes AS (SELECT DISTINCT minute FROM counts),
    templates AS (SELECT DISTINCT template_id FROM counts),
    grid AS (
        SELECT t.template_id, m.minute, coalesce(c.event_count, 0) AS event_count
        FROM templates AS t
        CROSS JOIN active_minutes AS m
        LEFT JOIN counts AS c USING (template_id, minute)
    ),
    expected AS (
        SELECT template_id,
               avg(event_count) AS expected_count,
               greatest(sqrt(avg(event_count)), 1.4826 * mad(event_count)) AS spread
        FROM grid
        GROUP BY template_id
    )
    SELECT g.template_id,
           g.minute,
           g.event_count,
           e.expected_count,
           (g.event_count - e.expected_count) / e.spread AS score
    FROM grid AS g
    JOIN expected AS e USING (template_id)
    WHERE g.event_count > 0
    ORDER BY g.template_id, g.minute
"""

WINDOW_SCHEMA = pa.schema(
    [
        ("template_id", pa.int32()),
        ("window_start", pa.timestamp("us", tz="UTC")),
        ("window_end", pa.timestamp("us", tz="UTC")),
        ("observed_count", pa.int64()),
        ("expected_count", pa.float64()),
        ("score", pa.float64()),
    ]
)


def score_minutes(con: duckdb.DuckDBPyConnection, counts_glob: str) -> list[dict]:
    """Score every (template, minute) that has at least one line."""
    return con.sql(SCORES_SQL, params=[counts_glob]).to_arrow_table().to_pylist()


def merge_into_windows(flagged: list[dict]) -> list[dict]:
    """Join flagged minutes of the same template that follow each other.

    `flagged` must be sorted by template_id, then minute. A window covers
    [window_start, window_end), so window_end is one minute after the last
    flagged minute.
    """
    windows: list[dict] = []
    for row in flagged:
        current = windows[-1] if windows else None
        if (
            current is not None
            and current["template_id"] == row["template_id"]
            and current["window_end"] == row["minute"]
        ):
            current["window_end"] = row["minute"] + ONE_MINUTE
            current["observed_count"] += row["event_count"]
            current["expected_count"] += row["expected_count"]
            current["score"] = max(current["score"], row["score"])
        else:
            windows.append(
                {
                    "template_id": row["template_id"],
                    "window_start": row["minute"],
                    "window_end": row["minute"] + ONE_MINUTE,
                    "observed_count": row["event_count"],
                    "expected_count": row["expected_count"],
                    "score": row["score"],
                }
            )
    return windows


def build_anomalies(service: str, gold_root: Path, threshold: float) -> list[dict]:
    """Find anomaly windows for one service and save them to Gold."""
    counts_glob = str(gold_root / service / "date=*" / "template_minute_counts.parquet")
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    scored = score_minutes(con, counts_glob)
    con.close()

    flagged = [row for row in scored if row["score"] >= threshold]
    windows = merge_into_windows(flagged)
    pq.write_table(
        pa.Table.from_pylist(windows, WINDOW_SCHEMA),
        gold_root / service / "anomaly_windows.parquet",
    )
    return windows


def main() -> None:
    parser = argparse.ArgumentParser(description="Find anomaly windows in Gold.")
    parser.add_argument("--service", choices=["hdfs", "ssh"], required=True)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    args = parser.parse_args()

    windows = build_anomalies(args.service, GOLD_ROOT, args.threshold)
    print(
        f"{args.service}: {len(windows):,} anomaly windows at threshold {args.threshold:g}"
    )
    for window in sorted(windows, key=lambda w: w["score"], reverse=True)[:5]:
        print(
            f"  template {window['template_id']:>3}  {window['window_start']:%Y-%m-%d %H:%M}"
            f"  observed {window['observed_count']:>6,}"
            f"  expected {window['expected_count']:>9.1f}  score {window['score']:.1f}"
        )


if __name__ == "__main__":
    main()