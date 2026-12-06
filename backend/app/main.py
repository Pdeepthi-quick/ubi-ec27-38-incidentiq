"""IncidentIQ API: entry point of the backend."""

from fastapi import FastAPI

from app.routers import auth

app = FastAPI(title="IncidentIQ API", version="0.1.0")
app.include_router(auth.router)


@app.get("/health")
def health() -> dict:
    """Simple check that the API is running."""
    return {"status": "ok"}