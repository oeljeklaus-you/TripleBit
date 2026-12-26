"""Exact guarded synthetic native recorded-child lifecycle attribution.

Private generated CLI only, no runtime source/default changes. The actual
HTTP observer, grid oracle, receipt, held-gate and lost-reply controls
are inherited from the concurrent phase diagnostic.
"""
import json
from pathlib import Path

import benchmark_concurrent_http_attribution as prior
from sustained_grid_pilot import Trial, ROOT, digest

SOURCE = "3df1a4a43427be919e728f2ac0a9a00983f18855"
NATIVE_TREE = "0501882503b437656fa193d5a100538eb6dac150"
# Exact private generated executable digest inserted after independent
# CLI-only compilation; the product executable is not instrumented.
BINARY_SHA = "fcbefcccf4f382eafadc82d533ef06de4489c5a412b9f10d7149e5470f6cb02f"
LABELS = {"worker_entry", "frame_ready", "update_enter", "update_exit",
          "receipt_lookup", "receipt_lookup_complete", "open_graph", "opened_graph",
          "stage_wal", "staged_wal", "head_lock_acquire", "head_lock_acquired",
          "validated", "conflict", "published", "receipt_staged", "head_staged",
          "components_synced"}


def intervals(events, start, end):
    pairs = []
    pending = None
    for name, time, wal in events:
        if name == start:
            assert pending is None
            pending = time
        elif name == end:
            assert pending is not None and pending <= time
            pairs.append((pending, time))
            pending = None
    assert pending is None
    return pairs


def decode_native(line):
    parts = line.split()
    assert parts[0] == "TB_RECORDED_NATIVE"
    pid, returned, overflow, n = map(int, parts[1:5])
    assert pid > 0 and returned in (0, 1) and overflow == 0 and 4 <= n <= 64
    assert len(parts) == 5 + 3 * n
    events = [(parts[i], int(parts[i+1]), int(parts[i+2])) for i in range(5, len(parts), 3)]
    assert all(name in LABELS and 0 <= wal <= 1000 for name, _, wal in events)
    assert [e[1] for e in events] == sorted(e[1] for e in events)
    assert [e[0] for e in events[:3]] == ["worker_entry", "frame_ready", "update_enter"]
    assert events[-1][0] == "update_exit"
    return pid, bool(returned), events


class NativeArm(prior.ProfileArm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.record("native_probe_manifest", source=SOURCE, binary_sha256=BINARY_SHA,
                    runner_sha256=digest(Path(__file__)),
                    probe_header_sha256=digest(ROOT / "tests/native_recorded_phase_probe.hpp"),
                    generator_sha256=digest(ROOT / "tests/prepare_native_recorded_phase_probe.py"),
                    pid_observer_sha256=digest(ROOT / "tests/http_native_recorded_phase_observer.py"))

    def launch(self, argv, **kwargs):
        argv = list(argv)
        if "triplebit_http.server" in argv:
            argv[argv.index("--workers") + 1] = "7"
            argv[argv.index("--queue-size") + 1] = "4"
            argv.remove("--dataset-reuse-default-reads")
            pos = argv.index("triplebit_http.server")
            assert argv[pos - 1] == "-m"
            argv[pos - 1:pos + 1] = [ROOT / "tests/http_native_recorded_phase_observer.py"]
        return Trial.launch(self, argv, **kwargs)

    def validate_traces(self):
        traces = super().validate_traces()
        pid_map, native = {}, {}
        for line in (self.logs / "server.log").read_text(errors="replace").splitlines():
            if line.startswith("TB_RECORDED_PID "):
                data = json.loads(line[len("TB_RECORDED_PID "):])
                assert set(data) == {"id", "pid"} and data["pid"] not in pid_map
                assert data["id"] is None or data["id"] in traces
                pid_map[data["pid"]] = data["id"]
            elif line.startswith("TB_RECORDED_NATIVE "):
                pid, returned, events = decode_native(line)
                assert pid not in native
                native[pid] = (returned, events)
        assert pid_map.keys() == native.keys()
        fresh = replays = failed = untraced = 0
        for pid, (returned, events) in native.items():
            identifier = pid_map[pid]
            names = [e[0] for e in events]
            lookup = intervals(events, "receipt_lookup", "receipt_lookup_complete")
            opens = intervals(events, "open_graph", "opened_graph")
            assert 1 <= len(lookup) <= 3
            if "published" in names:
                fresh += 1
                assert returned and len(lookup) == 3 and len(opens) == 2
                assert names.count("head_lock_acquire") == names.count("head_lock_acquired") == 1
                assert names.count("stage_wal") == names.count("staged_wal") == 1
                assert names.count("validated") == names.count("published") == 1
            elif returned:
                replays += 1
                assert len(lookup) == 1 and not opens
            else:
                failed += 1
            if identifier is None:
                # Exactly one direct raw lost-ack control, not a timed sample.
                untraced += 1
                assert returned and "published" in names
            else:
                s = traces[identifier]
                assert s["recorded_child_start"] <= s["spawn_start"] <= events[0][1]
                assert s["spawn_start"] <= s["spawn_end"] <= s["recorded_child_end"]
                assert events[-1][1] <= s["recorded_child_end"]
                assert (self.traces[identifier][0] == 204) == returned
            self.record("native_trace", pid=pid, id=identifier, returned=returned, events=events)
        assert fresh == self.completed and replays == 3 and failed == 3 and untraced == 1
        self.record("native_trace_validation", total=len(native), paired=len(native)-untraced,
                    untraced_raw_lost_ack=untraced, fresh=fresh, replays=replays,
                    refused=failed, monotonic_clock=True)
        return traces


if __name__ == "__main__":
    prior.SOURCE = SOURCE
    prior.NATIVE_TREE = NATIVE_TREE
    prior.BINARY_SHA = BINARY_SHA
    prior.ProfileArm = NativeArm
    prior.main()
