"""Verify the opt-in yielding WAL controller with native files and installed API."""
from contextlib import contextmanager
import fcntl
from http.client import HTTPConnection
import json
import math
import os
from pathlib import Path
import subprocess
import selectors
import signal
import shutil
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from triplebit_http import __file__ as wheel_module
from triplebit_http.server import Endpoint
from triplebit_http.metrics import Metrics
from triplebit_http.wal_maintenance import validate_wal_maintenance

HOT, COLD = "urn:maintenance:hot", "urn:maintenance:cold"


def cli(binary, *args, data=None):
    return subprocess.check_output([binary, *map(str,args)], input=data, timeout=60)


def wal(binary, db, graph):
    return json.loads(cli(binary,"dataset-health",db,"--graph",f"<{graph}>"))["wal_segments"]


def rdf(binary, db):
    return sorted(cli(binary,"dataset-export",db,"nquads").splitlines())


WAL = "triplebit_managed_wal_maintenance"
WORKER = "triplebit_protocol_worker"
OUTCOMES = ("compacted", "skipped", "deferred", "failed", "timeout", "budget_blocked")


def parse_metrics(body):
    return {line.rsplit(" ", 1)[0]: float(line.rsplit(" ", 1)[1])
            for line in body.decode().splitlines() if line and not line.startswith("#")}


def metric_invariants(m):
    # Scrape is one locked snapshot. The active process may start/finish
    # between separate scrapes, never between fields of this response.
    assert m[WAL + "_active"] in (0, 1)
    count = sum(m[f'{WAL}_runs_total{{result="{outcome}"}}'] for outcome in OUTCOMES)
    assert count == m[WAL + "_duration_seconds_count"]
    assert count == m[f'{WAL}_duration_seconds_bucket{{le="+Inf"}}']
    assert m[WAL + "_duration_seconds_sum"] >= 0
    for operation in ("read", "update"):
        for suffix in ("count", "sum"):
            original = m[f'{WORKER}_duration_seconds_{suffix}{{operation="{operation}"}}']
            grouped = sum(m[f'{WORKER}_wal_overlap_duration_seconds_{suffix}'
                            f'{{operation="{operation}",maintenance_overlap="{value}"}}']
                          for value in ("false", "true"))
            assert math.isclose(original, grouped, rel_tol=1e-12, abs_tol=1e-12)
    if m[WAL + "_enabled"] == 0:
        assert m[WAL + "_active"] == count == m[WAL + "_duration_seconds_sum"] == 0
        for operation in ("read", "update"):
            assert m[f'{WORKER}_wal_overlap_duration_seconds_count'
                     f'{{operation="{operation}",maintenance_overlap="true"}}'] == 0


def deterministic_metrics(root):
    # The fake clock exercises exact boundaries without timing races. Native
    # compactor operation and its real metrics are tested separately below.
    clock = [100.0]
    with patch("triplebit_http.metrics.time.monotonic", side_effect=lambda: clock[0]):
        m = Metrics()
        def snapshot():
            values = parse_metrics(m.render(root / "no-such-wal"))
            metric_invariants(values)
            return values
        # Disabled, then enabled but idle.
        obs = m.protocol_worker_start()
        clock[0] += 0.25
        m.protocol_worker_stats(False, obs[0]-0.125, obs)
        assert snapshot()[WAL + "_active"] == 0
        m.enable_wal_maintenance()
        idle = m.protocol_worker_start()
        clock[0] += 0.25
        m.protocol_worker_stats(True, idle[0], idle)
        # Start before dispatch, finish during that dispatch.
        m.wal_maintenance_begin()
        assert snapshot()[WAL + "_active"] == 1
        clock[0] += 0.25
        r = m.protocol_worker_start()
        clock[0] += 0.25
        m.wal_maintenance_result("compacted", 2)
        clock[0] += 0.25
        m.protocol_worker_stats(False, r[0], r)
        # Maintenance begins AND ends during one worker, so active at
        # either worker boundary is false but the sequence changed.
        w = m.protocol_worker_start()
        clock[0] += 0.125
        m.wal_maintenance_begin()
        clock[0] += 0.125
        m.wal_maintenance_result("skipped")
        clock[0] += 0.25
        m.protocol_worker_stats(True, w[0], w)
        # Start during a worker and remain active at completion.
        r = m.protocol_worker_start()
        m.wal_maintenance_begin()
        clock[0] += 0.5
        m.protocol_worker_stats(False, r[0], r)
        assert snapshot()[WAL + "_active"] == 1
        m.wal_maintenance_result("deferred")
        # A new worker starts after the previous attempt completed.
        w = m.protocol_worker_start()
        clock[0] += 0.25
        m.protocol_worker_stats(True, w[0], w)
        for result in ("failed", "timeout", "budget_blocked"):
            m.wal_maintenance_begin()
            clock[0] += 1
            m.wal_maintenance_result(result, budget_skipped=2 if result=="budget_blocked" else 0)
        v = snapshot()
        assert v[WAL + "_active"] == 0 and v[WAL + "_duration_seconds_count"] == 6
        assert math.isclose(v[WAL + "_duration_seconds_sum"], 4.125)
        assert v[WAL + "_graphs_compacted_total"] == 2
        assert v[WAL + "_graphs_budget_skipped_total"] == 2
        assert all(v[f'{WAL}_runs_total{{result="{result}"}}'] == 1 for result in OUTCOMES)
        assert [v[f'{WORKER}_wal_overlap_duration_seconds_count'
                  f'{{operation="{op}",maintenance_overlap="{overlap}"}}']
                for op in ("read", "update") for overlap in ("false", "true")] == [1, 2, 2, 1]
        assert math.isclose(v[f'{WORKER}_wal_overlap_duration_seconds_sum'
                              '{operation="read",maintenance_overlap="true"}'], 1.0)
    print("Deterministic WAL metrics: complete outcome timing and read/update overlap windows passed")


def metrics(port):
    conn=HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        conn.request("GET","/v1/metrics")
        response=conn.getresponse()
        assert response.status==200
        m = parse_metrics(response.read())
        metric_invariants(m)
        return m
    finally:conn.close()


def submit(port, text):
    conn=HTTPConnection("127.0.0.1",port,timeout=10)
    try:
        conn.request("POST","/v1/sparql",body=text.encode(),headers={"Content-Type":"application/sparql-update"})
        response=conn.getresponse()
        body=response.read()
        assert response.status==204 and not body,(response.status,body)
    finally:conn.close()


def wait_metric(port, result, count=1):
    name=f'triplebit_managed_wal_maintenance_runs_total{{result="{result}"}}'
    end=time.monotonic()+20
    while time.monotonic()<end:
        m=metrics(port)
        if m[name]>=count: return m
        time.sleep(.05)
    raise AssertionError((result,metrics(port)))


@contextmanager
def server(binary, db, automatic, retry=None, graph_cap=None, budget_skip=False, rotate=False):
    flags={"dataset_auto_wal_compact_segments":4,
           "dataset_auto_wal_compact_interval_ms":1000,
           "dataset_auto_wal_compact_timeout_ms":5000} if automatic else {}
    if retry is not None: flags["dataset_auto_wal_publication_retry_ms"]=retry
    if graph_cap is not None: flags["dataset_auto_wal_max_graphs_per_pass"]=graph_cap
    if budget_skip: flags["dataset_auto_wal_allow_budget_skip"]=True
    if rotate: flags["dataset_auto_wal_rotate_graphs"]=True
    with Endpoint(binary,db,updates=True,dataset=True,dataset_disk_reads=True,
                  dataset_coordinate_writes=True,dataset_bounded_data_writes=True,**flags) as endpoint:
        thread=threading.Thread(target=endpoint.serve_forever,kwargs={"poll_interval":.02})
        thread.start()
        try:yield endpoint.server_port
        finally:endpoint.shutdown();thread.join()


def publication_retry(binary, root):
    db=root/"publication-retry"
    cli(binary,"dataset-create",db)
    for i in range(4):
        cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ <urn:retry:{i}> <urn:p> <urn:o> }}".encode())
    expected=rdf(binary,db)
    command=[binary,"dataset-checkpoint",db,"--wal-only","--yield-to-writes","--timeout-ms","3000"]
    def files():
        return {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
    with (db/"WRITERS").open("a+b") as gate:
        fcntl.flock(gate,fcntl.LOCK_EX)
        before=files()
        refused=subprocess.run(command,capture_output=True,timeout=5)
        assert refused.returncode==75 and files()==before
        refused=subprocess.run([*command,"--publication-retry-ms","60"],capture_output=True,timeout=5)
        assert refused.returncode==75 and files()==before
        timed=subprocess.run([binary,"dataset-checkpoint",db,"--wal-only","--yield-to-writes",
                              "--timeout-ms","50","--publication-retry-ms","1000"],capture_output=True,timeout=5)
        assert timed.returncode!=0 and timed.returncode!=75 and files()==before
        # Busy gate stays held until the controller has entered its one pass.
        # The normal 1s interval cannot explain publication without deferral.
        with server(binary,db,True,retry=1000) as port:
            until=time.monotonic()+10
            while not metrics(port)[WAL+"_active"]:
                assert time.monotonic()<until
                time.sleep(.01)
            time.sleep(.1)
            assert files()==before
            # The directory lock occasionally collides with a nonblocking try,
            # but must remain obtainable while writer admission stays busy.
            fd=os.open(db,os.O_RDONLY)
            try:
                until=time.monotonic()+.5
                while True:
                    try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);break
                    except BlockingIOError:
                        assert time.monotonic()<until
                        time.sleep(.005)
                fcntl.flock(fd,fcntl.LOCK_UN)
            finally:os.close(fd)
            fcntl.flock(gate,fcntl.LOCK_UN)
            m=wait_metric(port,"compacted")
            assert m[WAL+'_runs_total{result="deferred"}']==0
            assert m[WAL+"_graphs_compacted_total"]==1
        assert rdf(binary,db)==expected
        assert cli(binary,"dataset-verify",db)==b"verified\t1 graphs\n"
    for bad in (0,1001,True):
        try:validate_wal_maintenance(4,None,None,dataset=True,updates=True,coordinated=True,
                                     graph_scoped=False,publication_retry_ms=bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    print("Bounded publication retry preserves staging, yields both gates, times out before mutation, and compacts on a released writer gate.")


def capped_graph_passes(binary, root):
    db=root/"graph-cap"
    cli(binary,"dataset-create",db)
    graphs=[f"urn:cap:{i:02}" for i in range(35)]
    cli(binary,"dataset-update",db,"-",data=("; ".join(f"CREATE GRAPH <{g}>" for g in graphs)).encode())
    cli(binary,"dataset-checkpoint",db)
    def insert(names,epoch):
        body=" ".join(f"GRAPH <{g}> {{ <urn:cap:s:{epoch}> <urn:p> <urn:o> }}" for g in names)
        cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ {body} }}".encode())
    for i in range(4):insert(graphs,i)
    insert([graphs[33],graphs[34]],4)
    insert([graphs[34]],5)
    expected=rdf(binary,db)
    head=(db/"HEAD").read_bytes()
    command=[binary,"dataset-checkpoint",db,"--wal-only","--yield-to-writes","--timeout-ms","10000"]
    uncapped=subprocess.run(command,capture_output=True,timeout=20)
    assert uncapped.returncode!=0 and (db/"HEAD").read_bytes()==head and rdf(binary,db)==expected
    before=json.loads(cli(binary,"dataset-checkpoint",db,"--wal-only","--dry-run","--min-wal-segments","4"))
    assert before["graph_limit_exceeded"] and len(before["eligible_graphs"])==35
    receipt=json.loads(cli(binary,"dataset-checkpoint",db,"--wal-only","--yield-to-writes","--timeout-ms","10000",
                           "--min-wal-segments","4","--max-graphs-per-pass","3","--expect-version",before["version"],"--with-receipt"))
    assert receipt["compacted_graphs"]==3 and receipt["previous_version"]==before["version"]
    assert all(wal(binary,db,g)==(1 if g in (graphs[0],graphs[33],graphs[34]) else 4) for g in graphs)
    assert rdf(binary,db)==expected
    # A second pass at the old exact catalog must not silently refresh.
    stale=subprocess.run([*command,"--max-graphs-per-pass","3","--expect-version",before["version"]],capture_output=True,timeout=20)
    assert stale.returncode==4
    for invalid in ([*command,"--max-graphs-per-pass","0"],[*command,"--max-graphs-per-pass","33"],
                    [*command,"--max-graphs-per-pass","3","--graph",f"<{graphs[1]}>"],
                    [binary,"dataset-checkpoint",db,"--wal-only","--max-graphs-per-pass","3"],
                    [*command,"--max-graphs-per-pass","3","--dry-run"]):
        assert subprocess.run(invalid,capture_output=True,timeout=10).returncode!=0
    # Background controller can make progress even when the original plan
    # exceeded the native all-or-nothing graph limit. No unrelated graph edits.
    with server(binary,db,True,retry=100,graph_cap=8) as port:
        m=wait_metric(port,"compacted",4)
        assert m[WAL+"_graphs_compacted_total"]==32
        assert m[WAL+'_runs_total{result="failed"}']==0
    assert all(wal(binary,db,g)==1 for g in graphs)
    assert rdf(binary,db)==expected and cli(binary,"dataset-verify",db)==b"verified\t36 graphs\n"
    for bad in (0,33,True):
        try:validate_wal_maintenance(4,None,None,dataset=True,updates=True,coordinated=True,
                                     graph_scoped=False,max_graphs_per_pass=bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    print("Capped WAL maintenance selects deepest chains, preserves deterministic ties, drains 35 graphs across passes, and keeps exact RDF.")


def budget_skip_passes(binary, root):
    db=root/"budget-skip"
    cli(binary,"dataset-create",db)
    big,medium,other,small=("urn:budget:big","urn:budget:medium","urn:budget:other","urn:budget:small")
    names=(big,medium,other,small)
    cli(binary,"dataset-update",db,"-",data=("; ".join(f"CREATE GRAPH <{g}>" for g in names)).encode())
    cli(binary,"dataset-checkpoint",db)
    for graph,segments,rows,size in ((big,4,300,1024),(medium,3,200,1024),(other,2,250,1024),(small,2,1,20)):
        for epoch in range(segments):
            triples=" ".join(f'<urn:budget:s:{epoch}:{i}> <urn:p> "{("x"*size)}" .' for i in range(rows))
            cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <{graph}> {{ {triples} }} }}".encode())
    original=rdf(binary,db)
    command=[binary,"dataset-checkpoint",db,"--wal-only","--yield-to-writes","--timeout-ms","20000",
             "--min-wal-segments","2","--max-graphs-per-pass","4"]
    def files():
        return {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
    before=files()
    strict=subprocess.run(command,capture_output=True,timeout=30)
    assert strict.returncode!=0 and b"exceeds 1 MiB" in strict.stderr and files()==before
    plan=json.loads(cli(binary,"dataset-checkpoint",db,"--wal-only","--dry-run"))
    opt=[*command,"--allow-budget-skip","--with-receipt"]
    first=json.loads(cli(binary,*opt[1:],"--expect-version",plan["version"]))
    assert first["status"]=="compacted" and first["compacted_graphs"]==2 and first["budget_skipped_graphs"]==2
    assert first["previous_version"]==plan["version"]
    assert [wal(binary,db,g) for g in names]==[4,1,2,1]
    assert rdf(binary,db)==original
    second=json.loads(cli(binary,*opt[1:],"--expect-version",first["committed_version"]))
    assert second["status"]=="compacted" and second["compacted_graphs"]==1 and second["budget_skipped_graphs"]==1
    assert [wal(binary,db,g) for g in names]==[4,1,1,1] and rdf(binary,db)==original
    before=files()
    blocked=json.loads(cli(binary,*opt[1:],"--expect-version",second["committed_version"]))
    assert blocked["status"]=="budget_blocked" and blocked["compacted_graphs"]==0 and blocked["budget_skipped_graphs"]==1
    assert blocked["previous_version"] is None and blocked["committed_version"] is None and files()==before
    # Refill two cooler graphs so the installed controller demonstrates
    # partial progress even though the deepest graph remains oversized.
    for epoch in range(7,10):
        for g in (small,other):
            cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <{g}> {{ <urn:more:{epoch}> <urn:p> <urn:o> }} }}".encode())
    expected=rdf(binary,db)
    rotating=root/"budget-skip-rotate"
    shutil.copytree(db,rotating)
    with server(binary,rotating,True,graph_cap=1,budget_skip=True,rotate=True) as port:
        blocked=wait_metric(port,"budget_blocked")
        assert blocked[WAL+"_graphs_budget_skipped_total"]>=1
        m=wait_metric(port,"compacted",2)
        assert m[WAL+"_graphs_compacted_total"]>=2
    assert wal(binary,rotating,big)==4 and wal(binary,rotating,small)==wal(binary,rotating,other)==1
    assert rdf(binary,rotating)==expected
    with server(binary,db,True,retry=100,graph_cap=4,budget_skip=True) as port:
        first_metrics=wait_metric(port,"compacted")
        assert first_metrics[WAL+"_graphs_budget_skipped_total"]>=1
        blocked_metrics=wait_metric(port,"budget_blocked")
        assert blocked_metrics[WAL+"_graphs_compacted_total"]==2
        assert blocked_metrics[WAL+"_graphs_budget_skipped_total"]>=2
        assert blocked_metrics[WAL+'_runs_total{result="failed"}']==0
    assert wal(binary,db,big)==4 and wal(binary,db,small)==wal(binary,db,other)==1
    assert rdf(binary,db)==expected and cli(binary,"dataset-verify",db)==b"verified\t5 graphs\n"
    # Do not skip other errors. A corrupted selected WAL remains a failure.
    bad=root/"budget-skip-corrupt"
    cli(binary,"dataset-create",bad)
    for epoch in range(2):
        cli(binary,"dataset-update",bad,"-",data=f"INSERT DATA {{ <urn:bad:{epoch}> <urn:p> <urn:o> }}".encode())
    cli(binary,"dataset-vacuum",bad)
    segment=next(bad.glob("delta-*.txn"))
    saved=segment.read_bytes(); segment.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
    head=(bad/"HEAD").read_bytes()
    result=subprocess.run([binary,"dataset-checkpoint",bad,"--wal-only","--yield-to-writes","--timeout-ms","10000",
                           "--max-graphs-per-pass","2","--allow-budget-skip"],capture_output=True,timeout=20)
    assert result.returncode!=0 and (bad/"HEAD").read_bytes()==head
    segment.write_bytes(saved)
    assert cli(binary,"dataset-verify",bad)==b"verified\t1 graphs\n"
    print("Net-byte budget skip permits exact smaller-chain progress; aggregate exhaustion and individually oversized graph reported, no-op preserves catalog.")


def rotating_graph_passes(binary, root):
    seed=root/"rotate-seed"
    cli(binary,"dataset-create",seed)
    names=[f"urn:rotate:{name}" for name in "abcd"]
    hot,cold=names[:2],names[2:]
    cli(binary,"dataset-update",seed,"-",data=("; ".join(f"CREATE GRAPH <{g}>" for g in names)).encode())
    cli(binary,"dataset-checkpoint",seed)
    def insert(db, graphs, epoch):
        triples=" ".join(f"GRAPH <{g}> {{ <urn:rotate:s:{epoch}> <urn:p> <urn:o> }}" for g in graphs)
        cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ {triples} }}".encode())
    for epoch in range(4):insert(seed,names,epoch)
    insert(seed,hot,4)
    base=root/"deepest"; candidate=root/"rotating"; automatic=root/"rotating-auto"
    for db in (base,candidate,automatic):shutil.copytree(seed,db)
    def pass_(db,offset=None):
        args=["dataset-checkpoint",db,"--wal-only","--yield-to-writes","--timeout-ms","10000",
              "--min-wal-segments","4","--max-graphs-per-pass","2","--with-receipt"]
        if offset is not None:args.extend(["--graph-window-offset",str(offset)])
        return json.loads(cli(binary,*args))
    offset=0
    for round_ in range(3):
        assert pass_(base)["compacted_graphs"]==2
        receipt=pass_(candidate,offset)
        assert receipt["compacted_graphs"]==2
        offset=receipt["next_graph_offset"]
        # Refill the hot set after each completed maintenance. The old
        # deepest-first cap can select the same two forever.
        for i in range(4):
            epoch=10+round_*4+i
            insert(base,hot,epoch);insert(candidate,hot,epoch)
        assert all(wal(binary,base,g)==4 for g in cold)
        if round_==0: assert offset==3 and all(wal(binary,candidate,g)==4 for g in cold)
        else: assert all(wal(binary,candidate,g)==1 for g in cold)
    assert rdf(binary,base)==rdf(binary,candidate) and cli(binary,"dataset-verify",candidate)==b"verified\t5 graphs\n"
    # The same rotation is used by the installed background worker; a
    # busy publication does not consume the rotation window.
    with (automatic/"WRITERS").open("a+b") as gate:
        fcntl.flock(gate,fcntl.LOCK_EX)
        with server(binary,automatic,True,graph_cap=2,rotate=True) as port:
            wait_metric(port,"deferred")
            fcntl.flock(gate,fcntl.LOCK_UN)
            wait_metric(port,"compacted")
            assert all(wal(binary,automatic,g)==1 for g in hot)
            assert all(wal(binary,automatic,g)==4 for g in cold)
            for epoch in range(30,34):insert(automatic,hot,epoch)
            wait_metric(port,"compacted",2)
            assert all(wal(binary,automatic,g)==1 for g in cold)
    assert cli(binary,"dataset-verify",automatic)==b"verified\t5 graphs\n"
    for value in (True,1,None):
        try: validate_wal_maintenance(4,None,None,dataset=True,updates=True,coordinated=True,
                                      graph_scoped=False,rotate_graphs=value)
        except ValueError:pass
        else:raise AssertionError(value)
    print("Stable-catalog rotation visits cold graphs under repeated hot refill, preserves RDF, and holds cursor on deferral.")


def run(binary, root):
    assert Path(wheel_module).is_relative_to(sys.prefix)
    deterministic_metrics(root)
    publication_retry(binary,root)
    capped_graph_passes(binary,root)
    budget_skip_passes(binary,root)
    rotating_graph_passes(binary,root)
    db=root/"live"
    cli(binary,"dataset-create",db)
    cli(binary,"dataset-update",db,"-",data=f"CREATE GRAPH <{HOT}>; CREATE GRAPH <{COLD}>".encode())
    cli(binary,"dataset-checkpoint",db)
    for i in range(6):
        cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <{HOT}> {{ <urn:hot:{i}> <urn:p> <urn:o> }} }}".encode())
    cli(binary,"dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <{COLD}> {{ <urn:cold> <urn:p> <urn:o> }} }}".encode())
    assert wal(binary,db,HOT)==6 and wal(binary,db,COLD)==1
    before=rdf(binary,db)
    old_bases={p.name:p.read_bytes() for p in db.glob("graph-*.tb")}
    head=(db/"HEAD").read_bytes()
    # Disabled is a true default: no background activity, no catalog mutation.
    with server(binary,db,False) as port:
        assert metrics(port)["triplebit_managed_wal_maintenance_enabled"]==0
        time.sleep(1.3)
        assert (db/"HEAD").read_bytes()==head
    # The external coordinating writer admission lock must make the scheduled
    # pass defer instead of publishing across a foreground writer reservation.
    lock=(db/"WRITERS").open("a+b")
    fcntl.flock(lock,fcntl.LOCK_EX)
    try:
        with server(binary,db,True) as port:
            assert metrics(port)["triplebit_managed_wal_maintenance_enabled"]==1
            deferred = wait_metric(port,"deferred")
            assert deferred[WAL + "_duration_seconds_sum"] > 0
            assert (db/"HEAD").read_bytes()==head
            fcntl.flock(lock,fcntl.LOCK_UN)
            m=wait_metric(port,"compacted")
            assert m["triplebit_managed_wal_maintenance_graphs_compacted_total"]>=1
            assert wal(binary,db,HOT)==1 and wal(binary,db,COLD)==1 and rdf(binary,db)==before
            assert old_bases=={p.name:p.read_bytes() for p in db.glob("graph-*.tb")}
            # Subsequent actual HTTP writes still commit while the worker
            # runs, and a second maintenance cycle must reduce their depth.
            for i in range(8):
                submit(port,f"INSERT DATA {{ GRAPH <{HOT}> {{ <urn:later:{i}> <urn:p> <urn:o> }} }}")
            skipped=metrics(port)['triplebit_managed_wal_maintenance_runs_total{result="skipped"}']
            wait_metric(port,"compacted",2)
            wait_metric(port,"skipped",skipped+1)
            assert wal(binary,db,HOT)<4 and wal(binary,db,COLD)==1
            m=metrics(port)
            assert m[f'{WORKER}_duration_seconds_count{{operation="update"}}'] >= 8
            assert m[WAL + "_duration_seconds_sum"] > 0
            from triplebit_http import Client
            assert Client(f"http://127.0.0.1:{port}").query(f"ASK {{ GRAPH <{HOT}> {{ <urn:later:7> <urn:p> <urn:o> }} }}")
            assert metrics(port)[f'{WORKER}_duration_seconds_count{{operation="read"}}'] >= 1
            assert m['triplebit_managed_wal_maintenance_runs_total{result="failed"}']==0
            assert m['triplebit_managed_wal_maintenance_runs_total{result="timeout"}']==0
    finally:
        lock.close()
    after=rdf(binary,db)
    expected=sorted(before+[f"<urn:later:{i}> <urn:p> <urn:o> <{HOT}> .".encode() for i in range(8)])
    assert after==expected
    final=(db/"HEAD").read_bytes()
    time.sleep(1.3)
    assert (db/"HEAD").read_bytes()==final
    assert cli(binary,"dataset-verify",db)==b"verified\t3 graphs\n"
    backup=root/"backup"; restored=root/"restored"
    cli(binary,"dataset-backup",db,backup)
    cli(binary,"dataset-restore",backup,restored)
    assert rdf(binary,restored)==expected
    # Config validation cannot turn maintenance on in read-only or uncoordinated modes.
    for args in [
        (None,1000,None,True,True,True,False),
        (1,None,None,True,True,True,False),
        (4,10,None,True,True,True,False),
        (4,None,None,False,True,True,False),
        (4,None,None,True,False,True,False),
        (4,None,None,True,True,False,False),
        (4,None,None,True,True,True,True),
    ]:
        m,i,t,d,u,c,g=args
        try:validate_wal_maintenance(m,i,t,dataset=d,updates=u,coordinated=c,graph_scoped=g)
        except ValueError:pass
        else:raise AssertionError(args)
    # Native corruption must fail closed; the controller remains alive,
    # waits the normal interval, and accepts a repaired immutable component.
    bad=root/"corrupt"
    cli(binary,"dataset-create",bad)
    cli(binary,"dataset-update",bad,"-",data=f"CREATE GRAPH <{HOT}>".encode())
    cli(binary,"dataset-checkpoint",bad)
    for i in range(4):
        cli(binary,"dataset-update",bad,"-",data=f"INSERT DATA {{ GRAPH <{HOT}> {{ <urn:bad:{i}> <urn:p> <urn:o> }} }}".encode())
    wanted=rdf(binary,bad)
    cli(binary,"dataset-vacuum",bad) # remove bootstrap's obsolete components
    bad_head=(bad/"HEAD").read_bytes()
    segment=next(bad.glob("delta-*.txn"))
    saved=segment.read_bytes()
    damaged=bytearray(saved); damaged[-1]^=1;segment.write_bytes(damaged)
    with server(binary,bad,True) as port:
        wait_metric(port,"failed")
        assert (bad/"HEAD").read_bytes()==bad_head
        segment.write_bytes(saved)
        wait_metric(port,"compacted")
        assert wal(binary,bad,HOT)==1 and rdf(binary,bad)==wanted
    try:
        validate_wal_maintenance(4,None,None,dataset=True,updates=True,coordinated=True,
                                 graph_scoped=False,resident=True)
    except ValueError:pass
    else:raise AssertionError("resident explorer opted into catalog churn")
    command_db=root/"command"
    cli(binary,"dataset-create",command_db)
    cli(binary,"dataset-update",command_db,"-",data=f"CREATE GRAPH <{HOT}>".encode())
    cli(binary,"dataset-checkpoint",command_db)
    launcher=[sys.executable,"-I","-m","triplebit_http.server",str(command_db),
              "--binary",str(binary),"--port","0","--dataset","--allow-update",
              "--dataset-disk-reads","--dataset-bounded-data-writes",
              "--dataset-auto-wal-compact-segments","2",
              "--dataset-auto-wal-compact-interval-ms","1000"]
    rejected=subprocess.run(launcher,capture_output=True,timeout=10)
    assert rejected.returncode==2 and b"coordinated writable" in rejected.stderr and not rejected.stdout
    with (root/"launcher.log").open("wb") as log:
        with subprocess.Popen([*launcher,"--dataset-coordinate-writes"],stdout=subprocess.PIPE,
                              stderr=log,start_new_session=True,text=True) as child:
            try:
                with selectors.DefaultSelector() as poll:
                    poll.register(child.stdout,selectors.EVENT_READ)
                    assert poll.select(20),"installed launcher not ready"
                url=child.stdout.readline().strip()
                assert url.startswith("http://127.0.0.1:"),url
                port=int(url.rsplit(":",1)[-1])
                for i in range(2):
                    submit(port,f"INSERT DATA {{ GRAPH <{HOT}> {{ <urn:cli:{i}> <urn:p> <urn:o> }} }}")
                wait_metric(port,"compacted")
                assert wal(binary,command_db,HOT)==1
            finally:
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGINT)
                    try:child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=10)
                        raise
    assert len(rdf(binary,command_db))==2
    print("Installed WAL controller: opt-in/default-off, actual CLI flags, real writer-lock deferral, per-graph threshold, repeated compaction, corruption refusal/recovery, shutdown and exact portable RDF passed")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="triplebit-auto-wal-") as tmp:
        run(Path(sys.argv[1]).resolve(),Path(tmp))
