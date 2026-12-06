"""Tests for pipelines/load_to_db.py against a real PostgreSQL database.

They use the db_conn and tiny_gold fixtures from conftest.py, so they run
only when TEST_DATABASE_URL is set (CI sets it).
"""

from pipelines.load_to_db import load_service

TABLES = ["log_templates", "log_events_agg", "anomalies", "data_quality_results"]


def table_counts(conn):
    return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


def test_gold_rows_end_up_in_the_database(db_conn, tiny_gold):
    loaded = load_service(db_conn, "ssh", tiny_gold)

    counts = table_counts(db_conn)
    assert counts["log_templates"] == loaded["templates"] == 2
    assert counts["log_events_agg"] == loaded["minute_counts"] == 2
    assert counts["data_quality_results"] == loaded["quality_results"]


def test_loading_twice_gives_the_same_database(db_conn, tiny_gold):
    load_service(db_conn, "ssh", tiny_gold)
    first = table_counts(db_conn)
    load_service(db_conn, "ssh", tiny_gold)

    assert table_counts(db_conn) == first