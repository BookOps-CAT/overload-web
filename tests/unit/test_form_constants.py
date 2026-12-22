"""Test db interactions via unit of work within infrastructure layer."""

import json
import pathlib

import pytest

from overload_web.infrastructure import form_constants


class TestFormConstantsCatalog:
    def test_form_constants_catalog(self):
        catalog = form_constants.load_form_catalog(
            pathlib.Path("overload_web/data/form_constants.json")
        )
        assert isinstance(catalog.var_fields["blanket_po"], form_constants.InputField)
        assert isinstance(
            catalog.fixed_fields["acquisition_type"], form_constants.SelectField
        )
        assert isinstance(catalog.fixed_fields["acquisition_type"].options, dict)
        assert sorted(catalog.var_fields.keys()) == sorted(
            [
                "blanket_po",
                "identity",
                "internal_note",
                "selector_note",
                "vendor_notes",
                "vendor_title_no",
            ]
        )
        assert sorted(catalog.as_template_context().keys()) == sorted(
            [
                "context_fields",
                "fixed_fields",
                "matchpoints",
                "material_form",
                "var_fields",
                "vendors",
                "wc2sierra_fields",
            ]
        )

    def test_form_constants_catalog_no_file(self):
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(pathlib.Path("foo.json"))
        assert (
            str(exc.value)
            == "Failed to read form catalog from foo.json: [Errno 2] No such file or directory: 'foo.json'"
        )

    def test_form_constants_catalog_invalid_json(self, tmp_path):
        file = tmp_path / "foo.json"
        file.write_bytes(b'["field_1", "field_2"]')
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(file)
        assert (
            str(exc.value)
            == f"Invalid form catalog schema in {file}: 1 validation error for FormConstantsCatalog\n  Input should be an object [type=model_type, input_value=['field_1', 'field_2'], input_type=list]\n    For further information visit https://errors.pydantic.dev/2.14/v/model_type"
        )

    def test_form_constants_catalog_invalid_data(self, tmp_path):
        invalid_data = {
            "context_fields": {"record_type": {"label": "Department"}},
            "fixed_fields": [],
            "matchpoints": {},
            "material_form": {"label": "Material Form", "fields": {}},
            "var_fields": [],
            "vendors": [],
            "wc2sierra_fields": [],
        }

        file = tmp_path / "foo.json"
        file.write_bytes(json.dumps(invalid_data).encode("utf-8"))
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(file)
        assert str(exc.value).startswith(
            f"Invalid form catalog schema in {file}: 7 validation errors for FormConstantsCatalog"
        )

    def test_form_constants_catalog_missing_context_fields(self, tmp_path):
        with open("overload_web/data/form_constants.json", "rb") as fh:
            data = json.load(fh)
        data["context_fields"] = {
            "record_type": {
                "label": "Department",
                "options": {
                    "acq": "Acquisitions",
                    "cat": "Cataloging",
                    "sel": "Selection",
                },
            }
        }
        file = tmp_path / "foo.json"
        file.write_bytes(json.dumps(data).encode("utf-8"))
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(file)
        assert (
            str(exc.value)
            == f"Invalid form catalog schema in {file}: 1 validation error for FormConstantsCatalog\ncontext_fields\n  Dictionary should have at least 3 items after validation, not 1 [type=too_short, input_value={{'record_type': {{'label':...', 'sel': 'Selection'}}}}}}, input_type=dict]\n    For further information visit https://errors.pydantic.dev/2.14/v/too_short"
        )

    def test_form_constants_catalog_no_vendors(self, tmp_path):
        with open("overload_web/data/form_constants.json", "rb") as fh:
            data = json.load(fh)
        data["vendors"] = {}
        file = tmp_path / "foo.json"
        file.write_bytes(json.dumps(data).encode("utf-8"))
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(file)
        assert (
            str(exc.value)
            == f"Invalid form catalog schema in {file}: 1 validation error for FormConstantsCatalog\nvendors\n  Dictionary should have at least 1 item after validation, not 0 [type=too_short, input_value={{}}, input_type=dict]\n    For further information visit https://errors.pydantic.dev/2.14/v/too_short"
        )

    def test_form_constants_catalog_too_many_matchpoints(self, tmp_path):
        with open("overload_web/data/form_constants.json", "rb") as fh:
            data = json.load(fh)
        data["matchpoints"] = {
            "1": {
                "label": "Primary Matchpoint",
                "options": {
                    "isbn": "020",
                    "bib_id": "Sierra ID",
                    "upc": "024",
                    "control_number": "001",
                },
            },
            "2": {
                "label": "Primary Matchpoint",
                "options": {
                    "isbn": "020",
                    "bib_id": "Sierra ID",
                    "upc": "024",
                    "control_number": "001",
                },
            },
            "3": {
                "label": "Primary Matchpoint",
                "options": {
                    "isbn": "020",
                    "bib_id": "Sierra ID",
                    "upc": "024",
                    "control_number": "001",
                },
            },
            "4": {
                "label": "Primary Matchpoint",
                "options": {
                    "isbn": "020",
                    "bib_id": "Sierra ID",
                    "upc": "024",
                    "control_number": "001",
                },
            },
        }
        file = tmp_path / "foo.json"
        file.write_bytes(json.dumps(data).encode("utf-8"))
        with pytest.raises(form_constants.FormCatalogLoadError) as exc:
            form_constants.load_form_catalog(file)
        assert (
            str(exc.value)
            == f"Invalid form catalog schema in {file}: 1 validation error for FormConstantsCatalog\nmatchpoints\n  Dictionary should have at most 3 items after validation, not more [type=too_long, input_value={{'1': {{'label': 'Primary ...ontrol_number': '001'}}}}}}, input_type=dict]\n    For further information visit https://errors.pydantic.dev/2.14/v/too_long"
        )
