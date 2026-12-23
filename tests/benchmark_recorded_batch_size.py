"""Native managed durable write batch-size sweep with exact reopened RDF and receipts."""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from benchmark_managed_http_mix import HOT, EMPTY, VALUE, graph_update, native, point
from benchmark_managed_maintenance import exact_quads, inventory


def request(worker, body):
    worker.stdin.write(b"R " + str(len(body)).encode() + b"\n" + body)
    worker.stdin.flush()
    header = worker.stdout.readline().split()
    assert len(header) == 6 and header[:2] == [b"OK", b"-"], header
    assert worker.stdout.read(int(header[-1])) == b""


def digest(data):
    return hashlib.sha256(b"TripleBit direct managed SPARQL update v1\x00" + data).hexdigest()


def percentile(values, p):
    return round(sorted(values)[(len(values)*p + 99)//100-1] / 1e6, 3)


def manifest(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.iterdir() if p.is_file()}


def run(args):
    binary = args.binary.resolve(strict=True)
    points = [point(i) for i in range(args.items)]
    def edit(i, value):
        return f"<urn:batch:item:{i}> {VALUE} <urn:batch:{value}>"
    before = [edit(i, "old") for i in range(args.edits)]
    after = [edit(i, "new") for i in range(args.edits)]
    with tempfile.TemporaryDirectory(prefix="triplebit-batch-", dir=args.scratch) as tmp:
        root = Path(tmp)
        seed = root / "seed"
        native(binary, "dataset-create", seed)
        native(binary, "dataset-update", seed, "-", data=(f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " +
               graph_update("INSERT", points+before)).encode())
        native(binary, "dataset-checkpoint", seed, "--memory-mib", "64")
        start = inventory(binary, seed)
        seed_files = manifest(seed)
        exact_quads(binary, seed, points+before)
        proof = None
        for trial in range(args.trials):
            order = [(batch, 0) for batch in args.batches]
            if args.compare_reserve is not None:
                order.append((args.batches[0], args.compare_reserve))
            if trial % 2:
                order.reverse()
            for batch, reserve in order:
                db = root / f"{trial}-{batch}-{reserve}"
                reserve_flags = ["--recorded-min-free-bytes", str(reserve)] if reserve else []
                shutil.copytree(seed, db)
                assert inventory(binary, db) == start
                worker = subprocess.Popen([str(binary), "dataset-protocol-worker", str(db),
                    "--bounded-data-writes", "--coordinate-writes", "--write-receipts", *reserve_flags,
                    "--memory-mib", "64", "--graph-memory-mib", "64", "--timeout-ms", "15000"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                latencies, receipts, maintenance_ns = [], [], 0
                started = time.perf_counter_ns()
                try:
                    for i in range(0, args.edits, batch):
                        count = min(batch, args.edits-i)
                        payload = (graph_update("DELETE", before[i:i+count]) + "; " +
                                   graph_update("INSERT", after[i:i+count])).encode()
                        assert len(payload) <= 65536
                        key = f"{i+1:032x}"
                        fingerprint = digest(payload)
                        tick = time.perf_counter_ns()
                        request(worker, (key + fingerprint).encode() + payload)
                        latencies.append(time.perf_counter_ns()-tick)
                        receipts.append((key, fingerprint, count, payload))
                        if len(receipts) % args.compact_every == 0:
                            tick = time.perf_counter_ns()
                            native(binary, "dataset-checkpoint", db, "--wal-only",
                                   "--min-wal-segments", str(args.compact_every), "--memory-mib", "64")
                            maintenance_ns += time.perf_counter_ns()-tick
                finally:
                    worker.stdin.close()
                    assert worker.wait(timeout=15) == 0
                elapsed = time.perf_counter_ns()-started
                exact = exact_quads(binary, db, points+after)
                assert proof is None or exact == proof
                proof = exact
                for key, fingerprint, count, payload in receipts:
                    receipt = json.loads(native(binary, "dataset-write-receipt", db, key))
                    assert receipt["inserted"] == count and receipt["deleted"] == count
                    assert receipt["request_id"] == key and receipt["previous_version"] != receipt["committed_version"], receipt
                # Reopen a fresh worker and replay every exact original key/digest/body.
                # The receipt lookup exposes counts and versions, not the raw digest.
                persisted = manifest(db)
                replay = subprocess.Popen([str(binary), "dataset-protocol-worker", str(db),
                    "--bounded-data-writes", "--coordinate-writes", "--write-receipts", *reserve_flags,
                    "--memory-mib", "64", "--graph-memory-mib", "64", "--timeout-ms", "15000"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                try:
                    for key, fingerprint, count, payload in receipts:
                        request(replay, (key + fingerprint).encode() + payload)
                finally:
                    replay.stdin.close()
                    assert replay.wait(timeout=15) == 0
                assert manifest(db) == persisted
                assert native(binary, "dataset-verify", db) == b"verified\t3 graphs\n"
                assert manifest(seed) == seed_files
                depth = json.loads(native(binary,"dataset-health",db))["wal_segments"]
                result = dict(trial=trial,batch=batch,transactions=len(receipts),
                    logical_replacements=args.edits,physical_triple_changes=2*args.edits,
                    total_wall_ms=round(elapsed/1e6,3),maintenance_ms=round(maintenance_ns/1e6,3),
                    txn_p50_ms=percentile(latencies,50),txn_p95_ms=percentile(latencies,95),
                    replacements_per_second=round(args.edits/(elapsed/1e9),2),wal_depth=depth,
                    reopened=exact)
                if args.compare_reserve is not None:
                    result["recorded_min_free_bytes"] = reserve
                print(json.dumps(result,sort_keys=True),flush=True)
                shutil.rmtree(db)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--items", type=int,default=262144)
    parser.add_argument("--edits", type=int,default=1024)
    parser.add_argument("--batches",type=int,nargs="+",default=[8,32,128])
    parser.add_argument("--trials",type=int,default=2)
    parser.add_argument("--compact-every",type=int,default=16)
    parser.add_argument("--scratch",type=Path,default=Path("/tmp"))
    parser.add_argument("--compare-reserve",type=int,metavar="N",
                        help="compare disabled and enabled recorded reserve at one batch size")
    args=parser.parse_args()
    if min(args.items,args.edits,args.trials,args.compact_every,*args.batches)<=0:
        parser.error("positive sizes required")
    if args.compare_reserve is not None and (len(args.batches) != 1 or not 1 <= args.compare_reserve <= 2**63-1):
        parser.error("--compare-reserve requires exactly one batch size and positive reserved bytes")
    run(args)
