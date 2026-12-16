"""Adapter module that defines a unit of work to for use with DB interactions."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from types import TracebackType
from typing import Any, Self

from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, select

from overload_web.domain.pvf import ports
from overload_web.domain.shared.exceptions import ClosedSQLModelSessionError
from overload_web.infrastructure import tables

logger = logging.getLogger(__name__)


class SqlModelUnitOfWork(ports.UnitOfWorkProtocol):
    """Concrete implementation of `UnitOfWorkProtocol`.

    The unit of work pattern helps manage interactions with databases
    within the application.

    Attributes:
        session:
            a sqlmodel `Session` object that is created when creating
            a context manager for the class.

    """

    def __init__(self, engine: Engine) -> None:
        """Initialize a `SqlModelUnitOfWork` instance.

        Args:
            engine: a sqlalchemy `Engine` used to create a session.

        """
        self.engine = engine
        self._session: Session | None = None

    @property
    def session(self) -> Session:
        """SQLAlchemy session used within SqlModelUnitOfWork.

        Handles errors caused by instantiating an unit of work without
        opening a context manager.
        """
        if self._session is None:
            raise ClosedSQLModelSessionError(
                "Cannot access session attribute outside of an active 'with' block."
            )
        return self._session

    def __enter__(self) -> Self:
        """Open a `SqlModelUnitOfWork` object as a context manager."""
        self._session = Session(self.engine, expire_on_commit=False)
        self.incoming_files = IncomingFileRepository(session=self.session)
        self.order_templates = OrderTemplateRepository(session=self.session)
        self.processed_batches = PVFBatchRepository(session=self.session)
        self.processed_files = ProcessedFileRepository(session=self.session)
        self.workflow_states = WorkflowStatusRepository(session=self.session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close the context manager."""
        if self._session is not None:
            if exc_type:
                self.rollback()
            self._session.close()
            self._session = None

    def commit(self) -> None:
        """Commit all changes to the database."""
        self.session.commit()

    def rollback(self) -> None:
        """Rollback changes and do not commit them to the database."""
        self.session.rollback()


class IncomingFileRepository(ports.IncomingFileRepositoryProtocol):
    """Interact with `IncomingFileModel` objects within a database."""

    def __init__(self, session: Session) -> None:
        """Initialize `IncomingFileRepository` instance.

        Args:
            session: a sqlmodel `Session` object.

        """
        self.session = session

    def delete(self, id: str) -> None:
        """Delete an `IncomingFileModel` object from the workflow's list of files.

        Args:
            id: the ID of the file to delete.

        Returns:
            None

        """
        statement = select(tables.IncomingFileModel).where(
            tables.IncomingFileModel.id == id
        )
        results = self.session.exec(statement)
        file = results.one_or_none()
        self.session.delete(file)

    def get(self, id: str) -> tables.IncomingFileModel | None:
        """Retrieve a `IncomingFileModel` object by its ID.

        Args:
            id: the primary key of the `IncomingFileModel`.

        Returns:
            a `IncomingFileModel` object or None if not found.

        """
        batch = self.session.get(tables.IncomingFileModel, id)
        return batch if batch else None

    def list_by_id(self, id: uuid.UUID) -> Sequence[tables.IncomingFileModel]:
        """Retrieve all `IncomingFileModel` objects in the database.

        Args:
            id: the `workflow_id` whose files to retrieve.

        Returns:
            a sequence of `IncomingFileModel` objects.

        """
        statement = select(tables.IncomingFileModel).where(
            tables.IncomingFileModel.workflow_id == id
        )
        results = self.session.exec(statement)
        all_files = results.all()
        return all_files

    def save(self, obj: tables.IncomingFileModel) -> tables.IncomingFileModel:
        """Add a new `IncomingFileModel` to the database.

        Args:
            obj: the `IncomingFileModel` object to save.

        Returns:
            The new `IncomingFileModel` data.

        """
        valid_obj = tables.IncomingFileModel.model_validate(obj, from_attributes=True)
        self.session.add(valid_obj)
        self.session.flush()
        self.session.refresh(valid_obj)
        return valid_obj


class OrderTemplateRepository(ports.TemplateRepositoryProtocol):
    """Interact with `TemplateModel` objects within a database."""

    def __init__(self, session: Session) -> None:
        """Initialize `OrderTemplateRepository` instance.

        Args:
            session: a sqlmodel `Session` object.

        """
        self.session = session

    def get(self, id: int) -> tables.TemplateModel | None:
        """Retrieve a `TemplateModel` object by its ID.

        Args:
            id: the primary key of the `TemplateModel`.

        Returns:
            a `TemplateModel` or `None` if not found.

        """
        template = self.session.get(tables.TemplateModel, id)
        return template if template else None

    def list_templates(
        self, offset: int | None = 0, limit: int | None = 0
    ) -> Sequence[tables.TemplateModel]:
        """Retrieve all `TemplateModel` objects in the database.

        Args:
            offset: start position of `TemplateModel` objects to return
            limit: the maximum number of `TemplateModel` objects to return

        Returns:
            a sequence of `TemplateModel` objects.

        """
        statement = select(tables.TemplateModel).offset(offset).limit(limit)
        results = self.session.exec(statement)
        all_templates = results.all()
        return all_templates

    def save(self, obj: tables.TemplateModel) -> tables.TemplateModel:
        """Add a new `TemplateModel` to the database.

        Args:
            obj: the `TemplateModel` object to save.

        Returns:
            The new `TemplateModel` object.

        """
        valid_obj = tables.TemplateModel.model_validate(obj, from_attributes=True)
        self.session.add(valid_obj)
        self.session.flush()
        self.session.refresh(valid_obj)
        return valid_obj

    def update(self, data: SQLModel, id: int) -> tables.TemplateModel | None:
        """Update an existing `TemplateModel` in the database.

        Args:
            data: the data to be used to update the existing template.
            id: the id of the template to be updated
        Returns:
            a `TemplateModel` instance or None if not found.

        """
        template = self.session.get(tables.TemplateModel, id)
        if not template:
            logger.error("Template '%s' does not exist", id)
        else:
            valid_obj = tables.TemplateUpdateModel.model_validate(
                data, from_attributes=True
            )
            patch_data = valid_obj.model_dump(exclude_unset=True)
            template.sqlmodel_update(patch_data)
            self.session.add(template)
            self.session.flush()
            self.session.refresh(template)
        return template if template else None


class PVFBatchRepository(ports.BatchRepositoryProtocol):
    """Interact with `PVFBatch` objects within a database."""

    def __init__(self, session: Session) -> None:
        """Initialize `PVFBatchRepository` instance.

        Args:
            session: a sqlmodel `Session` object.

        """
        self.session = session

    def get(self, id: uuid.UUID) -> tables.PVFBatch | None:
        """Retrieve a `PVFBatch` object by its ID.

        Args:
            id: the primary key of the `PVFBatch`.

        Returns:
            a `PVFBatch` object or None if not found.

        """
        batch = self.session.get(tables.PVFBatch, id)
        return batch if batch else None

    def save(self, obj: tables.PVFBatch) -> tables.PVFBatch:
        """Add a new `PVFBatch` to the database.

        Args:
            obj: the `PVFBatch` object to save.

        Returns:
            The new `PVFBatch` object.

        """
        valid_files = [
            tables.ProcessedFileModel.model_validate(i, from_attributes=True)
            for i in obj.files
        ]
        valid_batch = tables.PVFBatch(
            files=valid_files,
            stats=obj.stats,
            file_names=obj.file_names,
            total_files=obj.total_files,
            total_records=obj.total_records,
            missing_barcodes=obj.missing_barcodes,
            processing_integrity=obj.processing_integrity,
            call_number_report=obj.call_number_report,
            duplicate_report=obj.duplicate_report,
            vendor_report=obj.vendor_report,
            id=obj.id,
            record_type=obj.record_type,
        )
        self.session.add(valid_batch)
        self.session.flush()
        self.session.refresh(valid_batch)
        return valid_batch


class ProcessedFileRepository(ports.ProcessedFileRepositoryProtocol):
    """Interact with `ProcessedFileModel` objects within a database."""

    def __init__(self, session: Session) -> None:
        """Initialize `PVFBatchRepository` instance.

        Args:
            session: a sqlmodel `Session` object.

        """
        self.session = session

    def get(self, id: str | int) -> tables.ProcessedFileModel | None:
        """Retrieve a `ProcessedFileModel` object by its ID.

        Args:
            id: the primary key of the `ProcessedFileModel`.

        Returns:
            a `ProcessedFileModel` object or None if not found.

        """
        file = self.session.get(tables.ProcessedFileModel, id)
        return file if file else None


class WorkflowStatusRepository(ports.WorkflowRepositoryProtocol):
    """Interact with `WorkflowStateModel` objects within a database."""

    def __init__(self, session: Session) -> None:
        """Initialize `WorkflowStatusRepository` instance.

        Args:
            session: a sqlmodel `Session` object.

        """
        self.session = session

    def delete(self, id: uuid.UUID) -> None:
        """Delete a `WorkflowStateModel` and its cascaded incoming files.

        Args:
            id: the primary key of the `WorkflowStateModel`.

        Returns:
            None

        """
        statement = select(tables.WorkflowStateModel).where(
            tables.WorkflowStateModel.id == id
        )
        results = self.session.exec(statement)
        workflow = results.one_or_none()
        self.session.delete(workflow)

    def get(self, id: uuid.UUID) -> tables.WorkflowStateModel | None:
        """Retrieve an `WorkflowStateModel` object by its ID.

        Args:
            id: the primary key of the `WorkflowStateModel`.

        Returns:
            a `WorkflowStateModel` or None if not found.

        """
        workflow = self.session.get(tables.WorkflowStateModel, id)
        return workflow if workflow else None

    def save(self, obj: tables.WorkflowStateModel) -> tables.WorkflowStateModel:
        """Add a new `WorkflowStateModel` to the database.

        Args:
            obj: the `WorkflowStateModel` object to save.

        Returns:
            The new `WorkflowStateModel` object.

        """
        valid_obj = tables.WorkflowStateModel.model_validate(obj, from_attributes=True)
        self.session.add(valid_obj)
        self.session.flush()
        self.session.refresh(valid_obj)
        return valid_obj

    def update(
        self, data: dict[str, Any], id: uuid.UUID
    ) -> tables.WorkflowStateModel | None:
        """Update an existing `WorkflowStateModel` in the database.

        Args:
            data: the data to be used to update the existing workflow.
            id: the id of the workflow to be updated
        Returns:
            a `WorkflowStateModel` instance or None if not found.

        """
        workflow = self.session.get(tables.WorkflowStateModel, id)
        if not workflow:
            logger.error("Workflow '%s' does not exist", id)
        else:
            valid_obj = tables.WorkflowUpdateModel(**data)
            patch_data = valid_obj.model_dump(exclude_unset=True, exclude_defaults=True)
            logger.info("Update data: %s", patch_data)
            workflow.sqlmodel_update(patch_data)
            self.session.add(workflow)
            self.session.flush()
            self.session.refresh(workflow)
        return workflow if workflow else None
