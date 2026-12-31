"""Dependency injection functions."""

from __future__ import annotations

import functools
import logging
import os
from collections.abc import Generator
from typing import Annotated, Any

import boto3
from fastapi import Depends, Request

from overload_web.bootstrap import bootstrap_message_bus
from overload_web.domain.pvf import ports, services
from overload_web.infrastructure import (
    file_io,
    marc_handler,
    message_bus,
    reporter,
    sierra_clients,
    unit_of_work,
)
from overload_web.settings import get_settings

logger = logging.getLogger(__name__)


@functools.cache
def _s3_client() -> Any:
    """Create one boto3 S3 client and reuse it (clients are thread-safe)."""
    return boto3.client("s3")


def get_file_storage() -> ports.FileStorage:
    """Create the `FileStorage` used within workflows.

    Files are written to the `S3_BUCKET` bucket under `S3_PREFIX`. For local
    development, setting `AWS_ENDPOINT_URL` points boto3 at the moto server
    started by `scripts/local_aws.py` instead of AWS.
    """
    settings = get_settings()
    return file_io.S3FileStorage(
        bucket=settings.s3_bucket, prefix=settings.s3_prefix, client=_s3_client()
    )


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
    storage: Annotated[Any, Depends(get_file_storage)],
) -> message_bus.MessageBus:
    """Instantiate the message bus and register all command/event handlers."""
    return bootstrap_message_bus(
        uow=uow,
        storage=storage,
        parser=services.BibParser(handler=marc_handler.MarcParser()),
        matcher=services.BibMatcher(fetcher_factory=sierra_clients.FetcherFactory.make),
        updater=services.BibUpdater(handler=marc_handler.MarcUpdater()),
    )
