"""Check cached JSON accessors against the upstream JMESPath interpreter."""

import json

import jmespath
import pytest

from chadselect.engine import json as engine


@pytest.mark.parametrize(
    "expr",
    [
        "items",
        "items[]",
        "items[*]",
        "items[].name",
        "items[*].name",
        "items[].name[]",
        "items[].name[0]",
        "items[0].name[-1]",
        "items[-2].name",
        "items[100].name",
        "items[-100].name",
        "items[?active].name",
        "items[?name[0]].active",
        "items[?active == `true`].name",
        "items[0:3]",
        'items[]."a.b"',
        "length(items)",
        "items[].{key: name}",
        "items[*].name[*].field",
    ],
)
def test_cached_accessor_matches_jmespath(expr):
    items = [
        {"name": [None, "a", ["b"]], "a.b": "quoted", "active": True},
        {"name": [{"field": "nested"}], "active": []},
        [{"name": "nested"}],
        {},
        None,
        "text",
        0,
        False,
    ]
    items.extend(
        {"name": str(i), "active": flag}
        for i, flag in enumerate(
            [False, True, 0, 0.0, 1, "", "x", None, {}, {"a": 1}, [], [0]]
        )
    )
    lookup = engine._compile(expr)
    for data in [{"items": items}, {"items": []}, {"items": list(reversed(items))}]:
        assert json.dumps(lookup(data)) == json.dumps(jmespath.search(expr, data))


def test_invalid_query_does_not_poison_cached_document():
    cache = {}
    content = '{"items":[{"name":"ok"}]}'
    assert engine.process("items[?", content, cache) == []
    assert engine.process("items[].name >> uppercase()", content, cache) == ["OK"]
    assert engine.process("items", content, cache) == ['{"name":"ok"}']


def test_indexed_serialization_skips_empty_results(monkeypatch):
    values = []
    encode = engine._encode

    def track(value):
        values.append(value)
        return encode(value)

    monkeypatch.setattr(engine, "_encode", track)
    content = '[null, "", {"id":1}, {"id":2}]'
    assert engine.process("@", content, limit=1) == ['{"id":1}']
    assert values == [{"id": 1}]
    assert engine.process("@ >> join('|')", content, limit=1) == ['{"id":1}|{"id":2}']
