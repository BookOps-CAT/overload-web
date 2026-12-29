"""Vendor rules used to identify, match, and update full-level MARC records.

Each library maps vendor names to a `VendorInfo` object describing:
    - the MARC fields used to identify records from that vendor (`vendor_tags`)
    - the matchpoints used to search Sierra for the vendor's records (`matchpoints`)
    - the MARC fields added to the vendor's records during processing (`bib_fields`)

Every library must include an `UNKNOWN` vendor, used when no other vendor matches.
"""

from __future__ import annotations

from overload_web.domain.pvf.models import VendorInfo


def _command_tag(value: str) -> dict[str, str]:
    """Build a 949 command tag field definition for `VendorInfo.bib_fields`."""
    return {"tag": "949", "ind1": " ", "ind2": " ", "code": "a", "value": value}


NYPL_VENDORS: dict[str, VendorInfo] = {
    "BT SERIES": VendorInfo(
        name="BT SERIES",
        vendor_tags={"primary": {"901": {"code": "a", "value": "BTSERIES"}}},
        matchpoints={
            "primary_matchpoint": "isbn",
            "secondary_matchpoint": "control_number",
        },
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT PARADE": VendorInfo(
        name="BT PARADE",
        vendor_tags={"primary": {"901": {"code": "a", "value": "PARADE"}}},
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT ROMANCE": VendorInfo(
        name="BT ROMANCE",
        vendor_tags={"primary": {"901": {"code": "a", "value": "BTROMAN"}}},
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT URBAN": VendorInfo(
        name="BT URBAN",
        vendor_tags={"primary": {"901": {"code": "a", "value": "BTURBN"}}},
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT ODC": VendorInfo(
        name="BT ODC",
        vendor_tags={"primary": {"901": {"code": "a", "value": "BTODC"}}},
        matchpoints={"primary_matchpoint": "bib_id", "secondary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT LEASED": VendorInfo(
        name="BT LEASED",
        vendor_tags={"primary": {"901": {"code": "a", "value": "LEASED"}}},
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "Midwest DVD": VendorInfo(
        name="Midwest DVD",
        vendor_tags={
            "primary": {
                "901": {"code": "a", "value": "Midwest"},
                "091": {"code": "f", "value": "DVD"},
            }
        },
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "upc",
        },
        bib_fields=[_command_tag("*b2=v;")],
    ),
    "Midwest Blu-ray": VendorInfo(
        name="Midwest Blu-ray",
        vendor_tags={
            "primary": {
                "901": {"code": "a", "value": "Midwest"},
                "091": {"code": "f", "value": "BLURAY"},
            }
        },
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "upc",
        },
        bib_fields=[_command_tag("*b2=b;")],
    ),
    "Midwest CD": VendorInfo(
        name="Midwest CD",
        vendor_tags={
            "primary": {
                "901": {"code": "a", "value": "Midwest"},
                "091": {"code": "f", "value": "CD"},
                "336": {"code": "a", "value": "performed music"},
            }
        },
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "upc",
        },
        bib_fields=[_command_tag("*b2=y;")],
    ),
    "Midwest Audio": VendorInfo(
        name="Midwest Audio",
        vendor_tags={
            "primary": {
                "901": {"code": "a", "value": "Midwest"},
                "091": {"code": "f", "value": "CD"},
                "336": {"code": "a", "value": "spoken word"},
            }
        },
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "upc",
        },
        bib_fields=[_command_tag("*b2=u;")],
    ),
    "AMALIVRE": VendorInfo(
        name="AMALIVRE",
        vendor_tags={"primary": {"901": {"code": "a", "value": "AUXAM"}}},
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
        },
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "INGRAM": VendorInfo(
        name="INGRAM",
        vendor_tags={"primary": {"901": {"code": "a", "value": "INGRAM"}}},
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
        },
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "Sulaiman": VendorInfo(
        name="Sulaiman",
        vendor_tags={"primary": {"037": {"code": "b", "value": "Sulaiman"}}},
        matchpoints={
            "primary_matchpoint": "control_number",
            "secondary_matchpoint": "isbn",
        },
        bib_fields=[
            _command_tag("*b2=a;"),
            {"tag": "901", "ind1": "", "ind2": "", "code": "a", "value": "SULAIMAN"},
        ],
    ),
    "UNKNOWN": VendorInfo(
        name="UNKNOWN",
        vendor_tags={"primary": {}},
        matchpoints={
            "primary_matchpoint": "isbn",
            "secondary_matchpoint": "control_number",
        },
        bib_fields=[],
    ),
}

BPL_VENDORS: dict[str, VendorInfo] = {
    "INGRAM": VendorInfo(
        name="INGRAM",
        vendor_tags={"primary": {"947": {"code": "a", "value": "INGRAM"}}},
        matchpoints={
            "primary_matchpoint": "bib_id",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "control_number",
        },
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT CLS": VendorInfo(
        name="BT CLS",
        vendor_tags={"primary": {"960": {"code": "n", "value": "B&amp;T"}}},
        matchpoints={
            "primary_matchpoint": "bib_id",
            "secondary_matchpoint": "isbn",
            "tertiary_matchpoint": "022",
        },
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT SERIES": VendorInfo(
        name="BT SERIES",
        vendor_tags={
            "primary": {"037": {"code": "b", "value": "B&amp;T SERIES"}},
            "alternate": {"947": {"code": "a", "value": "B&amp;T SERIES"}},
        },
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT ROMANCE": VendorInfo(
        name="BT ROMANCE",
        vendor_tags={
            "primary": {"037": {"code": "b", "value": "B&amp;T ROMANCE"}},
            "alternate": {"947": {"code": "a", "value": "B&amp;T ROMANCE"}},
        },
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT URBAN": VendorInfo(
        name="BT URBAN",
        vendor_tags={
            "primary": {"037": {"code": "b", "value": "B&amp;T URBAN"}},
            "alternate": {"947": {"code": "a", "value": "B&amp;T URBAN"}},
        },
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT LEASE": VendorInfo(
        name="BT LEASE",
        vendor_tags={
            "primary": {"037": {"code": "b", "value": "B&amp;T LEASE"}},
            "alternate": {"947": {"code": "a", "value": "B&amp;T LEASE"}},
        },
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "BT PBP": VendorInfo(
        name="BT PBP",
        vendor_tags={
            "primary": {"037": {"code": "b", "value": "B&amp;T PBP"}},
            "alternate": {"947": {"code": "a", "value": "B&amp;T PBP"}},
        },
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=a;")],
    ),
    "Midwest DVD": VendorInfo(
        name="Midwest DVD",
        vendor_tags={
            "primary": {
                "037": {"code": "b", "value": "Midwest"},
                "099": {"code": "a", "value": "DVD"},
            }
        },
        matchpoints={"primary_matchpoint": "bib_id", "secondary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=h;")],
    ),
    "Midwest Audio": VendorInfo(
        name="Midwest Audio",
        vendor_tags={
            "primary": {
                "037": {"code": "b", "value": "Midwest"},
                "099": {"code": "a", "value": "AUDIO"},
            }
        },
        matchpoints={"primary_matchpoint": "bib_id", "secondary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=i;")],
    ),
    "Midwest CD": VendorInfo(
        name="Midwest CD",
        vendor_tags={
            "primary": {
                "037": {"code": "b", "value": "Midwest"},
                "099": {"code": "a", "value": "CD"},
            }
        },
        matchpoints={"primary_matchpoint": "bib_id", "secondary_matchpoint": "isbn"},
        bib_fields=[_command_tag("*b2=j;")],
    ),
    "UNKNOWN": VendorInfo(
        name="UNKNOWN",
        vendor_tags={"primary": {}},
        matchpoints={"primary_matchpoint": "isbn"},
        bib_fields=[],
    ),
}

VENDORS: dict[str, dict[str, VendorInfo]] = {"nypl": NYPL_VENDORS, "bpl": BPL_VENDORS}
