"""Overload Web application entry point for FastAPI."""

from __future__ import annotations

import logging
import logging.config
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from overload_web.presentation import (
    app_config,
    error_handlers,
    files,
    frontend,
    order_templates,
    pvf,
    pvf_deps,
    reports,
    wc2s,
)

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(dotenv_path=".env")
logger = logging.getLogger("overload_web")


logging.config.dictConfig(app_config.get_log_config())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Create and drop database tables on startup, dispose of engine on shutdown."""
    logger.info("Starting up Overload...")
    uri = pvf_deps.get_uri_for_engine()
    engine = pvf_deps.get_engine(uri)
    app.state.engine = engine
    pvf_deps.create_db_and_tables(engine)
    yield
    logger.info("Shutting down Overload...")
    engine.dispose()


app = FastAPI(lifespan=lifespan)


error_handlers.register_exception_handlers(app=app)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(frontend.frontend_router)
app.include_router(files.api_router, prefix="/files")
app.include_router(pvf.api_router, prefix="/pvf")
app.include_router(order_templates.api_router, prefix="/ot")
app.include_router(reports.api_router, prefix="/reports")
app.include_router(wc2s.api_router, prefix="/wc2s")
