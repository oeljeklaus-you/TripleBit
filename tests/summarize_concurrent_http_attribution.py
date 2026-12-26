"""Summarize disjoint synthetic HTTP wire phases and nested child spans.

No comparison or production conclusions. Exact one-to-one trace/sample
associations and per-sample sums are mandatory, not differences of medians.
"""
import argparse
from collections import defaultdict, Counter
import gzip
import json
import math
from pathlib import Path


def summary(values):
    values = sorted(values)
    def quantile(p):
        return round(values[math.ceil(len(values) * p) - 1] / 1e6, 3)
    return {"n": len(values), "p50_ms": quantile(.5), "p95_ms": quantile(.95),
            "p99_ms": quantile(.99) if len(values) >= 100 else None}


def summarize(rows):
    clients = {r["id"]: r for r in rows if r["kind"] == "client_trace"}
    servers = {r["id"]: r for r in rows if r["kind"] == "server_trace"}
    assert len(clients) == len(servers) and set(clients) == set(servers)
    measured = {r["start_ns"]: r for r in rows if r["kind"] == "sample"}
    classes = defaultdict(list)
    for identifier, c in clients.items():
        if c["phase"] != "mixed":
            continue
        r = measured[c["start_ns"]]
        assert r["end_ns"] == c["end_ns"]
        e = dict(servers[identifier]["events"])
        assert c["status"] == servers[identifier]["status"]
        route = "managed" if "managed_submit" in e else "dispatch"
        begin, end = e[route + "_enter"], e[route + "_leave"]
        gate = e["writer_gate_acquired"] - e["writer_gate_acquire"] if "writer_gate_acquire" in e else 0
        protocol = e["protocol_end"] - e["protocol_start"] if route == "dispatch" else 0
        managed = end - begin if route == "managed" else 0
        phases = {
            "client_to_accept": e["accepted"] - c["start_ns"],
            "connection_queue": e["handler_enter"] - e["accepted"],
            "headers_and_auth": e["headers_parsed"] - e["handler_enter"],
            "pre_engine": e[route + "_submit"] - e["headers_parsed"],
            "engine_queue": begin - e[route + "_submit"],
            "service_writer_gate": gate,
            "protocol_exchange": protocol,
            "managed_cli_exchange": managed,
            "other_engine": end - begin - gate - protocol - managed,
            "post_engine_to_reply": e["response_headers_start"] - end,
            "reply_to_client": c["end_ns"] - e["response_headers_start"],
        }
        assert min(phases.values()) >= 0
        assert sum(phases.values()) == c["duration_ns"] == r["duration_ns"]
        nested = e["recorded_child_end"] - e["recorded_child_start"] if "recorded_child_start" in e else None
        assert nested is None or 0 <= nested <= protocol
        classes[r["shape"]].append((phases, nested, c["duration_ns"]))
    for shape, items in sorted(classes.items()):
        names = items[0][0].keys()
        ordered = sorted(items, key=lambda x: x[2])
        tail = ordered[math.floor(.95 * len(ordered)):]
        dominates = Counter(max(phases, key=phases.get) for phases, _, _ in tail)
        yield {"shape": shape, "wire": summary([x[2] for x in items]),
               "phase_distribution": {k: summary([x[0][k] for x in items]) for k in names},
               "tail_items": len(tail), "largest_phase_in_top_5_percent": dict(dominates),
               "nested_recorded_child": summary([x[1] for x in items if x[1] is not None])
               if any(x[1] is not None for x in items) else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    a = p.parse_args()
    open_file = gzip.open if a.raw.suffix == ".gz" else open
    with open_file(a.raw, "rt") as f:
        rows = [json.loads(line) for line in f]
    for item in summarize(rows):
        print(json.dumps(item, sort_keys=True))


if __name__ == "__main__":
    main()
