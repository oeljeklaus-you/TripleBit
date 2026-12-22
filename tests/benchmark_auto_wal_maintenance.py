"""Opt-in mixed durable HTTP load: same checkpointed RDF/WAL, auto WAL off/on.

Uses the installed Python wheel and CLI; two opposite-order rounds,
fixed offered slots, real acknowledged writes, exact reopened RDF, no
maintenance deletion. Unmatched completions are reported as such.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from http.client import HTTPConnection

sys.path.append(str(Path(__file__).resolve().parent))
from benchmark_managed_http_mix import HOT, EMPTY, edits, graph_update, http, ledger_entry, native, phase, point, read
from benchmark_managed_maintenance import exact_quads, inventory
from triplebit_http import __file__ as wheel_module
from triplebit_http.server import Endpoint


def metrics(port):
    conn=HTTPConnection("127.0.0.1",port,timeout=10)
    try:
        conn.request("GET","/v1/metrics")
        response=conn.getresponse()
        assert response.status==200
        return {line.rsplit(" ",1)[0]:float(line.rsplit(" ",1)[1])
                for line in response.read().decode().splitlines()
                if line.startswith("triplebit_managed_wal_maintenance")}
    finally:conn.close()


@contextmanager
def serve(binary, dataset, options, enabled):
    extra={"dataset_auto_wal_compact_segments":options.threshold,
           "dataset_auto_wal_compact_interval_ms":options.interval,
           "dataset_auto_wal_compact_timeout_ms":10000} if enabled else {}
    with Endpoint(binary,dataset,updates=True,dataset=True,dataset_disk_reads=True,
                  dataset_coordinate_writes=True,dataset_bounded_data_writes=True,
                  memory_mib=64,workers=options.workers,queue_size=options.queue,
                  timeout_ms=15000,**extra) as endpoint:
        class QuietHandler(endpoint.RequestHandlerClass):
            def log_message(self,format,*args):pass
        endpoint.RequestHandlerClass=QuietHandler
        thread=Thread(target=endpoint.serve_forever,kwargs={"poll_interval":.02})
        thread.start()
        try:yield endpoint.server_port
        finally:endpoint.shutdown();thread.join()


def depth(binary, db):
    return json.loads(native(binary,"dataset-health",db))["wal_segments"]


def seed(binary, db, points, options):
    native(binary,"dataset-create",db)
    query=f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; "+graph_update("INSERT",points+edits(options.batch,0))
    native(binary,"dataset-update",db,"-",data=query.encode("ascii"))
    native(binary,"dataset-checkpoint",db,"--memory-mib","64")
    with serve(binary,db,options,False) as port:
        for i in range(options.depth):
            old,new=(0,10001) if i%2==0 else (10001,0)
            http(port,"update",graph_update("DELETE",edits(options.batch,old))+";"+graph_update("INSERT",edits(options.batch,new)))
    assert depth(binary,db)==options.depth


def exercise(binary,db,points,options,enabled):
    starting=exact_quads(binary,db,points+edits(options.batch,0))
    starting["wal_segments"]=depth(binary,db)
    assert starting["wal_segments"]==options.depth
    with serve(binary,db,options,enabled) as port:
        assert read(port,0,options.batch,named_read=True)==0
        phase_start_segments=depth(binary,db)
        start_metrics=metrics(port)
        report=phase(port,options,writable=True,maintenance_plan=())
        end_metrics=metrics(port)
        phase_end_segments=depth(binary,db)
        write=report["write"]
        epochs=write["acknowledged_epochs"]
        last=write["last_acknowledged_epoch"]
        assert len(epochs)==write["commits"] and epochs[-1]==last
        assert read(port,1,options.batch,named_read=True)==last
    # Reopen an independently launched listener after orderly controller shutdown.
    expected=points+edits(options.batch,last)+[ledger_entry(e) for e in epochs]
    recovered=exact_quads(binary,db,expected)
    version=inventory(binary,db)
    assert json.loads(native(binary,"dataset-verify",db,"--expect-version",version))=={
        "graphs":3,"scope":"dataset","status":"verified","version":version}
    recovered["wal_segments"]=depth(binary,db)
    with serve(binary,db,options,False) as port:assert read(port,0,options.batch,named_read=True)==last
    if not enabled:
        assert recovered["wal_segments"]==options.depth+len(epochs)
    return dict(starting=starting,mixed=report,reopened=recovered,
                phase_start_segments=phase_start_segments,phase_end_segments=phase_end_segments,
                maintenance_before=start_metrics,maintenance_after=end_metrics)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary",type=Path)
    parser.add_argument("--items",type=int,default=50000)
    parser.add_argument("--depth",type=int,default=64)
    parser.add_argument("--seconds",type=float,default=12.5)
    parser.add_argument("--threshold",type=int,default=16)
    parser.add_argument("--interval",type=int,default=1000)
    parser.add_argument("--reads-per-client-second",type=int,default=5)
    parser.add_argument("--writes-per-second",type=int,default=8)
    options=parser.parse_args()
    assert Path(wheel_module).is_relative_to(sys.prefix)
    if not (1<=options.items<=65536 and 2<=options.depth<=512 and options.depth%2==0 and
            2<=options.threshold<=options.depth and 2<=options.seconds<=60):
        parser.error("fixture requires even depth 2..512, threshold 2..depth, items 1..65536 and seconds 2..60")
    options.binary=options.binary.resolve()
    options.readers,options.workers,options.queue,options.batch,options.named_read=4,4,16,8,True
    points=[point(i) for i in range(options.items)]
    with TemporaryDirectory(prefix="triplebit-auto-maintenance-mix-") as name:
        root=Path(name); source=root/"seed"
        seed(options.binary,source,points,options)
        for trial,order in enumerate(((False,True),(True,False))):
            variants={}
            for enabled in order:
                arm="auto" if enabled else "manual"
                scratch=root/f"{trial}-{arm}";copytree(source,scratch)
                result=exercise(options.binary,scratch,points,options,enabled)
                variants[arm]=result
                print(f"checked {trial} {arm}",file=sys.stderr,flush=True)
            a,b=variants["manual"],variants["auto"]
            assert a["starting"]==b["starting"],"different starting catalog"
            matched=all(p["mixed"]["read"]["offered"]==p["mixed"]["read"]["completed"] and
                        p["mixed"]["write"]["offered"]==p["mixed"]["write"]["commits"]
                        for p in variants.values())
            same=a["reopened"]["sorted_rdf_sha256"]==b["reopened"]["sorted_rdf_sha256"]
            same_start=a["phase_start_segments"]==b["phase_start_segments"]==options.depth
            print(json.dumps(dict(trial=trial,order=order,items=options.items,
                                  initial_segments=options.depth,threshold=options.threshold,interval_ms=options.interval,
                                  matched_load=matched and same and same_start,all_offered_completed=matched,
                                  same_starting_wal_depth=same_start,same_reopened_rdf=same,arms=variants),sort_keys=True),flush=True)


if __name__=="__main__":
    main()
