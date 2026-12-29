"""Dependency injection functions."""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from typing import Annotated, Any, Literal

from fastapi import Depends, Request
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import URL, Engine
from sqlmodel import SQLModel, create_engine

from overload_web.bootstrap import bootstrap_message_bus
from overload_web.domain.pvf import services
from overload_web.infrastructure import (
    file_io,
    marc_handler,
    message_bus,
    reporter,
    sierra_clients,
    tables,
    unit_of_work,
)

logger = logging.getLogger(__name__)


class ProcessingContext(BaseModel):
    """A model that represents context necessary to determine processing workflow."""

    library: Literal["nypl", "bpl"]
    record_type: Literal["acq", "cat", "sel"]
    collection: Literal["BL", "RL", ""] | None = None

    @model_validator(mode="after")
    def validate_values(self) -> ProcessingContext:
        """Ensure `collection` is not passed when processing BPL records."""
        if self.library == "nypl" and not self.collection:
            raise ValueError("Collection is required for NYPL records.")
        elif self.library == "bpl" and self.collection:
            raise ValueError("Collection should be `None` for BPL records.")
        return self

    @field_validator("collection", mode="before")
    @classmethod
    def parse_collection(
        cls, value: Literal["BL", "RL"] | None
    ) -> Literal["BL", "RL"] | None:
        """Parse value of `collection` param from html forms."""
        if not value:
            return None
        else:
            return value


class TemplateDataModel(tables.TemplateBase):
    """A model that represents an order template used in a processing workflow."""

    primary_matchpoint: str | None = None
    secondary_matchpoint: str | None = None
    tertiary_matchpoint: str | None = None

    @property
    def matchpoints(self) -> dict[str, str]:
        """Identifiers used by `BibMatcher`."""
        matchpoints = {
            "primary_matchpoint": self.primary_matchpoint,
            "secondary_matchpoint": self.secondary_matchpoint,
            "tertiary_matchpoint": self.tertiary_matchpoint,
        }
        return {k: v for k, v in matchpoints.items() if v}

    @property
    def template_data(self) -> dict[str, Any]:
        """Values used to update `Order` objects during processing."""
        return {
            k: v for k, v in self.model_dump().items() if v and "matchpoint" not in k
        }


def get_uri_for_engine() -> URL:
    """Get the Postgres database URI from environment variables."""
    url_str = URL.create(
        drivername=os.environ["DB_TYPE"],
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ["POSTGRES_PORT"]),
        database=os.environ["POSTGRES_DB"],
    )
    return url_str


def get_engine(uri: URL | str) -> Engine:
    """Build an engine for the URI."""
    engine = create_engine(uri)
    return engine


def create_db_and_tables(engine: Engine) -> None:
    """Create the database and tables if they do not exist."""
    SQLModel.metadata.create_all(engine)


def local_file_storage() -> file_io.LocalFileStorage:
    """Create a `LocalFileStorage` object for use within workflows."""
    return file_io.LocalFileStorage(base_path="temp/uploads")


def remote_file_retriever(vendor: str) -> Generator[file_io.SFTPFileRetriever]:
    """Yield an SFTP file retriever service and ensure it closes after the request."""
    with file_io.SFTPFileRetriever.connect(
        name=vendor.upper(),
        username=os.environ["NSDROP_USER"],
        password=os.environ["NSDROP_PASSWORD"],
        host=os.environ["NSDROP_HOST"],
        port=int(os.environ["NSDROP_PORT"]),
        host_key_b64=os.environ["NSDROP_HOST_KEY"],
        host_key_type=os.environ["NSDROP_HOST_KEY_TYPE"],
    ) as retriever:
        yield retriever


def get_report_writer() -> reporter.GoogleSheetsReporter:
    """Return a `GoogleSheetsReporter` in order to write stats to a Google Sheet."""
    return reporter.GoogleSheetsReporter()


def get_uow(request: Request) -> unit_of_work.SqlModelUnitOfWork:
    """Provide an un-entered Unit of Work instance.

    The UoW takes the engine and manages its own session lifecycle when
    used in a context manager, making it safe to pass to BackgroundTasks.
    """
    return unit_of_work.SqlModelUnitOfWork(engine=request.app.state.engine)


def get_message_bus(
    uow: Annotated[Any, Depends(get_uow)],
    storage: Annotated[Any, Depends(local_file_storage)],
) -> message_bus.MessageBus:
    """Instantiate the message bus and register all command/event handlers."""
    return bootstrap_message_bus(
        uow=uow,
        storage=storage,
        parser=services.BibParser(handler=marc_handler.MarcParser()),
        matcher=services.BibMatcher(fetcher_factory=sierra_clients.FetcherFactory.make),
        updater=services.BibUpdater(handler=marc_handler.MarcUpdater()),
    )
