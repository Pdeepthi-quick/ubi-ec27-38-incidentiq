"""Tests for pipelines/load_to_db.py against a real PostgreSQL database.

They run only when TEST_DATABASE_URL is set (CI sets it). Each test works
in its own temporary schema, which is dropped afterwards, so the tests
never touch your real tables.
"""

import os
import uuid
from pathlib import Path

import psycopg
import pytest

from pipelines.anomalies import build_anomalies
from pipelines.gold import build_gold
from pipelines.load_to_db import load_service
from pipelines.quality import run_quality_checks
from pipelines.silver import build_silver

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
SCHEMA_SQL = Path("infra/db/init/002_schema.sql").read_text()

pytestmark = pytest.mark.skipif(
    DATABASE_URL is None, reason="TEST_DATABASE_URL is not set"
)

SSH_LINES = [
    "Dec 31 23:59:58 LabSZ sshd[1]: Failed password for root from 10.0.0.1 port 22 ssh2",
    "Dec 31 23:59:59 LabSZ sshd[2]: Failed password for admin from 10.0.0.2 port 23 ssh2",
    "Jan  1 00:00:01 LabSZ sshd[3]: Connection closed by 10.0.0.3 [preauth]",
]


@pytest.fixture
def conn():
    """A connection whose tables live in a fresh schema that is dropped after."""
    schema = f"test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(DATABASE_URL) as connection:
        connection.execute(f"CREATE SCHEMA {schema}")
        connection.execute(f"SET search_path TO {schema}")
        connection.execute(SCHEMA_SQL)
        connection.commit()
        yield connection
        connection.rollback()
        connection.execute(f"DROP SCHEMA {schema} CASCADE")
        connection.commit()


def build_tiny_gold(tmp_path):
    bronze_file = tmp_path / "SSH.log"
    bronze_file.write_text("\n".join(SSH_LINES) + "\n")
    silver_root, gold_root = tmp_path / "silver", tmp_path / "gold"
    silver_stats = build_silver("ssh", bronze_file, silver_root)
    build_gold("ssh", silver_root, gold_root)
    build_anomalies("ssh", gold_root, threshold=50)
    run_quality_checks("ssh", silver_stats, silver_root, gold_root)
    return gold_root


def table_counts(conn):
    tables = ["log_templates", "log_events_agg", "anomalies", "data_quality_results"]
    return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}


def test_gold_rows_end_up_in_the_database(conn, tmp_path):
    gold_root = build_tiny_gold(tmp_path)

    loaded = load_service(conn, "ssh", gold_root)

    counts = table_counts(conn)
    assert counts["log_templates"] == loaded["templates"] == 2
    assert counts["log_events_agg"] == loaded["minute_counts"] == 2
    assert counts["data_quality_results"] == loaded["quality_results"]


def test_loading_twice_gives_the_same_database(conn, tmp_path):
    gold_root = build_tiny_gold(tmp_path)

    load_service(conn, "ssh", gold_root)
    first = table_counts(conn)
    load_service(conn, "ssh", gold_root)

    assert table_counts(conn) == first