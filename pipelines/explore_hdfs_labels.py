"""One-off analysis: how do the HDFS anomaly labels relate to our templates?

The labels say which HDFS blocks had a real problem. Before building the
anomaly detector, this checks two things:
  1. What share of Anomaly and Normal blocks have at least one WARN line?
  2. Which templates appear mostly in Anomaly blocks?
The answers tell us which signals a detector can use to reach recall >= 0.6.

Run from the project folder (after the pipeline has run):
  python3 -m pipelines.explore_hdfs_labels
"""

import duckdb

BLOCK_LINES = """
    CREATE TEMP TABLE block_lines AS
    SELECT regexp_extract(e.message, 'blk_-?[0-9]+') AS block_id,
           e.template_id,
           t.template,
           t.level
    FROM read_parquet('data/silver/hdfs/date=*/events.parquet') AS e
    JOIN read_parquet('data/gold/hdfs/templates.parquet') AS t USING (template_id)
    WHERE regexp_extract(e.message, 'blk_-?[0-9]+') <> ''
"""

LABELS = """
    CREATE TEMP TABLE labels AS
    SELECT BlockId AS block_id, Label AS label
    FROM read_csv('data/bronze/HDFS_v1/preprocessed/anomaly_label.csv', header = true)
"""

WARN_BY_LABEL = """
    WITH blocks AS (
        SELECT block_id, bool_or(level = 'WARN') AS has_warn
        FROM block_lines
        GROUP BY block_id
    )
    SELECT l.label,
           count(*) AS blocks,
           count(*) FILTER (WHERE b.has_warn) AS with_warn_line,
           round(100.0 * count(*) FILTER (WHERE b.has_warn) / count(*), 1) AS pct
    FROM labels AS l
    LEFT JOIN blocks AS b USING (block_id)
    GROUP BY l.label
    ORDER BY l.label
"""

TEMPLATES_BY_LABEL = """
    SELECT bl.template_id,
           any_value(bl.level) AS level,
           count(DISTINCT bl.block_id) FILTER (WHERE l.label = 'Anomaly') AS anomaly_blocks,
           count(DISTINCT bl.block_id) FILTER (WHERE l.label = 'Normal') AS normal_blocks,
           left(any_value(bl.template), 70) AS template
    FROM block_lines AS bl
    JOIN labels AS l USING (block_id)
    GROUP BY bl.template_id
    ORDER BY anomaly_blocks DESC
    LIMIT 15
"""


def main() -> None:
    con = duckdb.connect()
    con.execute(BLOCK_LINES)
    con.execute(LABELS)
    print("1. Blocks with at least one WARN line, by label")
    con.sql(WARN_BY_LABEL).show()
    print("2. Templates found in the most Anomaly blocks")
    con.sql(TEMPLATES_BY_LABEL).show(max_width=200)
    con.close()


if __name__ == "__main__":
    main()