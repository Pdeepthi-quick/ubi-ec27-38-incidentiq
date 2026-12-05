"""Tests for pipelines/gold.py, built on a tiny made-up Bronze file."""

from datetime import UTC, datetime

import pyarrow.parquet as pq

from pipelines.gold import build_gold
from pipelines.silver import build_silver

SSH_LINES = [
    "Dec 31 23:59:58 LabSZ sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2",
    "Dec 31 23:59:59 LabSZ sshd[2]: Failed password for admin from 10.0.0.2 port 23 ssh2",
    "Jan  1 00:00:01 LabSZ sshd[3]: Connection closed by 10.0.0.3 [preauth]",
]


def build_both_layers(tmp_path):
    bronze_file = tmp_path / "SSH.log"
    bronze_file.write_text("\n".join(SSH_LINES) + "\n")
    silver_root = tmp_path / "silver"
    gold_root = tmp_path / "gold"
    build_silver("ssh", bronze_file, silver_root)
    build_gold("ssh", silver_root, gold_root)
    return gold_root


def read_counts(gold_root, day):
    path = gold_root / "ssh" / f"date={day}" / "template_minute_counts.parquet"
    return pq.read_table(path).to_pylist()


def test_lines_in_the_same_minute_are_counted_together(tmp_path):
    gold_root = build_both_layers(tmp_path)

    rows = read_counts(gold_root, "2015-12-31")

    assert len(rows) == 1
    assert rows[0]["minute"] == datetime(2015, 12, 31, 23, 59, tzinfo=UTC)
    assert rows[0]["event_count"] == 2


def test_templates_get_the_level_of_their_lines(tmp_path):
    gold_root = build_both_layers(tmp_path)

    templates = pq.read_table(gold_root / "ssh" / "templates.parquet").to_pylist()
    levels = {t["template"]: t["level"] for t in templates}

    assert levels["Failed password for <*> from <*> port <*> ssh2"] == "WARN"
    assert levels["Connection closed by <*> [preauth]"] == "INFO"


def test_running_gold_twice_gives_the_same_result(tmp_path):
    gold_root = build_both_layers(tmp_path)
    first_run = read_counts(gold_root, "2016-01-01")

    build_gold("ssh", tmp_path / "silver", gold_root)

    assert read_counts(gold_root, "2016-01-01") == first_run
    