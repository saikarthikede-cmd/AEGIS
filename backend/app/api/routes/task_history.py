"""Workspace-scoped task and result metadata endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.dependencies import SessionDep, require_token
from app.core.exceptions import NotFoundError
from app.orchestrator.history_schemas import (
    ResultSummaryList,
    ResultSummaryOut,
    TaskRunList,
    TaskRunOut,
)
from app.orchestrator.task_models import TaskRun
from app.orchestrator.task_service import get_task, list_tasks
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["task-history", "results"],
    dependencies=[Depends(require_token)],
)


@router.get("/tasks", response_model=TaskRunList)
def get_tasks(
    workspace_id: str,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskRunList:
    workspace_service.get_workspace(session, workspace_id)
    runs, total = list_tasks(session, workspace_id=workspace_id, limit=limit, offset=offset)
    return TaskRunList(
        items=[TaskRunOut.model_validate(run, from_attributes=True) for run in runs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/tasks/{task_id}", response_model=TaskRunOut)
def get_task_detail(workspace_id: str, task_id: str, session: SessionDep) -> TaskRunOut:
    workspace_service.get_workspace(session, workspace_id)
    run = get_task(session, workspace_id, task_id)
    if run is None:
        raise NotFoundError("Task not found")
    return TaskRunOut.model_validate(run, from_attributes=True)


@router.get("/results", response_model=ResultSummaryList)
def get_results(
    workspace_id: str,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ResultSummaryList:
    workspace_service.get_workspace(session, workspace_id)
    filters = (TaskRun.workspace_id == workspace_id, TaskRun.result_id.is_not(None))
    query = select(TaskRun).where(*filters)
    total = session.execute(
        select(func.count()).select_from(TaskRun).where(*filters)
    ).scalar_one()
    runs = list(
        session.execute(
            query.order_by(TaskRun.finished_at.desc(), TaskRun.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    items = [
        ResultSummaryOut(
            result_id=run.result_id,
            task_run_id=run.id,
            task=run.task,
            agent=run.agent,
            provider=run.provider,
            model=run.model,
            status=run.result_status or run.status,
            payload_hash=run.payload_hash,
            received_at=run.finished_at or run.started_at,
        )
        for run in runs
        if run.result_id
    ]
    return ResultSummaryList(items=items, total=int(total), limit=limit, offset=offset)
