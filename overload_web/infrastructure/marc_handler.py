"""Adapter module defining classes used to parse and update MARC records.

Includes wrappers that allow for MARC records to be translated from pymarc/bookops_marc
objects to domain objects. The `MarcUpdater` updates fields and the
`MarcParser` extracts values from fields.

Protocols:

`MarcTarget`
    A protocol that defines MARC field to be identified by a `MarcUpdater`.

Classes:

`MarcParser`
    Parse binary MARC data using `bookops_marc` and `pymarc`. Uses config data
    to determine field mapping and processing workflows.
`MarcUpdater`
    Update binary MARC data using `bookops_marc` and `pymarc`. Uses config data
    to determine field mapping and processing workflows.
"""

from __future__ import annotations

import logging
from typing import Any, BinaryIO, Protocol

from bookops_marc import Bib, SierraBibReader
from bookops_marc.models import Order
from pymarc import Field, Indicators, Subfield

from overload_web.domain.pvf import models, ports

logger = logging.getLogger(__name__)

# Mapping of `DomainBib` attributes to `bookops_marc.Bib` attributes.
BIB_MAPPING: dict[str, str | dict[str, str]] = {
    "barcodes": "barcodes",
    "bib_id": "sierra_bib_id",
    "branch_call_number": "branch_call_no",
    "collection": "collection",
    "control_number": "control_number",
    "isbn": "isbn",
    "library": "library",
    "oclc_number": "oclc_nos",
    "research_call_number": "research_call_no",
    "title": "title",
    "upc": "upc_number",
    "update_date": {"tag": "005"},
}

# Mapping of domain `Order` attributes to `bookops_marc.Order` attributes.
ORDER_MAPPING: dict[str, str | dict[str, str]] = {
    "audience": "audn",
    "branches": "branches",
    "copies": "copies",
    "create_date": "created",
    "format": "form",
    "lang": "lang",
    "locations": "locs",
    "order_id": "order_id",
    "shelves": "shelves",
    "status": "status",
    "vendor_notes": "venNotes",
    "_field": {
        "c": "order_code_1",
        "d": "order_code_2",
        "e": "order_code_3",
        "f": "order_code_4",
        "i": "order_type",
        "k": "project_code",
        "s": "price",
        "u": "fund",
        "v": "vendor_code",
        "x": "country",
    },
    "_following_field": {
        "d": "internal_note",
        "f": "selector_note",
        "i": "vendor_title_no",
        "m": "blanket_po",
    },
}


class MarcParser(ports.MarcParserPort):
    """Parse binary MARC data using `bookops_marc`."""

    def compare_mapped_tags(self, obj: Bib, tags: dict[str, dict[str, str]]) -> bool:
        """Extract values from fields within a `Bib` and compare to values in a dict.

        Args:
            obj: A `bookops_marc.Bib` object
            tags: A dictionary containing MARC tags, subfield codes, and subfield values

        Returns:
            A boolean indicating whether or not the tags match.

        """
        bib_dict: dict = {}
        for tag, data in tags.items():
            fields = obj.get_fields(tag)
            if not fields:
                continue
            values = [i.get(data["code"]) for i in fields]
            for value in values:
                if value != data["value"]:
                    continue
                bib_dict[tag] = {"code": data["code"], "value": value}
        if bib_dict:
            return bib_dict == tags
        return False

    def create_bib_obj(self, data: bytes | BinaryIO, library: str) -> Bib:
        """Create a `bookops_marc.Bib` object from binary data."""
        return Bib(data, library=library)  # type: ignore

    def get_reader(self, data: bytes | BinaryIO, library: str) -> SierraBibReader:
        """Instantiate a `SierraBibReader` to read MARC binary data."""
        return SierraBibReader(data, library=library)

    def identify_vendor(
        self, obj: Bib, vendors: dict[str, models.VendorInfo]
    ) -> models.VendorInfo:
        """Determine the vendor who created a `bookops_marc.Bib` record."""
        for info in vendors.values():
            tags = info.vendor_tags.get("primary", {})
            tag_match = self.compare_mapped_tags(obj=obj, tags=tags)
            if tag_match:
                return info
            alt_tags = info.vendor_tags.get("alternate", {})
            alt_match = self.compare_mapped_tags(obj=obj, tags=alt_tags)
            if alt_match:
                return info
        return vendors["UNKNOWN"]

    def map_bib_data(self, obj: Bib) -> dict[str, Any]:
        """Map a `Bib` object to a dict representing a `DomainBib`.

        Args:
            obj: MARC record represented as a `bookops_marc.Bib` object.

        Returns:
            a dictionary containing a mapping between a `bookops_marc` object
            and a domain object.

        """
        out: dict[str, Any] = {}
        # Adds or removes OCLC prefix from `001` field based on library
        obj.normalize_oclc_control_number()
        for k, v in BIB_MAPPING.items():
            # control field values are read directly from the field
            if isinstance(v, dict):
                field = obj.get(v["tag"])
                out[k] = getattr(field, "data", None)
            # OCLC Numbers have to be converted from a list to a dictionary
            elif v == "oclc_nos":
                property = getattr(obj, v)
                out[k] = list(set(property.values()))
            # most attrs have 1:1 mapping between `Bib` and `DomainBib`
            else:
                out[k] = getattr(obj, v)
        parsed_fields: list[dict[str, Any]] = []
        for field in obj.get_fields():
            if field.is_control_field():
                parsed_fields.append({"tag": field.tag, "value": field.data})
            else:
                parsed_fields.append(
                    {
                        "tag": field.tag,
                        "indicators": (field.indicator1, field.indicator2),
                        "subfields": [
                            {"code": sf.code, "value": sf.value}
                            for sf in field.subfields
                        ],
                    }
                )
        out["parsed_fields"] = parsed_fields
        return out

    def map_order_data(self, obj: Order) -> dict[str, Any]:
        """Map a `bookops_marc.Order` to a dict representing a domain `Order`.

        Args:
            obj: a `bookops_marc.Order` object.

        Returns:
            a dictionary containing a mapping between a `bookops_marc` object
            and a domain object.

        """
        out: dict[str, Any] = {}

        for k, v in ORDER_MAPPING.items():
            # most attrs have 1:1 mapping
            if isinstance(v, str):
                out[k] = getattr(obj, v)
            # nested dict for `bookops_marc.Order` attrs nested in fields
            else:
                field = getattr(obj, k)
                for code, attr in v.items():
                    out[attr] = field.get(code) if field else None
        return out


class MarcTarget(Protocol):
    """A MARC field containing specific values."""

    tag: str
    indicators: tuple[str, str]
    code: str
    value: str


class MarcUpdater(ports.MarcUpdaterPort):
    """Update binary MARC data using `bookops_marc`."""

    def _find_specific_field(self, bib: Bib, target: MarcTarget) -> Field | None:
        """Find a field based on generic domain criteria."""
        for field in bib.get_fields(target.tag):
            subfield = field.get(target.code, "")
            if field.indicators == target.indicators and subfield == target.value:
                return field
        return None

    def create_bib(self, binary_data: bytes, library: str) -> Bib:
        """Create a `bookops_marc.Bib` object from a `bytes` object."""
        return Bib(data=binary_data, library=library)  # type: ignore

    def update_fields(self, bib: Bib, field_updates: list[Any]) -> None:
        """Update a bibliographic record.

        Args:
            bib:
                A MARC record as a `bookops_marc.Bib` object
            field_updates:
                A list of updates to make to the record as `rules.MarcFieldUpdateValues`
                objects

        Returns:
            None. The record's fields are updated in place.

        """
        for update in field_updates:
            if update.delete_fields_by_tag is True:
                bib.remove_fields(update.tag)
            if update.target_field_to_delete is not None:
                to_delete = self._find_specific_field(
                    bib, update.target_field_to_delete
                )
                if to_delete:
                    bib.remove_field(to_delete)
            bib.add_ordered_field(
                Field(
                    tag=update.tag,
                    indicators=Indicators(update.ind1, update.ind2),
                    subfields=[
                        Subfield(code=i["code"], value=i["value"])
                        for i in update.subfields
                    ],
                )
            )

    def update_leader_encoding(self, bib: Bib, leader: str) -> None:
        """Update a bib record's leader[9] value to indicate unicode character encoding.

        Args:
            bib:
                A MARC record as a `bookops_marc.Bib` object
            leader:
                A MARC leader as a string

        Returns:
            None. The record's leader is updated in place.

        """
        bib.leader = leader[:9] + "a" + leader[10:]
