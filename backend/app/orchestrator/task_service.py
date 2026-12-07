from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.orchestrator.task_models import TaskRun


def start_task(
    session: Session,
    *,
    workspace_id: str,
    approval_id: str,
    agent: str,
    task: str,
    provider: str,
    model: str | None,
    payload_hash: str,
) -> TaskRun:
    run = TaskRun(
        workspace_id=workspace_id,
        approval_id=approval_id,
        agent=agent,
        task=task,
        provider=provider,
        model=model,
        status="running",
        payload_hash=payload_hash,
    )
    session.add(run)
    session.flush()
    return run


def finish_task(
    session: Session,
    run: TaskRun,
    *,
    status: str,
    result_id: str | None = None,
    result_status: str | None = None,
    error_code: str | None = None,
) -> TaskRun:
    run.status = status
    run.result_id = result_id
    run.result_status = result_status
    run.error_code = error_code[:80] if error_code else None
    run.finished_at = datetime.now(UTC)
    session.flush()
    return run


def list_tasks(
    session: Session,
    *,
    workspace_id: str,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[TaskRun], int]:
    base = select(TaskRun).where(TaskRun.workspace_id == workspace_id)
    total = session.execute(
        select(func.count()).select_from(TaskRun).where(TaskRun.workspace_id == workspace_id)
    ).scalar_one()
    runs = list(
        session.execute(
            base.order_by(TaskRun.started_at.desc(), TaskRun.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return runs, int(total)


def get_task(session: Session, workspace_id: str, task_id: str) -> TaskRun | None:
    return session.execute(
        select(TaskRun).where(TaskRun.workspace_id == workspace_id, TaskRun.id == task_id)
    ).scalar_one_or_none()
