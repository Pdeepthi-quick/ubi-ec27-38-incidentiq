"""Tests for pipelines/samples.py: sample log lines per anomaly window."""

from datetime import UTC, datetime

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.anomalies import WINDOW_SCHEMA
from pipelines.load_to_db import load_service
from pipelines.samples import SAMPLE_SCHEMA, build_log_samples
from pipelines.silver import EVENT_SCHEMA

START = datetime(2008, 11, 10, 10, 0, tzinfo=UTC)


def at(minute: int, second: int) -> datetime:
    return START.replace(minute=minute, second=second)


def write_silver(silver_root, events):
    day = silver_root / "hdfs" / "date=2008-11-10"
    day.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(events, EVENT_SCHEMA), day / "events.parquet")


def write_windows(gold_root, windows):
    (gold_root / "hdfs").mkdir(parents=True, exist_ok=True)
    pq.write_table(
        pa.Table.from_pylist(windows, WINDOW_SCHEMA),
        gold_root / "hdfs" / "anomaly_windows.parquet",
    )


def event(when, message, template_id=1):
    return {
        "timestamp": when,
        "level": "INFO",
        "component": "dfs.FSNamesystem",
        "message": message,
        "template_id": template_id,
    }


WINDOW = {
    "template_id": 1,
    "window_start": START,
    "window_end": at(5, 0),  # the window is [10:00, 10:05)
    "observed_count": 7,
    "expected_count": 0.5,
    "score": 60.0,
}


def test_keeps_the_first_lines_of_the_template_inside_each_window(tmp_path):
    silver, gold = tmp_path / "silver", tmp_path / "gold"
    write_silver(
        silver,
        [
            event(at(4, 59), "last inside"),
            event(at(0, 1), "b second"),
            event(at(0, 1), "a first"),  # same second: ordered by message
            event(at(1, 0), "third"),
            event(at(2, 0), "fourth"),
            event(at(3, 0), "fifth"),
            event(at(5, 0), "at the end: outside"),
            event(at(0, 30), "other template", template_id=2),
        ],
    )
    write_windows(gold, [WINDOW])

    count = build_log_samples("hdfs", silver, gold)

    rows = pq.read_table(gold / "hdfs" / "log_samples.parquet").to_pylist()
    assert count == 5
    assert [r["message"] for r in rows] == [
        "a first",
        "b second",
        "third",
        "fourth",
        "fifth",
    ]
    assert [r["line_no"] for r in rows] == [1, 2, 3, 4, 5]
    assert {r["template_id"] for r in rows} == {1}


def test_running_twice_writes_the_same_file(tmp_path):
    silver, gold = tmp_path / "silver", tmp_path / "gold"
    write_silver(silver, [event(at(0, s), f"line {s}") for s in range(10)])
    write_windows(gold, [WINDOW])
    samples_file = gold / "hdfs" / "log_samples.parquet"

    build_log_samples("hdfs", silver, gold)
    first = pq.read_table(samples_file)
    build_log_samples("hdfs", silver, gold)

    assert pq.read_table(samples_file).equals(first)


def test_no_anomaly_windows_gives_an_empty_file(tmp_path):
    silver, gold = tmp_path / "silver", tmp_path / "gold"
    write_silver(silver, [event(at(0, 1), "line")])
    write_windows(gold, [])

    assert build_log_samples("hdfs", silver, gold) == 0
    assert pq.read_metadata(gold / "hdfs" / "log_samples.parquet").num_rows == 0


def test_samples_are_loaded_once_per_anomaly(db_conn, tiny_gold):
    """Load tiny Gold plus one window with two sample lines, twice."""
    templates = pq.read_table(tiny_gold / "ssh" / "templates.parquet").to_pylist()
    template_id = templates[0]["template_id"]
    window = WINDOW | {"template_id": template_id}
    pq.write_table(
        pa.Table.from_pylist([window], WINDOW_SCHEMA),
        tiny_gold / "ssh" / "anomaly_windows.parquet",
    )
    samples = [
        {
            "template_id": template_id,
            "window_start": START,
            "line_no": n,
            "logged_at": at(0, n),
            "level": "INFO",
            "component": "sshd",
            "message": f"Failed password line {n}",
        }
        for n in (1, 2)
    ]

    pq.write_table(
        pa.Table.from_pylist(samples, SAMPLE_SCHEMA),
        tiny_gold / "ssh" / "log_samples.parquet",
    )

    loaded = load_service(db_conn, "ssh", tiny_gold)
    load_service(db_conn, "ssh", tiny_gold)

    rows = db_conn.execute(
        "SELECT a.window_start, s.line_no, s.message FROM log_samples AS s"
        " JOIN anomalies AS a ON a.id = s.anomaly_id ORDER BY s.line_no"
    ).fetchall()
    assert loaded["log_samples"] == 2
    assert [(r[1], r[2]) for r in rows] == [
        (1, "Failed password line 1"),
        (2, "Failed password line 2"),
    ]
    assert rows[0][0] == START
