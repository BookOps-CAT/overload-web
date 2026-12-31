"""API router for Overload Web Worldcat2Sierra."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse

from overload_web.application.wc2s import match
from overload_web.infrastructure import marc_handler, oclc
from overload_web.presentation.form_models import SourceDataModel, UserCriteria
from overload_web.presentation.templates import templates

logger = logging.getLogger(__name__)


api_router = APIRouter()


def get_marc_parser() -> marc_handler.MarcParser:
    """Create a `MarcParser` to inject as a dependency."""
    return marc_handler.MarcParser()


def oclc_fetcher(
    user_criteria: Annotated[UserCriteria, Form()],
) -> oclc.WorldcatFetcher:
    """Create a `WorldcatFetcher` for use within Worldcat2Sierra app."""
    return oclc.WorldcatFetcher(session=oclc.OclcSession(library=user_criteria.library))


def load_wc2s_file(file: UploadFile) -> list[str]:
    """Load a file for processing within Worldcat2Sierra app."""
    lines = file.file.readlines()
    return [i.decode("utf-8").strip("\r\n") for i in lines]


def source_data_from_load(
    ids: Annotated[list[str], Depends(load_wc2s_file)],
    data: Annotated[UserCriteria, Form()],
) -> list[SourceDataModel]:
    """Create a list of `SourceDataModel` objects from an HTML form and loaded file."""
    return [
        SourceDataModel(
            id=i,
            id_type=data.id_type,
            library=data.library,
            collection=data.collection,
            material_type=data.material_type,
            action=data.action,
            record_level=data.record_level,
            required_cataloging_agency=data.cat_agency,
            required_cataloging_rules=data.cat_rules,
        )
        for i in ids
    ]


@api_router.post("/match_record", response_class=HTMLResponse)
def match_record(
    request: Request,
    marc_parser: Annotated[Any, Depends(get_marc_parser)],
    source_data: Annotated[Any, Depends(source_data_from_load)],
    oclc_handler: Annotated[Any, Depends(oclc_fetcher)],
) -> HTMLResponse:
    """Match a Sierra record against WorldCat with optional specifications."""
    out = match.MatchWorldcat2Sierra.execute(
        fetcher=oclc_handler,
        source_data=[i.model_dump() for i in source_data],
        parser=marc_parser,
    )
    out_dict = {}
    for item in out:
        out_dict[item.source_data.id] = [
            i.full_record for i in item.full_record_matches
        ]
    return templates.TemplateResponse(
        request=request,
        name="wc2s/partials/wc2s_results.html",
        context={"wc2s_results": out, "out_dict": out_dict},
    )
