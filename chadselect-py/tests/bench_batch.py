"""Run with the installed wheel or PYTHONPATH=src to compare batch latency."""

import json
from statistics import median
from timeit import repeat

from chadselect import ChadSelect


def benchmark(engine, content, selector):
    queries = [(0, engine + ":" + selector.format(i)) for i in range(20)]
    expected = [[f"item{i}"] for i in range(len(queries))]

    def load():
        cs = ChadSelect()
        if engine == "json":
            cs.add_json(content)
        else:
            cs.add_html(content)
        return cs

    cs = load()
    assert cs.query_batch(queries) == expected
    for label, run in [
        ("fresh", lambda: load().query_batch(queries)),
        ("warm", lambda: cs.query_batch(queries)),
    ]:
        seconds = median(repeat(run, number=10, repeat=5))
        print(f"{engine:5} {label:5} {seconds * 1000 / 10:.3f} ms/batch")


if __name__ == "__main__":
    html = (
        "<html><body>"
        + "".join(f'<div class="v{i}">item{i}</div>' for i in range(1000))
        + "</body></html>"
    )
    benchmark("css", html, ".v{}")
    benchmark("xpath", html, '//div[@class="v{}"]')
    benchmark("json", json.dumps({f"v{i}": f"item{i}" for i in range(1000)}), "v{}")
