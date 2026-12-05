"""Tests for pipelines/quality.py, on a tiny made-up Bronze file."""

import pyarrow.parquet as pq

from pipelines.gold import build_gold
from pipelines.quality import run_quality_checks
from pipelines.silver import build_silver

SSH_LINES = [
    "Dec 31 23:59:58 LabSZ sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2",
    "Dec 31 23:59:59 LabSZ sshd[2]: Failed password for admin from 10.0.0.2 port 23 ssh2",
    "Jan  1 00:00:01 LabSZ sshd[3]: Connection closed by 10.0.0.3 [preauth]",
    "this line is not in SSH format",
]


def run_all_layers(tmp_path):
    bronze_file = tmp_path / "SSH.log"
    bronze_file.write_text("\n".join(SSH_LINES) + "\n")
    silver_root, gold_root = tmp_path / "silver", tmp_path / "gold"
    silver_stats = build_silver("ssh", bronze_file, silver_root)
    build_gold("ssh", silver_root, gold_root)
    results = run_quality_checks("ssh", silver_stats, silver_root, gold_root)
    return {r["check_name"]: r for r in results}, gold_root


def test_there_are_at_least_five_checks_and_clean_data_passes_them(tmp_path):
    results, _ = run_all_layers(tmp_path)

    assert len(results) >= 5
    for name in ["rows_with_missing_fields", "negative_counts", "duplicate_gold_keys"]:
        assert results[name]["passed"]
    assert results["gold_minus_silver_rows"]["metric_value"] == 0


def test_a_low_parse_rate_fails_the_check(tmp_path):
    results, _ = run_all_layers(tmp_path)

    # 3 of the 4 lines parse: 75% is below the 99% target
    assert results["timestamp_parse_rate"]["metric_value"] == 0.75
    assert not results["timestamp_parse_rate"]["passed"]


def test_results_are_saved_for_the_app(tmp_path):
    results, gold_root = run_all_layers(tmp_path)

    saved = pq.read_table(gold_root / "ssh" / "quality_results.parquet")

    assert saved.num_rows == len(results)
    assert set(saved.column_names) >= {"check_name", "metric_value", "passed"}