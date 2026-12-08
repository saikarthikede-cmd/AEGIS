"""Database engine, session management and migration runner.

SQLite stores *metadata only*. Document content, chunks, embeddings and token
mappings live in the encrypted blob store. This keeps the encrypted surface
small and makes the "SQLite is not encryption" limitation impossible to hit for
confidential payloads.

Concurrency: SQLite is a single-writer database. pysqlite's default deferred
transactions let two writers read the same snapshot and then race to write,
which forks read-then-write sequences (notably the audit hash chain). Following
SQLAlchemy's documented pysqlite recipe, implicit BEGIN is disabled and every
transaction begins with ``BEGIN IMMEDIATE``. A writer takes the RESERVED lock up
front and other writers wait (``busy_timeout``) instead of observing a stale
snapshot. This is a local, single-user desktop app, so serialized writes are an
acceptable and deliberate trade for correctness.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.paths import resource_root

logger = logging.getLogger(__name__)

REPO_ROOT = resource_root()

# SQLite is a single-writer database. Writers acquire the RESERVED lock up front
# (BEGIN IMMEDIATE below) and others wait on the busy handler. On Windows each
# write also fsyncs the WAL, so a burst of writers can queue well past the old
# 10s default; 30s gives the busy handler room to serialize without surfacing a
# spurious "database is locked" to the user. The API maps a genuine timeout to a
# retryable 503 rather than a 500 (see app.core.exceptions).
BUSY_TIMEOUT_MS = 30_000


class Base(DeclarativeBase):
    pass


def create_engine_for(database_path: Path) -> Engine:
    from sqlalchemy import create_engine

    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 10},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        # Take control of transaction boundaries: pysqlite must not emit its own
        # implicit BEGIN, or the explicit BEGIN IMMEDIATE below is rejected.
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def _begin_immediate(connection) -> None:  # type: ignore[no-untyped-def]
        # Serialize writers at the database level: acquire the RESERVED lock when
        # the transaction starts, so a read-then-write cannot observe a stale
        # snapshot that another writer is about to change.
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


class Database:
    """Owns the engine and session factory for one application instance."""

    def __init__(self, database_path: Path) -> None:
        self.path = database_path
        self.engine = create_engine_for(database_path)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False, class_=Session
        )

    def session(self) -> Iterator[Session]:
        session = self.session_factory()
        try:
            yield session
        finally:
            session.close()

    def migrate(self) -> None:
        run_migrations(self.engine)

    def dispose(self) -> None:
        self.engine.dispose()


def run_migrations(engine: Engine) -> None:
    """Apply Alembic migrations programmatically (idempotent)."""
    from alembic import command
    from alembic.config import Config

    from app.core.paths import is_frozen, resource_root

    root = resource_root()
    if is_frozen():
        config_path = root / "alembic.ini"
        script_location = root / "migrations"
    else:
        config_path = root / "alembic.ini"
        script_location = root / "backend" / "migrations"
    config = Config(str(config_path))
    config.set_main_option("script_location", str(script_location))
    # Alembic treats '%' as interpolation; escape it for URLs.
    config.set_main_option("sqlalchemy.url", str(engine.url).replace("%", "%%"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    logger.info("database migrated to head")
