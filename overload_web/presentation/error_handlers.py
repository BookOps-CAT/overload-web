"""Error handling for presentation layer."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from pydantic import ValidationError as PydanticValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from overload_web.domain.shared.exceptions import (
    DuplicateBarcodeError,
    GoogleSheetsReportError,
    RecordNotFoundError,
    SierraClientError,
    WorkflowFailedError,
    WorldcatQueryError,
)
from overload_web.presentation.templates import templates

logger = logging.getLogger(__name__)


DOMAIN_ERROR_CATALOG: dict[str, tuple[int, str, str]] = {
    RecordNotFoundError: (404, "warning", "Item Not Found"),
    DuplicateBarcodeError: (422, "warning", "Duplicate Barcodes Found"),
    SierraClientError: (502, "error", "Sierra Client Error"),
    WorldcatQueryError: (502, "error", "Worldcat Query Error"),
    GoogleSheetsReportError: (502, "error", "Google Sheets Report Error"),
    WorkflowFailedError: (422, "warning", "Workflow Failed"),
}


def render_alert(
    request: Request, status_code: int, title: str, message: str, level: str = "error"
) -> HTMLResponse:
    """Return an alert partial or full error page error depending on alert."""
    context: dict[str, Any] = {
        "request": request,
        "level": level,
        "title": title,
        "message": message,
        "page_title": title,
    }

    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(
            request=request,
            name="components/alert.html",
            context=context,
            status_code=status_code,
            headers={"HX-Retarget": "#global-alert-region", "HX-Reswap": "outerHTML"},
        )

    return templates.TemplateResponse(
        request=request, name="error.html", context=context, status_code=status_code
    )


def _format_validation_error(
    exc: RequestValidationError | PydanticValidationError,
) -> str:
    """Convert Pydantic validation errors into plain-English sentences."""
    field_labels = {
        "library": "Library",
        "collection": "Collection",
        "record_type": "Record Type",
        "workflow_id": "Workflow session (please reload the page)",
        "name": "Template Name",
        "agent": "User",
        "primary_matchpoint": "Primary Matchpoint",
        "file": "File",
    }
    messages: list[str] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        field = str(loc[-1]) if loc else ""
        msg = err.get("msg", "").removeprefix("Value error, ")

        if err.get("type") == "missing":
            label = field_labels.get(field, field.replace("_", " ").title())
            messages.append(f"{label} is required.")
        else:
            messages.append(msg)

    return (
        " ".join(dict.fromkeys(messages)) or "Please check your entries and try again."
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all exception handlers for presentation layer."""

    @app.exception_handler(RecordNotFoundError)
    @app.exception_handler(DuplicateBarcodeError)
    @app.exception_handler(SierraClientError)
    @app.exception_handler(WorldcatQueryError)
    @app.exception_handler(GoogleSheetsReportError)
    @app.exception_handler(WorkflowFailedError)
    def handle_application_error(request: Request, exc: Exception) -> HTMLResponse:
        logger.warning("Domain/Application error: %s", exc)
        status, level, title = DOMAIN_ERROR_CATALOG.get(
            type(exc), (400, "error", "Action Could Not Be Completed")
        )
        return render_alert(
            request=request,
            status_code=status,
            title=title,
            message=str(exc),
            level=level,
        )

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(PydanticValidationError)
    def handle_validation_error(
        request: Request, exc: RequestValidationError | PydanticValidationError
    ) -> HTMLResponse:
        logger.warning("Validation error on %s: %s", request.url.path, exc.errors())
        return render_alert(
            request=request,
            status_code=422,
            title="Missing or Invalid Information",
            message=_format_validation_error(exc),
            level="warning",
        )

    @app.exception_handler(UnicodeDecodeError)
    def handle_unicode_error(request: Request, exc: UnicodeDecodeError) -> HTMLResponse:
        logger.warning("Invalid file encoding on %s", request.url.path)
        message = """The selected file could not be read as plain text. 
        Please upload a UTF-8 text file with one ID per line."""
        return render_alert(
            request=request,
            status_code=422,
            title="Unreadable File",
            message=message,
            level="warning",
        )

    @app.exception_handler(TimeoutError)
    def handle_timeout_error(request: Request, exc: TimeoutError) -> HTMLResponse:
        logger.error("Timeout on %s: %s", request.url.path, exc)
        return render_alert(
            request=request,
            status_code=504,
            title="Request Timed Out",
            message="The operation took too long to respond. Please try again.",
            level="warning",
        )

    @app.exception_handler(StarletteHTTPException)
    def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> HTMLResponse:
        if exc.status_code == 404:
            level = "warning"
            title = "Not Found"
            default_msg = (
                "The requested page could not be found. Please try again shortly."
            )
        else:
            level = "error"
            title = "Request Failed"
            default_msg = (
                "The request could not be completed. Please try again shortly."
            )
        message = (
            exc.detail
            if isinstance(exc.detail, str) and exc.status_code < 500
            else default_msg
        )
        return render_alert(
            request=request,
            status_code=exc.status_code,
            title=title,
            message=message,
            level=level,
        )

    @app.exception_handler(Exception)
    def handle_unexpected_exception(request: Request, exc: Exception) -> HTMLResponse:
        logger.error("Unhandled error on %s: %s", request.url.path, exc)
        message = f"An unexpected error occurred while processing your request: {exc}"
        return render_alert(
            request=request,
            status_code=500,
            title="Unexpected System Error",
            message=message,
            level="error",
        )
