"""JMESPath engine — powered by the ``jmespath`` library."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Any, Callable, List

import jmespath

from chadselect._functions import parse_and_apply, split_functions
from chadselect.engine import DocumentCache, parse_document

logger = logging.getLogger(__name__)


_Accessor = Callable[[Any], Any]
_encode = json.JSONEncoder(separators=(",", ":")).encode


@lru_cache(maxsize=128)
def _compile(expr: str) -> _Accessor:
    """Use the library parser, specializing only known, side-effect-free nodes."""
    compiled = jmespath.compile(expr)
    try:
        return _accessor(compiled.parsed)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        # The tree representation can vary with jmespath versions.
        return compiled.search


def _accessor(node: dict) -> _Accessor:
    """Resolve node dispatch once instead of for every element of each array."""
    kind = node["type"]
    if kind == "identity":
        return lambda data: data
    if kind == "field":
        key = node["value"]
        return lambda data: data.get(key) if isinstance(data, dict) else None
    if kind == "index":
        index = node["value"]

        def lookup(data):
            if isinstance(data, list) and -len(data) <= index < len(data):
                return data[index]
            return None

        return lookup

    if kind in ("subexpression", "index_expression"):
        steps = tuple(_accessor(child) for child in node["children"])

        def path(data):
            for step in steps:
                data = step(data)
            return data

        return path

    if kind == "flatten":
        (source,) = node["children"]
        base = _accessor(source)

        def flatten(data):
            items = base(data)
            if not isinstance(items, list):
                return None
            out = []
            for item in items:
                if isinstance(item, list):
                    out.extend(item)
                else:
                    out.append(item)
            return out

        return flatten

    if kind in ("projection", "filter_projection"):
        source, target, *conditions = node["children"]
        base, select = _accessor(source), _accessor(target)
        if kind == "filter_projection":
            (condition,) = conditions
            predicate = _accessor(condition)

            def matches(item):
                value = predicate(item)
                # JMESPath considers numeric zero true, unlike Python.
                return bool(value) or (value is not False and value == 0)
        elif conditions:
            raise ValueError("Unexpected projection children")
        else:
            matches = None

        def project(data):
            items = base(data)
            if not isinstance(items, list):
                return None
            return [
                value
                for item in items
                if (matches is None or matches(item))
                and (value := select(item)) is not None
            ]

        return project

    raise ValueError("Unsupported node")


def process(
    jmespath_with_functions: str,
    raw_json: str,
    cache: DocumentCache | None = None,
    *,
    limit: int | None = None,
) -> List[str]:
    """Run a JMESPath expression against JSON content.

    Returns all result values stringified. Supports ``>>`` function piping.
    """
    expr, func_chain = split_functions(jmespath_with_functions)

    try:
        data = parse_document(raw_json, json.loads, cache)
    except json.JSONDecodeError as e:
        logger.warning("Invalid JSON content: %s", e)
        return []

    try:
        result = _compile(expr)(data)
    except Exception as e:
        logger.warning("JMESPath failed for '%s': %s", expr, e)
        return []

    # Stringifying large nested objects can cost more than the search.
    # A transformation may need later values, even for index zero.
    results = _to_string_list(result, None if func_chain else limit)

    if func_chain.strip():
        results = parse_and_apply(results, func_chain)

    return results


def _to_string_list(value, limit: int | None = None) -> List[str]:
    """Convert a JMESPath result into a flat list of strings."""
    if value is None:
        return []
    if isinstance(value, list):
        out: List[str] = []
        for item in value:
            s = _stringify(item)
            if s:
                out.append(s)
                if len(out) == limit:
                    break
        return out
    s = _stringify(value)
    return [s] if s else []


def _stringify(value) -> str:
    """Convert a single value to string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return _encode(value)
    return str(value)
