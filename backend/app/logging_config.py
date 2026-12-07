"""Structured logging: every log line is one JSON object.

JSON lines are easy for log tools (and for us, with grep or jq) to search
and filter. Each line carries the request ID of the request that wrote it,
so all lines from one request can be found together.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# The request ID of the request being handled right now (None outside one).
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Extra fields a log call may add with extra={...}; copied into the JSON.
EXTRA_FIELDS = ("method", "path", "status", "duration_ms")


class JsonFormatter(logging.Formatter):
    """Turn a log record into one line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            # Set by the request log line itself, else read from the context.
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        for field in EXTRA_FIELDS:
            if hasattr(record, field):
                entry[field] = getattr(record, field)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def setup_logging(level: int = logging.INFO) -> None:
    """Send the app's logs ("incidentiq" and below) to stdout as JSON."""
    logger = logging.getLogger("incidentiq")
    logger.setLevel(level)
    if not logger.handlers:  # importing twice must not double every line
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)