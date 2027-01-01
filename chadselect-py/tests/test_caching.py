"""Regression tests for document lifetime and indexed lookup."""

import pickle
from unittest.mock import Mock

import pytest

from chadselect import ChadSelect
from chadselect.engine import css, json, xpath


def test_lazy_independent_parsers(monkeypatch):
    css_parse = Mock(wraps=css.HTMLParser)
    xpath_parse = Mock(wraps=xpath.lxml_html.fromstring)
    json_parse = Mock(wraps=json.json.loads)
    monkeypatch.setattr(css, "HTMLParser", css_parse)
    monkeypatch.setattr(xpath.lxml_html, "fromstring", xpath_parse)
    monkeypatch.setattr(json.json, "loads", json_parse)
    cs = ChadSelect()
    cs.add_html("<b>one</b><i>two</i>")
    cs.add_json("null")
    assert cs.query(0, "regex:one") == ["one"]
    assert not any(p.called for p in (css_parse, xpath_parse, json_parse))
    for tag, value in [("b", "one"), ("i", "two")]:
        assert cs.query_batch(
            [(-1, "css:" + tag), (-1, "xpath://" + tag), (-1, "json:@")]
        ) == [[value], [value], []]
    for parser in (css_parse, xpath_parse, json_parse):
        parser.assert_called_once()
    cs.clear()
    cs.add_html("<b>new</b>")
    assert cs.query(-1, "css:b") == ["new"]
    assert css_parse.call_count == 2


@pytest.mark.parametrize("limit, calls", [(0, 6), (1, 5), (3, 3)])
def test_cache_limit(monkeypatch, limit, calls):
    parse = Mock(wraps=css.HTMLParser)
    monkeypatch.setattr(css, "HTMLParser", parse)
    cs = ChadSelect(max_cached_documents=limit)
    for i in range(3):
        cs.add_html(f"<b>{i}</b>")
    for _ in range(2):
        assert cs.query(-1, "css:b") == ["0", "1", "2"]
    assert parse.call_count == calls


def test_index_after_transform_stops_before_later_documents(monkeypatch):
    parse = Mock(wraps=css.HTMLParser)
    monkeypatch.setattr(css, "HTMLParser", parse)
    cs = ChadSelect()
    cs.add_html("<b>A</b><b>B</b>")
    cs.add_json("null")
    cs.add_html("<b>C</b>")
    cs.add_html("<b>D</b>")
    query = "css:b >> join('-') >> lowercase()"
    assert cs.query(1, query) == ["c"]
    assert parse.call_count == 2
    assert cs.query(-1, query) == ["a-b", "c", "d"]
    assert cs.query(3, query) == []
    assert cs.query(1, "css:b") == ["B"]


def test_compiled_xpath_reused_across_documents():
    cs = ChadSelect()
    cs.add_html("<b>A</b>")
    cs.add_html("<b>B</b>")
    xpath._compile.cache_clear()
    assert cs.query(-1, "xpath://b") == ["A", "B"]
    assert xpath._compile.cache_info().hits == 1
    assert cs.query(-1, "xpath://[") == []
    assert cs.query(0, "xpath://b >> lowercase()") == ["a"]


def test_pickle_omits_native_trees():
    cs = ChadSelect()
    cs.add_html("<b>A</b>")
    queries = [(0, "css:b"), (0, "xpath://b")]
    assert cs.query_batch(queries) == [["A"], ["A"]]
    restored = pickle.loads(pickle.dumps(cs))
    assert restored.query_batch(queries) == [["A"], ["A"]]


def test_negative_document_limit():
    with pytest.raises(ValueError, match="max_cached_documents"):
        ChadSelect(max_cached_documents=-1)


def test_default_limit_and_clear(monkeypatch):
    parse = Mock(wraps=css.HTMLParser)
    monkeypatch.setattr(css, "HTMLParser", parse)
    cs = ChadSelect()
    for i in range(9):
        cs.add_html(f"<b>{i}</b>")
    for _ in range(2):
        assert len(cs.query(-1, "css:b")) == 9
    assert parse.call_count == 10
    cs.clear()
    cs.add_html("<b>new</b>")
    for _ in range(2):
        assert cs.query(0, "css:b") == ["new"]
    assert parse.call_count == 11
