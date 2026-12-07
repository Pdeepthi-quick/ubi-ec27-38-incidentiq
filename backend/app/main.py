"""IncidentIQ API: entry point of the backend."""

from fastapi import FastAPI

from app.routers import anomalies, auth, incidents

app = FastAPI(title="IncidentIQ API", version="0.1.0")
app.include_router(auth.router)
app.include_router(incidents.router)
app.include_router(anomalies.router)


@app.get("/health")
def health() -> dict:
    """Simple check that the API is running."""
    return {"status": "ok"}