"""Compare installed releases and source builds using identical inputs.

Run from chadselect-py with python tests/bench_hotpaths.py, then repeat with
PYTHONPATH=src. CPU timings include result conversion. Peak traced allocations
exclude native HTML parser memory and are measured separately from timing.
"""

import json
import tracemalloc
from statistics import median
from time import process_time
from timeit import repeat

from bench import ECOMMERCE_HTML, TASKS

from chadselect import ChadSelect


def measure(label, run):
    result = run()
    samples = repeat(run, number=10, repeat=5, timer=process_time)
    tracemalloc.start()
    actual = run()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert actual == result
    print(f"{label:35s} {median(samples) * 100_000:10.1f} us {peak / 1024:10.1f} KiB")


def main():
    for label, kind, content, index, query in TASKS:
        cs = ChadSelect()
        getattr(cs, "add_" + kind)(content)
        measure(label, lambda i=index, q=query, doc=cs: doc.query(i, q))

    cs = ChadSelect()
    cs.add_html("".join(f"<b>  Item   {i} </b>" for i in range(2000)))
    for query in ("regex:Item +([0-9]+)", "css:b", "xpath://b"):
        measure("First " + query, lambda q=query: cs.query(0, q))
    nested = ChadSelect()
    nested.add_html(ECOMMERCE_HTML)
    measure("Bulk nested XPath", lambda: nested.query(-1, "xpath://div"))
    measure(
        "Normalize 2,000 matches", lambda: cs.query(-1, "css:b >> normalize-space()")
    )
    measure(
        "Join 2,000 captures", lambda: cs.query(-1, "regex:Item +(\\d+) >> join(',')")
    )

    cs = ChadSelect()
    cs.add_json(json.dumps([{"id": i, "tags": ["a", "b"]} for i in range(2000)]))
    measure("First of 2,000 JSON objects", lambda: cs.query(0, "json:@"))

    cs = ChadSelect()
    for _ in range(24):
        cs.add_json(json.dumps({f"k{i}": i for i in range(500)}))
    queries = [(-1, f"json:k{i}") for i in range(10)]
    assert cs.query_batch(queries) == [[str(i)] * 24 for i in range(10)]
    measure("Batch 24 docs x 10 fields", lambda: cs.query_batch(queries))


if __name__ == "__main__":
    main()
