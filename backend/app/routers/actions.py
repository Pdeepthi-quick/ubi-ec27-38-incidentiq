"""Remediation action endpoints: propose, list, approve, reject, execute.

Anyone logged in may propose an action and execute an approved one.
Approve and reject need the approver role, otherwise 403 (AC-04).
"""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_user, require_approver
from app.db import get_conn
from app.schemas import (
    ActionCreate,
    ActionDecision,
    ActionOut,
    ActionPage,
    ActionStatus,
)
from app.services import actions as service_layer
from app.services.incidents import NotFoundError

router = APIRouter(tags=["actions"])

Conn = Annotated[psycopg.Connection, Depends(get_conn)]
User = Annotated[dict, Depends(get_current_user)]
Approver = Annotated[dict, Depends(require_approver)]
PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def run_step(conn, user: dict, action_id: int, decision: str, reason=None) -> dict:
    """Call the service and turn its errors into 404 or 409."""
    try:
        return service_layer.decide(conn, user["id"], action_id, decision, reason)
    except NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None
    except service_layer.InvalidActionStateError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None


@router.post("/incidents/{incident_id}/actions", status_code=status.HTTP_201_CREATED)
def propose_action(
    incident_id: int, body: ActionCreate, conn: Conn, user: User
) -> ActionOut:
    """Propose a fix for an incident. It starts as pending."""
    try:
        action = service_layer.propose_action(
            conn, user["id"], incident_id, body.action_type, body.description
        )
    except NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None
    return ActionOut(**action)


@router.get("/incidents/{incident_id}/actions")
def list_incident_actions(
    incident_id: int,
    conn: Conn,
    user: User,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> ActionPage:
    """All actions for one incident, newest first."""
    rows, total = service_layer.list_actions(
        conn, incident_id=incident_id, status=None, page=page, page_size=page_size
    )
    return ActionPage(items=rows, total=total, page=page, page_size=page_size)


@router.get("/actions")
def list_actions(
    conn: Conn,
    user: User,
    status_filter: Annotated[ActionStatus | None, Query(alias="status")] = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> ActionPage:
    """All actions, e.g. GET /actions?status=pending for the approval queue."""
    rows, total = service_layer.list_actions(
        conn, incident_id=None, status=status_filter, page=page, page_size=page_size
    )
    return ActionPage(items=rows, total=total, page=page, page_size=page_size)


@router.post("/actions/{action_id}/approve")
def approve_action(action_id: int, conn: Conn, user: Approver) -> ActionOut:
    """Approve a pending action (approver only)."""
    return ActionOut(**run_step(conn, user, action_id, "approve"))


@router.post("/actions/{action_id}/reject")
def reject_action(
    action_id: int, conn: Conn, user: Approver, body: ActionDecision | None = None
) -> ActionOut:
    """Reject a pending action, optionally with a reason (approver only)."""
    reason = body.reason if body else None
    return ActionOut(**run_step(conn, user, action_id, "reject", reason))


@router.post("/actions/{action_id}/execute")
def execute_action(action_id: int, conn: Conn, user: User) -> ActionOut:
    """Mark an approved action as executed (simulated: nothing really runs)."""
    return ActionOut(**run_step(conn, user, action_id, "execute"))