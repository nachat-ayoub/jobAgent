"""Versioned local profile interchange. JSON data is never executed or fetched."""
import json

from pydantic import ValidationError

from app.profile.schema import CATALOG, Fact

JSON_LIMIT = 2 * 1024 * 1024
MAX_FACTS = 500


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def valid_text(value: str) -> bool:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return all(ord(c) >= 32 or c in "\n\r\t" for c in value)


def parse_profile_json(content: bytes, source: str) -> list[dict]:
    if len(content) > JSON_LIMIT:
        raise ValueError("Maximum JSON size is 2 MiB")
    try:
        document = json.loads(content.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("Choose a valid UTF-8 JSON file with unique object keys") from None
    if not isinstance(document, dict) or set(document) != {"version", "facts"}:
        raise ValueError("Expected a JSON object with version and facts")
    if type(document["version"]) is not int or document["version"] != 1:
        raise ValueError("Unsupported profile version. Use version 1")
    facts = document["facts"]
    if not isinstance(facts, list) or not 1 <= len(facts) <= MAX_FACTS:
        raise ValueError("Include between 1 and 500 facts")
    rows = []
    for index, raw in enumerate(facts, 1):
        if not isinstance(raw, dict) or set(raw) != {"section", "value", "fields"}:
            raise ValueError(f"Fact {index}: expected section, value and fields")
        try:
            fact = Fact.model_validate(raw, strict=True)
        except ValidationError:
            # Do not echo private values or unknown keys in API errors.
            raise ValueError(f"Fact {index}: invalid section, value or field. Check the JSON schema") from None
        if not all(valid_text(value) for value in (fact.value, *fact.fields.values())):
            raise ValueError(f"Fact {index}: invalid text characters")
        rows.append({**fact.model_dump(), "source": source})
    return rows


def profile_json_schema() -> dict:
    """Use the same catalog as server validation; no personal data in this schema."""
    text = {"type": "string", "minLength": 1, "maxLength": 6000}
    items = []
    for key, spec in CATALOG.items():
        fields = {
            "type": "object",
            "properties": {name: {**text, "title": title} for name, title in spec["fields"].items()},
            "additionalProperties": False,
        }
        if key == "answer":
            fields["required"] = ["answer"]
        items.append({
            "type": "object",
            "title": spec["label"],
            "properties": {"section": {"const": key},
                           "value": {**text, **({"format": "email"} if key == "email" else {})},
                           "fields": fields},
            "required": ["section", "value", "fields"],
            "additionalProperties": False,
        })
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "JobAgent profile import version 1",
        "type": "object",
        "properties": {"version": {"type": "integer", "const": 1},
                       "facts": {"type": "array", "minItems": 1, "maxItems": MAX_FACTS,
                                 "items": {"oneOf": items}}},
        "required": ["version", "facts"],
        "additionalProperties": False,
    }
