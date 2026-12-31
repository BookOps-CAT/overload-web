"""API router for Overload Web backend MARC file processing services."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request
from fastapi.responses import HTMLResponse

from overload_web.application.pvf import queries
from overload_web.domain.pvf import commands, models
from overload_web.presentation import pvf_deps
from overload_web.presentation.form_models import ProcessingContext, TemplateDataModel
from overload_web.presentation.templates import safe_html, templates

logger = logging.getLogger(__name__)


DOMAIN_ERROR_CATALOG: dict[str, tuple[str, str]] = {
    "RecordNotFoundError": ("warning", "Item Not Found"),
    "DuplicateBarcodeError": ("warning", "Duplicate Barcodes Found"),
    "SierraClientError": ("error", "Sierra Client Error"),
    "WorldcatQueryError": ("error", "Worldcat Query Error"),
    "GoogleSheetsReportError": ("error", "Google Sheets Report Error"),
}

api_router = APIRouter()


@api_router.post("/workflow", response_class=HTMLResponse)
def initialize_workflow(
    bus: Annotated[pvf_deps.message_bus.MessageBus, Depends(pvf_deps.get_message_bus)],
) -> HTMLResponse:
    """Initialize a workflow for processing vendor files."""
    workflow = models.WorkflowStateBase(status=models.WorkflowStatus.PENDING)
    bus.send(
        commands.InitializeWorkflow(workflow_id=workflow.id, status=workflow.status)
    )
    partial = """
    <input value={workflow_id}
       name="workflow_id"
       id="workflow_id"
       type="hidden">"""
    html_str = safe_html(partial, workflow_id=workflow.id)
    return HTMLResponse(html_str)


@api_router.post("/process", response_class=HTMLResponse)
def process_records(
    request: Request,
    background_tasks: BackgroundTasks,
    bus: Annotated[pvf_deps.message_bus.MessageBus, Depends(pvf_deps.get_message_bus)],
    context: Annotated[ProcessingContext, Form()],
    order_template: Annotated[TemplateDataModel, Form()],
    workflow_id: Annotated[str, Form()],
) -> HTMLResponse:
    """Process one or more files of MARC records.

    Args:
        background_tasks:
            tasks run after returning the HTML template response
        bus:
            a `ports.MessageBusPort` object used by the workflow
        context:
            a `ProcessingContext` object containing the library, collection,
            and record_type for the workflow.
        order_template:
            an order template loaded from the database or input via an html form.
        request:
            `FastAPI` Request object.
        workflow_id:
            the ID for the given workflow.

    Returns:
        the ID for the processed files and stats wrapped in an `HTMLResponse` object

    """
    command: (
        commands.StartFullLevelRecordsWorkflow | commands.StartOrderLevelRecordsWorkflow
    )
    if context.record_type == "cat":
        command = commands.StartFullLevelRecordsWorkflow(
            collection=context.collection,
            library=context.library,
            record_type=context.record_type,
            workflow_id=uuid.UUID(workflow_id),
        )
    else:
        command = commands.StartOrderLevelRecordsWorkflow(
            collection=context.collection,
            library=context.library,
            matchpoints=order_template.matchpoints,
            record_type=context.record_type,
            template_data=order_template.template_data,
            vendor=getattr(order_template, "vendor", "UNKNOWN"),
            workflow_id=uuid.UUID(workflow_id),
        )
    background_tasks.add_task(bus.send, command)
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/workflow_poller.html",
        context={"workflow_id": workflow_id},
    )


@api_router.get("/workflow/{workflow_id}/status", response_class=HTMLResponse)
def workflow_status_check(
    request: Request,
    workflow_id: str,
    uow: Annotated[pvf_deps.unit_of_work.SqlModelUnitOfWork, Depends(pvf_deps.get_uow)],
) -> HTMLResponse:
    """HTMX endpoint to poll workflow progress."""
    state = queries.get_workflow_state(workflow_id=uuid.UUID(workflow_id), uow=uow)
    if state.status == models.WorkflowStatus.COMPLETED:
        batch = queries.get_batch_data(workflow_id=state.id, uow=uow)
        return templates.TemplateResponse(
            request=request,
            name="pvf/partials/workflow_completed.html",
            context={
                "workflow_id": state.id,
                "record_type": state.record_type,
                "total_records": batch.total_records,
                "file_names": batch.file_names,
                "total_files": batch.total_files,
                "vendor_report": batch.vendor_report,
                "duplicate_report": batch.duplicate_report,
                "missing_barcodes": batch.missing_barcodes,
                "processing_integrity": batch.processing_integrity,
                "call_number_report": batch.call_number_report,
                "files": batch.files,
                "detailed_report": batch.stats,
            },
            headers={"HX-Trigger": "workflow-completed"},
        )
    elif state.status == models.WorkflowStatus.FAILED:
        level, title = DOMAIN_ERROR_CATALOG.get(
            state.error,
            (
                "error",
                f"Action Could Not Be Completed. {state.error}: {state.error_message}",
            ),
        )
        return templates.TemplateResponse(
            request=request,
            name="pvf/partials/workflow_failed.html",
            context={
                "workflow_id": state.id,
                "level": level,
                "title": title,
                "message": str(state.error_message)
                or "An error occurred while processing the vendor file(s).",
            },
        )
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/workflow_poller.html",
        context={"workflow_id": workflow_id},
    )
