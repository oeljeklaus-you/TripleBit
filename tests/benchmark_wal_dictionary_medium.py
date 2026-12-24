"""Exact recorded writes/reads across the small, medium and spilled WAL term index."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from benchmark_managed_http_mix import HOT, EMPTY, VALUE, edits, graph_update, ledger_entry, point, native
from benchmark_managed_maintenance import exact_quads, inventory

BATCH = 8
N = 128

def call(worker, opcode, body):
    start = perf_counter_ns()
    worker.stdin.write(opcode + b" " + str(len(body)).encode() + b"\n" + body)
    worker.stdin.flush()
    header = worker.stdout.readline().split()
    assert len(header) == 6 and header[0] == b"OK", header
    result = worker.stdout.read(int(header[-1]))
    assert len(result) == int(header[-1])
    return header, result, perf_counter_ns() - start

def run(old, new, root):
    points = [point(i) for i in range(65536)]
    seed = root / "seed"
    native(old, "dataset-create", seed)
    native(old, "dataset-update", seed, "-", data=(
        f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " +
        graph_update("INSERT", points + edits(BATCH, 0))).encode())
    native(old, "dataset-checkpoint", seed, "--memory-mib", "64")
    version = inventory(old, seed)
    start_proof = exact_quads(old, seed, points + edits(BATCH, 0))
    expected_final = None
    for mode in ("checkpoint16", "accumulating"):
        for trial, order in enumerate(((old, new), (new, old))):
            for arm, binary in enumerate(order):
                db = root / f"{mode}-{trial}-{arm}"
                shutil.copytree(seed, db)
                assert inventory(binary, db) == version
                assert exact_quads(binary, db, points + edits(BATCH, 0)) == start_proof
                worker = subprocess.Popen([binary, "dataset-protocol-worker", db,
                    "--bounded-data-writes", "--coordinate-writes", "--write-receipts",
                    "--memory-mib", "64", "--graph-memory-mib", "64", "--timeout-ms", "15000"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                samples = []
                try:
                    for epoch in range(1, N+1):
                        payload = (graph_update("DELETE", edits(BATCH, epoch-1)) + "; " +
                                   graph_update("INSERT", edits(BATCH, epoch) + [ledger_entry(epoch)])).encode()
                        digest = hashlib.sha256(b"TripleBit direct managed SPARQL update v1\x00" + payload).hexdigest()
                        header, body, write_ns = call(worker, b"R", (f"{epoch:032x}" + digest).encode() + payload)
                        assert header[1] == b"-" and not body
                        idx = epoch * 997 % len(points)
                        query = (f"SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{idx}> {VALUE} ?v . "
                                 f"<urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{BATCH-1}> {VALUE} ?last . }} }}").encode()
                        _, body, read_ns = call(worker, b"Q", query)
                        assert body.decode().splitlines() == ["?v\t?first\t?last",
                            f"<urn:mix:value:{idx}>\t<urn:mix:commit:{epoch}>\t<urn:mix:commit:{epoch}>"]
                        samples.append({"epoch":epoch,"write_ns":write_ns,"read_ns":read_ns})
                        if mode == "checkpoint16" and epoch % 16 == 0:
                            native(binary, "dataset-checkpoint", db, "--memory-mib", "64")
                finally:
                    worker.stdin.close()
                    assert worker.wait(timeout=15) == 0
                proof = exact_quads(binary, db, points + edits(BATCH,N) + [ledger_entry(i) for i in range(1,N+1)])
                assert expected_final is None or proof == expected_final
                expected_final = proof
                for i in range(1,N+1):
                    rec=json.loads(native(binary, "dataset-write-receipt", db, f"{i:032x}"))
                    assert (rec["status"], rec["inserted"], rec["deleted"], rec["request_id"]) == (
                        "committed", 9, 8, f"{i:032x}")
                assert native(binary, "dataset-verify", db) == b"verified\t3 graphs\n"
                depth=json.loads(native(binary, "dataset-health", db))["wal_segments"]
                print(json.dumps({"mode":mode,"trial":trial,"binary":"candidate" if binary==new else "baseline",
                    "wal_segments":depth,"receipt_count":N,"proof":proof,"samples":samples}), flush=True)
                shutil.rmtree(db)

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    args=p.parse_args()
    with TemporaryDirectory(prefix="triplebit-medium-dict-") as tmp:
        run(args.baseline.resolve(),args.candidate.resolve(),Path(tmp))
