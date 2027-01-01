"""Engine modules — one per query type."""

from typing import Any, Callable, Dict, Optional, TypeVar

_T = TypeVar("_T")
DocumentCache = Dict[Callable[..., Any], Any]


def parse_document(
    content: str, parser: Callable[[str], _T], cache: Optional[DocumentCache]
) -> _T:
    """Reuse a successful parse only within its source document."""
    if cache is None:
        return parser(content)
    if parser not in cache:
        cache[parser] = parser(content)
    return cache[parser]
