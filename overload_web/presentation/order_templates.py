"""API router for Overload Web order template services."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from overload_web.application.pvf import queries
from overload_web.domain.pvf import commands, order_templates
from overload_web.infrastructure import tables
from overload_web.presentation import pvf_deps
from overload_web.presentation.templates import templates

logger = logging.getLogger(__name__)


api_router = APIRouter()


@api_router.post("/template", response_class=Response)
def create_template(
    bus: Annotated[Any, Depends(pvf_deps.get_message_bus)],
    template: Annotated[tables.TemplateCreateModel, Form()],
) -> Response:
    """Save a new order template to the template database.

    Args:
        bus: a `ports.MessageBusPort` object used by the workflow
        template: the order template as an `TemplateCreateModel` object.

    Returns:
        204 response with 'templatesChanged' in headers for htmx trigger.

    """
    template_data = template.model_dump(exclude_unset=True)
    bus.send(
        commands.CreateOrderTemplate(
            data=order_templates.OrderTemplateBase(**template_data)
        )
    )
    return Response(status_code=204, headers={"HX-Trigger": "templatesChanged"})


@api_router.get("/template", response_class=HTMLResponse)
def get_template(
    request: Request, template_id: int, uow: Annotated[Any, Depends(pvf_deps.get_uow)]
) -> HTMLResponse:
    """Retrieve an order template from the database.

    Args:
        request: the HTTP request sent by the app
        template_id: the template's ID as a string.
        uow: a `ports.UnitOfWorkProtocol` object used by the endpoint.

    Returns:
        the retrieved order template as a dict wrapped in an `HTMLResponse` object

    """
    template = queries.get_order_template(template_id=template_id, uow=uow)
    template_out = {k: v for k, v in template.__dict__.items() if v} if template else {}
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/order_templates/form.html",
        context={
            "template": template_out,
            "fixed_fields": request.app.state.fixed_fields,
            "var_fields": request.app.state.var_fields,
            "vendors": request.app.state.vendors,
            "material_form": request.app.state.material_form,
            "matchpoints": request.app.state.matchpoints,
        },
    )


@api_router.get("/templates", response_class=HTMLResponse)
def get_template_list(
    request: Request,
    uow: Annotated[Any, Depends(pvf_deps.get_uow)],
    offset: int = 0,
    limit: int = 20,
) -> HTMLResponse:
    """List order templates in the database.

    Args:
        request: the HTTP request sent by the app
        uow: a `ports.UnitOfWorkProtocol` object used by the endpoint.
        offset: the first template to be listed
        limit: the maximum number of templates to list

    Returns:
        a list of order templates retrieved from the database wrapped in an
        `HTMLResponse` object

    """
    template_list = queries.list_order_templates(uow=uow, offset=offset, limit=limit)
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/order_templates/list.html",
        context={"templates": template_list},
    )


@api_router.patch("/template", response_class=Response)
def update_template(
    bus: Annotated[Any, Depends(pvf_deps.get_message_bus)],
    template_id: Annotated[int, Form()],
    template_patch: Annotated[tables.TemplateUpdateModel, Form()],
) -> Response:
    """Apply patch updates to an order template in the database.

    Args:
        bus:
            a `ports.MessageBusPort` object used by the workflow
        template_id:
            the template's ID as a string.
        template_patch:
            data to be updated in the template as an `TemplateDataModel` object

    Returns:
        204 response with 'templatesChanged' in headers for htmx trigger.

    """
    template_data = template_patch.model_dump()
    bus.send(
        commands.UpdateOrderTemplate(
            template_id=template_id,
            data=order_templates.OrderTemplateBase(**template_data),
        )
    )
    return Response(status_code=204, headers={"HX-Trigger": "templatesChanged"})


@api_router.get("/section", response_class=HTMLResponse)
def get_template_section(request: Request, record_type: str = "") -> HTMLResponse:
    """Render the order template section with a blank form.

    The section is only rendered for `'acq'` and `'sel'` record types; otherwise the
    response is empty. Also used by the 'Clear Template Form' button.

    Args:
        request: the HTTP request sent by the app
        record_type: the record_type as a string (`'acq'`, `'cat'`, `'sel'`, or '').

    Returns:
        HTML partial for the order template section.

    """
    return templates.TemplateResponse(
        request=request,
        name="pvf/partials/order_templates/source.html",
        context={
            "record_type": record_type,
            "fixed_fields": request.app.state.fixed_fields,
            "var_fields": request.app.state.var_fields,
            "vendors": request.app.state.vendors,
            "material_form": request.app.state.material_form,
            "matchpoints": request.app.state.matchpoints,
        },
    )
