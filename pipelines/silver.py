"""Silver layer: parse the Bronze logs, attach templates, save as Parquet.

Output for each service:
  data/silver/<service>/templates.parquet               one row per template
  data/silver/<service>/date=YYYY-MM-DD/events.parquet  one row per log line

Templates are always mined from the whole Bronze file, so template IDs are
the same on every run. The --start/--end dates only choose which days are
written. Each run replaces the days it writes, so running twice with the
same parameters gives the same files and no duplicates.

Run from the project folder:
  python3 -m pipelines.silver --service ssh
  python3 -m pipelines.silver --service hdfs --start 2008-11-09 --end 2008-11-09
"""

import argparse
import shutil
from collections import Counter
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.parse_lines import parse_hdfs_line, parse_ssh_line
from pipelines.templates import make_template_miner

BRONZE_FILES = {
    "hdfs": Path("data/bronze/HDFS_v1/HDFS.log"),
    "ssh": Path("data/bronze/SSH/SSH.log"),
}
PARSERS = {"hdfs": parse_hdfs_line, "ssh": parse_ssh_line}
SILVER_ROOT = Path("data/silver")
BATCH_SIZE = 100_000  # rows held in memory per day before writing to disk

EVENT_SCHEMA = pa.schema(
    [
        ("timestamp", pa.timestamp("ms", tz="UTC")),
        ("level", pa.string()),
        ("component", pa.string()),
        ("message", pa.string()),
        ("template_id", pa.int32()),
    ]
)
TEMPLATE_SCHEMA = pa.schema(
    [
        ("template_id", pa.int32()),
        ("template", pa.string()),
        ("line_count", pa.int64()),
    ]
)


def in_range(day: date, start: date | None, end: date | None) -> bool:
    """True if day is inside [start, end]; a missing limit means no limit."""
    return (start is None or day >= start) and (end is None or day <= end)


def remove_old_days(service_dir: Path, start: date | None, end: date | None) -> None:
    """Delete earlier output for the days this run will rewrite."""
    for day_dir in service_dir.glob("date=*"):
        day = date.fromisoformat(day_dir.name.removeprefix("date="))
        if in_range(day, start, end):
            shutil.rmtree(day_dir)


def build_silver(
    service: str,
    bronze_path: Path,
    silver_root: Path,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    """Build the Silver files for one service and return simple counts."""
    parse = PARSERS[service]
    service_dir = silver_root / service
    service_dir.mkdir(parents=True, exist_ok=True)
    remove_old_days(service_dir, start, end)

    miner = make_template_miner()
    lines_per_template = Counter()
    buffers: dict[date, list[dict]] = {}
    writers: dict[date, pq.ParquetWriter] = {}
    rows_per_day = Counter()
    total_lines = 0

    def flush(day: date) -> None:
        """Write the rows waiting in memory for one day to its Parquet file."""
        if day not in writers:
            day_dir = service_dir / f"date={day.isoformat()}"
            day_dir.mkdir()
            writers[day] = pq.ParquetWriter(day_dir / "events.parquet", EVENT_SCHEMA)
        writers[day].write_table(pa.Table.from_pylist(buffers[day], EVENT_SCHEMA))
        buffers[day] = []

    with bronze_path.open(encoding="utf-8", errors="replace") as log_file:
        for line in log_file:
            total_lines += 1
            event = parse(line)
            if event is None:
                continue
            template_id = miner.add_log_message(event["message"])["cluster_id"]
            lines_per_template[template_id] += 1
            day = event["timestamp"].date()
            if not in_range(day, start, end):
                continue
            event["template_id"] = template_id
            buffers.setdefault(day, []).append(event)
            rows_per_day[day] += 1
            if len(buffers[day]) >= BATCH_SIZE:
                flush(day)

    for day in list(buffers):
        if buffers[day]:
            flush(day)
    for writer in writers.values():
        writer.close()

    # Templates can become more general as more lines arrive, so the final
    # template text is read from the miner only after all lines are processed.
    templates = [
        {
            "template_id": cluster.cluster_id,
            "template": cluster.get_template(),
            "line_count": lines_per_template[cluster.cluster_id],
        }
        for cluster in miner.drain.clusters
    ]
    pq.write_table(
        pa.Table.from_pylist(templates, TEMPLATE_SCHEMA),
        service_dir / "templates.parquet",
    )
    return {
        "total_lines": total_lines,
        "parsed_lines": sum(lines_per_template.values()),
        "templates": len(templates),
        "rows_per_day": dict(sorted(rows_per_day.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Silver layer.")
    parser.add_argument("--service", choices=sorted(BRONZE_FILES), required=True)
    parser.add_argument("--start", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()

    stats = build_silver(
        args.service, BRONZE_FILES[args.service], SILVER_ROOT, args.start, args.end
    )
    print(
        f"{args.service}: {stats['parsed_lines']:,} of {stats['total_lines']:,} "
        f"lines parsed, {stats['templates']} templates"
    )
    for day, rows in stats["rows_per_day"].items():
        print(f"  {day}: {rows:,} rows written")


if __name__ == "__main__":
    main()