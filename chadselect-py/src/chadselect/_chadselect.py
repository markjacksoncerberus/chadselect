"""
ChadSelect — the main extraction class.

API-compatible with the Rust ``chadselect`` crate.
"""

from __future__ import annotations

import logging
from typing import Callable, List, Sequence, Tuple

from chadselect._query import ContentType, QueryType, is_query_compatible, parse_query
from chadselect.engine import DocumentCache
from chadselect.engine import css as css_engine
from chadselect.engine import json as json_engine
from chadselect.engine import regex as regex_engine
from chadselect.engine import xpath as xpath_engine

logger = logging.getLogger(__name__)


def _default_valid(s: str) -> bool:
    """Default validator — non-empty, non-whitespace."""
    return bool(s and s.strip())


class _ContentItem:
    """Internal content item with type tag."""

    __slots__ = ("content", "content_type", "parsed")

    def __init__(self, content: str, content_type: ContentType, cache: bool) -> None:
        self.content = content
        self.content_type = content_type
        self.parsed: DocumentCache | None = {} if cache else None

    def __reduce__(self):
        # Native parser objects cannot be pickled. Rebuild them on demand.
        return type(self), (self.content, self.content_type, self.parsed is not None)


def _run(
    kind: QueryType,
    expression: str,
    content: str,
    parsed: DocumentCache | None,
    remaining: int,
) -> List[str]:
    """Engines may stop once the requested transformed value is available."""
    limit = None if remaining == -1 else remaining + 1
    if kind is QueryType.CSS:
        return css_engine.process(expression, content, parsed, limit=limit)
    if kind is QueryType.XPATH:
        return xpath_engine.process(expression, content, parsed, limit=limit)
    if kind is QueryType.REGEX:
        return regex_engine.process(expression, content, limit=limit)
    return json_engine.process(expression, content, parsed, limit=limit)


class ChadSelect:
    """Unified data extraction — CSS, XPath, Regex, and JMESPath.

    Load content, then query with a prefixed query string::

        cs = ChadSelect()
        cs.add_html('<span class="price">$49.99</span>')
        price = cs.select(0, "css:.price")  # "$49.99"

    Query prefixes:
        - ``css:``   → CSS Selectors (selectolax / lexbor)
        - ``xpath:`` → XPath 1.0 (lxml / libxml2)
        - ``json:``  → JMESPath
        - ``regex:`` → Python ``re``
        - *(none)*   → Regex (default)

    Post-processing via ``>>``::

        cs.select(0, "css:.price >> normalize-space() >> uppercase()")
    """

    __slots__ = ("_content_list", "_max_cached_documents")

    def __init__(self, *, max_cached_documents: int = 8) -> None:
        """Cache parse trees for the first N documents until clear(). Use 0 to disable."""
        if max_cached_documents < 0:
            raise ValueError("max_cached_documents must be non-negative")
        self._max_cached_documents = max_cached_documents
        self._content_list: List[_ContentItem] = []

    # ── Content management ──────────────────────────────────────────────

    def _add(self, content: str, content_type: ContentType) -> None:
        # Keep a stable prefix so repeated full scans don't evict every entry.
        cache = len(self._content_list) < self._max_cached_documents
        self._content_list.append(_ContentItem(content, content_type, cache))

    def add_text(self, content: str) -> None:
        """Add plain text content."""
        self._add(content, ContentType.TEXT)

    def add_html(self, content: str) -> None:
        """Add HTML content (compatible with CSS, XPath, and Regex)."""
        self._add(content, ContentType.HTML)

    def add_json(self, content: str) -> None:
        """Add JSON content (compatible with JMESPath and Regex)."""
        self._add(content, ContentType.JSON)

    def content_count(self) -> int:
        """Return the number of loaded content items."""
        return len(self._content_list)

    def clear(self) -> None:
        """Remove all loaded content and its cached parse trees."""
        self._content_list.clear()

    # ── Querying ────────────────────────────────────────────────────────

    def query(self, index: int, query_str: str) -> List[str]:
        """Query all loaded content and return matching results.

        Args:
            index: ``-1`` returns **all** matches. ``>= 0`` returns the
                match at that position (or empty list if out of bounds).
            query_str: Prefixed query string (e.g. ``"css:.price"``).

        Returns:
            List of matched strings. Never raises — invalid queries or
            out-of-bounds indices return ``[]``.
        """
        if index < -1:
            logger.warning("Invalid index: %d", index)
            return []

        query_type, expression = parse_query(query_str)

        remaining = index
        all_results: List[str] = []

        for item in self._content_list:
            if not is_query_compatible(query_type, item.content_type):
                continue

            results = _run(query_type, expression, item.content, item.parsed, remaining)

            # Index after per-document transformations such as join().
            if index == -1:
                all_results.extend(results)
            elif remaining < len(results):
                return [results[remaining]]
            else:
                remaining -= len(results)

        if index >= 0:
            logger.warning("Index %d out of range (have %d results)", index, index - remaining)
        return all_results

    def select(self, index: int, query_str: str) -> str:
        """Return a single result string, or ``""``.

        Args:
            index: ``-1`` queries **all** loaded content and returns the
                first valid match across every document. ``>= 0`` returns
                the match at that position (or ``""`` if out of bounds).
            query_str: Prefixed query string (e.g. ``"css:.price"``).

        A result is valid when it is non-empty and non-whitespace.
        """
        return self.select_where(index, query_str, _default_valid)

    def select_where(
        self,
        index: int,
        query_str: str,
        valid: Callable[[str], bool],
    ) -> str:
        """Like :meth:`select` but with a custom validity check.

        Args:
            index: ``-1`` queries **all** loaded content and returns the
                first match that passes *valid*. ``>= 0`` returns the
                match at that position (or ``""`` if out of bounds).
            query_str: Prefixed query string (e.g. ``"css:.price"``).
            valid: Receives each candidate string, returns ``True`` to accept.
        """
        result = self.query(index, query_str)
        if result and valid(result[0]):
            return result[0]
        return ""

    def select_first(
        self, queries: Sequence[Tuple[int, str]]
    ) -> List[str]:
        """Try multiple queries in order, return the first valid result set.

        A result set is valid when all its elements are non-empty and
        non-whitespace.
        """
        return self.select_first_where(queries, _default_valid)

    def select_first_where(
        self,
        queries: Sequence[Tuple[int, str]],
        valid: Callable[[str], bool],
    ) -> List[str]:
        """Like :meth:`select_first` but with a custom validity check."""
        for index, query_str in queries:
            result = self.query(index, query_str)
            if result and all(valid(r) for r in result):
                return result
        return []

    def select_many(
        self, queries: Sequence[Tuple[int, str]]
    ) -> List[str]:
        """Run multiple queries and return combined unique results."""
        return self.select_many_where(queries, _default_valid)

    def select_many_where(
        self,
        queries: Sequence[Tuple[int, str]],
        valid: Callable[[str], bool],
    ) -> List[str]:
        """Like :meth:`select_many` but with a custom validity check."""
        seen: set[str] = set()
        out: List[str] = []
        for index, query_str in queries:
            for r in self.query(index, query_str):
                if valid(r) and r not in seen:
                    seen.add(r)
                    out.append(r)
        return out

    def query_batch(
        self, queries: Sequence[Tuple[int, str]]
    ) -> List[List[str]]:
        """Execute multiple queries in one call.

        Returns a list of result lists, one per input query, in order.
        This is the most efficient way to extract many fields.
        """
        if len(self._content_list) <= self._max_cached_documents:
            return [self.query(index, q) for index, q in queries]

        # Visit one document at a time so even documents outside the retained
        # cache are parsed at most once per engine during a batch.
        output: List[List[str]] = []
        pending = {}
        for pos, (index, query) in enumerate(queries):
            output.append([])
            if index < -1:
                logger.warning("Invalid index: %d", index)
                continue
            kind, expression = parse_query(query)
            pending[pos] = (kind, expression, index, index)

        for item in self._content_list:
            if not pending:
                break
            parsed = item.parsed if item.parsed is not None else {}
            for pos, (kind, expression, index, remaining) in list(pending.items()):
                if not is_query_compatible(kind, item.content_type):
                    continue
                values = _run(kind, expression, item.content, parsed, remaining)
                if remaining == -1:
                    output[pos].extend(values)
                elif remaining < len(values):
                    output[pos].append(values[remaining])
                    del pending[pos]
                elif values:
                    pending[pos] = (kind, expression, index, remaining - len(values))

        for _, _, index, remaining in pending.values():
            if remaining >= 0:
                logger.warning(
                    "Index %d out of range (have %d results)", index, index - remaining
                )
        return output

    # ── Dunder ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        return f"ChadSelect(content_count={self.content_count()})"

    def __len__(self) -> int:
        return self.content_count()
