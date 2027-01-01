"""Behavioral checks for fast XPath result extraction."""

import pytest

from chadselect.engine import xpath


def test_xpath_mixed_results():
    markup = '<p id=" x "> A<b>B</b>C </p>tail<p id="y"> D &amp; E </p>'
    result = xpath.process("//p | //p/@id | //p/text()", markup)
    assert result == ["ABC", "x", "A", "C", "D & E", "y", "D & E"]
    assert all(type(value) is str for value in result)


@pytest.mark.parametrize("expr", ["//p", "//html", "//body", "//p/text()", "//p/@id"])
def test_xpath_limit_agrees_with_full_document(expr):
    markup = '<p id=" ">   </p><p id="one">1</p><p id="two"><b>2</b>y</p>tail'
    cache = {}
    expected = xpath.process(expr, markup, cache)
    for limit in (1, 2, 3):
        assert xpath.process(expr, markup, cache, limit=limit) == expected[:limit]


def test_xpath_limit_keeps_full_pipeline_input():
    markup = "<p>ignored</p><p>id:1</p><p>id:2</p>"
    query = "//p >> substring-after(':') >> join('-')"
    assert xpath.process(query, markup, limit=1) == ["1-2"]


def test_xpath_limit_counts_only_transformed_matches():
    markup = "<p>ignored</p><p>id:one</p><p>id:two</p>"
    query = "//p >> substring-after(':') >> uppercase()"
    assert xpath.process(query, markup, limit=1) == ["ONE"]


def test_nested_text_preserves_descendant_tails_but_excludes_comments():
    markup = "<html><body><div>é<!--hidden-->漢<b>in<i>side</i>!</b>&amp;end</div>after</body></html>"
    assert xpath.process("//div", markup) == ["é漢inside!&end"]
