"""Anomaly endpoint: the windows found by the detector, newest first."""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Query

from app.auth import get_current_user
from app.db import get_conn
from app.schemas import AnomalyPage, Service
from app.services import incidents as service_layer

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("")
def list_anomalies(
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
    user: Annotated[dict, Depends(get_current_user)],
    service: Service | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AnomalyPage:
    """List anomaly windows, optionally for one service (GET /anomalies?service=)."""
    rows, total = service_layer.list_anomalies(
        conn, service=service, page=page, page_size=page_size
    )
    return AnomalyPage(items=rows, total=total, page=page, page_size=page_size)