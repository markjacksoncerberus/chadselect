"""Compare release-mode Rust, installed Python and checkout Python on identical inputs.

Run with the Python release installed in a clean virtual environment. See
BENCHMARKS.md for the full command. Output is CSV, with all timings in µs.
"""

import csv
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

SOURCE = Path(__file__).resolve().parents[1] / "src"
RUST = SOURCE.parents[1] / "chadselect-rs"


def python_samples(spec):
    from chadselect import ChadSelect

    def sample(task):
        def load():
            doc = ChadSelect()
            getattr(doc, "add_" + task["kind"])(task["content"])
            return doc

        index, query = task["index"], task["query"]
        doc = load()
        expected = doc.query(index, query)

        def measure(document):
            start = perf_counter_ns()
            values = document.query(index, query)
            elapsed = perf_counter_ns() - start
            if values != expected:
                raise ValueError(f"Inconsistent results for {query}")
            return elapsed

        return {
            "values": expected,
            "fresh": [measure(load()) for _ in range(spec["fresh"])],
            "warm": [measure(doc) for _ in range(spec["warm"])],
        }

    return [sample(task) for task in spec["tasks"]]


def compare():
    import chadselect
    from bench import TASKS

    if SOURCE in Path(chadselect.__file__).resolve().parents:
        sys.exit("Install the baseline wheel and unset PYTHONPATH before comparing.")
    tasks = [
        dict(label=label, kind=kind, content=content, index=index, query=query)
        for label, kind, content, index, query in TASKS
    ]
    spec = dict(tasks=tasks, fresh=101, warm=501)
    payload = json.dumps(spec).encode()
    rust = json.loads(
        subprocess.check_output(
            ["cargo", "run", "--release", "--example", "query_timings"],
            input=payload,
            cwd=RUST,
        )
    )
    installed = python_samples(spec)
    checkout = json.loads(
        subprocess.check_output(
            [sys.executable, __file__, "--checkout"],
            input=payload,
        )
    )

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        ["task", "hits"]
        + [
            f"{mode}_{impl}_us"
            for mode in ("fresh", "warm")
            for impl in ("rust", f"python_{chadselect.__version__}", "checkout")
        ]
    )
    for i, task in enumerate(tasks):
        results = rust[i], installed[i], checkout[i]
        expected = installed[i]["values"]
        if not expected or any(row["values"] != expected for row in results):
            raise ValueError(f"Missing or different results for {task['query']}")
        writer.writerow(
            [task["label"], len(expected)]
            + [
                round(median(row[mode]) / 1000, 2)
                for mode in ("fresh", "warm")
                for row in results
            ]
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["--checkout"]:
        sys.path.insert(0, str(SOURCE))
        json.dump(python_samples(json.load(sys.stdin)), sys.stdout)
    else:
        compare()
