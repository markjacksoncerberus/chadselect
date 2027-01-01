"""CSS selector engine — powered by selectolax (lexbor).

Includes custom text pseudo-selectors that mirror the Rust crate:

- ``:has-text('...')``  — select elements whose subtree *contains* the text
- ``:contains-text('...')`` — select elements whose *own* text contains the substring
- ``:text-equals('...')``  — select elements whose text *equals* the argument
- ``:text-starts('...')``  — select elements whose text *starts with* the argument
- ``:text-ends('...')``    — select elements whose text *ends with* the argument
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Iterator, List, Optional, Tuple

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from chadselect._functions import can_limit, parse_and_apply, split_functions
from chadselect.engine import DocumentCache, parse_document

logger = logging.getLogger(__name__)

# ── pseudo-selector regex ────────────────────────────────────────────────────
# Matches  :pseudo-name('argument')  (with optional trailing selectors)
_PSEUDO_RE = re.compile(
    r":(?P<pseudo>has-text|contains-text|text-equals|text-starts|text-ends)"
    # Argument may be single-quoted, double-quoted, or unquoted (matching the
    # Rust crate, which accepts `:has-text(VIN)` as well as `:has-text('VIN')`).
    r"\(\s*(?:'(?P<sq>[^']*)'|\"(?P<dq>[^\"]*)\"|(?P<uq>[^)]*?))\s*\)"
)


def _extract_pseudo(selector: str) -> Tuple[str, Optional[str], Optional[str], str]:
    """Split a selector into (base_selector, pseudo_name, pseudo_arg, trailing).

    Returns ``(selector, None, None, "")`` when no custom pseudo is present.
    """
    m = _PSEUDO_RE.search(selector)
    if not m:
        return selector, None, None, ""
    base = selector[: m.start()]
    trailing = selector[m.end() :].strip()  # e.g. " .value"
    arg = m.group("sq")
    if arg is None:
        arg = m.group("dq")
    if arg is None:
        arg = m.group("uq") or ""
    return base, m.group("pseudo"), arg, trailing


def _matches_pseudo(text: str, pseudo: str, arg: str) -> bool:
    if pseudo in ("has-text", "contains-text"):
        return arg in text
    if pseudo == "text-equals":
        return text == arg
    if pseudo == "text-starts":
        return text.startswith(arg)
    if pseudo == "text-ends":
        return text.endswith(arg)
    return False


def _next_element(node: Node) -> Optional[Node]:
    """Next *element* sibling, skipping text/comment nodes."""
    n = node.next
    while n is not None and (n.tag is None or n.tag.startswith("-")):
        n = n.next
    return n


def _apply_post(node: Node, post: str) -> List[Node]:
    """Apply a post-selector relative to a text-matched node, honouring a
    leading combinator (``+`` adjacent sibling, ``~`` following siblings,
    ``>`` children); otherwise treat it as a descendant selector."""
    post = post.strip()
    if not post:
        return [node]
    combinator = post[0] if post[0] in "+~>" else " "
    rest = post[1:].strip() if combinator != " " else post
    if combinator != " " and not rest:
        return []
    try:
        if combinator == "+":
            sib = _next_element(node)
            return [sib] if sib is not None and sib.css_matches(rest) else []
        if combinator == "~":
            out: List[Node] = []
            sib = _next_element(node)
            while sib is not None:
                if sib.css_matches(rest):
                    out.append(sib)
                sib = _next_element(sib)
            return out
        if combinator == ">":
            return [c for c in node.iter(include_text=False) if c.css_matches(rest)]
        return list(node.css(post))  # descendant
    except Exception:
        return []


@lru_cache(maxsize=256)
def _prepare(query: str):
    """Keep only query metadata here. Node references belong to the document."""
    selector, chain = split_functions(query)
    attr = _extract_get_attr(chain) if chain else None
    if attr:
        chain = _remove_get_attr(chain)
    return _extract_pseudo(selector), attr, chain.strip()


def _pseudo_values(
    nodes: List[Node], pseudo: str, arg: str, trailing: str, attr: str | None
) -> Iterator[str | None]:
    for node in nodes:
        text = node.text(strip=True)
        if not _matches_pseudo(text.strip(), pseudo, arg):
            continue
        if trailing:
            for child in _apply_post(node, trailing):
                yield child.attributes.get(attr) if attr else child.text(strip=True)
        else:
            # The pseudo already extracted the subtree text.
            yield node.attributes.get(attr) if attr else text


def process(
    selector_with_functions: str,
    html: str,
    cache: DocumentCache | None = None,
    *,
    limit: int | None = None,
) -> List[str]:
    """Return CSS matches, optionally stopping after enough usable results."""
    (base, pseudo, arg, trailing), attr, chain = _prepare(selector_with_functions)
    tree = parse_document(html, HTMLParser, cache)

    # Lexbor can stop its native traversal on the first match. If extraction
    # or a transformation discards it, fall back to the complete query.
    if limit == 1 and not pseudo and (not chain or can_limit(chain)):
        try:
            first = tree.css_first(base)
        except Exception as e:
            logger.warning("CSS selector failed for '%s': %s", base, e)
            return []
        if first is None:
            return []
        value = first.attributes.get(attr) if attr else first.text(strip=True)
        if value:
            result = parse_and_apply([value], chain) if chain else [value]
            if result:
                return result

    try:
        nodes = [tree.body] if pseudo and not base else tree.css(base)
    except Exception as e:
        logger.warning("CSS selector failed for '%s': %s", base, e)
        return []

    if not pseudo and (chain or limit is None):
        # Keep unrestricted extraction in one pass without a generator frame.
        if attr:
            results = [v for node in nodes if (v := node.attributes.get(attr))]
        else:
            results = [v for node in nodes if (v := node.text(strip=True))]
        return parse_and_apply(results, chain) if chain else results

    if pseudo:
        values = _pseudo_values(nodes, pseudo, arg or "", trailing, attr)
    elif attr:
        values = (node.attributes.get(attr) for node in nodes)
    else:
        values = (node.text(strip=True) for node in nodes)

    # A chain can drop arbitrary matches or combine them all into one.
    if chain:
        return parse_and_apply([v for v in values if v], chain)

    results = []
    for value in values:
        if value:
            results.append(value)
            if len(results) == limit:
                break
    return results


def _extract_get_attr(func_chain: str) -> str | None:
    """Extract the attribute name from a ``get-attr('name')`` call."""
    m = re.search(r"get-attr\(['\"](\w[\w-]*?)['\"]\)", func_chain)
    return m.group(1) if m else None


def _remove_get_attr(func_chain: str) -> str:
    """Remove ``get-attr(...)`` from a function chain string."""
    cleaned = re.sub(r"\s*get-attr\(['\"][\w-]+?['\"]\)\s*", " ", func_chain)
    # Clean up stray >> delimiters
    cleaned = re.sub(r"(>>\s*)+", ">> ", cleaned).strip().strip(">>").strip()
    return cleaned
