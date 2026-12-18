"""Request and response shapes for the API (Pydantic models).

FastAPI uses these to check incoming data (wrong types are refused with
422) and to describe every endpoint in the OpenAPI docs at /docs.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Service = Literal["hdfs", "ssh"]
Severity = Literal["P1", "P2", "P3", "P4"]
Status = Literal["open", "investigating", "resolved", "closed"]


class LogSample(BaseModel):
    line_no: int
    logged_at: datetime
    level: str
    component: str | None
    message: str


class AnomalyOut(BaseModel):
    id: int
    incident_id: int | None
    template_id: int
    service: Service
    template: str
    level: str
    window_start: datetime
    window_end: datetime
    observed_count: int
    expected_count: float
    score: float
    # Real log lines from the window; filled in on the incident detail only.
    samples: list[LogSample] = []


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


AgentStatus = Literal["running", "completed", "failed", "timed_out"]


class AgentCitation(BaseModel):
    doc_id: str
    doc_type: str
    title: str
    section: str


class AgentRunSummary(BaseModel):
    id: int
    incident_id: int
    requested_by: int
    status: AgentStatus
    step_count: int
    recommendation: str | None
    started_at: datetime
    finished_at: datetime | None


class AgentRunOut(AgentRunSummary):
    citations: list[AgentCitation]
    trace: list[dict[str, Any]]
    actions: list[ActionOut]


class NoiseReduction(BaseModel):
    log_lines: int
    minute_counts: int
    anomaly_windows: int
    incidents: int


class DashboardSummary(BaseModel):
    incidents_total: int
    open_incidents: int
    by_status: dict[Status, int]
    by_severity: dict[Severity, int]
    by_service: dict[Service, int]
    pending_actions: int
    mttr_minutes: float | None
    noise_reduction: NoiseReduction


class ErrorRatePoint(BaseModel):
    bucket_start: datetime
    total_lines: int
    warn_error_lines: int
    error_rate: float


class QualityCheck(BaseModel):
    service: Service
    run_id: str
    check_name: str
    metric_value: float
    threshold: float
    passed: bool
    checked_at: datetime
