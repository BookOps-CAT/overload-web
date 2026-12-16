"""Events describing stages of vendor processing workflows."""

import uuid
from dataclasses import dataclass
from typing import Any

from overload_web.domain.pvf.models import WorkflowStatus
from overload_web.domain.shared.models import Event

# Process Vendor File Workflow Steps


# 1) Initialization
@dataclass
class WorkflowInitialized(Event):
    """Event marking creation of new workflow."""

    status: WorkflowStatus
    workflow_id: uuid.UUID


# 2) Start
@dataclass
class WorkflowStartedFullLevel(Event):
    """Event marking start of full MARC record processing workflow."""

    collection: str | None
    library: str
    record_type: str
    workflow_id: str


@dataclass
class WorkflowStartedOrderLevel(Event):
    """Event marking start of order-level record processing workflow."""

    collection: str | None
    library: str
    matchpoints: dict[str, str]
    record_type: str
    template_data: dict[str, Any]
    vendor: str
    workflow_id: str


# 3) Parse MARC files to domain objects
@dataclass
class WorkflowParsedFullLevel(Event):
    """Event marking completion of full MARC record parsing."""

    workflow_id: str


@dataclass
class WorkflowParsedOrderLevel(Event):
    """Event marking completion of order-level record parsing."""

    workflow_id: str


# 4) Match records in Sierra
@dataclass
class WorkflowMatchedFullLevel(Event):
    """Event marking completion of full MARC record matching."""

    workflow_id: str


@dataclass
class WorkflowMatchedOrderLevel(Event):
    """Event marking completion of order-level record matching."""

    workflow_id: str


# 5) Finish workflow
@dataclass
class WorkflowCompleted(Event):
    """Event marking completion of processing workflow."""

    workflow_id: str


@dataclass
class WorkflowFailed(Event):
    """Event marking failure of processing workflow."""

    workflow_id: str
    error: str
    error_message: str
