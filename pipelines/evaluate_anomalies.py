"""Measure both anomaly detectors against the HDFS labels (AC-02).

The labels mark each HDFS block as Normal or Anomaly. For every setting
this prints:

  precision = flagged Anomaly blocks / all flagged blocks
  recall    = flagged Anomaly blocks / all Anomaly blocks   (AC-02: >= 0.6)

A. Time-window detector (pipelines/anomalies.py): a block counts as flagged
   when one of its log lines falls in a flagged (template, minute).
B. Block detector (pipelines/block_anomalies.py): a block is flagged when
   its score is at least 1.

Run from the project folder (after the pipeline has run):
  python3 -m pipelines.evaluate_anomalies
"""

import duckdb

from pipelines.anomalies import SCORES_SQL
from pipelines.block_anomalies import BLOCK_SCORES_SQL, SILVER_EVENTS, prepare

GOLD_COUNTS = "data/gold/hdfs/date=*/template_minute_counts.parquet"
LABELS_CSV = "data/bronze/HDFS_v1/preprocessed/anomaly_label.csv"
WINDOW_THRESHOLDS = [3, 5, 10, 20, 50]
RARE_SHARES = [0.005, 0.01, 0.02]
COMMON_SHARES = [0.95, 0.98, 0.99]

LABELS_SQL = """
    CREATE TEMP TABLE labels AS
    SELECT BlockId AS block_id, Label AS label
    FROM read_csv(?, header = true)
"""

BLOCK_MINUTES_SQL = """
    CREATE TEMP TABLE block_minutes AS
    SELECT DISTINCT
           unnest(regexp_extract_all(message, 'blk_-?[0-9]+')) AS block_id,
           template_id,
           date_trunc('minute', timestamp) AS minute
    FROM read_parquet(?)
"""

WINDOW_FLAGS_SQL = """
    CREATE OR REPLACE TEMP TABLE flagged AS
    SELECT DISTINCT block_id
    FROM block_minutes
    JOIN (SELECT template_id, minute FROM scores WHERE score >= ?)
        USING (template_id, minute)
"""

BLOCK_FLAGS_SQL = f"""
    CREATE OR REPLACE TEMP TABLE flagged AS
    SELECT block_id FROM ({BLOCK_SCORES_SQL}) WHERE score >= 1
"""

CONFUSION_SQL = """
    SELECT
        count(*) FILTER (WHERE l.label = 'Anomaly' AND f.block_id IS NOT NULL),
        count(*) FILTER (WHERE l.label = 'Normal' AND f.block_id IS NOT NULL),
        count(*) FILTER (WHERE l.label = 'Anomaly' AND f.block_id IS NULL)
    FROM labels AS l
    LEFT JOIN flagged AS f USING (block_id)
"""


def report(con: duckdb.DuckDBPyConnection, setting: str) -> None:
    """Print precision and recall for the blocks in the 'flagged' view."""
    tp, fp, fn = con.execute(CONFUSION_SQL).fetchall()[0]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    print(
        f"  {setting:<24} precision {precision:.3f}  recall {recall:.3f}"
        f"  (tp {tp:,} / fp {fp:,} / fn {fn:,})"
    )


def main() -> None:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    print("Preparing labels and block data (this takes a little while) ...")
    con.execute(LABELS_SQL, [LABELS_CSV])
    con.execute(BLOCK_MINUTES_SQL, [SILVER_EVENTS])
    # SCORES_SQL and BLOCK_SCORES_SQL are our own fixed query text pasted into
    # larger queries; all values (paths, thresholds) are still parameters.
    con.execute(f"CREATE TEMP TABLE scores AS {SCORES_SQL}", [GOLD_COUNTS])
    prepare(con, SILVER_EVENTS)

    print("\nA. Time-window detector")
    for threshold in WINDOW_THRESHOLDS:
        con.execute(WINDOW_FLAGS_SQL, [threshold])
        report(con, f"threshold {threshold}")

    print("\nB. Block detector")
    for rare in RARE_SHARES:
        for common in COMMON_SHARES:
            con.execute(BLOCK_FLAGS_SQL, {"rare": rare, "common": common})
            report(con, f"rare <{rare:.1%}, common >={common:.0%}")
    con.close()


if __name__ == "__main__":
    main()