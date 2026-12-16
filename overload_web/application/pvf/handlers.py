"""Command handlers used within process vendor file application services."""

from __future__ import annotations

import functools
import logging
import uuid
from typing import Any, Protocol, TypeVar

from overload_web.domain.pvf import aggregate, commands, events, files, ports, services

logger = logging.getLogger(__name__)

C_contra = TypeVar("C_contra", bound=commands.Command, contravariant=True)


class AbstractCommandHandler(Protocol[C_contra]):  # pragma: no branch
    """Base class for all command handlers used during vendor file processing."""

    def __call__(self, cmd: C_contra) -> None:
        """Call a command."""
        ...


class WorkflowCommandHandler(AbstractCommandHandler):
    """Base class for handlers used during workflow."""

    bus: ports.MessageBusPort

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Wrap `__call__` method in subclass and publish `WorkflowFailed` on error."""
        super().__init_subclass__(**kwargs)

        original_call = cls.__dict__["__call__"]

        @functools.wraps(original_call)
        def wrapped_call(self: WorkflowCommandHandler, cmd: Any) -> None:
            try:
                original_call(self, cmd)
            except Exception as exc:
                logger.exception(
                    "Workflow %s failed during %s: %s",
                    cmd.workflow_id,
                    cmd.__class__.__name__,
                    type(exc).__name__,
                )
                self.bus.publish(
                    events.WorkflowFailed(
                        workflow_id=cmd.workflow_id,
                        error=type(exc).__name__,
                        error_message=str(exc),
                    )
                )

        cls.__call__ = wrapped_call


# ---------------------------------------------------------
# Handlers for process vendor file workflow
# ---------------------------------------------------------


class InitializeWorkflow(WorkflowCommandHandler):
    """Initialize/create a new workflow."""

    def __init__(
        self, bus: ports.MessageBusPort, uow: ports.UnitOfWorkProtocol
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.bus = bus
        self.uow = uow

    def __call__(self, cmd: commands.InitializeWorkflow) -> None:
        """Call the `InitializeWorkflow` command.

        Args:
            cmd: a `commands.InitializeWorkflow` object containing a workflow ID

        Returns:
            None. New workflow is initialized and a `WorkflowInitialized` event
            is published to the message bus.

        """
        self.bus.publish(
            events.WorkflowInitialized(workflow_id=cmd.workflow_id, status=cmd.status)
        )


class StartOrderLevelRecordsWorkflow(WorkflowCommandHandler):
    """Start an order-level record processing workflow."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        storage: ports.FileStorage,
        uow: ports.UnitOfWorkProtocol,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            storage: a `ports.FileStorage` object where files will be saved.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.bus = bus
        self.storage = storage
        self.uow = uow

    def __call__(self, cmd: commands.StartOrderLevelRecordsWorkflow) -> None:
        """Call the `StartOrderLevelRecordsWorkflow` command.

        Args:
            cmd:
                a `commands.StartOrderLevelRecordsWorkflow` object. Command
                contains the workflow ID, library, collection, record_type,
                matchpoints, vendor, and template data for the workflow.

        Returns:
            None. New workflow is started and a `WorkflowStartedOrderLevel` event
            is published to the message bus.

        """
        job = aggregate.OrderLevelJob(workflow_id=cmd.workflow_id, vendor=cmd.vendor)
        with self.uow:
            incoming_files = self.uow.incoming_files.list_by_id(id=cmd.workflow_id)
            job.load_files(files=incoming_files, storage=self.storage)
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(
            events.WorkflowStartedOrderLevel(
                workflow_id=cmd.workflow_id,
                vendor=cmd.vendor,
                matchpoints=cmd.matchpoints,
                template_data=cmd.template_data,
                library=cmd.library,
                collection=cmd.collection,
                record_type=cmd.record_type,
            )
        )


class StartFullLevelRecordsWorkflow(WorkflowCommandHandler):
    """Start a record processing workflow for full MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        storage: ports.FileStorage,
        uow: ports.UnitOfWorkProtocol,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            storage: a `ports.FileStorage` object where files will be saved.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.bus = bus
        self.storage = storage
        self.uow = uow

    def __call__(self, cmd: commands.StartFullLevelRecordsWorkflow) -> None:
        """Call the `StartFullLevelRecordsWorkflow` command.

        Args:
            cmd:
                a `commands.StartFullLevelRecordsWorkflow` object. Command
                contains the workflow ID, library, collection, and record type
                for the workflow.

        Returns:
            None. New workflow is started and a `WorkflowStartedFullLevel` event
            is published to the message bus.

        """
        job = aggregate.FullRecordJob(workflow_id=cmd.workflow_id)
        with self.uow:
            incoming_files = self.uow.incoming_files.list_by_id(id=cmd.workflow_id)
            job.load_files(files=incoming_files, storage=self.storage)
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(
            events.WorkflowStartedFullLevel(
                workflow_id=cmd.workflow_id,
                library=cmd.library,
                collection=cmd.collection,
                record_type=cmd.record_type,
            )
        )


class ParseOrderLevelFiles(WorkflowCommandHandler):
    """Handle file parsing for files of order-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        parser: services.BibParser,
        storage: ports.FileStorage,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            parser: a `services.BibParser` object used to parse MARC files.
            storage: a `ports.FileStorage` object where files will be saved.

        """
        self.bus = bus
        self.parser = parser
        self.storage = storage

    def __call__(self, cmd: commands.ParseOrderLevelFiles) -> None:
        """Call the `ParseOrderLevelFiles` command.

        Args:
            cmd:
                a `commands.ParseOrderLevelFiles` object. Command
                contains the workflow ID, library, collection, record type
                and vendor for the workflow.

        Returns:
            None. Intermediate records are saved and `WorkflowParsedOrderLevel` event
            is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.parse_files(
            parser=self.parser,
            library=cmd.library,
            record_type=cmd.record_type,
            vendor=cmd.vendor,
        )
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(events.WorkflowParsedOrderLevel(workflow_id=cmd.workflow_id))


class ParseFullLevelFiles(WorkflowCommandHandler):
    """Handle file parsing for files of full-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        parser: services.BibParser,
        storage: ports.FileStorage,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            parser: a `services.BibParser` object used to parse MARC files.
            storage: a `ports.FileStorage` object where files will be saved.

        """
        self.bus = bus
        self.parser = parser
        self.storage = storage

    def __call__(self, cmd: commands.ParseFullLevelFiles) -> None:
        """Call the `ParseFullLevelFiles` command.

        Args:
            cmd:
                a `commands.ParseFullLevelFiles` object. Command
                contains the workflow ID, library, collection, and
                record type for the workflow.

        Returns:
            None. Intermediate records are saved and `WorkflowParsedFullLevel` event
            is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.parse_files(
            parser=self.parser, library=cmd.library, record_type=cmd.record_type
        )
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(events.WorkflowParsedFullLevel(workflow_id=cmd.workflow_id))


class MatchOrderLevelRecords(WorkflowCommandHandler):
    """Handle record matching for order-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        matcher: services.BibMatcher,
        storage: ports.FileStorage,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            matcher: a `services.BibMatcher` object used to match records in Sierra.
            storage: a `ports.FileStorage` object where files will be saved.

        """
        self.bus = bus
        self.matcher = matcher
        self.storage = storage

    def __call__(self, cmd: commands.MatchOrderLevelRecords) -> None:
        """Call the `MatchOrderLevelRecords` command.

        Args:
            cmd:
                a `commands.MatchOrderLevelRecords` object. Command contains
                the workflow ID, library, and matchpoints for the workflow.

        Returns:
            None. Intermediate records are saved and `WorkflowMatchedOrderLevel` event
            is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.match_records(
            matcher=self.matcher, matchpoints=cmd.matchpoints, library=cmd.library
        )
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(events.WorkflowMatchedOrderLevel(workflow_id=cmd.workflow_id))


class MatchFullLevelRecords(WorkflowCommandHandler):
    """Handle record matching for full-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        matcher: services.BibMatcher,
        storage: ports.FileStorage,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            matcher: a `services.BibMatcher` object used to match records in Sierra.
            storage: a `ports.FileStorage` object where files will be saved.

        """
        self.bus = bus
        self.matcher = matcher
        self.storage = storage

    def __call__(self, cmd: commands.MatchFullLevelRecords) -> None:
        """Call the `MatchFullLevelRecords` command.

        Args:
            cmd:
                a `commands.MatchFullLevelRecords` object. Command contains
                the workflow ID, and library, for the workflow.

        Returns:
            None. Intermediate records are saved and `WorkflowMatchedFullLevel`
            event is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.match_records(matcher=self.matcher, library=cmd.library)
        self.storage.save_intermediate_records(id=cmd.workflow_id, job=job)
        self.bus.publish(events.WorkflowMatchedFullLevel(workflow_id=cmd.workflow_id))


class OutputOrderLevelRecords(WorkflowCommandHandler):
    """Handle record updates and file outputs for order-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        storage: ports.FileStorage,
        updater: services.BibUpdater,
        uow: ports.UnitOfWorkProtocol,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            storage: a `ports.FileStorage` object where files will be saved.
            updater: a `services.BibUpdater` object used to update MARC records.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.bus = bus
        self.storage = storage
        self.uow = uow
        self.updater = updater

    def __call__(self, cmd: commands.OutputOrderLevelRecords) -> None:
        """Call the `OutputOrderLevelRecords` command.

        Args:
            cmd:
                a `commands.OutputOrderLevelRecords` object.
                Command contains the workflow ID, library, collection,
                record type, and template data for the workflow.

        Returns:
            None. Workflow is completed and a  `WorkflowCompleted`
            event is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.apply_updates_and_create_batch(
            collection=cmd.collection,
            library=cmd.library,
            template_data=cmd.template_data,
            updater=self.updater,
            record_type=cmd.record_type,
        )
        with self.uow:
            self.uow.processed_batches.save(job.processed)
            self.uow.commit()
        self.bus.publish(events.WorkflowCompleted(workflow_id=cmd.workflow_id))


class OutputFullLevelRecords(WorkflowCommandHandler):
    """Handle record updates and file outputs for full-level MARC records."""

    def __init__(
        self,
        bus: ports.MessageBusPort,
        storage: ports.FileStorage,
        updater: services.BibUpdater,
        uow: ports.UnitOfWorkProtocol,
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            bus: a `ports.MessageBusPort` object.
            storage: a `ports.FileStorage` object where files will be saved.
            updater: a `services.BibUpdater` object used to update MARC records.
            uow: a `ports.UnitOfWorkProcotol` object.


        """
        self.bus = bus
        self.storage = storage
        self.uow = uow
        self.updater = updater

    def __call__(self, cmd: commands.OutputFullLevelRecords) -> None:
        """Call the `OutputFullLevelRecords` command.

        Args:
            cmd:
                a `commands.OutputFullLevelRecords` object.
                Command contains the workflow ID, library, collection,
                and record type for the workflow.

        Returns:
            None. Workflow is completed and a `WorkflowCompleted`
            event is published to the message bus.

        """
        job = self.storage.load_intermediate_records(id=cmd.workflow_id)
        job.apply_updates_and_create_batch(
            updater=self.updater,
            collection=cmd.collection,
            library=cmd.library,
            record_type=cmd.record_type,
        )
        with self.uow:
            self.uow.processed_batches.save(job.processed)
            self.uow.commit()
        self.bus.publish(events.WorkflowCompleted(workflow_id=cmd.workflow_id))


# ---------------------------------------------------------
# Handlers for file I/O operations
# ---------------------------------------------------------


class UploadFileToWorkflow(AbstractCommandHandler):
    """Save file data to storage and file metadata to database."""

    def __init__(
        self, storage: ports.FileStorage, uow: ports.UnitOfWorkProtocol
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            storage: a `ports.FileStorage` object where files will be saved.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.storage = storage
        self.uow = uow

    def __call__(self, cmd: commands.UploadFileToWorkflow) -> None:
        """Excecute `UploadFileToWorkflow` command.

        Args:
            cmd:
                a `commands.UploadFileToWorkflow` object. Command
                contains the workflow ID (as a string), filename
                (as a string), file source (either 'ftp' or 'local'),
                and file content (as a bytes object)

        Returns:
            None. File is uploaded to workflow.

        """
        file_id = str(uuid.uuid4())
        reference = self.storage.save(
            id=file_id, filename=cmd.filename, content=cmd.content
        )
        with self.uow:
            file = files.IncomingFile(
                id=file_id,
                workflow_id=cmd.workflow_id,
                filename=cmd.filename,
                source=cmd.source,
                reference=reference,
            )
            self.uow.incoming_files.save(file)
            logger.info("File added to workflow %s: %s.", cmd.workflow_id, file)

            self.uow.commit()


class DeleteFileFromWorkflow(AbstractCommandHandler):
    """Delete an incoming file from the workflow's list of files."""

    def __init__(
        self, storage: ports.FileStorage, uow: ports.UnitOfWorkProtocol
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            storage: a `ports.FileStorage` object where files are located.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.storage = storage
        self.uow = uow

    def __call__(self, cmd: commands.DeleteFileFromWorkflow) -> None:
        """Execute `DeleteFileFromWorkflow` command.

        Args:
            cmd:
                a `commands.DeleteFileFromWorkflow` object. Command
                contains the ID for the file to be deleted.

        Returns:
            None. File is deleted from workflow.

        """
        with self.uow:
            file = self.uow.incoming_files.get(cmd.file_id)
            self.storage.delete(reference=file.reference)
        with self.uow:
            self.uow.incoming_files.delete(cmd.file_id)
            logger.info(
                "File removed from workflow %s: %s.", cmd.workflow_id, cmd.file_id
            )
            self.uow.commit()


class CreateOrderTemplate(AbstractCommandHandler):
    """Save an order template."""

    def __init__(self, uow: ports.UnitOfWorkProtocol) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.uow = uow

    def __call__(self, cmd: commands.CreateOrderTemplate) -> None:
        """Execute `CreateOrderTemplate` command.

        Args:
            cmd:
                a `commands.CreateOrderTemplate` object. Command
                contains order template's data as a domain object.

        Returns:
            None. The template is saved to the database.

        """
        with self.uow:
            self.uow.order_templates.save(obj=cmd.data)
            logger.info("New template saved to database: %s.", cmd.data)
            self.uow.commit()


class UpdateOrderTemplate(AbstractCommandHandler):
    """Save an order template."""

    def __init__(self, uow: ports.UnitOfWorkProtocol) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.uow = uow

    def __call__(self, cmd: commands.UpdateOrderTemplate) -> None:
        """Execute `UpdateOrderTemplate` command.

        Args:
            cmd:
                a `commands.UpdateOrderTemplate` object. Command
                contains order template ID as a string and data to be
                updated as a domain object.

        Returns:
            None. The template is saved to the database.

        """
        with self.uow:
            self.uow.order_templates.update(id=cmd.template_id, data=cmd.data)
            logger.info("Order template %s updated: %s.", cmd.template_id, cmd.data)
            self.uow.commit()


class CleanUpWorkflowFiles(AbstractCommandHandler):
    """Delete all intermediate files and database records for a completed workflow."""

    def __init__(
        self, storage: ports.FileStorage, uow: ports.UnitOfWorkProtocol
    ) -> None:
        """Initialize the handler with injected dependencies and application services.

        Args:
            storage: a `ports.FileStorage` object.
            uow: a `ports.UnitOfWorkProcotol` object.

        """
        self.storage = storage
        self.uow = uow

    def __call__(self, cmd: commands.CleanUpWorkflowFiles) -> None:
        """Execute `CleanUpWorkflowFiles` command.

        Args:
            cmd:
                a `commands.CleanUpWorkflowFiles` object. Command
                contains workflow ID as a string

        Returns:
            None. The intermediate files and database records for the
            completed workflow are deleted.

        """
        with self.uow:
            incoming_files = self.uow.incoming_files.list_by_id(cmd.workflow_id)
            file_references = [f.reference for f in incoming_files]
        for ref in file_references:
            self.storage.delete(reference=ref)
        self.storage.delete_intermediate_records(id=cmd.workflow_id)
        with self.uow:
            self.uow.workflow_states.delete(id=cmd.workflow_id)
            self.uow.commit()
        logger.info(
            "Removed workflow %s and %s incoming file record(s).",
            cmd.workflow_id,
            len(incoming_files),
        )
