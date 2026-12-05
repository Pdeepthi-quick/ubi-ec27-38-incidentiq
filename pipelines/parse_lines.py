"""Silver step 1: split raw log lines into clean fields.

Each parse function takes one raw line and returns a dict with
service, timestamp, level, component and message. If the line is not
in the expected format it returns None, so the pipeline can count it
as a parsing failure (data-quality check: at least 99% must parse).
"""

import re
from datetime import UTC, datetime

# HDFS example:
# 081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1608...
HDFS_PATTERN = re.compile(
    r"^(?P<date>\d{6}) (?P<time>\d{6}) (?P<pid>\d+) (?P<level>[A-Z]+) "
    r"(?P<component>[^:]+): (?P<message>.*)$"
)

# SSH example:
# Dec 10 06:55:48 LabSZ sshd[24200]: Failed password for invalid user webmaster ...
SSH_PATTERN = re.compile(
    r"^(?P<month>[A-Z][a-z]{2}) +(?P<day>\d{1,2}) (?P<time>\d{2}:\d{2}:\d{2}) "
    r"(?P<host>\S+) (?P<component>[^\[\s]+)\[(?P<pid>\d+)\]: (?P<message>.*)$"
)

# Assumption: the SSH log has no year. It runs from December into January,
# so December lines get SSH_START_YEAR and January lines the year after.
# Only the order of events matters, not which year we pick.
SSH_START_YEAR = 2015

# Assumption: the logs carry no time zone, so all times are treated as UTC.
# (The database stores timestamptz, which needs a time zone.)

# The SSH log has no level, so lines about failed or suspicious logins
# are marked WARN and everything else INFO.
SSH_WARN_KEYWORDS = (
    "failed password",
    "authentication failure",
    "invalid user",
    "break-in attempt",
    "did not receive identification",
)


def parse_hdfs_line(line: str) -> dict | None:
    """Split one HDFS log line into fields, or return None if it does not fit."""
    match = HDFS_PATTERN.match(line.strip())
    if match is None:
        return None
    try:
        timestamp = datetime.strptime(
            match["date"] + match["time"], "%y%m%d%H%M%S"
        ).replace(tzinfo=UTC)
    except ValueError:  # e.g. an impossible date such as month 13
        return None
    return {
        "service": "hdfs",
        "timestamp": timestamp,
        "level": match["level"],
        "component": match["component"],
        "message": match["message"],
    }


def parse_ssh_line(line: str) -> dict | None:
    """Split one SSH log line into fields, or return None if it does not fit."""
    match = SSH_PATTERN.match(line.strip())
    if match is None:
        return None
    year = SSH_START_YEAR if match["month"] == "Dec" else SSH_START_YEAR + 1
    try:
        timestamp = datetime.strptime(
            f"{year} {match['month']} {match['day']} {match['time']}",
            "%Y %b %d %H:%M:%S",
        ).replace(tzinfo=UTC)
    except ValueError:
        return None
    message = match["message"]
    is_warning = any(word in message.lower() for word in SSH_WARN_KEYWORDS)
    return {
        "service": "ssh",
        "timestamp": timestamp,
        "level": "WARN" if is_warning else "INFO",
        "component": match["component"],
        "message": message,
    }