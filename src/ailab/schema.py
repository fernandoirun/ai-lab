"""A small JSON Schema checker and a tolerant JSON reader.

The model proposes; this is the part of the program that checks. It covers the
subset of JSON Schema that structured outputs use across providers, so the same
schema can be sent to the model and enforced here. No dependencies.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

_TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float), "null": type(None),
}
# Keywords some providers reject inside a structured-output schema. We remove them
# from what is sent and keep enforcing them here.
_LOCAL_ONLY = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
               "minLength", "maxLength", "pattern", "minItems", "maxItems", "uniqueItems")


def _is_type(value: Any, name: str) -> bool:
    if name in ("integer", "number") and isinstance(value, bool):
        return False
    if isinstance(value, float) and name in ("integer", "number"):
        if not math.isfinite(value):      # NaN compares false with everything, so it would pass any range
            return False
        return name == "number" or value.is_integer()
    return isinstance(value, _TYPES.get(name, object))


def _resolve(schema: dict, root: dict) -> dict:
    ref = schema.get("$ref")
    if not ref:
        return schema
    if not ref.startswith("#/"):
        raise ValueError(f"only local $ref is supported, got {ref!r}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def validate(value: Any, schema: dict, *, _root: dict | None = None, _path: str = "$") -> list[str]:
    """Return the list of problems; an empty list means the value fits the schema."""
    root = _root or schema
    schema = _resolve(schema, root)
    errors: list[str] = []

    def sub(v: Any, s: dict, path: str) -> list[str]:
        return validate(v, s, _root=root, _path=path)

    if "const" in schema and value != schema["const"]:
        return [f"{_path}: must be {schema['const']!r}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{_path}: {value!r} is not one of {schema['enum']!r}"]
    if "anyOf" in schema or "oneOf" in schema:
        options = schema.get("anyOf") or schema.get("oneOf")
        if not any(not sub(value, option, _path) for option in options):
            errors.append(f"{_path}: matches none of the allowed shapes")
    for part in schema.get("allOf", []):
        errors += sub(value, part, _path)

    kind = schema.get("type")
    if kind is not None:
        kinds = kind if isinstance(kind, list) else [kind]
        if not any(_is_type(value, k) for k in kinds):
            return errors + [f"{_path}: expected {' or '.join(kinds)}, got {type(value).__name__}"]

    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{_path}.{key}: missing")
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                errors += sub(item, props[key], f"{_path}.{key}")
            elif extra is False:
                errors.append(f"{_path}.{key}: not allowed")
            elif isinstance(extra, dict):
                errors += sub(item, extra, f"{_path}.{key}")
    elif isinstance(value, list):
        if "items" in schema:
            for i, item in enumerate(value):
                errors += sub(item, schema["items"], f"{_path}[{i}]")
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{_path}: needs at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{_path}: allows at most {schema['maxItems']} items")
        if schema.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            errors.append(f"{_path}: items must be unique")
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{_path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{_path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{_path}: does not match {schema['pattern']!r}")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{_path}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{_path}: above {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{_path}: must be above {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(f"{_path}: must be below {schema['exclusiveMaximum']}")
    return errors


def for_wire(schema: dict) -> dict:
    """The schema as it is sent to a provider: every object closed, and the
    constraints providers reject removed (they stay enforced by `validate`)."""
    if not isinstance(schema, dict):
        return schema
    out: dict = {}
    for key, value in schema.items():
        if key in _LOCAL_ONLY:
            continue
        if key in ("properties", "$defs", "definitions"):
            out[key] = {name: for_wire(sub) for name, sub in value.items()}
        elif key in ("items", "additionalProperties") and isinstance(value, dict):
            out[key] = for_wire(value)
        elif key in ("anyOf", "oneOf", "allOf"):
            out[key] = [for_wire(sub) for sub in value]
        else:
            out[key] = value
    if out.get("type") == "object" or "properties" in out:
        out["additionalProperties"] = False
    return out


def all_required(schema: dict) -> bool:
    """True when every object lists all of its properties as required (OpenAI's
    strict mode asks for that)."""
    if not isinstance(schema, dict):
        return True
    props = schema.get("properties", {})
    if props and set(schema.get("required", [])) != set(props):
        return False
    children = [*props.values(), *schema.get("$defs", {}).values(),
                *schema.get("anyOf", []), *schema.get("oneOf", []), *schema.get("allOf", [])]
    if isinstance(schema.get("items"), dict):
        children.append(schema["items"])
    return all(all_required(child) for child in children)


def read_json(text: str) -> Any:
    """Read the JSON a model wrote, even with a code fence, prose around it, a
    trailing comma or a cut-off ending. Raises ValueError when there is none."""
    text = (text or "").strip()
    if not text:
        raise ValueError("empty reply, no JSON to read")
    try:
        return _loads(text)
    except ValueError:
        pass
    fenced = re.search(r"```(?:json|JSON)?\s*\n(.*?)```", text, re.S)
    if fenced:
        found = _first_reading(fenced.group(1))
        if found:
            return found[1]
    # Prose may hold both a stray `[1]` and the real object: take the longest value.
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    readings = [r for r in (_first_reading(text[i:]) for i in starts) if r]
    if readings:
        return max(readings, key=lambda reading: reading[0])[1]
    raise ValueError("no valid JSON found in the reply")


def _loads(text: str) -> Any:
    try:
        return json.loads(text)
    except RecursionError as e:        # thousands of nested brackets
        raise ValueError("the JSON is nested too deeply to read") from e


def _first_reading(candidate: str) -> tuple[int, Any] | None:
    """(length read, value) for the first way `candidate` parses, else None."""
    for attempt in (candidate, _balanced(candidate), _repair(candidate)):
        if attempt is None:
            continue
        try:
            return len(attempt), _loads(attempt)
        except ValueError:
            continue
    return None


def _balanced(text: str) -> str | None:
    """The first complete JSON value at the start of `text`, dropping what follows."""
    depth, in_string, escaped = 0, False, False
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return text[: i + 1]
    return None


def _repair(text: str) -> str:
    """Close what a cut-off reply left open and drop trailing commas."""
    stack: list[str] = []
    in_string, escaped = False, False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack:
            stack.pop()
    fixed = text + ('"' if in_string else "")
    fixed = re.sub(r",\s*$", "", fixed.rstrip())
    fixed += "".join(reversed(stack))
    return re.sub(r",(\s*[}\]])", r"\1", fixed)


def sample(schema: dict, *, _root: dict | None = None) -> Any:
    """A minimal value that fits the schema. The offline model uses it."""
    root = _root or schema
    schema = _resolve(schema, root)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    for key in ("anyOf", "oneOf"):
        if key in schema:
            return sample(schema[key][0], _root=root)
    kind = schema.get("type")
    kind = kind[0] if isinstance(kind, list) else kind
    if kind == "object" or "properties" in schema:
        props = schema.get("properties", {})
        wanted = schema.get("required", list(props))
        return {k: sample(props[k], _root=root) for k in props if k in wanted}
    if kind == "array":
        count = schema.get("minItems", 1)
        return [sample(schema.get("items", {}), _root=root) for _ in range(count)]
    if kind == "string":
        return "x" * max(1, schema.get("minLength", 1))
    if kind in ("integer", "number"):
        return schema.get("minimum", 0)
    if kind == "boolean":
        return False
    return None
