"""Tests for pipelines/anomalies.py, on made-up per-minute counts."""

from datetime import UTC, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.anomalies import build_anomalies, merge_into_windows

START = datetime(2008, 11, 9, 20, 0, tzinfo=UTC)


def minute(n):
    return START + timedelta(minutes=n)


def write_gold_counts(gold_root, rows):
    day_dir = gold_root / "hdfs" / "date=2008-11-09"
    day_dir.mkdir(parents=True)
    table = pa.Table.from_pylist(
        rows,
        pa.schema(
            [
                ("template_id", pa.int32()),
                ("minute", pa.timestamp("us", tz="UTC")),
                ("event_count", pa.int64()),
            ]
        ),
    )
    pq.write_table(table, day_dir / "template_minute_counts.parquet")


def test_a_spike_in_a_busy_template_is_found(tmp_path):
    # Template 1: 10 lines every minute for an hour, but 100 at minute 30.
    rows = [
        {"template_id": 1, "minute": minute(n), "event_count": 100 if n == 30 else 10}
        for n in range(60)
    ]
    write_gold_counts(tmp_path, rows)

    windows = build_anomalies("hdfs", tmp_path, threshold=5)

    assert len(windows) == 1
    assert windows[0]["window_start"] == minute(30)
    assert windows[0]["observed_count"] == 100


def test_a_rare_template_appearing_is_found(tmp_path):
    busy = [
        {"template_id": 1, "minute": minute(n), "event_count": 10} for n in range(60)
    ]
    rare = [{"template_id": 2, "minute": minute(45), "event_count": 1}]
    write_gold_counts(tmp_path, busy + rare)

    windows = build_anomalies("hdfs", tmp_path, threshold=5)

    assert [w["template_id"] for w in windows] == [2]


def test_flagged_minutes_next_to_each_other_become_one_window():
    def flagged(template_id, n):
        return {
            "template_id": template_id,
            "minute": minute(n),
            "event_count": 50,
            "expected_count": 5.0,
            "score": 20.0,
        }

    windows = merge_into_windows(
        [flagged(1, 10), flagged(1, 11), flagged(1, 12), flagged(1, 20), flagged(2, 21)]
    )

    assert [
        (w["template_id"], w["window_start"], w["window_end"]) for w in windows
    ] == [
        (1, minute(10), minute(13)),
        (1, minute(20), minute(21)),
        (2, minute(21), minute(22)),
    ]
    assert windows[0]["observed_count"] == 150