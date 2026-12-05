"""Gold layer: per-minute counts for each template, built from Silver.

Output for each service:
  data/gold/<service>/templates.parquet
      template_id, template, level, line_count
  data/gold/<service>/date=YYYY-MM-DD/template_minute_counts.parquet
      template_id, minute, event_count

A template's level is the most common level among its lines, so the
error rate for a minute is (lines of WARN/ERROR templates) / (all lines).
Like Silver, each run replaces only the days it writes (no duplicates).

Run from the project folder:
  python3 -m pipelines.gold --service ssh
  python3 -m pipelines.gold --service hdfs --start 2008-11-09 --end 2008-11-09
"""

import argparse
from datetime import date
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from pipelines.silver import SILVER_ROOT, in_range, remove_old_days

GOLD_ROOT = Path("data/gold")

MINUTE_COUNTS_SQL = """
    SELECT template_id,
           date_trunc('minute', timestamp) AS minute,
           count(*) AS event_count
    FROM read_parquet(?)
    GROUP BY template_id, minute
    ORDER BY minute, template_id
"""

TEMPLATES_SQL = """
    SELECT t.template_id, t.template, levels.level, t.line_count
    FROM read_parquet(?) AS t
    LEFT JOIN (
        SELECT template_id, mode(level) AS level
        FROM read_parquet(?)
        GROUP BY template_id
    ) AS levels USING (template_id)
    ORDER BY t.template_id
"""


def build_gold(
    service: str,
    silver_root: Path,
    gold_root: Path,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    """Build the Gold files for one service and return simple counts."""
    silver_dir = silver_root / service
    gold_dir = gold_root / service
    gold_dir.mkdir(parents=True, exist_ok=True)
    remove_old_days(gold_dir, start, end)

    # DuckDB runs SQL directly on Parquet files; nothing is stored in it.
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")

    rows_per_day = {}
    for day_dir in sorted(silver_dir.glob("date=*")):
        day = date.fromisoformat(day_dir.name.removeprefix("date="))
        if not in_range(day, start, end):
            continue
        events_file = str(day_dir / "events.parquet")
        counts = con.sql(MINUTE_COUNTS_SQL, params=[events_file]).to_arrow_table()
        out_dir = gold_dir / day_dir.name
        out_dir.mkdir()
        pq.write_table(counts, out_dir / "template_minute_counts.parquet")
        rows_per_day[day] = counts.num_rows

    all_events = str(silver_dir / "date=*" / "events.parquet")
    templates_file = str(silver_dir / "templates.parquet")
    templates = con.sql(
        TEMPLATES_SQL, params=[templates_file, all_events]
    ).to_arrow_table()
    pq.write_table(templates, gold_dir / "templates.parquet")
    con.close()

    return {"templates": templates.num_rows, "rows_per_day": rows_per_day}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Gold layer.")
    parser.add_argument("--service", choices=["hdfs", "ssh"], required=True)
    parser.add_argument("--start", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()

    stats = build_gold(args.service, SILVER_ROOT, GOLD_ROOT, args.start, args.end)
    print(f"{args.service}: {stats['templates']} templates")
    for day, rows in stats["rows_per_day"].items():
        print(f"  {day}: {rows:,} template-minute rows")


if __name__ == "__main__":
    main()