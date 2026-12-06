"""Tests for pipelines/create_incidents.py."""

from datetime import UTC, datetime, timedelta

from pipelines.create_incidents import (
    create_incidents,
    group_windows,
    severity_for,
    title_for,
)
from pipelines.load_to_db import load_service

START = datetime(2016, 1, 5, 14, 0, tzinfo=UTC)


def window(service, start_minute, length=5, score=60.0, template="Failed <*>"):
    start = START + timedelta(minutes=start_minute)
    return {
        "id": start_minute,
        "service": service,
        "template": template,
        "level": "WARN",
        "window_start": start,
        "window_end": start + timedelta(minutes=length),
        "score": score,
    }


def test_windows_close_together_become_one_incident():
    windows = [window("ssh", 0), window("ssh", 20), window("ssh", 120)]

    groups = group_windows(windows)

    # 0-5 and 20-25 are 15 minutes apart (one incident); 120 is far away.
    assert [[w["id"] for w in g] for g in groups] == [[0, 20], [120]]


def test_different_services_never_share_an_incident():
    windows = [window("hdfs", 0), window("ssh", 1)]

    assert len(group_windows(windows)) == 2


def test_warnings_rank_above_bursts_of_normal_messages():
    assert severity_for(250, has_warning=True) == "P1"
    assert severity_for(60, has_warning=True) == "P2"
    assert severity_for(5000, has_warning=False) == "P3"
    assert severity_for(60, has_warning=False) == "P4"


def test_title_names_the_highest_scoring_template():
    group = [
        window("ssh", 0, score=60, template="Connection closed <*>"),
        window("ssh", 3, score=300, template="Failed password for <*>"),
    ]

    assert title_for(group) == "SSH: unusual activity in 'Failed password for <*>'"


def test_running_twice_creates_no_duplicate_incidents(db_conn, tiny_gold):
    load_service(db_conn, "ssh", tiny_gold)
    db_conn.execute(
        "INSERT INTO anomalies (template_id, window_start, window_end,"
        " observed_count, expected_count, score)"
        " SELECT id, '2016-01-05 14:00+00', '2016-01-05 14:05+00', 90, 1, 300"
        " FROM log_templates LIMIT 1"
    )
    db_conn.commit()

    first = create_incidents(db_conn)
    second = create_incidents(db_conn)

    assert (first, second) == (1, 0)