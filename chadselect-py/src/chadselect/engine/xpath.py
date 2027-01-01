"""XPath 1.0 engine — powered by lxml (libxml2)."""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import List

from lxml import etree
from lxml import html as lxml_html

from chadselect._functions import can_limit, parse_and_apply, split_functions
from chadselect.engine import DocumentCache, parse_document

logger = logging.getLogger(__name__)

_SIMPLE_TAG = re.compile(r"//([A-Za-z_][A-Za-z0-9_.-]*)")


@lru_cache(maxsize=128)
def _compile(expression: str) -> etree.XPath:
    # Results leave the engine as plain strings. Avoid constructing lxml
    # wrappers and parent proxies for each text or attribute match.
    return etree.XPath(expression, smart_strings=False)


def process(
    xpath_with_functions: str,
    content: str,
    cache: DocumentCache | None = None,
    *,
    limit: int | None = None,
) -> List[str]:
    """Run an XPath 1.0 expression against HTML/text content.

    Supports ``>>`` function piping.
    """
    xpath_expr, func_chain = split_functions(xpath_with_functions)

    # Aggregations such as join() need the entire result set.
    if limit is not None and func_chain and not can_limit(func_chain):
        limit = None

    try:
        tree = parse_document(content, lxml_html.fromstring, cache)
        if limit is not None and (tag := _SIMPLE_TAG.fullmatch(xpath_expr)):
            # Absolute //tag starts at the document root, even for fragments.
            # Iterate lazily so lxml need not materialize every matching node.
            raw = tree.getroottree().iter(tag.group(1))
        else:
            raw = _compile(xpath_expr)(tree)
    except Exception as e:
        logger.warning("XPath failed for '%s': %s", xpath_expr, e)
        return []

    # XPath string() and normalize-space() return a scalar.
    if isinstance(raw, str):
        raw = (raw,)

    results: List[str] = []
    for item in raw:
        if isinstance(item, str):
            text = item.strip()
        elif isinstance(item, lxml_html.HtmlElement):
            # Avoid a separate XPath string() evaluation per node. Include
            # descendant tails, but exclude the selected element's own tail.
            if len(item):
                text = etree.tostring(
                    item, method="text", encoding="unicode", with_tail=False
                ).strip()
            else:
                text = (item.text or "").strip()
        elif hasattr(item, "text_content"):
            text = item.text_content().strip()
        else:
            text = str(item).strip()
        if not text:
            continue
        if limit is not None and func_chain:
            # A pointwise transform may discard a match. Count only outputs.
            results.extend(parse_and_apply([text], func_chain))
        else:
            results.append(text)
        if limit is not None and len(results) >= limit:
            break

    if limit is None and func_chain:
        results = parse_and_apply(results, func_chain)

    return results
