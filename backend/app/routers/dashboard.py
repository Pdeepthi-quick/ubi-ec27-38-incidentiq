"""Dashboard and data-quality endpoints (read only, any logged-in user)."""

from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.db import get_conn
from app.schemas import DashboardSummary, ErrorRatePoint, QualityCheck, Service
from app.services import dashboard as service_layer

router = APIRouter(tags=["dashboard"])

Conn = Annotated[psycopg.Connection, Depends(get_conn)]
User = Annotated[dict, Depends(get_current_user)]


@router.get("/dashboard/summary")
def dashboard_summary(conn: Conn, user: User) -> DashboardSummary:
    """Incident counts, pending approvals, MTTR and the noise-reduction KPI."""
    return DashboardSummary(**service_layer.summary(conn))


@router.get("/dashboard/error-rate")
def error_rate(
    conn: Conn,
    user: User,
    service: Service,
    bucket: Literal["hour", "day"] = "hour",
) -> list[ErrorRatePoint]:
    """Share of WARN/ERROR lines per hour or day, for one service."""
    return [
        ErrorRatePoint(**row) for row in service_layer.error_rate(conn, service, bucket)
    ]


@router.get("/data-quality")
def data_quality(conn: Conn, user: User) -> list[QualityCheck]:
    """The newest data-quality check results for each service."""
    return [QualityCheck(**row) for row in service_layer.latest_quality(conn)]