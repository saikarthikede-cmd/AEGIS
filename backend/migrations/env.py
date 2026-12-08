"""Alembic environment. Supports both CLI use and programmatic upgrades."""

from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.audit_engine.ledger_models import DisclosureRecord  # noqa: E402,F401  (register table)
from app.audit_engine.models import AuditEvent  # noqa: E402,F401  (register table)
from app.core.database import Base  # noqa: E402
from app.document_engine.models import Document  # noqa: E402,F401  (register table)
from app.orchestrator.task_models import TaskRun  # noqa: E402,F401  (register table)
from app.provider_gateway.approval_models import Approval  # noqa: E402,F401  (register table)
from app.workspace.models import Workspace  # noqa: E402,F401  (register table)

config = context.config
# Only apply the INI logging config for CLI migrations. When Alembic is invoked
# programmatically from application startup, fileConfig() would reset the root
# logger (WARNING + disable_existing_loggers), silencing request logging.
if config.config_file_name is not None and "connection" not in config.attributes:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is None:
        connectable = engine_from_config(
            config.get_section(config.config_ini_section, {}),
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    else:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
