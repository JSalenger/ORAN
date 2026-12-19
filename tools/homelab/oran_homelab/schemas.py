"""Versioned JSON schemas for every diagnostic output, and a small validator (standard library only).

Each output carries `kind` and `schema_version`. A breaking change to an output bumps its schema_version and adds
a new `<kind>-<version>.schema.json`; old files stay so archived reports can still be validated.
The validator understands the subset of JSON Schema the shipped schemas use (type, required, properties, items,
enum, const, minimum); it ignores everything else, so use a full validator such as `jsonschema` for strict checking.
"""

import json
import os

SCHEMA_VERSION = 1
KINDS = ("doctor", "trace", "soak", "spec_coverage", "spec_coverage_diff", "report")
SCHEMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schemas")

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def schema_path(kind: str, version: int = SCHEMA_VERSION) -> str:
    return os.path.join(SCHEMA_DIR, f"{kind}-{version}.schema.json")


def load_schema(kind: str, version: int = SCHEMA_VERSION) -> dict:
    if kind not in KINDS:
        raise KeyError(f"unknown kind {kind!r}; expected one of {', '.join(KINDS)}")
    with open(schema_path(kind, version), encoding="utf-8") as f:
        return json.load(f)


def _type_ok(value, t: str) -> bool:
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, _TYPES[t]) and not (t != "boolean" and isinstance(value, bool))


def check(value, schema: dict, path: str = "$") -> list[str]:
    errs: list[str] = []
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_type_ok(value, x) for x in types):
            return [f"{path}: expected {'/'.join(types)}, got {type(value).__name__}"]
    if "const" in schema and value != schema["const"]:
        errs.append(f"{path}: must be {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} is not one of {schema['enum']}")
    if "minimum" in schema and isinstance(value, (int, float)) and not isinstance(value, bool) and value < schema["minimum"]:
        errs.append(f"{path}: {value} is below the minimum {schema['minimum']}")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errs.append(f"{path}: missing required key {k!r}")
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errs += check(value[k], sub, f"{path}.{k}")
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict):
            for k, v in value.items():
                if k not in schema.get("properties", {}):
                    errs += check(v, extra, f"{path}.{k}")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, v in enumerate(value):
            errs += check(v, schema["items"], f"{path}[{i}]")
    return errs


def validate(doc) -> list[str]:
    """Validates a diagnostic output against the schema named by its own `kind` and `schema_version`."""
    if not isinstance(doc, dict):
        return ["$: expected a JSON object"]
    kind, ver = doc.get("kind"), doc.get("schema_version")
    if kind not in KINDS:
        return [f"$: unknown or missing kind {kind!r}"]
    if not isinstance(ver, int) or isinstance(ver, bool):
        return [f"$: missing integer schema_version for kind {kind!r}"]
    try:
        schema = load_schema(kind, ver)
    except OSError:
        return [f"$: no schema for {kind} version {ver}"]
    return check(doc, schema)
