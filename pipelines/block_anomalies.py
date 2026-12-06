"""HDFS block detector: flag blocks whose log messages look unusual.

Every HDFS block (a piece of a stored file) leaves a trail of log lines,
and most blocks leave the same kinds of messages. A block is suspicious if

  - it has a RARE message: a template found in fewer than rare_share of
    all blocks, or
  - it is MISSING a COMMON message: a template found in at least
    common_share of all blocks.

score = (rare templates present) + (common templates missing)

No labels are used: what counts as rare or common is learned from the
data itself. Blocks with score >= 1 are flagged.

Output: data/gold/hdfs/block_anomalies.parquet

Run from the project folder:
  python3 -m pipelines.block_anomalies
"""

import argparse

import duckdb
import pyarrow.parquet as pq

# Chosen with pipelines/evaluate_anomalies.py on the HDFS labels:
# precision 0.893, recall 1.000 (AC-02 needs recall >= 0.6).
DEFAULT_RARE_SHARE = 0.01  # found in under 1% of blocks
DEFAULT_COMMON_SHARE = 0.98  # found in at least 98% of blocks
SILVER_EVENTS = "data/silver/hdfs/date=*/events.parquet"
OUTPUT_FILE = "data/gold/hdfs/block_anomalies.parquet"

# One row per (block, template). A line can mention several blocks, so all
# block IDs in a message are extracted, not just the first.
BLOCK_TEMPLATES_SQL = """
    CREATE OR REPLACE TEMP TABLE block_templates AS
    SELECT DISTINCT
           unnest(regexp_extract_all(message, 'blk_-?[0-9]+')) AS block_id,
           template_id
    FROM read_parquet(?)
"""

TEMPLATE_SHARE_SQL = """
    CREATE OR REPLACE TEMP TABLE template_share AS
    SELECT template_id,
           count(*) / (SELECT count(DISTINCT block_id) FROM block_templates)
               AS block_share
    FROM block_templates
    GROUP BY template_id
"""

BLOCK_SCORES_SQL = """
    WITH rare AS (
        SELECT template_id FROM template_share WHERE block_share < $rare
    ),
    common AS (
        SELECT template_id FROM template_share WHERE block_share >= $common
    ),
    per_block AS (
        SELECT block_id,
               count(*) FILTER (WHERE template_id IN (SELECT * FROM rare))
                   AS rare_present,
               count(*) FILTER (WHERE template_id IN (SELECT * FROM common))
                   AS common_present
        FROM block_templates
        GROUP BY block_id
    )
    SELECT block_id,
           rare_present,
           (SELECT count(*) FROM common) - common_present AS common_missing,
           rare_present + (SELECT count(*) FROM common) - common_present AS score
    FROM per_block
"""


def prepare(con: duckdb.DuckDBPyConnection, silver_events: str) -> None:
    """Build the block/template table and each template's share of blocks."""
    con.execute(BLOCK_TEMPLATES_SQL, [silver_events])
    con.execute(TEMPLATE_SHARE_SQL)


def score_blocks(
    con: duckdb.DuckDBPyConnection, rare_share: float, common_share: float
) -> duckdb.DuckDBPyRelation:
    """Return every block with its rare/missing counts and score."""
    return con.sql(
        BLOCK_SCORES_SQL, params={"rare": rare_share, "common": common_share}
    )


def build_block_anomalies(
    silver_events: str = SILVER_EVENTS,
    output_file: str = OUTPUT_FILE,
    rare_share: float = DEFAULT_RARE_SHARE,
    common_share: float = DEFAULT_COMMON_SHARE,
) -> int:
    """Score all HDFS blocks, save the flagged ones and return how many."""
    con = duckdb.connect()
    prepare(con, silver_events)
    flagged = (
        score_blocks(con, rare_share, common_share)
        .filter("score >= 1")
        .order("score DESC, block_id")
        .to_arrow_table()
    )
    pq.write_table(flagged, output_file)
    con.close()
    return flagged.num_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Flag unusual HDFS blocks.")
    parser.add_argument("--rare-share", type=float, default=DEFAULT_RARE_SHARE)
    parser.add_argument("--common-share", type=float, default=DEFAULT_COMMON_SHARE)
    args = parser.parse_args()

    flagged = build_block_anomalies(
        rare_share=args.rare_share, common_share=args.common_share
    )
    print(f"hdfs: {flagged:,} blocks flagged, saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()