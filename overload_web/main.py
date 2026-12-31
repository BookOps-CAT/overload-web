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

from overload_web.infrastructure.form_constants import load_form_catalog
from overload_web.presentation import (
    app_config,
    config,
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
FORM_CONSTANTS_PATH = BASE_DIR / "data" / "form_constants.json"

load_dotenv(dotenv_path=".env")
logger = logging.getLogger("overload_web")


logging.config.dictConfig(app_config.get_log_config())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Create and drop database tables on startup, dispose of engine on shutdown."""
    logger.info("Starting up Overload...")
    form_catalog = load_form_catalog(FORM_CONSTANTS_PATH)
    app.state.library_field = form_catalog.library_field
    app.state.collection_field = form_catalog.collection_field
    app.state.record_type_field = form_catalog.record_type_field
    app.state.fixed_fields = form_catalog.fixed_fields
    app.state.matchpoints = form_catalog.matchpoints
    app.state.material_form = form_catalog.material_form
    app.state.var_fields = form_catalog.var_fields
    app.state.vendors = form_catalog.vendors
    app.state.wc2sierra_fields = form_catalog.wc2sierra_fields
    uri = pvf_deps.get_uri_for_engine()
    engine = pvf_deps.get_engine(uri)
    app.state.engine = engine
    pvf_deps.create_db_and_tables(engine)
    yield
    logger.info("Shutting down Overload...")
    engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None)


error_handlers.register_exception_handlers(app=app)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(config.config_router)
app.include_router(frontend.frontend_router)
app.include_router(files.api_router, prefix="/files")
app.include_router(pvf.api_router, prefix="/pvf")
app.include_router(order_templates.api_router, prefix="/ot")
app.include_router(reports.api_router, prefix="/reports")
app.include_router(wc2s.api_router, prefix="/wc2s")
