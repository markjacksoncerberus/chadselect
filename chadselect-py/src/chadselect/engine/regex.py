"""Regex engine — powered by the ``re`` stdlib module."""

from __future__ import annotations

import logging
import re
from typing import List

from chadselect._functions import can_limit, parse_and_apply, split_functions

logger = logging.getLogger(__name__)


def process(
    pattern_with_functions: str, content: str, *, limit: int | None = None
) -> List[str]:
    """Return nonblank captures or, for patterns without groups, full matches."""
    pattern_str, func_chain = split_functions(pattern_with_functions)
    try:
        compiled = re.compile(pattern_str)
    except re.error as e:
        logger.warning("Invalid regex '%s': %s", pattern_str, e)
        return []

    # Try the first match before materializing a potentially large result.
    # If filtering removes it, run the normal bulk path. Applying a chain
    # separately to every capture is slower for late or missing results.
    if limit == 1 and can_limit(func_chain):
        match = compiled.search(content)
        if match is None:
            return []
        for value in match.groups() if compiled.groups else (match[0],):
            if value is not None and (text := value.strip()):
                first = parse_and_apply([text], func_chain) if func_chain else [text]
                if first:
                    return first

    # findall runs the match loop in C. Unmatched optional groups become
    # empty strings, which are discarded just like whitespace-only captures.
    if compiled.groups <= 1:
        results = [
            text for value in compiled.findall(content) if (text := value.strip())
        ]
    else:
        # Avoid allocating a tuple per match for the entire document.
        results = [
            text
            for match in compiled.finditer(content)
            for value in match.groups()
            if value is not None and (text := value.strip())
        ]

    if func_chain:
        results = parse_and_apply(results, func_chain)
    return results
