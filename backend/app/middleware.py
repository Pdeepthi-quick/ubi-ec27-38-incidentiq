"""Request middleware: give every request an ID, time it and log it.

The ID comes from the caller's X-Request-ID header when it looks safe,
otherwise a new one is made. It is sent back in the X-Request-ID response
header and written on every log line, so a user's error report can be
matched to the exact log lines. The duration is logged in milliseconds,
which is how we show the dashboard answers in under 2 seconds (AC-05).
"""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.logging_config import request_id_var

logger = logging.getLogger("incidentiq.requests")

# Letters, digits, dots, dashes and underscores, at most 64 characters.
# Anything else could be used to fake or break log lines, so we replace it.
SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def pick_request_id(incoming: str | None) -> str:
    """Use the caller's request ID if it is safe, otherwise make a new one."""
    if incoming and SAFE_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Set the request ID, run the request, then log one line about it."""
    request_id = pick_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = request_id
    request_id_var.set(request_id)
    start = time.perf_counter()

    def log_request(status: int) -> None:
        logger.info(
            "request finished",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": status,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            },
        )

    try:
        response = await call_next(request)
    except Exception:
        log_request(500)
        raise
    log_request(response.status_code)
    response.headers["X-Request-ID"] = request_id
    return response