"""Diagnosis Agent endpoints: start a run, read its trace, list past runs.

A run takes several model calls, so POST /incidents/{id}/diagnose can take
10 to 60 seconds. The answer is the saved run: status, diagnosis,
citations, the full step-by-step trace (AC-13) and the pending action.
"""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from app.agent import runner
from app.auth import get_current_user
from app.db import get_conn
from app.rag.ollama import OllamaError
from app.schemas import AgentRunOut, AgentRunSummary
from app.services import agent_runs
from app.services.incidents import NotFoundError

router = APIRouter(tags=["agent"])

Conn = Annotated[psycopg.Connection, Depends(get_conn)]
User = Annotated[dict, Depends(get_current_user)]


@router.post("/incidents/{incident_id}/diagnose", status_code=status.HTTP_201_CREATED)
def diagnose(incident_id: int, conn: Conn, user: User) -> AgentRunOut:
    """Run the Diagnosis Agent on an incident. Its fix starts as pending."""
    try:
        run = runner.diagnose(conn, incident_id, user["id"])
    except NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None
    except OllamaError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"The AI model is not available: {error}",
        ) from None
    return AgentRunOut(**run)


@router.get("/agent-runs/{run_id}")
def get_run(run_id: int, conn: Conn, user: User) -> AgentRunOut:
    """One run with its full trace: every model reply and tool call."""
    try:
        return AgentRunOut(**agent_runs.get_run(conn, run_id))
    except NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None


@router.get("/incidents/{incident_id}/agent-runs")
def list_runs(incident_id: int, conn: Conn, user: User) -> list[AgentRunSummary]:
    """Past runs for one incident, newest first."""
    return [AgentRunSummary(**run) for run in agent_runs.list_runs(conn, incident_id)]
