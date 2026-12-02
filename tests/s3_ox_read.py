"""One resident Oxigraph session. Print nanoseconds and the materialized IRI bindings."""
from pathlib import Path
import sys
import time

from pyoxigraph import Store


def main(path, query_file, count):
    query = Path(query_file).read_text()
    store = Store.read_only(path)
    for _ in range(int(count)):
        start = time.perf_counter_ns()
        iris = [str(row["o"]) for row in store.query(query)]
        elapsed = time.perf_counter_ns() - start
        print(elapsed, *iris, sep="\t")


if __name__ == "__main__":
    main(*sys.argv[1:])
