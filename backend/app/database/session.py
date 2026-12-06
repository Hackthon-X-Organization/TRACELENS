"""Database engine and session management."""
from __future__ import annotations

import logging
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from ..core.config import settings
from .base import Base

logger = logging.getLogger("tracelens.db")

engine_kwargs: dict = {"future": True}
if settings.db_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.db_url, **engine_kwargs)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_all() -> None:
    """Create all tables (development convenience).

    Production deployments should use the Alembic migrations in
    ``backend/migrations``. When tables are created here, the Alembic version
    table is stamped to the head revision so ``alembic upgrade head`` stays
    consistent.
    """
    from importlib import import_module

    # ensure every model module is imported before create_all
    import_module("app.models")
    Base.metadata.create_all(bind=engine)
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"
            )
            rows = conn.exec_driver_sql("SELECT version_num FROM alembic_version").fetchall()
            if not rows:
                conn.exec_driver_sql("INSERT INTO alembic_version (version_num) VALUES ('50ebca86a10b')")
            else:
                conn.exec_driver_sql("UPDATE alembic_version SET version_num = '50ebca86a10b'")
            conn.commit()
        logger.info("alembic stamp applied: 0001_initial")
    except Exception:  # pragma: no cover
        logger.warning("alembic stamping skipped", exc_info=True)
