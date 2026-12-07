"""Request and response shapes for the API (Pydantic models).

FastAPI uses these to check incoming data (wrong types are refused with
422) and to describe every endpoint in the OpenAPI docs at /docs.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Service = Literal["hdfs", "ssh"]
Severity = Literal["P1", "P2", "P3", "P4"]
Status = Literal["open", "investigating", "resolved", "closed"]


class AnomalyOut(BaseModel):
    id: int
    incident_id: int | None
    service: Service
    template: str
    level: str
    window_start: datetime
    window_end: datetime
    observed_count: int
    expected_count: float
    score: float


class IncidentOut(BaseModel):
    id: int
    title: str
    service: Service
    severity: Severity
    status: Status
    created_by: int | None
    created_at: datetime
    resolved_at: datetime | None
    anomaly_count: int


class IncidentDetail(IncidentOut):
    anomalies: list[AnomalyOut]


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    service: Service
    severity: Severity


class StatusChange(BaseModel):
    status: Status


class IncidentPage(BaseModel):
    items: list[IncidentOut]
    total: int
    page: int
    page_size: int


class AnomalyPage(BaseModel):
    items: list[AnomalyOut]
    total: int
    page: int
    page_size: int