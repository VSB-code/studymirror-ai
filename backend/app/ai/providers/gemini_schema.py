"""Build the Gemini-facing form of a Pydantic response schema.

The original Pydantic model remains the source of truth for validation. This
module only simplifies the generation grammar sent to Gemini, so constraints
that the API cannot enforce (or that inflate its decoder state) are still
checked locally after generation.
"""

from typing import Any

from pydantic import BaseModel


_UNENFORCED_VALIDATION_KEYS = {
    "exclusiveMinimum",
    "exclusiveMaximum",
    "exclusive_minimum",
    "exclusive_maximum",
    "pattern",
    "multipleOf",
    "multiple_of",
    "uniqueItems",
    "unique_items",
    "contains",
    "minContains",
    "maxContains",
    "min_contains",
    "max_contains",
    "minLength",
    "maxLength",
    "min_length",
    "max_length",
    "minProperties",
    "maxProperties",
    "min_properties",
    "max_properties",
    "default",
    "const",
    "not",
    "if",
    "then",
    "else",
    "dependentSchemas",
    "dependentRequired",
    "propertyNames",
    "unevaluatedItems",
    "unevaluatedProperties",
}
_SUPPORTED_FORMATS = {"date", "date-time", "time"}


class GeminiSchemaCompatibilityError(ValueError):
    """A Pydantic schema contains a construct that cannot be normalized safely."""


def gemini_response_schema(schema_model: type[BaseModel]) -> dict[str, Any]:
    """Return a Gemini-compatible schema while retaining Pydantic validation.

    Gemini supports ``minItems`` and ``maxItems``; they are preserved because
    exact quiz counts and four-option questions are part of the output shape.
    Validation-only keywords the constrained decoder ignores are omitted from
    this wire form, while the original Pydantic model remains the strict
    validator after generation.
    """
    return normalize_gemini_schema(schema_model.model_json_schema())


def normalize_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Remove only unsupported/nonessential constraints from a JSON schema.

    Structural keywords, field names, types, required fields, enums, refs,
    ``anyOf``/``oneOf``, ``additionalProperties``, and supported array bounds
    are preserved. Gemini does not enforce several validation-only keywords,
    so Pydantic enforces those on the response instead.
    """
    normalized = _normalize_node(schema)
    if not isinstance(normalized, dict):
        raise GeminiSchemaCompatibilityError("Gemini response schema root must be an object")
    return normalized


def _normalize_node(value: Any) -> Any:
    if isinstance(value, list):
        return [_normalize_node(item) for item in value]
    if not isinstance(value, dict):
        return value

    properties: dict[str, Any] = {}
    for key, item in value.items():
        if key in _UNENFORCED_VALIDATION_KEYS:
            continue
        if key == "format" and item not in _SUPPORTED_FORMATS:
            continue
        if key == "allOf":
            branches = [_normalize_node(branch) for branch in item]
            properties = _merge_all_of(properties, branches)
            continue
        properties[key] = _normalize_node(item)

    if "const" in value:
        constant = value["const"]
        if "enum" in properties and properties["enum"] != [constant]:
            raise GeminiSchemaCompatibilityError("Conflicting const and enum values")
        properties["enum"] = [constant]
    if "$ref" in properties and any(not key.startswith("$") for key in properties if key != "$ref"):
        raise GeminiSchemaCompatibilityError("Gemini does not support non-reference siblings next to $ref")
    if "type" in properties and ("anyOf" in properties or "oneOf" in properties):
        raise GeminiSchemaCompatibilityError(
            "Gemini does not enforce anyOf/oneOf when a sibling type is present"
        )
    return properties


def _merge_all_of(
    parent: dict[str, Any], branches: list[Any]
) -> dict[str, Any]:
    """Flatten compatible ``allOf`` intersections or fail instead of losing data."""
    merged = dict(parent)
    for branch in branches:
        if not isinstance(branch, dict):
            raise GeminiSchemaCompatibilityError("Cannot safely flatten a non-schema allOf branch")
        branch_type = branch.get("type")
        parent_type = merged.get("type")
        if branch_type is not None and parent_type is not None and branch_type != parent_type:
            raise GeminiSchemaCompatibilityError("Conflicting allOf types")
        if branch_type is not None:
            merged["type"] = branch_type

        branch_properties = branch.get("properties", {})
        is_object_schema = (
            merged.get("type") == "object"
            or bool(branch_properties)
            or bool(branch.get("required"))
            or "properties" in merged
        )
        if is_object_schema:
            if merged.get("type") not in (None, "object"):
                raise GeminiSchemaCompatibilityError("Cannot merge object allOf fields into a scalar schema")
            merged["type"] = "object"
            parent_properties = merged.setdefault("properties", {})
            if not isinstance(branch_properties, dict) or not isinstance(parent_properties, dict):
                raise GeminiSchemaCompatibilityError("Cannot safely merge allOf properties")
            for name, field_schema in branch_properties.items():
                if name in parent_properties and parent_properties[name] != field_schema:
                    raise GeminiSchemaCompatibilityError(
                        f"Conflicting allOf definitions for property {name!r}"
                    )
                parent_properties[name] = field_schema

        required = list(dict.fromkeys([*(merged.get("required") or []), *(branch.get("required") or [])]))
        if required:
            merged["required"] = required

        if branch.get("additionalProperties") is False:
            merged["additionalProperties"] = False
        elif "additionalProperties" in branch:
            existing = merged.get("additionalProperties")
            if existing is not None and existing != branch["additionalProperties"]:
                raise GeminiSchemaCompatibilityError(
                    "Conflicting allOf additionalProperties definitions"
                )
            merged["additionalProperties"] = branch["additionalProperties"]

        for key, item in branch.items():
            if key in {"type", "properties", "required", "additionalProperties"}:
                continue
            if key == "minimum":
                merged[key] = max(merged[key], item) if key in merged else item
                continue
            if key == "maximum":
                merged[key] = min(merged[key], item) if key in merged else item
                continue
            if key == "enum":
                merged[key] = [candidate for candidate in (merged.get(key) or item) if candidate in item]
                if not merged[key]:
                    raise GeminiSchemaCompatibilityError("Conflicting allOf enum values")
                continue
            if key in merged and merged[key] != item:
                if key in {"title", "description"}:
                    continue
                raise GeminiSchemaCompatibilityError(f"Conflicting allOf keyword {key!r}")
            merged[key] = item
    return merged
