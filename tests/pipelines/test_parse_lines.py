"""Tests for pipelines/parse_lines.py."""

from datetime import UTC, datetime

from pipelines.parse_lines import SSH_START_YEAR, parse_hdfs_line, parse_ssh_line

# Real lines copied from data/sample/
HDFS_LINE = (
    "081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block "
    "blk_-1608999687919862906 src: /10.250.19.102:54106 dest: /10.250.19.102:50010"
)
SSH_LINE = (
    "Dec 10 06:55:48 LabSZ sshd[24200]: Failed password for invalid user "
    "webmaster from 173.234.31.186 port 38926 ssh2"
)


def test_hdfs_line_is_split_into_fields():
    event = parse_hdfs_line(HDFS_LINE)

    assert event["service"] == "hdfs"
    assert event["timestamp"] == datetime(2008, 11, 9, 20, 35, 18, tzinfo=UTC)
    assert event["level"] == "INFO"
    assert event["component"] == "dfs.DataNode$DataXceiver"
    assert event["message"].startswith("Receiving block blk_-1608999687919862906")


def test_ssh_failed_password_is_a_warning():
    event = parse_ssh_line(SSH_LINE)

    assert event["service"] == "ssh"
    assert event["timestamp"] == datetime(SSH_START_YEAR, 12, 10, 6, 55, 48, tzinfo=UTC)
    assert event["level"] == "WARN"
    assert event["component"] == "sshd"


def test_ssh_january_line_moves_to_the_next_year():
    # Made-up line in the same format. Single-digit days are padded with a space.
    line = "Jan  5 10:00:00 LabSZ sshd[1]: Connection closed by 10.0.0.1 [preauth]"

    event = parse_ssh_line(line)

    assert event["timestamp"] == datetime(
        SSH_START_YEAR + 1, 1, 5, 10, 0, 0, tzinfo=UTC
    )
    assert event["level"] == "INFO"


def test_lines_in_the_wrong_format_return_none():
    assert parse_hdfs_line("this is not a log line") is None
    assert parse_ssh_line("this is not a log line") is None