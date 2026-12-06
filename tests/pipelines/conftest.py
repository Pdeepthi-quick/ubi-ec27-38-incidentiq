"""Shared test helpers for the pipeline tests.

pytest loads conftest.py automatically, so every test in this folder can
use the fixtures below (and db_conn from tests/conftest.py) just by naming
them as arguments.
"""

import pytest

from pipelines.anomalies import build_anomalies
from pipelines.gold import build_gold
from pipelines.quality import run_quality_checks
from pipelines.silver import build_silver

TINY_SSH_LINES = [
    "Dec 31 23:59:58 LabSZ sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2",
    "Dec 31 23:59:59 LabSZ sshd[2]: Failed password for admin from 10.0.0.2 port 23 ssh2",
    "Jan  1 00:00:01 LabSZ sshd[3]: Connection closed by 10.0.0.3 [preauth]",
]


@pytest.fixture
def tiny_gold(tmp_path):
    """Gold files built by the real pipeline from three made-up SSH lines."""
    bronze_file = tmp_path / "SSH.log"
    bronze_file.write_text("\n".join(TINY_SSH_LINES) + "\n")
    silver_root, gold_root = tmp_path / "silver", tmp_path / "gold"
    silver_stats = build_silver("ssh", bronze_file, silver_root)
    build_gold("ssh", silver_root, gold_root)
    build_anomalies("ssh", gold_root, threshold=50)
    run_quality_checks("ssh", silver_stats, silver_root, gold_root)
    return gold_root