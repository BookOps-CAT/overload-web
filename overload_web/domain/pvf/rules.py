"""Library-specific rules used when updating records in the pvf workflow.

Constants:

`BIB_ID_TAGS`
    The MARC tag in which each library stores Sierra bib IDs.
`DEFAULT_LOCATIONS`
    The default location code for each library and collection.
`ORDER_FIELD_MAPPING`
    The MARC tags and subfield codes that `Order` attributes are written to.
"""

from __future__ import annotations

BIB_ID_TAGS: dict[str, str] = {"nypl": "945", "bpl": "907"}

DEFAULT_LOCATIONS: dict[str, dict[str, str]] = {
    "nypl": {"BL": "zzzzz", "RL": "xxx"},
    "bpl": {},
}

ORDER_FIELD_MAPPING: dict[str, dict[str, str]] = {
    "960": {
        "c": "order_code_1",
        "d": "order_code_2",
        "e": "order_code_3",
        "f": "order_code_4",
        "g": "format",
        "i": "order_type",
        "k": "project_code",
        "m": "status",
        "o": "copies",
        "q": "create_date",
        "s": "price",
        "t": "locations",
        "u": "fund",
        "v": "vendor_code",
        "w": "lang",
        "x": "country",
        "z": "order_id",
    },
    "961": {
        "d": "internal_note",
        "f": "selector_note",
        "h": "vendor_notes",
        "i": "vendor_title_no",
        "m": "blanket_po",
    },
}
