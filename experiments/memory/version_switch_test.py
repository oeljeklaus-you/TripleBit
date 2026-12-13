"""Verify WAL rebuild, superseded builders and lease retirement over real HTTP."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from unittest.mock import patch

from http_worker_test import PRED, ask, expect_warm_payload, serving, wait_for
from metrics_test import metric
from triplebit_http import memory_explorer


def update(cli, graph, statement, *, check=True):
    return subprocess.run([cli, "dataset-update", graph, "-"],
                          input=statement.encode(), check=check, capture_output=True)


def compare(disk, fast):
    # Include incoming overlays, a deleted base edge, a loop, a new ID,
    # absent vertices, equal-length alternatives and clipped traversals.
    pairs = [("a", "d"), ("d", "a"), ("fresh", "a"), ("a", "missing"), ("b", "d")]
    cases = list(product(pairs, ("out", "in", "both"), (1, 2, 9, 100), (1, 4)))
    for (source, target), direction, edges, hops in cases:
        options = dict(source="urn:" + source, target="urn:" + target, direction=direction,
                       max_edges=edges, max_hops=hops)
        expected = ask(disk, **options)
        assert expected[0:2] == (200, "disk"), expected
        expect_warm_payload(fast, expected[2], **options)
    return len(cases)


def main():
    cli, probe, worker = (Path(x).resolve() for x in sys.argv[1:4])
    workers = []
    hold_read, entered, resume = Event(), Event(), Event()
    allow_publish = Event()
    allow_publish.set()
    forced_busy = Event()
    original_admission = memory_explorer.MemoryExplorer.query

    def admission_with_contention(explorer, args, deadline, control):
        if hold_read.is_set() and not forced_busy.is_set():
            forced_busy.set()
            # Exercise the real nonblocking admission failure, not a fake
            # response. The HTTP handler must use its version-pinned disk path.
            with explorer._lock:
                return original_admission(explorer, args, deadline, control)
        return original_admission(explorer, args, deadline, control)

    class ObservedWorker(memory_explorer._Worker):
        def __init__(self, command):
            super().__init__(command)
            workers.append(self)
            assert sum(w.child.poll() is None for w in workers) <= 2

        def warmed(self):
            # Withhold publication, not graph opening or query execution.
            if not allow_publish.is_set():
                return False
            return super().warmed()

        def query(self, frame, deadline, control):
            response = super().query(frame, deadline, control)
            if hold_read.is_set():
                entered.set()
                if not resume.wait(max(0, deadline - time.monotonic())):
                    raise TimeoutError
            return response

    with (TemporaryDirectory() as tmp, patch.object(memory_explorer, "_Worker", ObservedWorker),
          patch.object(memory_explorer.MemoryExplorer, "query", admission_with_contention)):
        graph = Path(tmp) / "graph"
        subprocess.run([probe, "verify", graph], check=True)
        with (serving(cli, graph, False, dataset=True) as disk,
              serving(cli, graph, False, dataset=True, timeout_ms=7000,
                      memory_explorer=worker, memory_predicate=PRED) as fast,
              ThreadPoolExecutor(max_workers=1) as pool):
            expected_a = ask(disk)[2]
            wait_for(lambda: ask(fast) == (200, "memory", expected_a))
            a = workers[0]
            assert ask(fast, version="1-1")[0] == 409 and a.child.poll() is None
            hold_read.set()
            try:
                # Contention may decline an otherwise-warm helper. Retry only
                # a completed, correct disk fallback for exactly A, not an
                # admitted read, an error, or a changed version.
                deadline = time.monotonic() + 4
                fallbacks = 0
                while True:
                    assert time.monotonic() < deadline, "old read did not pin A"
                    pending = pool.submit(ask, fast, version=expected_a["version"])
                    while not entered.wait(0.01) and not pending.done():
                        assert time.monotonic() < deadline, "old read did not pin A"
                    if entered.is_set():
                        assert not pending.done(), "admitted read did not keep its lease"
                        break
                    assert pending.result() == (200, "disk", expected_a)
                    fallbacks += 1
                assert forced_busy.is_set() and fallbacks > 0
                allow_publish.clear()
                update(cli, graph, f"INSERT DATA {{ <urn:a> <{PRED}> <urn:d> . }}")
                wait_for(lambda: len(workers) == 2)
                b = workers[1]
                expected_b = ask(disk)[2]
                assert len(expected_b["edges"]) == 1
                assert ask(fast) == (200, "disk", expected_b)
                assert ask(fast, version=expected_a["version"])[0] == 409
                assert a.child.poll() is None, "old admitted read was killed"
                assert metric(fast, "helpers", '{phase="retired"}') == 1
                assert metric(fast, "retirements_total", '{reason="version_changed"}') == 1
                # Supersede a paused builder without waiting for another query.
                update(cli, graph,
                       f"DELETE DATA {{ <urn:a> <{PRED}> <urn:d> . <urn:b> <{PRED}> <urn:d> . }};"
                       f"INSERT DATA {{ <urn:fresh> <{PRED}> <urn:a> . <urn:b> <{PRED}> <urn:b> ."
                       f" <urn:fresh> <{PRED}> <urn:d> . <urn:d> <{PRED}> <urn:a> . }}")
                wait_for(lambda: len(workers) == 3)
                failed_c = workers[2]
                assert b.child.poll() is not None, "superseded builder was not reaped"
                # Crash one warming helper; current reads remain on disk.
                failed_c.child.kill()
                failed_c.child.wait()
                expected_c = ask(disk)[2]
                assert expected_c["version"] not in (expected_a["version"], expected_b["version"])
                assert ask(fast) == (200, "disk", expected_c)
                hold_read.clear()
                allow_publish.set()
                # A is still leased while C becomes resident; no restart or checkpoint.
                wait_for(lambda: ask(fast) == (200, "memory", expected_c))
                assert a.child.poll() is None, "old generation vanished before its response"
                assert len(workers) == 4
                assert any(graph.glob("delta-*.txn")), "fixture did not exercise the committed WAL"
            finally:
                hold_read.clear()
                resume.set()
                allow_publish.set()
            assert pending.result(timeout=2) == (200, "memory", expected_a)
            # No HTTP traffic is needed to drop the old snapshot descriptors.
            wait_for(lambda: a.child.poll() is not None)
            assert metric(fast, "helpers", '{phase="retired"}') == 0
            assert metric(fast, "retirements_total", '{reason="version_changed"}') == 1
            assert not pending.cancelled()
            c = workers[-1]
            rolled_back = update(cli, graph,
                                 f"INSERT DATA {{ <urn:a> <{PRED}> <urn:d> . }};"
                                 "CREATE GRAPH <urn:twice>; CREATE GRAPH <urn:twice>",
                                 check=False)
            assert rolled_back.returncode != 0, rolled_back.stdout
            assert ask(disk)[2] == expected_c
            expect_warm_payload(fast, expected_c)
            assert workers[-1] is c and c.child.poll() is None
            checked = compare(disk, fast)

            # Exit an already-published worker (separate from the failed
            # builder above) and observe disk parity while its successor warms.
            allow_publish.clear()
            c.child.kill()
            c.child.wait(timeout=3)
            wait_for(lambda: metric(fast, "retirements_total", '{reason="helper_exited"}') == 1)
            assert metric(fast, "retirements_total", '{reason="version_changed"}') == 1
            assert ask(fast) == (200, "disk", expected_c)
            assert metric(fast, "helpers", '{phase="active"}') == 0
            allow_publish.set()
            expect_warm_payload(fast, expected_c)
            assert workers[-1] is not c and workers[-1].child.poll() is None
        assert all(w.child.poll() is not None for w in workers)
    print(f"PASS: version-pinned busy fallback then admitted read; A/B/C snapshots, builder and active exits, "
          f"rollback, quiet retirement, {checked} WAL path comparisons")


if __name__ == "__main__":
    main()
