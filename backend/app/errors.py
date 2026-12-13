"""One error format for the whole API.

Every error, whatever caused it, comes back in the same shape:

    {"error": {"code": "not_found",
               "message": "Incident 999 not found",
               "request_id": "3f2a..."}}

Validation errors (422) also list each wrong field in "details". The
frontend can show "message" to the user, and "request_id" links the error
to the server's log lines. Unexpected errors (500) never send the stack
trace to the caller; it goes to the logs only.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("incidentiq.errors")

ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    500: "internal_error",
    503: "service_unavailable",
}


def error_response(
    request: Request,
    status_code: int,
    message: str,
    details: list | None = None,
    headers: dict | None = None,
) -> JSONResponse:
    """Build the standard error body."""
    request_id = getattr(request.state, "request_id", None)
    body = {
        "code": ERROR_CODES.get(status_code, "http_error"),
        "message": message,
        "request_id": request_id,
    }
    if details is not None:
        body["details"] = details
    headers = dict(headers or {})
    if request_id:
        headers["X-Request-ID"] = request_id
    return JSONResponse({"error": body}, status_code=status_code, headers=headers)


async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Errors we raise on purpose (401, 403, 404, 409...) and unknown URLs."""
    return error_response(
        request, exc.status_code, str(exc.detail), headers=exc.headers
    )


async def validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Wrong input (422): say which field is wrong and why."""
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return error_response(
        request,
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "The request has invalid fields",
        details=details,
    )


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Any other error (500): log it fully, tell the caller only the basics."""
    logger.error("unexpected error", exc_info=exc)
    return error_response(
        request,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Something went wrong on the server",
    )


def register_error_handlers(app: FastAPI) -> None:
    """Attach the three handlers above to the app."""
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(Exception, unexpected_error)
