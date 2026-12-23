"""Schema definition and loader for form contants (read from form_constants.json."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class _FormModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InputField(_FormModel):
    """Input field definition (e.g., MARC variable fields)."""

    label: str


class SelectField(_FormModel):
    """Dropdown field definition with a human label and code -> display map."""

    label: str
    options: dict[str, str] = Field(default_factory=dict)


class FormConstantsCatalog(_FormModel):
    """Validated form option catalog loaded from data/form_constants.json."""

    library_field: SelectField
    collection_field: SelectField
    record_type_field: SelectField
    fixed_fields: dict[str, SelectField]
    matchpoints: dict[str, SelectField] = Field(min_length=3, max_length=3)
    material_form: SelectField
    var_fields: dict[str, InputField]
    vendors: dict[str, str] = Field(min_length=1)
    wc2sierra_fields: dict[str, SelectField]

    def as_template_context(self) -> dict[str, object]:
        """Return a plain dict matching the legacy template variable names."""
        return {
            "library_field": self.library_field,
            "collection_field": self.collection_field,
            "record_type_field": self.record_type_field,
            "fixed_fields": self.fixed_fields,
            "matchpoints": self.matchpoints,
            "material_form": self.material_form,
            "var_fields": self.var_fields,
            "vendors": self.vendors,
            "wc2sierra_fields": self.wc2sierra_fields,
        }


class FormCatalogLoadError(RuntimeError):
    """Raised when the form constants JSON cannot be read or validated."""


def load_form_catalog(path: Path) -> FormConstantsCatalog:
    """Load and validate form constants from disk without module side effects."""
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FormCatalogLoadError(
            f"Failed to read form catalog from {path}: {exc}"
        ) from exc
    try:
        return FormConstantsCatalog.model_validate_json(raw_text)
    except ValidationError as exc:
        raise FormCatalogLoadError(
            f"Invalid form catalog schema in {path}: {exc}"
        ) from exc
