"""Measure a disposable two-writer HTTP workload without changing service defaults.

Compare requests to the same or different graph, through one or two local
Endpoint instances. The two-instance profile is a same-host experiment;
it is not a shared production deployment or a replication test.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import platform
import os
import secrets
import shutil
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import perf_counter_ns, sleep

from benchmark_managed_http_mix import (
    Busy, WriteConflict, ReadTransportLoss, http, loopback, native, measure_ms, digest_quads,
)


@contextmanager
def traced_endpoint(binary, dataset, options, spans, *, updates=True, policy=None):
    from triplebit_http.server import Endpoint

    class TracedEndpoint(Endpoint):
        def _execute_measured(self, update, body, output, control, scoped, queued_at, receipt_opcode=None):
            begin = perf_counter_ns()
            try:
                return super()._execute_measured(update, body, output, control, scoped, queued_at, receipt_opcode)
            finally:
                if update:
                    # Called by the real Endpoint only after the instance's writer
                    # lock is acquired. This still includes pipe/catalog wait, not
                    # a storage lock or critical-section timing.
                    spans.append((begin, perf_counter_ns()))

    with TracedEndpoint(binary, dataset, updates=updates, dataset=True, dataset_disk_reads=True,
                        dataset_bounded_data_writes=updates, memory_mib=64,
                        dataset_coordinate_writes=updates and options.coordinate_writes,
                        dataset_write_receipts=updates and options.recorded, auth_policy=policy,
                        dataset_auto_wal_compact_segments=options.auto_wal_segments if updates else None,
                        dataset_auto_wal_compact_interval_ms=1000 if updates and options.auto_wal_segments else None,
                        dataset_auto_wal_compact_timeout_ms=5000 if updates and options.auto_wal_segments else None,
                        dataset_auto_wal_publication_retry_ms=options.publication_retry_ms if updates else None,
                        workers=options.workers, queue_size=options.queue,
                        timeout_ms=15000) as endpoint:
        class QuietHandler(endpoint.RequestHandlerClass):
            def log_message(self, format, *args):
                pass
        endpoint.RequestHandlerClass = QuietHandler
        thread = Thread(target=endpoint.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            assert endpoint.server_address[0] == "127.0.0.1"
            yield endpoint.server_port
        finally:
            endpoint.shutdown()
            thread.join()


GRAPHS = ["<urn:dual:graph:a>", "<urn:dual:graph:b>"]
EMPTY = "<urn:dual:empty>"
VALUE = "<urn:dual:val>"
NS = 1_000_000_000


def point(n):
    term = f"<urn:dual:point:{n}>"
    return f"{term} {VALUE} {term}"


def epoch(w, k):
    return f"<urn:dual:epoch:{w}:{k}>"


def witnesses(w, k):
    return [f"<urn:dual:witness:{w}:{i}> {VALUE} {epoch(w,k)}" for i in (0, 1)]


def ledger(w, k):
    return f"<urn:dual:ack:{w}:{k}> {VALUE} {epoch(w,k)}"


def block(graph, opcode, data):
    return f"{opcode} DATA {{ GRAPH {graph} {{ " + " . ".join(data) + " . } }"


def read(port, graph, w, i, *, token=None):
    q = (f"SELECT ?v ?a ?b WHERE {{ GRAPH {graph} {{ <urn:dual:point:{i}> {VALUE} ?v . "
         f"<urn:dual:witness:{w}:0> {VALUE} ?a . <urn:dual:witness:{w}:1> {VALUE} ?b . }} }}")
    obj = http(port, "query", q, token=token)
    data = obj["results"]["bindings"]
    if obj["head"]["vars"] != ["v","a","b"] or len(data)!=1:
        raise AssertionError("read returned a missing or duplicated snapshot")
    row = data[0]
    prefix = f"urn:dual:epoch:{w}:"
    if row["v"] != {"type":"uri","value":f"urn:dual:point:{i}"} or row["a"]!=row["b"]:
        raise AssertionError("incorrect data or torn writer epoch")
    term=row["a"]
    if term["type"]!="uri" or not term["value"].startswith(prefix) or not term["value"][len(prefix):].isdigit():
        raise AssertionError("wrong writer epoch")
    return int(term["value"][len(prefix):])


def exports(binary, db):
    return sorted(native(binary,"dataset-export",db,"nquads").decode().splitlines())


def init(binary, db, items):
    native(binary, "dataset-create", db)
    for g in (*GRAPHS,EMPTY):
        native(binary, "dataset-update",db,"-",data=f"CREATE GRAPH {g}".encode())
    template = [point(i) for i in range(items)] + witnesses(0,0) + witnesses(1,0)
    for g in GRAPHS:
        native(binary, "dataset-update", db, "-", data=block(g,"INSERT",template).encode())
    native(binary,"dataset-checkpoint",db)
    zero=json.loads(native(binary,"dataset-health",db))["wal_segments"]
    before=exports(binary,db)
    if zero!=0 or before!=sorted(f"{t} {g} ." for g in GRAPHS for t in template):
        raise AssertionError("unexpected checkpointed input")
    return before


def maintenance_metrics(port, token):
    connection = HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        connection.request("GET", "/v1/metrics", headers={"Authorization": "Bearer " + token})
        reply = connection.getresponse()
        assert reply.status == 200
        prefix = "triplebit_managed_wal_maintenance_runs_total"
        return {line.rsplit(" ", 1)[0]: int(float(line.rsplit(" ", 1)[1]))
                for line in reply.read().decode().splitlines() if line.startswith(prefix)}
    finally:
        connection.close()


def exercise(binary, root, mode, o, seed=None):
    db=root/mode
    if seed is None:
        before=init(binary,db,o.items)
    else:
        shutil.copytree(seed, db)
        before=exports(binary,db)
        assert before == exports(binary,seed)
        assert json.loads(native(binary, "dataset-list", db, "--json")) == json.loads(native(binary, "dataset-list", seed, "--json"))
    maint = None
    initial_version=json.loads(native(binary,"dataset-list",db,"--json"))["version"]
    token=policy=operator=None
    if o.recorded:
        from triplebit_http.auth import AuthPolicy
        token=secrets.token_urlsafe(32)
        cfg=root/(mode+"-auth.json")
        fd=os.open(cfg,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:
            credentials = [{"role":"write","sha256":hashlib.sha256(token.encode()).hexdigest()}]
            if o.auto_wal_segments:
                operator=secrets.token_urlsafe(32)
                credentials.append({"role":"operator","sha256":hashlib.sha256(operator.encode()).hexdigest()})
            json.dump({"version":1,"tokens":credentials},f)
        policy=AuthPolicy.load(cfg)
    def write_id(writer,slot):
        # Request IDs are deterministic per disposable catalog and unique even
        # when both clients use the same graph and offered slot.
        return f"{writer+1:016x}{slot+1:016x}"
    graphs=(GRAPHS[0],GRAPHS[0] if mode=="shared" else GRAPHS[1])
    barrier=Barrier(5,timeout=5)
    spans = tuple([] for _ in range(o.endpoints))
    with ExitStack() as stack:
        ports = [stack.enter_context(traced_endpoint(binary, db, o, timeline, policy=policy)) for timeline in spans]
        if o.endpoints == 1:
            ports *= 2
        for k,g in enumerate(graphs):
            assert read(ports[k],g,k,0,token=token)==0
        initial_metrics = maintenance_metrics(ports[0], operator) if operator else None
        start=perf_counter_ns() + NS//5

        def work(kind,w):
            g=graphs[w]
            port=ports[w]
            rate=o.writes if kind=="write" else o.reads
            offered=o.seconds*rate
            last=0
            events=[]
            barrier.wait()
            for i in range(offered):
                due=start + i*NS//rate
                # Readers alternate half-intervals. Both writers keep the same
                # due time in both profiles; no catch-up bursts or write retry.
                if kind=="read":
                    due+=((1+2*w)*NS)//(4*rate)
                now=perf_counter_ns()
                if due>now:
                    sleep((due-now)/NS)
                begin=perf_counter_ns()
                if begin>=min(due+NS//rate,start+o.seconds*NS):
                    events.append({"slot":i,"status":"missed"})
                    continue
                try:
                    if kind=="read":
                        k=read(port,g,w,(w*53+i*67)%o.items,token=token)
                        if k<last: raise AssertionError("same reader went backwards")
                        last=k
                    else:
                        k=i+1
                        edits=block(g,"DELETE",witnesses(w,last))+";\n"+block(g,"INSERT",witnesses(w,k)+[ledger(w,k)])
                        http(port,"update",edits,token=token,write_id=write_id(w,i) if o.recorded else None)
                        last=k
                    status="ok"
                except Busy:
                    status="busy"
                    k=None
                except WriteConflict:
                    if kind!="write": raise
                    status="conflict"
                    k=None
                except ReadTransportLoss:
                    if kind!="read": raise
                    status="read_transport_loss"
                    k=None
                end=perf_counter_ns()
                events.append({"slot":i,"status":status,"epoch":k,
                               "start_ns":begin-start,"end_ns":end-start,
                               "service_ns":end-begin,"due_latency_ns":end-due})
            return events

        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks={(role,i):pool.submit(work,role,i) for role in ("read","write") for i in (0,1)}
            barrier.wait()
            by={f"{role}{i}":t.result() for (role,i),t in tasks.items()}
        if operator:
            end_metrics = maintenance_metrics(ports[0], operator)
            maint = {k: v - initial_metrics.get(k, 0) for k, v in end_metrics.items()}
            assert maint.get('triplebit_managed_wal_maintenance_runs_total{result="failed"}', 0) == 0

    accepted=[]; expected=set(before); pub=[]
    for i,g in enumerate(graphs):
        ws=by[f"write{i}"]
        committed=[v["epoch"] for v in ws if v["status"]=="ok"]
        if not committed:
            raise AssertionError("one writer had no real acknowledgments")
        accepted.append(committed)
        pub.append({0,*committed})
        for line in witnesses(i,0): expected.remove(f"{line} {g} .")
        for line in witnesses(i,committed[-1]): expected.add(f"{line} {g} .")
        for k in committed: expected.add(f"{ledger(i,k)} {g} .")
        if not any(e["status"]=="ok" for e in by[f"read{i}"]):
            raise AssertionError("one reader returned no valid snapshots")
        if any(e["epoch"] not in pub[i] for e in by[f"read{i}"] if e["status"]=="ok"):
            raise AssertionError("a read saw an epoch with no confirmed commit")
    roster=json.loads(native(binary,"dataset-list",db,"--json"))
    assert set(roster["graphs"])=={None,*(g[1:-1] for g in GRAPHS),EMPTY[1:-1]}
    receipt=json.loads(native(binary,"dataset-verify",db,"--expect-version",roster["version"]))
    assert receipt=={"graphs":4,"scope":"dataset","status":"verified","version":roster["version"]}
    actual=exports(binary,db)
    assert actual==sorted(expected), "reopened RDF disagrees with confirmed writes"
    receipt_proof=None
    if o.recorded:
        committed_receipts=[]
        absent=0
        for w in range(2):
            for event in by[f"write{w}"]:
                request_id=write_id(w,event["slot"])
                observed=json.loads(native(binary,"dataset-write-receipt",db,request_id))
                assert observed["request_id"]==request_id
                if event["status"]=="ok":
                    assert (observed["status"],observed["inserted"],observed["deleted"])==("committed",3,2)
                    committed_receipts.append(observed)
                else:
                    assert observed=={"status":"not_observed","request_id":request_id},(event,observed)
                    absent+=1
        usage=json.loads(native(binary,"dataset-write-receipts",db))
        assert usage["used"]==len(committed_receipts) and usage["version"]==roster["version"]
        # Every receipt defines a unique catalog edge. Without maintenance
        # these edges must cover the complete chain. Maintenance can publish
        # its own catalog versions between receipts; prove acyclic, disjoint
        # chains plus exact RDF and all IDs, never claim continuous coverage.
        edges={r["previous_version"]:r["committed_version"] for r in committed_receipts}
        assert len(edges)==len(committed_receipts) and len(set(edges.values()))==len(edges)
        heads=set(edges)-set(edges.values())
        assert initial_version in heads and roster["version"] not in edges
        seen=set()
        for head in heads:
            previous=head
            while previous in edges:
                assert previous not in seen
                seen.add(previous);previous=edges[previous]
        assert len(seen)==len(edges)
        continuous=len(heads)==1 and roster["version"] in set(edges.values())
        if not o.auto_wal_segments:
            assert continuous
        receipt_proof={"committed":len(committed_receipts),"not_observed":absent,
                       "initial_version":initial_version,"final_version":roster["version"],
                       "continuous_version_chain":continuous,"receipt_chain_fragments":len(heads)}
    with loopback(binary,db,False,o,updates=False) as port:
        assert [read(port,g,i,0) for i,g in enumerate(graphs)]==[r[-1] for r in accepted]
    def summary(kind):
        events=by[kind+"0"]+by[kind+"1"]
        return {"offered":len(events),**{status:sum(e["status"]==status for e in events)
                                       for status in ("ok","conflict","busy","missed","read_transport_loss")},
                "wall_from_due":measure_ms([e["due_latency_ns"] for e in events if e["status"]=="ok"],fixed=True),
                "service":measure_ms([e["service_ns"] for e in events if e["status"]=="ok"],fixed=True)}
    a={v["slot"]:v for v in by["write0"] if "start_ns" in v}
    b={v["slot"]:v for v in by["write1"] if "start_ns" in v}
    overlaps=sum(max(a[k]["start_ns"],b[k]["start_ns"])<min(a[k]["end_ns"],b[k]["end_ns"]) for k in a.keys()&b.keys())
    if not overlaps: raise AssertionError("no writer HTTP round trips actually overlapped")

    # The first update on each endpoint can include native worker startup.
    # Counts below only assert overlap among the subsequent worker calls.
    if o.endpoints == 2:
        # Both timelines are in order and queries do not add write spans.
        active_pairs = 0
        first, second = spans[0][1:], spans[1][1:]
        i = j = 0
        while i < len(first) and j < len(second):
            a, b = first[i], second[j]
            active_pairs += max(a[0], b[0]) < min(a[1], b[1])
            if a[1] < b[1]:
                i += 1
            else:
                j += 1
        if not active_pairs:
            raise AssertionError("no overlapping per-endpoint writer-worker calls after startup")
    else:
        # One server's reserved writer lane executes these calls serially,
        # even when both clients have requests outstanding.
        if any(a[1] > b[0] for a, b in zip(spans[0], spans[0][1:])):
            raise AssertionError("overlapping calls inside a single reserved writer lane")
        active_pairs = 0
    return {"mode":mode,"overlapping_writer_worker_calls_excluding_first":active_pairs,
            "writer_worker_calls":[len(x) for x in spans],"start_rdf_sha256":digest_quads(before),"confirmed":accepted,
            "write_round_trip_slot_overlaps":overlaps,"read":summary("read"),"write":summary("write"),
            "reopened_exact_quads":len(actual),"reopened_sha256":digest_quads(actual),
            "reopened_wal_segments":json.loads(native(binary,"dataset-health",db))["wal_segments"],
            "receipts":receipt_proof,"maintenance":maint,"publication_retry_ms":o.publication_retry_ms,"events":by}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--seconds",type=int,default=25)
    p.add_argument("--items",type=int,default=1024)
    p.add_argument("--reads",type=int,default=6)
    p.add_argument("--writes",type=int,default=4)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--queue",type=int,default=16)
    p.add_argument("--endpoints", type=int, choices=(1, 2), default=2)
    p.add_argument("--reverse",action="store_true")
    p.add_argument("--coordinate-writes", action="store_true",
                   help="use the existing shared native writer coordinator on all endpoints")
    p.add_argument("--recorded",action="store_true",help="use authenticated durable recorded writes and verify every offered ID")
    p.add_argument("--compare-maintenance-retry-ms", type=int,
                   help="same-seed ABBA comparison of immediate deferral and bounded publication retry")
    p.add_argument("--auto-wal-segments", type=int, help="threshold used only with --compare-maintenance-retry-ms")
    p.add_argument("--layout", choices=("shared","disjoint"), help="graph layout for the maintenance experiment")
    o=p.parse_args()
    o.publication_retry_ms=None
    if o.compare_maintenance_retry_ms is not None:
        if not (1 <= o.compare_maintenance_retry_ms <= 1000 and o.auto_wal_segments is not None
                and 2 <= o.auto_wal_segments <= 4096 and o.layout and o.endpoints==1
                and o.recorded and o.coordinate_writes and not o.reverse
                and 64 <= o.items <= 65536 and 5 <= o.seconds <= 120
                and 1 <= o.reads <= 20 and 1 <= o.writes <= 20
                and o.seconds*o.writes*2 <= 4096):
            p.error("maintenance experiment requires bounded single-endpoint recorded comparison and layout")
    elif o.auto_wal_segments is not None or o.layout:
        p.error("maintenance threshold and layout require --compare-maintenance-retry-ms")
    if o.recorded and not o.coordinate_writes:
        p.error("recorded writes require --coordinate-writes")
    if o.recorded and o.compare_maintenance_retry_ms is None and o.seconds*o.writes*2 > 512:
        p.error("bounded recorded fixture: at most 512 offered writes")
    if min(o.seconds, o.items, o.reads, o.writes, o.workers) < 1 or o.queue < 0:
        p.error("positive seconds/items/rates/workers and a nonnegative queue are required")
    binary=o.binary.resolve(strict=True)
    order=("disjoint","shared") if o.reverse else ("shared","disjoint")
    with TemporaryDirectory(prefix="triplebit-dual-writers-") as tmp:
        root=Path(tmp)
        if o.compare_maintenance_retry_ms is None:
            result=[exercise(binary,root,kind,o) for kind in order]
        else:
            seed=root/"seed"
            init(binary,seed,o.items)
            native(binary,"dataset-write-receipt-limit",seed,"4096")
            result=[]
            for trial, configs in enumerate(((None,o.compare_maintenance_retry_ms),
                                             (o.compare_maintenance_retry_ms,None))):
                for index, config in enumerate(configs):
                    o.publication_retry_ms=config
                    arm=root/f"{trial}-{index}"
                    arm.mkdir()
                    result.append({"trial":trial,**exercise(binary,arm,o.layout,o,seed)})
                    shutil.rmtree(arm)
    assert len({q["start_rdf_sha256"] for q in result})==1
    assert len({(q["read"]["offered"],q["write"]["offered"]) for q in result})==1
    print(json.dumps({"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),
         "platform":platform.platform(),"cpu_affinity":sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
         "settings":{"loopback_endpoint_instances":o.endpoints,"seconds":o.seconds,"items_per_graph":o.items,"readers":2,"writers":2,"reads_per_reader_per_second":o.reads,
                     "writes_per_writer_per_second":o.writes,"workers":o.workers,"server_queue":o.queue,"bounded_opt_in":True,
                     "coordinate_writes":o.coordinate_writes,"recorded":o.recorded,
                     "auto_wal_segments":o.auto_wal_segments,"compare_maintenance_retry_ms":o.compare_maintenance_retry_ms},
         "profiles":result},sort_keys=True))

if __name__=="__main__":
    main()
