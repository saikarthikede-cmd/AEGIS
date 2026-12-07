"""HTTP schemas for task run and result metadata."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class TaskRunOut(BaseModel):
    id: str
    workspace_id: str
    approval_id: str
    agent: str
    task: str
    provider: str
    model: str | None
    status: str
    payload_hash: str
    result_id: str | None
    result_status: str | None
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None


class TaskRunList(BaseModel):
    items: list[TaskRunOut]
    total: int
    limit: int
    offset: int


class ResultSummaryOut(BaseModel):
    result_id: str
    task_run_id: str
    task: str
    agent: str
    provider: str
    model: str | None
    status: str
    payload_hash: str
    received_at: datetime


class ResultSummaryList(BaseModel):
    items: list[ResultSummaryOut]
    total: int
    limit: int
    offset: int
