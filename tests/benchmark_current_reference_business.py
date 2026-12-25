"""Predeclared exact warm serial HTTP comparison; two independent fixtures.

Current TripleBit vs stock pinned Oxigraph; Jena TDB2 is an untimed oracle.
Synthetic million scale uses historical standalone settings; frozen fictional
business graph uses original managed disk workspace. No cold, throughput or
production claims. No downloads, writes during timing, retries or sample edits.
"""
import argparse
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import psutil
from benchmark_reference_reads import data_file
from benchmark_reference_three_arm import (
    QUERIES, SOURCE_SHA, arithmetic, verify_jena, JENA_ARCHIVE_SHA,
    ox_manifest, python_manifest,
)
from bsbm_reads import OX_SHA, fetch, term, checked_count, COUNT_QUERY
from business_named_optional_diagnostic import Diagnostic, SOURCE, SEED
from business_workload_model import Model, CATALOG, SHIPPING, AUDIT, p, entity, typed_bag, term_uri, term_int, XSD
from business_workload_pilot import signature
from managed_http_pilot import MIB, DISK_CAP, MIN_FREE, digest, sorted_hash

ROOT = Path(__file__).resolve().parents[1]
BASE = "0b95865c0cde05df898c6035ef038b4acf13bc33"
TB_SHA = "bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75"
ITEMS = 222222
SAMPLES, WARM = 100, 2
FIXTURE_LIMIT = 360
ENGINE_RSS = 768*MIB
PAIR_RSS = 1024*MIB
GRAPH_COUNTS = {None:106478,CATALOG:12826,SHIPPING:39321,AUDIT:0}
SEVEN_LINE = [(49,0),(50,1),(51,1),(52,2),(53,2),(54,1),(55,1)]


def fixed_business_queries():
    witness=f"GRAPH <{SHIPPING}> {{ ?shipment {p('forLine')} ?line }}"
    body=f"?line {p('ofOrder')} {entity('order',13)} ."
    return {
        "point":f"SELECT ?qty {{ {entity('line',49)} {p('quantity')} ?qty }}",
        "trace":Model.query(None,"trace",13,0),
        "optional":Model.query(None,"shipping",13,0),
        "optional_missing":Model.query(None,"shipping",4097,0),
        "range_hot":Model.query(None,"range",1,271),
        "group_hot":Model.query(None,"group",1,0),
        "bind_exists":f"SELECT ?line ?has WHERE {{ {body} BIND(EXISTS {{ {witness} }} AS ?has) }}",
        "select_exists":f"SELECT ?line (EXISTS {{ {witness} }} AS ?has) WHERE {{ {body} }}",
    }


def boolean(value):
    return ("literal","true" if value else "false",XSD+"boolean","")


def business_truth(model):
    with closing(sqlite3.connect(model.path)) as oracle:
        shipment_counts=list(oracle.execute(
            "SELECT l.id,COUNT(s.id) FROM line l LEFT JOIN shipment s ON s.line=l.id WHERE l.order_id=13 GROUP BY l.id ORDER BY l.id"))
        assert shipment_counts==SEVEN_LINE,shipment_counts
        qty,=oracle.execute("SELECT qty FROM line WHERE id=49").fetchone()
        flag=typed_bag(("line","has"),((term_uri("line",line),boolean(count>0)) for line,count in shipment_counts))
        return {
            "point":typed_bag(("qty",),[(term_int(qty),)]),
            "trace":model.sql(oracle,"trace",13,0),
            "optional":model.sql(oracle,"shipping",13,0),
            "optional_missing":model.sql(oracle,"shipping",4097,0),
            "range_hot":model.sql(oracle,"range",1,271),
            "group_hot":model.sql(oracle,"group",1,0),
            "bind_exists":flag,
            "select_exists":flag,
        }


def decode(value, ordered):
    columns=value["head"]["vars"]
    rows=value["results"]["bindings"]
    assert columns and len(columns)==len(set(columns))
    assert all(set(row)<=set(columns) for row in rows)
    return typed_bag(columns, (tuple(term(row.get(c)) for c in columns) for row in rows), ordered)


def proc_rss(proc):
    try:
        root=psutil.Process(proc.pid)
        processes=[root,*root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return 0
    total=0
    for p in processes:
        try: total+=p.memory_info().rss
        except psutil.NoSuchProcess: pass
    return total


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid,signal.SIGTERM)
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait()


class Guard:
    def __init__(self,work,logs,out):
        self.work=work; self.logs=logs; self.out=out
        self.until=monotonic()+FIXTURE_LIMIT
        self.disk_peak=0; self.free_min=shutil.disk_usage(work).free

    def record(self,kind,**fields):
        self.out.write(json.dumps(dict(kind=kind,**fields),ensure_ascii=True)+"\n")
        self.out.flush()

    def remaining(self):
        left=self.until-monotonic()
        if left<=0:raise TimeoutError("fixture 360s deadline")
        return left

    def disk(self):
        peak=0
        for file in self.work.rglob("*"):
            try:
                if file.is_file() and not file.is_symlink():peak+=file.stat().st_size
            except FileNotFoundError:pass
        free=shutil.disk_usage(self.work).free
        self.disk_peak=max(self.disk_peak,peak);self.free_min=min(self.free_min,free)
        assert peak<=DISK_CAP and free>=MIN_FREE,("disk guard",peak,free)

    def command(self,tag,args,*,env=None,rss_cap=ENGINE_RSS):
        # Setup/oracle only, monitored process group, separate from timing.
        self.remaining();self.disk()
        peak=0;log=self.logs/(tag+".log");result=self.work/(tag+".out")
        with log.open("xb") as err,result.open("xb") as out:
            proc=subprocess.Popen([str(x) for x in args],cwd=self.work,stdout=out,stderr=err,
                                  env=env,start_new_session=True)
            try:
                while proc.poll() is None:
                    self.remaining();self.disk()
                    peak=max(peak,proc_rss(proc));assert peak<=rss_cap,("setup RSS",tag,peak)
                    sleep(.1)
            finally:stop(proc)
        self.record("setup_command",tag=tag,exit=proc.returncode,sampled_peak_tree_rss=peak)
        assert proc.returncode==0,(tag,proc.returncode)
        data=result.read_bytes();result.unlink()
        return data


@contextmanager
def service(engine,db,binary,guard,order,managed):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    env={**os.environ,"LC_ALL":"C.UTF-8"}
    if engine=="triplebit":
        env.update(PYTHONPATH=str(ROOT/"python"),MALLOC_ARENA_MAX="2")
        cmd=[os.sys.executable,"-m","triplebit_http.server",db,"--binary",binary,
             "--workers","1","--memory-mib","8" if managed else "64","--port",str(port)]
        if managed:
            cmd += ["--dataset","--dataset-disk-reads","--dataset-scope-default-reads","--dataset-reuse-default-reads"]
            cmd = ["prlimit",f"--as={512*MIB}:{512*MIB}","--",*cmd]
        ready,query="/v1/metrics","/v1/sparql"
    else:
        cmd=[binary,"serve-read-only","--location",db,"--bind",f"127.0.0.1:{port}"]
        ready,query="/","/query"
    log=guard.logs/f"{order}-{engine}.server.log"
    opener=build_opener(ProxyHandler({}))
    with log.open("xb") as stream:
        proc=subprocess.Popen([str(x) for x in cmd],cwd=guard.work,stdout=stream,stderr=subprocess.STDOUT,
                              env=env,start_new_session=True)
        try:
            deadline=monotonic()+min(30,guard.remaining())
            while proc.poll() is None and monotonic()<deadline:
                guard.disk();assert proc_rss(proc)<=ENGINE_RSS
                try:
                    with opener.open(base+ready,timeout=2) as response:response.read(65536)
                    break
                except (URLError,TimeoutError):sleep(.05)
            else:raise RuntimeError(f"{engine} failed readiness")
            yield base+query,proc
        finally:stop(proc)


def manifest_private(db):
    # Persistent files only; coordination lock files are not RDF payload.
    return {str(p.relative_to(db)):digest(p) for p in sorted(db.rglob("*"))
            if p.is_file() and p.name not in {"READERS","WRITERS","HTTP-WRITER"}}


def count_queries(managed):
    if not managed:return [(COUNT_QUERY.decode(),999999)]
    result=[(COUNT_QUERY.decode(),GRAPH_COUNTS[None])]
    for g,n in GRAPH_COUNTS.items():
        if g is not None and n:
            result.append((f"SELECT (COUNT(*) AS ?count) WHERE {{ GRAPH <{g}> {{ ?s ?p ?o }} }}",n))
    return result


def verify_counts(guard,opener,url,managed,label):
    for q,n in count_queries(managed):
        checked_count(fetch(opener,url,q.encode())[0],n,label)
    guard.remaining()


def timing(guard,stores,binaries,queries,truth,managed):
    # Readiness/count and two exact warmups before each timed cell. All
    # measured calls use new connections and one serial client alternating
    # the execution order. Both services stay alive during each arm.
    opener=build_opener(ProxyHandler({}))
    for order,startup in enumerate((("triplebit","oxigraph"),("oxigraph","triplebit"))):
        with ExitStack() as stack:
            servers={}
            for engine in startup:
                servers[engine]=stack.enter_context(service(engine,stores[engine],binaries[engine],guard,order,managed))
            peaks={engine:0 for engine in startup};pair_peak=0;errors=[];halt=Event()
            def observe():
                nonlocal pair_peak
                try:
                    while not halt.is_set():
                        values={name:proc_rss(proc) for name,(_,proc) in servers.items()}
                        for name,n in values.items():
                            peaks[name]=max(peaks[name],n)
                            assert n<=ENGINE_RSS,("engine RSS guard",name,n)
                        total=sum(values.values());pair_peak=max(pair_peak,total)
                        assert total<=PAIR_RSS,("pair RSS guard",total)
                        guard.disk();guard.remaining()
                        halt.wait(.2)
                except BaseException as e:errors.append(e);halt.set()
            thread=Thread(target=observe,daemon=True);thread.start()
            try:
                for engine,(url,_) in servers.items():verify_counts(guard,opener,url,managed,engine)
                for i in range(SAMPLES+WARM):
                    execution=startup if i%2==0 else startup[::-1]
                    for name,q in queries.items():
                        for engine in execution:
                            if errors:raise errors[0]
                            guard.remaining()
                            raw,ns=fetch(opener,servers[engine][0],q.encode())
                            expected=truth[name];actual=decode(raw,expected[2] is not None)
                            if actual!=expected:
                                guard.record("mismatch",engine=engine,shape=name,order=order,index=i-WARM,
                                             actual_sha256=signature(actual),expected_sha256=signature(expected),
                                             actual_rows=sum(actual[1].values()),expected_rows=sum(expected[1].values()))
                                raise AssertionError((engine,name,"exact RDF result mismatch"))
                            guard.record("sample",fixture="business" if managed else "million",engine=engine,
                                         order=order,shape=name,index=i-WARM,warm=i<WARM,wire_ns=ns,
                                         result_sha256=signature(actual),rows=sum(actual[1].values()))
                for engine,(url,_) in servers.items():verify_counts(guard,opener,url,managed,engine)
            finally:
                halt.set();thread.join(timeout=5)
                assert not thread.is_alive(),"sample monitor did not terminate"
                guard.record("resources",order=order,sampled_tree_rss=peaks,sampled_pair_rss=pair_peak,
                             disk_peak=guard.disk_peak,free_min=guard.free_min)
            if errors:raise errors[0]


def qualify(guard,binaries,jena,managed):
    work=guard.work;ox=work/"ox";tdb=work/"tdb"
    jenv={**os.environ,"LC_ALL":"C.UTF-8","TZ":"UTC","JVM_ARGS":"-Xmx256m -XX:ActiveProcessorCount=2"}
    for name in ("JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS"):jenv.pop(name,None)
    if managed:
        d=Diagnostic(binaries["triplebit"],None,work,guard.logs,guard.out,"4-7")
        d.deadline=guard.until
        model=Model(work,4096)
        try:
            paths,source,counts=model.seed()
            assert counts==GRAPH_COUNTS and sum(counts.values())==158625 and digest(source)==SOURCE
            d.cli("dataset-create",d.db)
            d.cli("dataset-update",d.db,"-",body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
            script="BEGIN GRAPH EDITS\n"+"".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING))+"COMMIT\n"
            d.cli("dataset-transaction",d.db,"-","--graph-memory-mib","8",body=script.encode())
            d.cli("dataset-checkpoint",d.db,"--memory-mib","8")
            version=d.info()["version"]
            _,actual=d.export("initial",version)
            expected=work/"seed.sorted.nq";d.run("sort","-S","16M","-T",work,"-o",expected,source)
            assert actual==sorted_hash(expected)==(158625,SEED)
            stores={"triplebit":d.db,"oxigraph":ox}
            queries=fixed_business_queries();truth=business_truth(model)
        finally:model.db.close()
        source_hash=SOURCE;tb_hash=manifest_private(stores["triplebit"]);assert "HEAD" in tb_hash
    else:
        source=work/"data.nt";snap=work/"snapshot.tb"
        assert data_file(source,ITEMS)==999999 and digest(source)==SOURCE_SHA[ITEMS]
        guard.command("native-build",[binaries["triplebit"],"build",source,snap])
        stores={"triplebit":snap,"oxigraph":ox};queries=QUERIES;truth=arithmetic(ITEMS)
        source_hash=SOURCE_SHA[ITEMS];tb_hash=digest(snap)
    assert set(queries)==set(truth) and len(queries)==(8 if managed else 7)
    frozen=json.loads((ROOT/"tests/benchmark_current_reference_manifest.json").read_text())["fixtures"]["business" if managed else "million"]
    assert frozen["source_sha256"]==source_hash and frozen["cases"]=={
        name:dict(query=q,query_sha256=sha256(q.encode()).hexdigest()) for name,q in queries.items()}
    guard.command("ox-load",[binaries["oxigraph"],"load","--location",ox,"--file",source])
    guard.command("jena-load",[jena/"tdb2.tdbloader","--loc",tdb,source],env=jenv,rss_cap=512*MIB)
    for i,(q,n) in enumerate(count_queries(managed)):
        path=work/"count.rq";path.write_text(q)
        doc=json.loads(guard.command(f"jena-count-{i}",[jena/"tdb2.tdbquery","--loc",tdb,"--query",path,"--results=JSON"],env=jenv,rss_cap=512*MIB))
        checked_count(doc,n,"Jena")
    for name,q in queries.items():
        path=work/"query.rq";path.write_text(q,encoding="utf-8")
        raw=guard.command(f"jena-{name}",[jena/"tdb2.tdbquery","--loc",tdb,"--query",path,"--results=JSON"],env=jenv,rss_cap=512*MIB)
        actual=decode(json.loads(raw),truth[name][2] is not None)
        if actual!=truth[name]:
            guard.record("reference_mismatch",shape=name,query_sha256=sha256(q.encode()).hexdigest(),
                         actual_sha256=signature(actual),expected_sha256=signature(truth[name]),
                         actual_rows=sum(actual[1].values()),expected_rows=sum(truth[name][1].values()))
            raise AssertionError((name,"Jena exact mismatch"))
    ox_hash=ox_manifest(ox)
    guard.record("fixture",fixture="business" if managed else "million",source_sha256=source_hash,
                 triple_count=158625 if managed else 999999, tb_manifest=tb_hash,ox_manifest=ox_hash,
                 cases={name:dict(query=q,query_sha256=sha256(q.encode()).hexdigest(),
                        result_sha256=signature(truth[name]),rows=sum(truth[name][1].values())) for name,q in queries.items()})
    timing(guard,stores,binaries,queries,truth,managed)
    assert digest(source)==source_hash and ox_manifest(ox)==ox_hash
    assert (manifest_private(stores["triplebit"]) if managed else digest(stores["triplebit"]))==tb_hash
    guard.record("final",fixture="business" if managed else "million",source_unchanged=True,store_manifest_unchanged=True,
                 exact_cases=len(queries),samples=len(queries)*2*2*SAMPLES,warmups=len(queries)*2*2*WARM,
                 disk_peak=guard.disk_peak,free_min=guard.free_min)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("triplebit",type=Path);p.add_argument("oxigraph",type=Path);p.add_argument("jena_bin",type=Path)
    p.add_argument("--fixture",choices=("million","business"),required=True)
    p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();binaries={key:getattr(a,key).resolve() for key in ("triplebit","oxigraph")};jena=a.jena_bin.resolve()
    assert digest(binaries["triplebit"])==TB_SHA and digest(binaries["oxigraph"])==OX_SHA
    assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==BASE
    assert os.sched_getaffinity(0)=={4,5,6,7}
    scratch=a.scratch.resolve();assert scratch.is_dir() and shutil.disk_usage(scratch).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-current-reference-",dir=scratch) as t:
        guard=Guard(Path(t),a.logs.resolve(),out)
        def deadline(*_):raise TimeoutError("fixture 360s signal deadline")
        signal.signal(signal.SIGALRM,deadline);signal.alarm(FIXTURE_LIMIT)
        guard.record("setup",native_source=BASE,binaries={k:digest(v) for k,v in binaries.items()},
                     python_manifest=python_manifest(),jena_archive_sha256=JENA_ARCHIVE_SHA,
                     jena_manifest=verify_jena(jena),fixture=a.fixture,cpus=sorted(os.sched_getaffinity(0)),
                     samples=SAMPLES,warmups=WARM,engine_rss_guard=ENGINE_RSS,pair_rss_guard=PAIR_RSS,
                     disk_guard=DISK_CAP,free_min=MIN_FREE,fixture_limit_s=FIXTURE_LIMIT)
        try:qualify(guard,binaries,jena,a.fixture=="business")
        except BaseException as error:
            guard.record("failed",exception=type(error).__name__,detail=str(error)[:1000]);raise
        finally:signal.alarm(0)
    print(a.fixture+" exact current/reference comparison",flush=True)


if __name__=="__main__":main()
