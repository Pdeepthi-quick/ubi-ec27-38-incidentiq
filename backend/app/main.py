"""IncidentIQ API: entry point of the backend."""
from fastapi import FastAPI

app = FastAPI(title="IncidentIQ API", version="0.1.0")


@app.get("/health")
def health() -> dict:
    """Simple check that the API is running."""
    return {"status": "ok"}

