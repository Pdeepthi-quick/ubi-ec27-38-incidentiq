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
    


ActionType = Literal["restart_service", "rollback", "other"]
ActionStatus = Literal["pending", "approved", "rejected", "executed_simulated"]


class ActionCreate(BaseModel):
    action_type: ActionType
    description: str = Field(min_length=5, max_length=1000)


class ActionDecision(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class ActionOut(BaseModel):
    id: int
    incident_id: int
    agent_run_id: int | None
    action_type: ActionType
    description: str
    status: ActionStatus
    decided_by: int | None
    decided_by_name: str | None
    decided_at: datetime | None
    created_at: datetime


class ActionPage(BaseModel):
    items: list[ActionOut]
    total: int
    page: int
    page_size: int