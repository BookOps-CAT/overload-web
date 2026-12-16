"""Commands used in vendor processing workflows."""

import uuid
from dataclasses import dataclass
from typing import Any

from overload_web.domain.pvf.models import WorkflowStatus
from overload_web.domain.pvf.order_templates import OrderTemplateBase
from overload_web.domain.shared.models import Command

# ==========================================================================
# Process Vendor File Workflow Steps
# ==========================================================================

# 1) Initialization


@dataclass
class InitializeWorkflow(Command):
    """Command to create a new workflow."""

    status: WorkflowStatus
    workflow_id: uuid.UUID


# 2) Start
@dataclass
class StartOrderLevelRecordsWorkflow(Command):
    """Command to start an order-level processing workflow."""

    collection: str | None
    library: str
    matchpoints: dict[str, str]
    record_type: str
    template_data: dict[str, Any]
    vendor: str
    workflow_id: uuid.UUID


@dataclass
class StartFullLevelRecordsWorkflow(Command):
    """Command to start a full MARC record processing workflow."""

    collection: str | None
    library: str
    record_type: str
    workflow_id: uuid.UUID


# 3) Parse MARC files to domain objects
@dataclass
class ParseOrderLevelFiles(Command):
    """Command to parse order-level records from incoming files."""

    collection: str | None
    library: str
    record_type: str
    workflow_id: uuid.UUID
    vendor: str


@dataclass
class ParseFullLevelFiles(Command):
    """Command to parse full MARC records from incoming files."""

    collection: str | None
    library: str
    record_type: str
    workflow_id: uuid.UUID


# 4) Match records in Sierra
@dataclass
class MatchOrderLevelRecords(Command):
    """Command to match order-level records after they have been parsed."""

    library: str
    matchpoints: dict[str, str]
    workflow_id: uuid.UUID


@dataclass
class MatchFullLevelRecords(Command):
    """Command to match full MARC records after they have been parsed."""

    library: str
    workflow_id: uuid.UUID


# 5) Update records and output to .mrc files
@dataclass
class OutputOrderLevelRecords(Command):
    """Command to update and output order-level records."""

    collection: str | None
    library: str
    record_type: str
    template_data: dict[str, Any]
    workflow_id: uuid.UUID


@dataclass
class OutputFullLevelRecords(Command):
    """Command to update and output full MARC records."""

    collection: str | None
    library: str
    record_type: str
    workflow_id: uuid.UUID


# 6) Finish workflow
@dataclass(frozen=True)
class CleanUpWorkflowFiles(Command):
    """Delete all intermediate and files after processing."""

    workflow_id: uuid.UUID


# ==========================================================================
# File handling commands
# ==========================================================================


@dataclass(frozen=True)
class UploadFileToWorkflow(Command):
    """Command to add an incoming file to a workflow."""

    content: bytes
    filename: str
    source: str
    workflow_id: uuid.UUID


@dataclass(frozen=True)
class DeleteFileFromWorkflow(Command):
    """Command to remove a file from a workflow."""

    file_id: str
    workflow_id: uuid.UUID


# ==========================================================================
# Order template handling commands
# ==========================================================================


@dataclass(frozen=True)
class CreateOrderTemplate(Command):
    """Command to save a new order template to the database."""

    data: OrderTemplateBase


@dataclass(frozen=True)
class UpdateOrderTemplate(Command):
    """Command to update an existing order template within the database."""

    data: OrderTemplateBase
    template_id: int


# ==========================================================================
# Reporting commands
# ==========================================================================


@dataclass(frozen=True)
class CreateOutputReport(Command):
    """Command a report summary for a batch of processed records."""

    record_type: str
    workflow_id: uuid.UUID
