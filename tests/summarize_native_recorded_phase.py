"""Disjoint per-child native update phases; nested probes kept separate."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from summarize_concurrent_http_attribution import summary
from benchmark_native_recorded_phase import intervals


def dissect(trace, server):
    events = trace["events"]
    stamps = defaultdict(list)
    for name, time, _ in events:
        stamps[name].append(time)

    def one(name):
        assert len(stamps[name]) == 1
        return stamps[name][0]
    lookups = intervals(events, "receipt_lookup", "receipt_lookup_complete")
    opens = intervals(events, "open_graph", "opened_graph")
    assert len(lookups) == 3 and len(opens) == 2
    e = dict(server["events"])
    start, end = e["recorded_child_start"], e["recorded_child_end"]
    a, b, c = lookups
    graph_open = sum(end - start for start, end in opens)
    apply = one("stage_wal") - b[1]
    stages = {
        "parent_to_worker_entry": one("worker_entry") - start,
        "worker_entry_to_frame": one("frame_ready") - one("worker_entry"),
        "frame_to_update": one("update_enter") - one("frame_ready"),
        "update_to_first_lookup": a[0] - one("update_enter"),
        "first_receipt_lookup": a[1] - a[0],
        "between_lookup1_and_lookup2": b[0] - a[1],
        "pinned_receipt_lookup": b[1] - b[0],
        "graph_open": graph_open,
        "remaining_apply": apply - graph_open,
        "stage_wal": one("staged_wal") - one("stage_wal"),
    }
    if "receipt_staged" in stamps:
        stages["receipt_staging_interval"] = one("receipt_staged") - one("staged_wal")
        stages["head_staging_interval"] = one("head_staged") - one("receipt_staged")
        stages["pre_head_lock_other"] = one("head_lock_acquire") - one("head_staged")
        profile = "pre_staged_receipt"
    else:
        stages["pre_head_lock_other"] = one("head_lock_acquire") - one("staged_wal")
        profile = "first_migration"
    stages.update({
        "head_lock_wait": one("head_lock_acquired") - one("head_lock_acquire"),
        "locked_read_before_lookup": c[0] - one("head_lock_acquired"),
        "locked_receipt_lookup": c[1] - c[0],
        "locked_validation_after_lookup": one("validated") - c[1],
        "publish_components_interval": one("components_synced") - one("validated"),
        "publish_head_interval": one("published") - one("components_synced"),
        "publish_return_cleanup": one("update_exit") - one("published"),
        "update_exit_to_parent_done": end - one("update_exit"),
    })
    assert min(stages.values()) >= 0
    assert sum(stages.values()) == end - start
    return profile, stages, end - start


def summarize(rows):
    clients = {r["id"]: r for r in rows if r["kind"] == "client_trace"}
    servers = {r["id"]: r for r in rows if r["kind"] == "server_trace"}
    native = {r["id"]: r for r in rows if r["kind"] == "native_trace" and r["id"] is not None}
    classes = defaultdict(list)
    for identifier, client in clients.items():
        if client["route"] != "recorded" or client["phase"] != "mixed":
            continue
        trace = native[identifier]
        assert trace["returned"] and client["status"] == 204
        profile, stages, child = dissect(trace, servers[identifier])
        classes[profile].append((stages, child))
    held = next(r for r in rows if r["kind"] == "held_native_gate")
    matching = []
    for trace in native.values():
        lookup = intervals(trace["events"], "receipt_lookup", "receipt_lookup_complete")
        if len(lookup) >= 2 and lookup[0][1] <= held["start_ns"] <= held["release_ns"] <= lookup[1][0]:
            matching.append((trace, lookup))
    assert len(matching) == 1
    trace, lookup = matching[0]
    assert clients[trace["id"]]["phase"] == "control"
    yield {"held_control": {"id": trace["id"], "hold_ns": held["release_ns"] - held["start_ns"],
                             "between_lookup1_and_lookup2_ns": lookup[1][0] - lookup[0][1]}}
    for profile, samples in sorted(classes.items()):
        names = samples[0][0].keys()
        assert all(x[0].keys() == names for x in samples)
        ordered = sorted(samples, key=lambda r: r[1])
        tail = ordered[int(.95 * len(samples)):]
        yield {"profile": profile, "child": summary([r[1] for r in samples]),
               "phase_distribution": {k: summary([r[0][k] for r in samples]) for k in names},
               "top_child_items": len(tail),
               "largest_disjoint_phase_in_top_5_percent": dict(Counter(max(r[0], key=r[0].get) for r in tail))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    a = p.parse_args()
    opening = gzip.open if a.raw.suffix == ".gz" else open
    with opening(a.raw, "rt") as f:
        rows = [json.loads(line) for line in f]
    for item in summarize(rows):
        print(json.dumps(item, sort_keys=True))


if __name__ == "__main__":
    main()
