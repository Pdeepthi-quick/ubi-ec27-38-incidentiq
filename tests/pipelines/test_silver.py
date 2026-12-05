"""Tests for pipelines/silver.py, using a tiny made-up Bronze file."""

from datetime import date

import pyarrow.parquet as pq

from pipelines.silver import build_silver

SSH_LINES = [
    "Dec 31 23:59:58 LabSZ sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2",
    "Dec 31 23:59:59 LabSZ sshd[2]: Failed password for admin from 10.0.0.2 port 23 ssh2",
    "Jan  1 00:00:01 LabSZ sshd[3]: Connection closed by 10.0.0.3 [preauth]",
    "this line is not in SSH format",
]


def make_bronze_file(tmp_path):
    bronze_file = tmp_path / "SSH.log"
    bronze_file.write_text("\n".join(SSH_LINES) + "\n")
    return bronze_file


def read_day(silver_root, day):
    return pq.read_table(silver_root / "ssh" / f"date={day}" / "events.parquet")


def test_lines_are_split_into_one_file_per_day(tmp_path):
    silver_root = tmp_path / "silver"

    stats = build_silver("ssh", make_bronze_file(tmp_path), silver_root)

    assert stats["total_lines"] == 4
    assert stats["parsed_lines"] == 3
    assert read_day(silver_root, "2015-12-31").num_rows == 2
    assert read_day(silver_root, "2016-01-01").num_rows == 1


def test_lines_with_the_same_template_share_a_template_id(tmp_path):
    silver_root = tmp_path / "silver"

    build_silver("ssh", make_bronze_file(tmp_path), silver_root)

    first, second = read_day(silver_root, "2015-12-31").to_pylist()
    assert first["template_id"] == second["template_id"]
    templates = pq.read_table(silver_root / "ssh" / "templates.parquet").to_pylist()
    template_text = {t["template_id"]: t["template"] for t in templates}
    assert (
        template_text[first["template_id"]]
        == "Failed password for <*> from <*> port <*> ssh2"
    )


def test_running_twice_gives_the_same_result(tmp_path):
    bronze_file = make_bronze_file(tmp_path)
    silver_root = tmp_path / "silver"

    build_silver("ssh", bronze_file, silver_root)
    first_run = read_day(silver_root, "2015-12-31")
    build_silver("ssh", bronze_file, silver_root)
    second_run = read_day(silver_root, "2015-12-31")

    assert second_run.equals(first_run)  # same rows, no duplicates


def test_days_outside_the_date_range_are_not_written(tmp_path):
    silver_root = tmp_path / "silver"
    new_year = date(2016, 1, 1)

    build_silver(
        "ssh", make_bronze_file(tmp_path), silver_root, start=new_year, end=new_year
    )

    assert not (silver_root / "ssh" / "date=2015-12-31").exists()
    assert read_day(silver_root, "2016-01-01").num_rows == 1