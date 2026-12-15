"""IncidentIQ API: entry point of the backend."""

from fastapi import FastAPI

from app.errors import register_error_handlers
from app.logging_config import setup_logging
from app.middleware import request_context
from app.routers import (
    actions,
    agent,
    anomalies,
    auth,
    dashboard,
    incidents,
    rag,
)

setup_logging()

app = FastAPI(title="IncidentIQ API", version="0.1.0")
app.middleware("http")(request_context)
register_error_handlers(app)

app.include_router(auth.router)
app.include_router(incidents.router)
app.include_router(anomalies.router)
app.include_router(actions.router)
app.include_router(dashboard.router)
app.include_router(rag.router)
app.include_router(agent.router)


@app.get("/health")
def health() -> dict:
    """Simple check that the API is running."""
    return {"status": "ok"}
