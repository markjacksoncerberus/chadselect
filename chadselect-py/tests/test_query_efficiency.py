"""Preserve result order, filtering and cache lifetime when skipping work."""

from unittest.mock import Mock

import pytest

from chadselect import ChadSelect
from chadselect.engine import json


@pytest.mark.parametrize("limit", [0, 1, 8])
def test_batch_one_parse_per_document(monkeypatch, limit):
    parse = Mock(wraps=json.json.loads)
    monkeypatch.setattr(json.json, "loads", parse)
    cs = ChadSelect(max_cached_documents=limit)
    for i in range(10):
        cs.add_json(f'{{"a": {i}, "b": {i + 1}}}')
    queries = [(-1, "json:a"), (3, "json:b"), (5, "json:a"), (-1, "json:b")]
    for calls in [10, 20 - limit]:
        assert cs.query_batch(queries) == [
            list(map(str, range(10))),
            ["4"],
            ["5"],
            list(map(str, range(1, 11))),
        ]
        assert parse.call_count == calls


@pytest.mark.parametrize("limit", [0, 1, 8])
def test_mixed_batch_matches_individual_queries(limit):
    cs = ChadSelect(max_cached_documents=limit)
    cs.add_html("<b>A</b><b>B</b>")
    cs.add_json('{"vals":["AA","BB"]}')
    cs.add_text("C D")
    cs.add_html("<b>E</b><b>F</b>")
    queries = [
        (i, q)
        for i in [-1, 0, 1, 2, 5, 8, -2]
        for q in [
            "regex:([A-Z])([A-Z])?",
            "css:b >> join('-')",
            "css:b",
            "xpath://b/text()",
            "json:vals[]",
            "regex:[A-Z] >> concat()",
        ]
    ]
    assert cs.query_batch(queries) == [cs.query(i, q) for i, q in queries]


@pytest.mark.parametrize(
    "query",
    [
        r"regex:(a)?(\d+)|(b)",
        r"regex:(?=(\d))",
        r"regex:(?:\s+|\d+)",
        r"regex:(\d+) >> regex-extract('2') >> uppercase()",
        r"regex:(\d+) >> join(' / ') >> substring-after('/')",
        r"regex:(\d+) >> concat",
        r"regex:(\d+) >> substring-after('2')",
    ],
)
def test_index_counts_only_nonempty_transformed_captures(query):
    cs = ChadSelect()
    cs.add_text("  a1 b  22   a321")
    cs.add_text("b 2  45 a65")
    all_results = cs.query(-1, query)
    for i in range(len(all_results) + 1):
        assert cs.query(i, query) == all_results[i : i + 1]


def test_unicode_normalize_and_chain():
    cs = ChadSelect()
    cs.add_json('[" first\\tname  ", "one\\u00a0two", "   ", "漢\\u3000字"]')
    assert cs.query(-1, "json:@ >> normalize-space() >> join('|')") == [
        "first name|one two|漢 字"
    ]
