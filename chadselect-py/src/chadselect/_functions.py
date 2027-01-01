"""
Post-processing text functions — shared by all engines.

Functions are chained using the ``>>`` delimiter after a selector expression::

    css:.price >> normalize-space() >> uppercase()
    xpath://div/text() >> substring-after('VIN: ') >> substring(0, 3)

Mirrors the Rust crate's ``functions.rs`` exactly.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import List, Tuple

from chadselect._query import FUNCTION_PIPE


def supported_text_functions() -> List[str]:
    """Return the list of all supported text function signatures."""
    return [
        "normalize-space()",
        "trim()",
        "uppercase()",
        "lowercase()",
        "substring(start, length)",
        "substring-after('delimiter')",
        "substring-before('delimiter')",
        "replace('find', 'replace')",
        "get-attr('attribute')",
        "join('separator')",
        "translate('from', 'to')",
        "regex-extract('pattern')",
        "regex-replace('pattern', 'replacement')",
        "substring-after-last('delimiter')",
        "substring-before-last('delimiter')",
    ]


@lru_cache(maxsize=256)
def split_functions(input_str: str) -> Tuple[str, str]:
    """Split ``expression >> func1() >> func2()`` into ``(expression, func_chain_str)``.

    Returns ``(expression, "")`` if no ``>>`` pipe is present.
    """
    pos = input_str.find(FUNCTION_PIPE)
    if pos == -1:
        return input_str.strip(), ""
    return input_str[:pos].strip(), input_str[pos + len(FUNCTION_PIPE):]


def parse_and_apply(results: List[str], func_chain_str: str) -> List[str]:
    """Parse a function chain string and apply it to results."""
    if not func_chain_str.strip():
        return results

    for name, args in _parse_chain(func_chain_str):
        results = _apply_one(results, name, args)
        # Filter empty results after each step (matches Rust behavior)
        results = list(filter(None, results))
    return results


@lru_cache(maxsize=256)
def _parse_chain(chain: str) -> Tuple[Tuple[str, str], ...]:
    parts = (part.strip() for part in chain.split(FUNCTION_PIPE))
    return tuple(_parse_function(part) for part in parts if part)


@lru_cache(maxsize=256)
def can_limit(chain: str) -> bool:
    """Only pointwise functions can run on an incomplete set of matches."""
    return all(name not in ("join", "concat") for name, _ in _parse_chain(chain))


def _parse_function(func_str: str) -> Tuple[str, str]:
    paren = func_str.find("(")
    if paren == -1:
        # Shorthand without parens — e.g. "trim"
        name = func_str.strip()
        args_str = ""
    else:
        name = func_str[:paren].strip()
        end = func_str.rfind(")")
        args_str = func_str[paren + 1: end if end != -1 else len(func_str)]

    return name, args_str


def _apply_one(results: List[str], name: str, args_str: str) -> List[str]:
    """Apply a single function to all results."""
    if name == "normalize-space":
        return [" ".join(s.split()) for s in results]

    if name == "trim":
        return [s.strip() for s in results]

    if name == "uppercase":
        return [s.upper() for s in results]

    if name == "lowercase":
        return [s.lower() for s in results]

    if name == "substring":
        args = [a.strip() for a in args_str.split(",")]
        if len(args) >= 2:
            try:
                start, length = int(args[0]), int(args[1])
                return [s[start: start + length] for s in results]
            except ValueError:
                return results
        return results

    if name == "substring-after":
        delim = args_str.strip().strip("\"'")
        out = []
        for s in results:
            idx = s.find(delim)
            out.append(s[idx + len(delim):] if idx != -1 else "")
        return out

    if name == "substring-before":
        delim = args_str.strip().strip("\"'")
        out = []
        for s in results:
            idx = s.find(delim)
            out.append(s[:idx] if idx != -1 else s)
        return out

    if name == "replace":
        args = _parse_two_string_args(args_str)
        if args:
            find, repl = args
            return [s.replace(find, repl) for s in results]
        return results

    if name == "get-attr":
        # Handled specially by the CSS engine — pass through here
        # (the attr name is extracted at the engine level)
        return results

    if name in ("join", "concat"):
        # Fold the whole result list into one separator-joined string.
        sep = args_str.strip().strip("\"'")
        joined = sep.join(results)
        return [joined] if joined else []

    if name == "translate":
        # XPath translate(from, to): per-char map; chars in `from` with no
        # counterpart in `to` are deleted. First occurrence in `from` wins.
        args = _parse_two_string_args(args_str)
        if args:
            frm, to = args
            table: dict = {}
            for idx, ch in enumerate(frm):
                if ord(ch) not in table:
                    table[ord(ch)] = to[idx] if idx < len(to) else None
            return [s.translate(table) for s in results]
        return results

    if name == "regex-extract":
        pat = args_str.strip().strip("\"'")
        try:
            rx = re.compile(pat)
        except re.error:
            return results
        out = []
        for s in results:
            m = rx.search(s)
            if m:
                out.append(m.group(1) if m.lastindex else m.group(0))
        return out

    if name == "regex-replace":
        args = _parse_two_string_args(args_str)
        if args:
            pat, repl = args
            try:
                sub = re.compile(pat).sub
                return [sub(repl, s) for s in results]
            except re.error:
                return results
        return results

    if name == "substring-after-last":
        delim = args_str.strip().strip("\"'")
        out = []
        for s in results:
            idx = s.rfind(delim)
            out.append(s[idx + len(delim):] if idx != -1 else "")
        return out

    if name == "substring-before-last":
        delim = args_str.strip().strip("\"'")
        return [
            (s[: s.rfind(delim)] if s.rfind(delim) != -1 else s) for s in results
        ]

    # Unknown function — skip silently
    return results


@lru_cache(maxsize=256)
def _parse_two_string_args(args_str: str) -> Tuple[str, str] | None:
    """Parse ``'find', 'replace'`` from an argument string."""
    # Match 'x', 'y' or "x", "y"
    m = re.match(r"""['"](.*?)['"],\s*['"](.*?)['"]""", args_str.strip())
    if m:
        return m.group(1), m.group(2)
    return None
