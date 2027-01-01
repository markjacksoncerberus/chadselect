"""Indexed CSS results must be a prefix of an unrestricted extraction."""

import pytest

from chadselect.engine import css

HTML = """
<a class="item">  </a>
<a class="item" href="">skip</a>
<a class="item" href="/one">id: one</a>
<a class="item" href="/two">id: two</a>
"""


@pytest.mark.parametrize(
    "selector, expected",
    [
        (".item", ["skip", "id: one", "id: two"]),
        ("a >> get-attr('href')", ["/one", "/two"]),
        ("a >> get-attr('HREF')", []),
        ("a >> substring-after(': ') >> uppercase()", ["ONE", "TWO"]),
        ("a[href] >> get-attr('href') >> concat('-')", ["/one-/two"]),
        ("a >> join(' / ')", ["skip / id: one / id: two"]),
        ("a:has-text('id')", ["id: one", "id: two"]),
        ("a:text-equals(skip) ~ a >> get-attr('href')", ["/one", "/two"]),
        ("a:text-equals(skip) + a", ["id: one"]),
        ("a[", []),
        ("a:not(.item)", []),
    ],
)
def test_limited_results(selector, expected):
    cache = {}
    for limit in (1, 2, None):
        result = css.process(selector, HTML, cache, limit=limit)
        assert result[:limit] == expected[:limit]


def test_first_success_uses_native_shortcut(monkeypatch):
    class Tree:
        def css_first(self, selector):
            return css.HTMLParser(HTML).css_first(selector)

        def css(self, selector):
            pytest.fail("A usable first result should end the search")

    monkeypatch.setattr(css, "parse_document", lambda *args: Tree())
    assert css.process("a[href='/one'] >> uppercase()", HTML, limit=1) == ["ID: ONE"]
