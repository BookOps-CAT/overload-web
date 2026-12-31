"""Database helper functions."""

from __future__ import annotations

from sqlalchemy import URL, Engine
from sqlmodel import SQLModel, create_engine

from overload_web.settings import get_settings


def get_engine() -> Engine:
    """Build an engine for the database using application settings."""
    settings = get_settings()
    url_str = URL.create(
        drivername=settings.db_type,
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )
    engine = create_engine(url_str)
    return engine


def create_db_and_tables(engine: Engine) -> None:
    """Create the database and tables if they do not exist."""
    SQLModel.metadata.create_all(engine)
