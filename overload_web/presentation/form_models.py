"""Pydantic models representing HTML form inputs."""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, model_validator

from overload_web.infrastructure import tables

logger = logging.getLogger(__name__)

# Shared validator functions


def validate_library_collection(obj: Any) -> Any:
    """Ensure `collection` is not passed when processing BPL records."""
    if obj.library == "nypl" and not obj.collection:
        raise ValueError("Collection is required for NYPL records.")
    elif obj.library == "bpl" and obj.collection:
        raise ValueError("Collection should be `None` for BPL records.")
    return obj


def parse_collection(
    value: Literal["BL", "RL", ""] | None,
) -> Literal["BL", "RL"] | None:
    """Parse value of `collection` param from html forms."""
    return value if value else None


# Process Vendor File Form Models


class ProcessingContext(BaseModel):
    """A model that represents context necessary to determine processing workflow."""

    library: Literal["nypl", "bpl"]
    record_type: Literal["acq", "cat", "sel"]
    collection: Annotated[
        Literal["BL", "RL", ""] | None, BeforeValidator(parse_collection)
    ] = None

    @model_validator(mode="after")
    def validate_model(self) -> ProcessingContext:
        """Validate combination of library and collection."""
        return validate_library_collection(self)


class TemplateDataModel(tables.TemplateBase):
    """A model that represents an order template used in a processing workflow."""

    primary_matchpoint: str | None = None
    secondary_matchpoint: str | None = None
    tertiary_matchpoint: str | None = None

    @property
    def matchpoints(self) -> dict[str, str]:
        """Identifiers used by `BibMatcher`."""
        matchpoints = {
            "primary_matchpoint": self.primary_matchpoint,
            "secondary_matchpoint": self.secondary_matchpoint,
            "tertiary_matchpoint": self.tertiary_matchpoint,
        }
        return {k: v for k, v in matchpoints.items() if v}

    @property
    def template_data(self) -> dict[str, Any]:
        """Values used to update `Order` objects during processing."""
        return {
            k: v for k, v in self.model_dump().items() if v and "matchpoint" not in k
        }


# Worldcat2Sierra Form Models


class SourceDataModel(BaseModel):
    """Model representing specifications for Worldcat2Sierra searches."""

    id: str
    id_type: Literal["isbn", "issn", "lccn", "upc", "oclc_number"]
    library: Literal["nypl", "bpl"]
    collection: Annotated[
        Literal["BL", "RL", ""] | None, BeforeValidator(parse_collection)
    ] = None
    material_type: Literal["any", "bluray", "dvd", "large_print", "print"]
    action: Literal["catalog", "upgrade"]
    record_level: Literal["1", "2", "3"]
    required_cataloging_agency: Literal["DLC", "any"] | None = None
    required_cataloging_rules: Literal["RDA", "any"] | None = None
    update_date: str | None = None


class UserCriteria(BaseModel):
    """Pydantic model used to validate form inputs for user search criteria."""

    id_type: Literal["isbn", "issn", "lccn", "upc", "oclc_number"]
    library: Literal["nypl", "bpl"]
    collection: Annotated[
        Literal["BL", "RL", ""] | None, BeforeValidator(parse_collection)
    ] = None
    material_type: Literal["any", "bluray", "dvd", "large_print", "print"]
    action: Literal["catalog", "upgrade"]
    record_level: Literal["1", "2", "3"]
    cat_agency: Literal["DLC", "any"] | None = None
    cat_rules: Literal["RDA", "any"] | None = None
    data_source: str | None = None

    @model_validator(mode="after")
    def validate_model(self) -> ProcessingContext:
        """Validate combination of library and collection."""
        return validate_library_collection(self)
