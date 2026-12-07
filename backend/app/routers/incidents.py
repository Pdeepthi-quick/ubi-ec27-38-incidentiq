"""Incident endpoints: list, view, create and change status.

Every endpoint needs a logged-in user (401 otherwise). Business rules live
in app/services/incidents.py; this file only turns HTTP into calls to it.
"""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_user
from app.db import get_conn
from app.schemas import (
    IncidentCreate,
    IncidentDetail,
    IncidentPage,
    Service,
    Severity,
    Status,
    StatusChange,
)
from app.services import incidents as service_layer

router = APIRouter(prefix="/incidents", tags=["incidents"])

Conn = Annotated[psycopg.Connection, Depends(get_conn)]
User = Annotated[dict, Depends(get_current_user)]


@router.get("")
def list_incidents(
    conn: Conn,
    user: User,
    status_filter: Annotated[Status | None, Query(alias="status")] = None,
    service: Service | None = None,
    severity: Severity | None = None,
    q: Annotated[str | None, Query(description="Search in titles")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> IncidentPage:
    """List incidents, newest first, with filters and pages."""
    rows, total = service_layer.list_incidents(
        conn,
        status=status_filter,
        service=service,
        severity=severity,
        search=q,
        page=page,
        page_size=page_size,
    )
    return IncidentPage(items=rows, total=total, page=page, page_size=page_size)


@router.get("/{incident_id}")
def get_incident(incident_id: int, conn: Conn, user: User) -> IncidentDetail:
    """Show one incident with its anomaly windows (the log evidence)."""
    try:
        return IncidentDetail(**service_layer.get_incident(conn, incident_id))
    except service_layer.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(body: IncidentCreate, conn: Conn, user: User) -> IncidentDetail:
    """Create an incident by hand (detected ones are created by the pipeline)."""
    incident = service_layer.create_incident(
        conn, user["id"], body.title, body.service, body.severity
    )
    return IncidentDetail(**incident)


@router.patch("/{incident_id}/status")
def change_status(
    incident_id: int, body: StatusChange, conn: Conn, user: User
) -> IncidentDetail:
    """Move an incident along its life cycle; every change is audited."""
    try:
        incident = service_layer.change_status(
            conn, user["id"], incident_id, body.status
        )
    except service_layer.NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from None
    except service_layer.InvalidStatusChangeError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return IncidentDetail(**incident)