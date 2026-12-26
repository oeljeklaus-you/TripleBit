"""One guarded synthetic concurrent diagnostic with exact RDF/receipts.

Uses the existing fixed-offer independent grid oracle and race/loss controls,
with scope-only reads. Tiny and 100K runs are distinct. Not a speed comparison.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Thread
from time import perf_counter_ns, monotonic, sleep

from benchmark_same_graph_reuse_fixed_offer import Arm, manifest, TOTAL_LIMIT
from sustained_grid_pilot import Trial, ROOT, digest, DISK_CAP, FREE_MIN, body

SOURCE = "c2b380d5e8daf6f308ae814b3a645010e6c3921e"
NATIVE_TREE = "5b246106959ce604326d8a773d0d39027bf5937c"
PYTHON_TREE = "a142e7550ef80a7c76bc3ec1b1019793d8241746"
BINARY_SHA = "7b9dc8404b6adf075fd072cd3a95b403f1c3e470e48bf7cb15f1bb460a30823b"
PREFIX = "TB_CONCURRENT_PHASE "


class ProfileArm(Arm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace_number = 0
        self.traces = {}

    def launch(self, argv, **kwargs):
        argv = list(argv)
        if "triplebit_http.server" in argv:
            pos = argv.index("--workers")
            argv[pos + 1] = "7"
            pos = argv.index("--queue-size")
            argv[pos + 1] = "4"
            argv.remove("--dataset-reuse-default-reads")
            pos = argv.index("triplebit_http.server")
            assert argv[pos - 1] == "-m"
            argv[pos - 1:pos + 1] = [ROOT / "tests/http_concurrent_phase_observer.py"]
        return Trial.launch(self, argv, **kwargs)

    def request(self, url, method, path, role, *, payload=None, headers=None):
        with self.lock:
            self.trace_number += 1
            assert self.trace_number < 10000
            trace = f"diag-{self.trace_number:08d}"
        result = super().request(url, method, path, role, payload=payload,
                                 headers={**(headers or {}), "X-TB-Private-Diagnostic": trace})
        status, _, _, timing = result
        ns, started, ended = timing
        if path == "/v1/sparql":
            route = "sparql"
        elif path == "/v1/recorded-sparql":
            route = "recorded"
        elif path == "/v1/graphs":
            route = "catalog"
        elif path.startswith("/v1/data?"):
            route = "pin"
        elif path.startswith("/v1/write-receipts"):
            route = "receipt"
        else:
            raise AssertionError("unexpected synthetic route")
        with self.lock:
            assert trace not in self.traces
            self.traces[trace] = (status, started, ended)
        self.record("client_trace", id=trace, route=route, phase=self.phase, status=status,
                    start_ns=started, end_ns=ended, duration_ns=ns)
        return result

    def race_and_loss(self, url, version):
        # Deterministic native admission control on a traced fresh write.
        # Only a synthetic fixture's own WRITERS file is held; no arbitrary
        # process/lock inspection. Keep the lock 200ms after HTTP-WRITER
        # coordination actually owns the operation. A successful receipt
        # followed by the inherited controls qualifies exact final RDF.
        old = self.writes
        with (self.db / "WRITERS").open("rb") as hold:
            fcntl.flock(hold, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with ThreadPoolExecutor(max_workers=1) as pool:
                submitted = pool.submit(self.write, url, old + 1, version)
                try:
                    until = monotonic() + 5
                    while True:
                        try:
                            with (self.db / "HTTP-WRITER").open("rb") as gate:
                                fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
                        except BlockingIOError:
                            break
                        except FileNotFoundError:
                            pass
                        assert monotonic() < until and not submitted.done()
                        sleep(.01)
                    held_start = perf_counter_ns()
                    sleep(.2)
                    assert not submitted.done()
                    released = perf_counter_ns()
                finally:
                    fcntl.flock(hold, fcntl.LOCK_UN)
                result = submitted.result(timeout=35)
        self.record("held_native_gate", start_ns=held_start, release_ns=released,
                    receipt=result, blocked_until_release=True)
        # Existing controls work at the next exact epoch and their own IDs;
        # timed offered counts have already been captured before this change.
        self.writes = old + 1
        return super().race_and_loss(url, result["committed_version"])

    def validate_traces(self):
        records = {}
        for line in (self.logs / "server.log").read_text(errors="replace").splitlines():
            if line.startswith(PREFIX):
                trace = json.loads(line[len(PREFIX):])
                assert set(trace) == {"events", "overflow", "id", "status"}
                identifier = trace["id"]
                assert identifier in self.traces and identifier not in records and not trace["overflow"]
                assert trace["status"] == self.traces[identifier][0]
                events = dict(trace["events"])
                assert len(events) == len(trace["events"])  # this workload has one operation per request
                assert len(events) <= 48
                assert [x[1] for x in trace["events"]] == sorted(x[1] for x in trace["events"])
                _, client_start, client_end = self.traces[identifier]
                assert client_start <= events["accepted"] <= events["handler_submit"] <= events["handler_enter"]
                assert events["handler_enter"] <= events["headers_parsed"] <= events["response_headers_start"] <= events["connection_finished"]
                assert events["response_headers_start"] <= client_end
                if "dispatch_submit" in events:
                    assert events["dispatch_submit"] <= events["dispatch_enter"] <= events["protocol_measure_start"]
                    assert events["protocol_measure_start"] <= events["protocol_start"] <= events["protocol_end"] <= events["protocol_measure_end"] <= events["dispatch_leave"]
                if "writer_gate_acquire" in events:
                    assert events["dispatch_enter"] <= events["writer_gate_acquire"] <= events["writer_gate_acquired"]
                    assert events["writer_gate_acquired"] <= events["protocol_measure_start"] <= events["writer_gate_released"]
                if "recorded_child_start" in events:
                    assert events["protocol_start"] <= events["recorded_child_start"] <= events["recorded_child_end"] <= events["protocol_end"]
                if "managed_submit" in events:
                    assert events["managed_submit"] <= events["managed_enter"] <= events["managed_leave"]
                records[identifier] = events
                self.record("server_trace", **trace)
        assert set(records) == set(self.traces), ("unpaired synthetic traces", len(records), len(self.traces))
        self.record("trace_validation", paired=len(records), overflow=0, ordering=True)
        return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--logs", type=Path, required=True)
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args()
    binary = a.binary.resolve()
    assert digest(binary) == BINARY_SHA
    for sub, tree in (("src", NATIVE_TREE), ("python", PYTHON_TREE)):
        assert subprocess.check_output(["git", "rev-parse", f"HEAD:{sub}"], cwd=ROOT, text=True).strip() == tree
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "src", "python"], cwd=ROOT, text=True)
    assert shutil.disk_usage(a.scratch).free >= DISK_CAP + FREE_MIN
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    assert os.sched_getaffinity(0) == {0, 1, 2, 3}
    a.logs.mkdir(exist_ok=False)
    started = monotonic()
    with a.output.open("x") as out, tempfile.TemporaryDirectory(prefix="tb-http-attribution-", dir=a.scratch) as temp:
        root = Path(temp)
        seed_dir = root / "seed"; seed_dir.mkdir(mode=0o700)
        logs = a.logs / "seed"; logs.mkdir()
        rows, writes = (10_000, 4) if a.smoke else (100_000, 60)
        seed = Trial(binary, seed_dir, out, logs, "4-8", rows, writes)
        seed.deadline = min(seed.deadline, started + TOTAL_LIMIT)
        seed.record("experiment", product_source=SOURCE, native_tree=NATIVE_TREE, python_tree=PYTHON_TREE,
                    binary_sha256=BINARY_SHA, harness_sha256=digest(Path(__file__)),
                    observer_sha256=digest(ROOT / "tests/http_concurrent_phase_observer.py"),
                    rows=rows, writes=writes, smoke=a.smoke, reuse=False, observed=True)
        sampler = Thread(target=seed.monitor, daemon=True); sampler.start()
        try:
            version = seed.initialize()
            frozen = manifest(seed.db)
        finally:
            seed.stop.set(); sampler.join(timeout=3)
        arm_dir = root / "arm"; arm_dir.mkdir(mode=0o700)
        arm_logs = a.logs / "arm"; arm_logs.mkdir()
        arm = ProfileArm(binary, arm_dir, out, arm_logs, "4-8", rows, writes,
                         reuse=False, arm_index=0, smoke=a.smoke)
        arm.deadline = min(arm.deadline, started + TOTAL_LIMIT)
        result = arm.qualify(seed, version, frozen)
        trace = arm.validate_traces()
        # A traced recorded POST must physically encompass the deterministic
        # native gate hold; this establishes correct child-span attribution,
        # not a decomposition into hash/replay/commit.
        out.flush()
        with a.output.open() as read:
            rows_json = [json.loads(line) for line in read]
        held = next(r for r in rows_json if r["kind"] == "held_native_gate")
        spanning = [x for x in trace.values() if "recorded_child_start" in x
                    and x["recorded_child_start"] <= held["start_ns"]
                    and x["recorded_child_end"] >= held["release_ns"]]
        assert len(spanning) == 1
        assert manifest(seed.db) == frozen
        seed.record("experiment_done", exact_final=result, paired=len(trace),
                    held_gate_child_span=True, seed_unchanged=True, elapsed_s=monotonic()-started)
    print("Concurrent observer exact workload completed; no speed comparison", flush=True)


if __name__ == "__main__":
    main()
