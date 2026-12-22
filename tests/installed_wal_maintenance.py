"""Verify the opt-in yielding WAL controller with native files and installed API."""
from contextlib import contextmanager
import fcntl
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import subprocess
import selectors
import signal
import sys
import tempfile
import threading
import time

from triplebit_http import __file__ as wheel_module
from triplebit_http.server import Endpoint
from triplebit_http.wal_maintenance import validate_wal_maintenance

HOT, COLD = "urn:maintenance:hot", "urn:maintenance:cold"


def cli(binary, *args, data=None):
    return subprocess.check_output([binary, *map(str,args)], input=data, timeout=60)


def wal(binary, db, graph):
    return json.loads(cli(binary,"dataset-health",db,"--graph",f"<{graph}>"))["wal_segments"]


def rdf(binary, db):
    return sorted(cli(binary,"dataset-export",db,"nquads").splitlines())


def metrics(port):
    conn=HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        conn.request("GET","/v1/metrics")
        response=conn.getresponse()
        assert response.status==200
        return {line.rsplit(" ",1)[0]:float(line.rsplit(" ",1)[1])
                for line in response.read().decode().splitlines() if line and not line.startswith("#")}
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
def server(binary, db, automatic):
    flags={"dataset_auto_wal_compact_segments":4,
           "dataset_auto_wal_compact_interval_ms":1000,
           "dataset_auto_wal_compact_timeout_ms":5000} if automatic else {}
    with Endpoint(binary,db,updates=True,dataset=True,dataset_disk_reads=True,
                  dataset_coordinate_writes=True,dataset_bounded_data_writes=True,**flags) as endpoint:
        thread=threading.Thread(target=endpoint.serve_forever,kwargs={"poll_interval":.02})
        thread.start()
        try:yield endpoint.server_port
        finally:endpoint.shutdown();thread.join()


def run(binary, root):
    assert Path(wheel_module).is_relative_to(sys.prefix)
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
            wait_metric(port,"deferred")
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
