"""Dependency injection functions."""

from __future__ import annotations

import logging

from overload_web.application.pvf import handlers, workflow_manager
from overload_web.domain.pvf import commands, events, ports, services
from overload_web.infrastructure import message_bus

logger = logging.getLogger(__name__)


def bootstrap_message_bus(
    matcher: services.BibMatcher,
    parser: services.BibParser,
    uow: ports.UnitOfWorkProtocol,
    updater: services.BibUpdater,
    storage: ports.FileStorage,
) -> message_bus.MessageBus:
    """Create `MessageBus` and inject dependencies."""
    bus = message_bus.MessageBus()

    pm = workflow_manager.WorkflowManager(bus=bus, uow=uow)
    # Register file handling commands
    bus.register_command(
        commands.UploadFileToWorkflow,
        handlers.UploadFileToWorkflow(uow=uow, storage=storage),
    )
    bus.register_command(
        commands.DeleteFileFromWorkflow,
        handlers.DeleteFileFromWorkflow(storage=storage, uow=uow),
    )
    bus.register_command(
        commands.CleanUpWorkflowFiles,
        handlers.CleanUpWorkflowFiles(uow=uow, storage=storage),
    )

    # Register template commands
    bus.register_command(
        commands.CreateOrderTemplate, handlers.CreateOrderTemplate(uow=uow)
    )
    bus.register_command(
        commands.UpdateOrderTemplate, handlers.UpdateOrderTemplate(uow=uow)
    )

    # Register workflow commands
    bus.register_command(
        commands.InitializeWorkflow, handlers.InitializeWorkflow(bus=bus, uow=uow)
    )
    bus.register_command(
        commands.StartOrderLevelRecordsWorkflow,
        handlers.StartOrderLevelRecordsWorkflow(bus=bus, storage=storage, uow=uow),
    )
    bus.register_command(
        commands.ParseOrderLevelFiles,
        handlers.ParseOrderLevelFiles(bus=bus, storage=storage, parser=parser),
    )
    bus.register_command(
        commands.MatchOrderLevelRecords,
        handlers.MatchOrderLevelRecords(bus=bus, matcher=matcher, storage=storage),
    )
    bus.register_command(
        commands.OutputOrderLevelRecords,
        handlers.OutputOrderLevelRecords(
            bus=bus, uow=uow, updater=updater, storage=storage
        ),
    )
    bus.register_command(
        commands.StartFullLevelRecordsWorkflow,
        handlers.StartFullLevelRecordsWorkflow(bus=bus, storage=storage, uow=uow),
    )
    bus.register_command(
        commands.ParseFullLevelFiles,
        handlers.ParseFullLevelFiles(bus=bus, storage=storage, parser=parser),
    )
    bus.register_command(
        commands.MatchFullLevelRecords,
        handlers.MatchFullLevelRecords(bus=bus, matcher=matcher, storage=storage),
    )
    bus.register_command(
        commands.OutputFullLevelRecords,
        handlers.OutputFullLevelRecords(
            bus=bus, uow=uow, updater=updater, storage=storage
        ),
    )
    # Register workflow events
    bus.register_event(events.WorkflowInitialized, pm.handle_workflow_initialized)
    bus.register_event(
        events.WorkflowStartedOrderLevel, pm.handle_workflow_started_order_level
    )
    bus.register_event(
        events.WorkflowParsedOrderLevel, pm.handle_files_parsed_order_level
    )
    bus.register_event(
        events.WorkflowMatchedOrderLevel, pm.handle_records_matched_order_level
    )
    bus.register_event(
        events.WorkflowStartedFullLevel, pm.handle_workflow_started_full_level
    )
    bus.register_event(
        events.WorkflowParsedFullLevel, pm.handle_files_parsed_full_level
    )
    bus.register_event(
        events.WorkflowMatchedFullLevel, pm.handle_records_matched_full_level
    )
    bus.register_event(events.WorkflowCompleted, pm.handle_workflow_completed)
    bus.register_event(events.WorkflowFailed, pm.handle_workflow_failed)

    return bus
