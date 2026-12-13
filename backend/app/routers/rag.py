"""RAG endpoint: ask a question, get a cited answer or "not found"."""

from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.db import get_conn
from app.rag import answer as rag
from app.rag.ollama import OllamaError
from app.schemas import Service

router = APIRouter(prefix="/rag", tags=["rag"])


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    doc_type: Literal["runbook", "postmortem"] | None = None
    service: Service | None = None
    k: int = Field(default=5, ge=1, le=10)


class Citation(BaseModel):
    doc_id: str
    doc_type: str
    title: str
    section: str


class Source(Citation):
    similarity: float
    content: str


class Answer(BaseModel):
    answer: str
    found: bool
    citations: list[Citation]
    sources: list[Source]
    model: str
    duration_ms: int


@router.post("/ask")
def ask(
    body: Question,
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
    user: Annotated[dict, Depends(get_current_user)],
) -> Answer:
    """Answer from the runbooks and postmortems only, citing the sections used."""
    try:
        result = rag.ask(conn, body.question, body.doc_type, body.service, body.k)
    except OllamaError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"The AI model is not available: {error}",
        ) from None
    return Answer(**result)
