# ChadSelect query times

Use the [first-query table](#first-query-on-a-fresh-document) to estimate the cost of
extracting one field per page. Use the [repeat-query table](#repeat-query-on-a-parsed-document)
when extracting more fields from a document you already queried with the same engine.

The comparison covers **Rust 0.4.5**, **Python 0.4.0** from PyPI and **Python 0.5.0**
(measured at `1b77e00` before the version bump). All three returned identical
values in the same order for all 20 queries. Times are **microseconds per call** (1,000 µs = 1 ms). Each call
includes every result in the row.

![Median repeat query time by engine, with 200 results per query](benchmarks/query-times.svg)

For example, extracting 200 titles with `css:.title` took **2.17 ms** on a fresh
document in Python 0.4.0 and **216 µs** on a repeat call. Python 0.5.0 took
**213 µs** on a repeat call. The larger change was in first-match queries.
Extracting just the first VIN and applying two text functions went from **346 µs**
to **6.3 µs** on a parsed page.

## Repeat query on a parsed document

Each measurement reuses the document after a warm-up call. Regex operates on
the original string, so it has no document parsing cost.

| Engine | Query | Results | Rust 0.4.5 | Python 0.4.0 | Python 0.5.0 |
|:---|:---|---:|---:|---:|---:|
| CSS | Product titles | 200 | 122 | 216 | 213 |
| CSS | Current prices | 200 | 141 | 234 | 228 |
| CSS | Buy link URLs | 200 | 97.6 | 204 | 173 |
| CSS | Ticker symbols | 20 | 4.5 | 21.0 | 18.4 |
| CSS | First VIN, strip prefix and uppercase | 1 | 166 | 346 | 6.3 |
| CSS | SKU attributes | 200 | 72.5 | 195 | 125 |
| XPath | Current prices | 200 | 3,323 | 1,154 | 785 |
| XPath | Buy link URLs | 200 | 2,168 | 648 | 278 |
| XPath | Headline | 1 | 17.1 | 9.6 | 5.1 |
| XPath | SKU attributes | 200 | 3,671 | 949 | 671 |
| XPath | H1 and H2 text | 200 | 2,771 | 390 | 194 |
| XPath | Normalize headline whitespace | 1 | 16.1 | 5.3 | 5.6 |
| Regex | Dollar prices | 400 | 106 | 179 | 171 |
| Regex | VIN captures | 200 | 256 | 225 | 82.4 |
| Regex | SKU captures | 200 | 124 | 214 | 71.6 |
| Regex | Percentage changes | 20 | 26.0 | 14.9 | 13.1 |
| JMESPath | Product names | 200 | 30.2 | 238 | 81.6 |
| JMESPath | In-stock filter | 133 | 29.6 | 377 | 96.1 |
| JMESPath | First product weight | 1 | 0.74 | 11.3 | 2.9 |
| JMESPath | Flatten categories | 400 | 49.3 | 625 | 182 |

## First query on a fresh document

Each measurement uses a new instance with the input already loaded. The first
query includes any lazy parsing. The process is already running, so compiled
expressions may be cached.

| Engine | Query | Results | Rust 0.4.5 | Python 0.4.0 | Python 0.5.0 |
|:---|:---|---:|---:|---:|---:|
| CSS | Product titles | 200 | 6,213 | 2,167 | 2,249 |
| CSS | Current prices | 200 | 5,694 | 2,210 | 2,537 |
| CSS | Buy link URLs | 200 | 5,633 | 2,300 | 2,253 |
| CSS | Ticker symbols | 20 | 58.8 | 55.3 | 50.8 |
| CSS | First VIN, strip prefix and uppercase | 1 | 5,508 | 2,463 | 1,945 |
| CSS | SKU attributes | 200 | 5,664 | 2,115 | 1,622 |
| XPath | Current prices | 200 | 8,320 | 5,286 | 3,209 |
| XPath | Buy link URLs | 200 | 7,725 | 5,192 | 4,204 |
| XPath | Headline | 1 | 49.7 | 63.8 | 33.4 |
| XPath | SKU attributes | 200 | 8,389 | 5,308 | 5,070 |
| XPath | H1 and H2 text | 200 | 8,265 | 4,628 | 4,574 |
| XPath | Normalize headline whitespace | 1 | 72.2 | 53.7 | 56.9 |
| Regex | Dollar prices | 400 | 95.9 | 172 | 172 |
| Regex | VIN captures | 200 | 229 | 224 | 132 |
| Regex | SKU captures | 200 | 121 | 217 | 83.5 |
| Regex | Percentage changes | 20 | 24.9 | 14.6 | 7.3 |
| JMESPath | Product names | 200 | 432 | 701 | 475 |
| JMESPath | In-stock filter | 133 | 502 | 818 | 492 |
| JMESPath | First product weight | 1 | 436 | 427 | 430 |
| JMESPath | Flatten categories | 400 | 513 | 1,055 | 576 |

## Method and fixtures

The [comparison runner](chadselect-py/tests/compare.py) passes the same input
strings, indices and queries to the [Rust example](chadselect-rs/examples/query_timings.rs)
and both Python builds. It times `query()` through result creation. Document setup,
result validation, program startup and I/O are outside the timer.

- **Product HTML** contains 200 products in 103,692 bytes. The prices, titles, links, SKUs, VINs and heading union use this page.
- **News HTML** contains 20 tickers in 1,151 bytes. The ticker, headline, whitespace and percentage queries use this page.
- **Product JSON** contains 200 products in 27,591 bytes. All JMESPath queries use this response.

Each cell shows the median of three run medians. Each run measured 101 fresh
calls and 501 repeat calls per implementation and query. These are local wall-clock
measurements on a shared Linux x86-64 host reporting an Intel Core i7-1165G7.
Host load varied between runs. For example, Rust's repeat title query ranged from
89 to 138 µs. Treat small differences as noise. [Inspect the three runs](benchmarks/query-times.csv)
or [read the exact queries and fixtures](chadselect-py/tests/bench.py).

## Reproduce the comparison

Run from the repository root with Rust 1.94.0 and CPython 3.12.3. A clean virtual
environment keeps the PyPI baseline separate from the checkout. The runner builds
Rust in release mode and loads the checkout from `chadselect-py/src` in a separate
process. The Rust run used chadpath 0.3.3, chadmespath 0.3.0, scraper 0.21.0 and
regex 1.13.2.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install chadselect==0.4.0 selectolax==1.0.2 lxml==6.2.1 jmespath==1.1.0
for run in 1 2 3; do
    .venv/bin/python chadselect-py/tests/compare.py > "query-$run.csv"
done
```

For Python batch timings, run `PYTHONPATH=chadselect-py/src .venv/bin/python chadselect-py/tests/bench_batch.py`.
For the standalone Rust Criterion suite, run `cargo bench --manifest-path chadselect-rs/Cargo.toml --bench engine_bench`.

## Historical Rust selector evaluation

The [separate Rust evaluation suite](chadselect-rs/eval/README.md) replays
2,086 crawler selectors against a synthetic dealer page of about 2 MB.
The following historical measurements cover the XPath improvements in 0.4.1,
including document-order caching and faster wildcard matching. They use a
different workload and measure CPU time.

| Metric (blocks=150, 2086 selectors) | 0.3.0 | 0.4.1 | Δ |
|---|---:|---:|---|
| Full warm-timing pass | 103.4 s | **84.5 s** | −18 % |
| `//`-rooted XPath (mean) | 63.3 ms | 49.5 ms | −22 % |
| `contains()` XPath (mean) | 69.9 ms | 55.5 ms | −21 % |
| trivial `//title` (16k-node page) | 12.3 ms | 7.2 ms | −41 % |
| `/html/body` (per-query overhead) | 2.05 ms | 0.28 ms | 7.3× |

To rerun the selector evaluation from `chadselect-rs/`, use the following command.

```bash
cargo run --release --example selector_eval -- --blocks 150 --csv eval/results.csv
```
