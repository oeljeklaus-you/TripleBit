#!/usr/bin/env python3
"""Fixed offered persistent HTTP comparison; recorded vs ordinary update acks."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import perf_counter_ns, monotonic, sleep

sys.path.append(str(Path(__file__).resolve().parent))
from benchmark_managed_http_mix import HOT, EMPTY, VALUE, edits, graph_update, ledger_entry, measure_ms, native, point, slot_offsets
from benchmark_managed_maintenance import exact_quads
from benchmark_recorded_wal_mix import host
from installed_http_crash_receipts import service
from bsbm_reads import OX_SHA, require

NS = 1_000_000_000
BATCH = 8


@contextmanager
def ox_service(exe, db):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with TemporaryDirectory() as work, (Path(work) / "server.log").open("w+b") as log:
        proc = subprocess.Popen([exe, "serve", "--location", db, "--bind", f"127.0.0.1:{port}",
                                 "--timeout-s", "15"], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                start_new_session=True)
        try:
            end = monotonic() + 30
            while proc.poll() is None and monotonic() < end:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except OSError:
                    sleep(.05)
            else:
                log.seek(0)
                raise RuntimeError(f"Oxigraph readiness failed: {log.read()[-2000:]!r}")
            yield proc, port
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)


def run(binary, launcher, ox, root, args):
    from triplebit_http import __file__ as wheel_module
    assert Path(wheel_module).is_relative_to(sys.prefix)
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve()
    points = [point(i) for i in range(args.items)]
    initial = points + edits(BATCH, 0)
    seeds = {e: root / ("seed-" + e) for e in ("triplebit", "oxigraph")}
    native(binary, "dataset-create", seeds["triplebit"])
    native(binary, "dataset-update", seeds["triplebit"], "-", data=(
        f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", initial)).encode("ascii"))
    native(binary, "dataset-checkpoint", seeds["triplebit"], "--memory-mib", "64")
    if args.receipt_limit != 1024:
        native(binary, "dataset-write-receipt-limit", seeds["triplebit"], str(args.receipt_limit))
    source = root / "seed.nq"
    source.write_text("".join(f"{triple} {HOT} .\n" for triple in initial), encoding="ascii")
    native(ox, "load", "--location", seeds["oxigraph"], "--file", source)
    # Graph roster is not inferred from N-Quads: register the empty named graph separately.
    native(ox, "update", "--location", seeds["oxigraph"], "--update", f"CREATE GRAPH {EMPTY}")
    auth = root / "auth.json"
    token = secrets.token_urlsafe(32)
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"version": 1, "tokens": [{"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}, stream)
    common = ("--workers", "4", "--memory-mib", "64", "--timeout-ms", "15000")
    maintenance = ("--dataset-auto-wal-compact-segments", str(args.threshold),
                   "--dataset-auto-wal-compact-interval-ms", "1000",
                   "--dataset-auto-wal-compact-timeout-ms", "5000")

    def start_service(engine, db):
        return service(launcher, binary, db, auth, True, extra_flags=common + maintenance) if engine == "triplebit" else ox_service(ox, db)

    def call(engine, port, method, path, data=None, kind=None, key=None):
        headers = {"Connection": "close"}
        if engine == "triplebit":
            headers["Authorization"] = f"Bearer {token}"
            if key:
                headers["X-TripleBit-Write-ID"] = key
        if kind:
            headers["Content-Type"] = "application/sparql-" + kind
        if kind == "query":
            headers["Accept"] = "application/sparql-results+json"
        conn = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            conn.request(method, path, data, headers)
            reply = conn.getresponse()
            raw = reply.read(65537)
            assert len(raw) <= 65536
            if engine == "triplebit":
                assert reply.getheader("X-TripleBit-API-Version") == "1"
            return reply.status, raw
        finally:
            conn.close()

    def query(engine, port, i):
        q = (f"SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{i}> {VALUE} ?v . "
             f"<urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{BATCH-1}> {VALUE} ?last . }} }}")
        status, raw = call(engine, port, "POST", "/v1/sparql" if engine == "triplebit" else "/query", q.encode(), "query")
        if engine == "triplebit" and status == 503 and json.loads(raw)["code"] == "busy":
            return None
        assert status == 200, (engine, status, raw[:500])
        value = json.loads(raw)
        assert value["head"]["vars"] == ["v", "first", "last"]
        rows = value["results"]["bindings"]
        assert len(rows) == 1
        row = rows[0]
        assert row["v"] == {"type":"uri","value":f"urn:mix:value:{i}"} and row["first"] == row["last"]
        term = row["first"]
        prefix = "urn:mix:commit:"
        assert term["type"] == "uri" and term["value"].startswith(prefix)
        return int(term["value"][len(prefix):])

    def write(engine, port, n):
        body = (graph_update("DELETE", edits(BATCH, n-1)) + "; " + graph_update("INSERT", edits(BATCH, n) + [ledger_entry(n)])).encode()
        status, raw = call(engine, port, "POST", "/v1/sparql" if engine == "triplebit" else "/update", body, "update", f"{n:032x}")
        if status == 204:
            assert not raw
            return "confirmed"
        if engine == "triplebit":
            if status == 503 and json.loads(raw)["code"] == "busy":
                return "busy"
            if status == 409 and json.loads(raw)["code"] == "conflict":
                assert json.loads(raw)["write_outcome"] == "not_committed"
                return "conflict"
        raise AssertionError((engine, status, raw[:500]))

    def proof(engine, db, rows):
        if engine == "triplebit":
            return exact_quads(binary, db, rows)
        actual = sorted(native(ox, "dump", "--location", db, "--format", "nq").decode().splitlines())
        expected = sorted(f"{triple} {HOT} ." for triple in rows)
        assert actual == expected, "Oxigraph reopened RDF does not match acknowledged updates"
        return {"quads": len(actual), "sorted_rdf_sha256": hashlib.sha256(("\n".join(actual)+"\n").encode()).hexdigest()}

    def arm(engine, db, killed):
        before = proof(engine, db, initial)
        with start_service(engine, db) as (child, port):
            assert query(engine, port, 0) == 0
            host_before = host()
            times, stop = {}, Event()
            def start():
                times["start"] = perf_counter_ns()
            barrier = Barrier(args.readers+1, action=start, timeout=25)
            def client(kind, index, rate):
                barrier.wait()
                n = attempted = missed = busy = conflict = lost = 0
                latency, service_times, dispatch, observations = [], [], [], []
                offered = args.seconds * rate
                try:
                    for ordinal in range(offered):
                        if stop.is_set():
                            raise RuntimeError("peer aborted")
                        offset, expires = slot_offsets(kind,index,ordinal,rate,args.readers)
                        scheduled = times["start"] + offset
                        remaining = scheduled-perf_counter_ns()
                        if remaining > 0:
                            stop.wait(remaining/NS)
                        now = perf_counter_ns()
                        if now >= min(times["start"]+expires,times["start"]+args.seconds*NS):
                            missed+=1
                            continue
                        attempted+=1
                        try:
                            if kind=="write":
                                outcome=write(engine,port,n+1)
                                if outcome=="busy":
                                    busy+=1
                                    continue
                                if outcome=="conflict":
                                    conflict+=1
                                    continue
                                n+=1
                            else:
                                epoch=query(engine,port,(index*53+ordinal*67)%args.items)
                                if epoch is None:
                                    busy+=1
                                    continue
                                assert epoch>=n
                                n=epoch
                                observations.append(epoch)
                        except (OSError,HTTPException):
                            if kind=="write":
                                raise  # uncertain outcome never retried
                            lost+=1
                            continue
                        done=perf_counter_ns()
                        latency.append(done-scheduled)
                        service_times.append(done-now)
                        dispatch.append(now-scheduled)
                except BaseException as exc:
                    # Preserve the initiating client error before peers abort.
                    print(f"{engine} {kind} client {index}: {exc!r}", file=sys.stderr, flush=True)
                    stop.set()
                    raise
                assert offered==attempted+missed and attempted==len(latency)+busy+conflict+lost
                return {"offered":offered,"attempted":attempted,"missed":missed,"busy":busy,"conflict":conflict,
                        "transport_lost":lost,"completed":len(latency),"last_epoch":n,"latency_ns":latency,
                        "service_ns":service_times,"dispatch_ns":dispatch,"observations":observations}
            with ThreadPoolExecutor(max_workers=args.readers+1) as pool:
                futures=[pool.submit(client,"read",i,args.read_rate) for i in range(args.readers)]
                writer=pool.submit(client,"write",0,args.write_rate)
                reads=[f.result() for f in futures]
                written=writer.result()
            last=written["last_epoch"]
            assert last==written["completed"] and last>=2
            assert all(r["completed"] and all(0<=e<=last for e in r["observations"]) for r in reads)
            host_after=host()
            assert query(engine,port,args.items-1)==last
            if killed:
                os.killpg(child.pid,signal.SIGKILL)
                assert child.wait(timeout=10)==-signal.SIGKILL
        reopened=proof(engine,db,points+edits(BATCH,last)+[ledger_entry(n) for n in range(1,last+1)])
        receipts=0
        with start_service(engine,db) as (_,port):
            assert query(engine,port,0)==last
            if engine=="triplebit":
                for n in range(1,last+1):
                    status,raw=call(engine,port,"GET",f"/v1/write-receipts/{n:032x}")
                    record=json.loads(raw)
                    assert (status,record["status"],record["inserted"],record["deleted"])==(200,"committed",9,8)
                    receipts+=1
        def summary(entries):
            return {**{k:sum(e[k] for e in entries) for k in ("offered","attempted","missed","busy","conflict","transport_lost","completed")},
                    **{name:measure_ms([v for e in entries for v in e[key]],fixed=True)
                       for name,key in (("scheduled_to_complete","latency_ns"),("dispatch_to_complete","service_ns"),("scheduled_to_dispatch","dispatch_ns"))}}
        return {"engine":engine,"termination":"sigkill_after_acks" if killed else "service_exit",
                "read":summary(reads),"write":summary([written]),"start_rdf":before,"reopened":reopened,
                "receipts_verified":receipts if engine=="triplebit" else None,"host_start":host_before,"host_end":host_after}
    for trial,order in enumerate((("triplebit","oxigraph"),("oxigraph","triplebit"))):
        arms=[]
        for engine in order:
            db=root/f"{trial}-{engine}"
            shutil.copytree(seeds[engine],db)
            result=arm(engine,db,trial==1)
            arms.append(result)
            print(json.dumps({"type":"arm","trial":trial,**result}),flush=True)
            shutil.rmtree(db)
        matched=all(a[k]["offered"]==a[k]["completed"] for a in arms for k in ("read","write"))
        same=arms[0]["reopened"]==arms[1]["reopened"]
        assert arms[0]["start_rdf"]==arms[1]["start_rdf"]
        print(json.dumps({"type":"pair","trial":trial,"matched":matched and same,"same_rdf":same,"all_offers_completed":matched}),flush=True)
    print(json.dumps({"type":"final","items":args.items,"seconds":args.seconds,"readers":args.readers,
                      "read_rate":args.read_rate,"write_rate":args.write_rate,"threshold":args.threshold,
                      "receipt_limit":args.receipt_limit,
                      "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"oxigraph_sha256":OX_SHA}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("launcher",type=Path)
    p.add_argument("oxigraph",type=Path)
    p.add_argument("--items",type=int,default=65536)
    p.add_argument("--seconds",type=int,default=60)
    p.add_argument("--readers",type=int,default=2)
    p.add_argument("--read-rate",type=int,default=6)
    p.add_argument("--write-rate",type=int,default=2)
    p.add_argument("--threshold",type=int,default=32)
    p.add_argument("--receipt-limit",type=int,choices=(1024,4096),default=1024)
    a=p.parse_args()
    assert min(a.items,a.seconds,a.readers,a.read_rate,a.write_rate,a.threshold)>0
    assert a.seconds*a.write_rate<=a.receipt_limit, "offered writes exceed active receipt capacity"
    exe=a.oxigraph.resolve()
    require(exe,OX_SHA)
    with TemporaryDirectory(prefix="triplebit-reference-mixed-") as temp:
        run(a.binary.resolve(),a.launcher,exe,Path(temp),a)
