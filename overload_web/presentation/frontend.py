"""Frontend router used to generate pages using `Jinja2` templates.

Serves HTML pages for Overload Web's user interface.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from overload_web.presentation.templates import templates

logger = logging.getLogger(__name__)


frontend_router = APIRouter(tags=["frontend"])


@frontend_router.get("/", response_class=HTMLResponse)
def root(request: Request, page_title: str = "Overload Web") -> HTMLResponse:
    """Render the home page.

    Args:
        request: the HTTP request sent by the app
        page_title: optional title to override the default.

    Returns:
        HTML template response for the home page.

    """
    return templates.TemplateResponse(
        request=request, name="pages/home.html", context={"page_title": page_title}
    )


@frontend_router.get("/process", response_class=HTMLResponse)
def vendor_file_page(
    request: Request, page_title: str = "Process Vendor File"
) -> HTMLResponse:
    """Render the 'Process Vendor File' page.

    This is the first page users see after selecting the Process Vendor File app and
    it is where they  can input values for `library`, `collection`, and `record_type`
    in order to determine the correct processing workflow. This also generates a
    `workflow_id` to be used while uploading and processing files.

    Args:
        request: the HTTP request sent by the app
        page_title: optional title to override the default.

    Returns:
        HTML template response for the 'Process Vendor File' page.

    """
    return templates.TemplateResponse(
        request=request,
        name="pages/pvf_index.html",
        context={
            "page_title": page_title,
            "collection_field": request.app.state.collection_field,
            "library_field": request.app.state.library_field,
            "record_type_field": request.app.state.record_type_field,
            "vendors": request.app.state.vendors,
        },
    )


@frontend_router.get("/context/header", response_class=HTMLResponse)
def get_header_context(
    request: Request, library: str = "", collection: str = "", record_type: str = ""
) -> HTMLResponse:
    """Render the header's library logo, collection, and record_type.

    Used by both the 'Process Vendor File' and 'WorldCat2Sierra' pages.

    Args:
        request:
            the HTTP request sent by the app
        library:
            the library as a string (either `'nypl'` or `'bpl'`).
        collection:
            the collection as a string (either `'BL'`, `'RL'`, or '').
        record_type:
            the record_type as a string (either `'acq'`, `'cat'`, `'sel'`, or '').

    Returns:
        HTML partial for the header's context display.

    """
    if library == "bpl":
        collection = ""
    return templates.TemplateResponse(
        request=request,
        name="components/header_context.html",
        context={
            "library": library,
            "collection": collection,
            "record_type": record_type,
            "collection_field": request.app.state.collection_field,
            "record_type_field": request.app.state.record_type_field,
        },
    )


@frontend_router.get("/context/collection", response_class=HTMLResponse)
def get_collection_select(
    request: Request, library: str = "", collection: str = ""
) -> HTMLResponse:
    """Render the collection select box for the selected library.

    BPL has no collections, so the select box is disabled for `'bpl'` and
    required otherwise. The current collection is kept unless it is disabled.

    Args:
        request:
            the HTTP request sent by the app
        library:
            the library as a string (either `'nypl'`, `'bpl'`, or '').
        collection:
            the currently selected collection (either `'BL'`, `'RL'`, or '').

    Returns:
        HTML partial for the collection select box.

    """
    collection_disabled = library == "bpl"
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/collection_select.html",
        context={
            "collection": "" if collection_disabled else collection,
            "collection_disabled": collection_disabled,
            "collection_field": request.app.state.collection_field,
        },
    )


@frontend_router.get("/wc2sierra", response_class=HTMLResponse)
def wc2sierra_page(
    request: Request, page_title: str = "WorldCat2Sierra"
) -> HTMLResponse:
    """Render the 'WorldCat2Sierra' page.

    This is the first page users see after selecting the WorldCat2Sierra app.

    Args:
        request: `FastAPI` Request object.
        page_title: optional title to override the default.

    Returns:
        HTML template response for the 'Process Vendor File' page.

    """
    return templates.TemplateResponse(
        request=request,
        name="pages/wc2s_index.html",
        context={
            "page_title": page_title,
            "wc2sierra_fields": request.app.state.wc2sierra_fields,
            "collection_field": request.app.state.collection_field,
            "library_field": request.app.state.library_field,
        },
    )


@frontend_router.get("/health", include_in_schema=False)
def health_check() -> dict[str, str]:
    """Report that the application is running."""
    return {"status": "ok"}
