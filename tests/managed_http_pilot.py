"""Bounded private managed HTTP pilot: recorded writer, pinned/unpinned
readers, exact receipt chain and independent full RDF model.

No live dataset, retries or performance claim. Linux prlimit/flock/psutil
only. Source seed must be the independently known synthetic checkpoint.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock, Thread
from time import monotonic, perf_counter_ns, sleep
from urllib.parse import quote, urlsplit

import psutil

ROOT=Path(__file__).resolve().parents[1]
MIB=1024**2
CLI_CAP=128*MIB
RSS_CAP=512*MIB
DISK_CAP=int(1.25*1024**3)
MIN_FREE=2*1024**3
SEED_SHA="811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d"
SEED_COUNT=1_000_002
NATIVE_SHA="ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1"
GRAPH="urn:tb:pilot:events"
PRED="<urn:tb:pilot:marker>"
OBJ="<urn:tb:pilot:committed>"
SUB="<urn:tb:pilot:s:"
TSV="text/tab-separated-values"
JSON="application/json"
VERSION=re.compile(r"[0-9]+-[0-9]+\Z")
WRITES=120


def digest(path):
    d=sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(MIB),b""):
            d.update(block)
    return d.hexdigest()


def manifest(root):
    assert root.is_dir() and not root.is_symlink()
    result={}
    for p in sorted(root.iterdir()):
        st=p.lstat()
        assert stat.S_ISREG(st.st_mode) and not p.is_symlink(),("nonregular seed entry",p.name)
        result[p.name]=dict(sha256=digest(p),size=st.st_size)
    assert "HEAD" in result
    return result


def sorted_hash(path):
    count=0; d=sha256()
    with path.open("rb") as f:
        for row in f:
            assert row.endswith(b"\n"),"truncated export"
            count+=1;d.update(row)
    return count,d.hexdigest()


def subject(i):return f"{SUB}{i:09d}>"
def row(i):return f"{subject(i)} {PRED} {OBJ}"
def update(i):return f"INSERT DATA {{ {row(i)} . GRAPH <{GRAPH}> {{ {row(i)} . }} }}"
def rid(i,namespace=1):return f"{(namespace<<124)+i+1:032x}" # distinct fresh-fixture namespace


def number(term):
    assert term.startswith(SUB) and term.endswith(">"),term
    value=term[len(SUB):-1]
    assert len(value)==9 and value.isascii() and value.isdigit(),term
    return int(value)


def prefix(values):
    assert len(values)==len(set(values)) and set(values)==set(range(len(values))),("not exact prefix",values[:10])
    assert len(values)<=WRITES+1
    return len(values)


def event_prefix(payload):
    values=[]
    for line in payload.decode("utf-8").splitlines():
        fields=line.split(" ")
        assert len(fields)==4 and fields[1:]==[PRED,OBJ,"."],line
        values.append(number(fields[0]))
    return prefix(values)


def union_prefix(payload):
    lines=payload.decode("utf-8").splitlines()
    assert lines and lines[0]=="?s\t?a\t?b",lines[:1]
    left=[];right=[]
    for line in lines[1:]:
        fields=line.split("\t")
        assert len(fields)==3,line
        s,a,b=fields
        if (a,b)==(OBJ,""):
            left.append(number(s))
        elif (a,b)==("",OBJ):
            right.append(number(s))
        else:
            raise AssertionError(("wrong UNION binding",line))
    assert prefix(left)==prefix(right),("incomplete cross-graph publication",left[:5],right[:5])
    return len(left)


class Pilot:
    def __init__(self,binary,seed,work,logdir,out,server_cpus,*,operator_environment=None,id_namespace=1):
        self.binary=binary;self.seed=seed;self.work=work;self.logdir=logdir
        self.out=out;self.log_lock=Lock();self.deadline=monotonic()+240
        self.db=work/"catalog"
        self.abort=Event()
        self.server_cpus=server_cpus
        self.operator_environment=operator_environment
        self.id_namespace=id_namespace
        self.disk_peak=0;self.disk_free_min=shutil.disk_usage(work).free
        self.tokens={role:secrets.token_urlsafe(32) for role in ("read","write")}
        self.config=work/"auth.json"
        fd=os.open(self.config,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,"w") as stream:
            json.dump({"version":1,"tokens":[{"role":role,"sha256":sha256(token.encode()).hexdigest()}
                    for role,token in self.tokens.items()]},stream)

    def id(self,i):
        return rid(i,self.id_namespace)

    def record(self,kind,**fields):
        with self.log_lock:
            self.out.write(json.dumps(dict(kind=kind,**fields),ensure_ascii=True)+"\n")
            self.out.flush()

    def remaining(self):
        remaining=self.deadline-monotonic()
        if remaining<=0:
            self.abort.set()
            raise TimeoutError("overall 240s pilot deadline")
        return remaining

    def disk(self):
        total=0
        for path in self.work.rglob("*"):
            try:
                info=path.lstat()
            except FileNotFoundError:
                continue  # concurrent atomic catalog replacement
            if stat.S_ISREG(info.st_mode):
                total+=info.st_size
        self.disk_peak=max(self.disk_peak,total)
        self.disk_free_min=min(self.disk_free_min,shutil.disk_usage(self.work).free)
        if total>DISK_CAP:
            self.abort.set()
            raise RuntimeError("private fixture disk guard exceeded")
        return total

    def run(self,*cmd,body=None,timeout=90):
        self.remaining();self.disk()
        start=monotonic()
        proc=subprocess.run(["prlimit",f"--as={CLI_CAP}:{CLI_CAP}","--",*map(str,cmd)],
            cwd=self.work,input=body,capture_output=True,
            env={**os.environ,"LC_ALL":"C"},timeout=min(timeout,self.remaining()))
        self.record("cli",operation=Path(str(cmd[0])).name+" "+str(cmd[1] if len(cmd)>1 else ""),
                    exit=proc.returncode,elapsed_s=round(monotonic()-start,3))
        if proc.returncode:
            raise RuntimeError(("bounded CLI failed",str(cmd[1]),proc.stderr.decode("utf-8","replace")[-1500:]))
        self.disk()
        return proc.stdout

    def cli(self,*args,**kwargs):
        return self.run(self.binary,*args,**kwargs)

    def info(self):
        return json.loads(self.cli("dataset-info",self.db,"--graph-memory-mib","8","--with-version"))

    def export(self,tag,version):
        raw=self.work/f"{tag}.nq";ordered=self.work/f"{tag}.sorted.nq"
        self.cli("dataset-export",self.db,"nquads","--graph-memory-mib","32","--expect-version",version,
                 "--sequential-graphs","--output",raw,timeout=90)
        self.run("sort","-S","16M","-T",self.work,"-o",ordered,raw,timeout=90)
        raw.unlink()
        result=sorted_hash(ordered)
        self.record("exact_export",tag=tag,rows=result[0],sha256=result[1])
        return ordered,result

    def request(self,url,method,path,role,*,body=None,headers=None):
        self.remaining()
        peer=urlsplit(url)
        assert peer.hostname=="127.0.0.1"
        conn=http.client.HTTPConnection(peer.hostname,peer.port,timeout=min(15,self.remaining()))
        start=perf_counter_ns()
        try:
            h={"Authorization":"Bearer "+self.tokens[role],"Connection":"close"}
            if headers:h.update(headers)
            conn.request(method,path,body=body,headers=h)
            response=conn.getresponse()
            length=response.getheader("Content-Length")
            payload=response.read(MIB+1)
            elapsed=perf_counter_ns()-start
            # Existing reply contract intentionally omits Content-Length
            # on a bodyless 204. Never interpret that as transport loss.
            if response.status==204:
                assert length is None and not payload,(method,path,length,len(payload))
            else:
                assert length is not None and 0<=int(length)==len(payload)<=MIB,(method,path,length,len(payload))
            assert response.headers.get_all("X-TripleBit-API-Version")==["1"],response.status
            assert response.getheader("Cache-Control")=="no-store",response.status
            return response.status,response.headers,payload,elapsed
        except (OSError,http.client.HTTPException) as err:
            self.record("transport_error",role=role,method=method,path=path,
                        exception=type(err).__name__,errno=getattr(err,"errno",None))
            raise
        finally:
            conn.close()

    def metadata(self,url):
        status,h,body,ns=self.request(url,"GET","/v1/graphs","read",headers={"Accept":JSON})
        assert status==200,(status,body[:200])
        data=json.loads(body)
        assert set(data["graphs"])=={None,GRAPH} and data["next_offset"] is None,data
        token=data["version"]
        assert isinstance(token,str) and VERSION.fullmatch(token),data
        return token,ns

    def pinned(self,url,token):
        path="/v1/data?graph="+quote(GRAPH,safe="")
        status,h,body,ns=self.request(url,"GET",path,"read",headers={
            "Accept":"application/n-triples","X-TripleBit-Expect-Version":token})
        if status==409:
            assert json.loads(body)["code"]=="stale_dataset",body
            return status,None,ns
        assert status==200,(status,body[:200])
        assert h.get_all("X-TripleBit-Dataset-Version")==[token],h
        assert "application/n-triples"==h.get_content_type()
        return status,event_prefix(body),ns

    def read_query(self,url,query):
        s,h,b,ns=self.request(url,"POST","/v1/sparql","read",body=query.encode(),
            headers={"Content-Type":"application/sparql-query","Accept":TSV})
        assert s==200 and h.get_content_type()==TSV,(s,b[:200])
        return b,ns

    def point(self,url,i):
        i=i%1_000_000
        b,ns=self.read_query(url,f"SELECT ?o {{ <https://example.test/s/{i:09d}> <urn:p:large> ?o }}")
        assert b==f"?o\n<https://example.test/o/{i:09d}>\n".encode(),b[:200]
        return ns

    def union(self,url):
        b,ns=self.read_query(url,f"SELECT ?s ?a ?b {{ {{ ?s {PRED} ?a }} UNION {{ GRAPH <{GRAPH}> {{ ?s {PRED} ?b }} }} }}")
        return union_prefix(b),ns

    def usage(self,url):
        s,h,b,ns=self.request(url,"GET","/v1/write-receipts","write",headers={"Accept":JSON})
        assert s==200,(s,b[:200])
        data=json.loads(b)
        assert data["used"]+data["remaining"]==data["limit"] and VERSION.fullmatch(data["version"]),data
        return data

    def post(self,url,id,token,body):
        return self.request(url,"POST","/v1/recorded-sparql","write",body=body.encode(),
            headers={"Content-Type":"application/sparql-update","X-TripleBit-Write-ID":id,
                     "X-TripleBit-Write-Expect-Version":token})

    def receipt(self,url,id,absent=False):
        s,h,b,ns=self.request(url,"GET","/v1/write-receipts/"+id,"write",headers={"Accept":JSON})
        data=json.loads(b)
        if absent:
            assert s==404 and data["code"]=="receipt_not_observed",data
            return None
        assert s==200 and data["status"]=="committed" and data["request_id"]==id,data
        assert VERSION.fullmatch(data["previous_version"]) and VERSION.fullmatch(data["committed_version"]),data
        assert data["previous_version"]!=data["committed_version"],data
        assert data["inserted"]==2 and data["deleted"]==0,data
        return data

    def accept(self,url,i,token):
        id=self.id(i)
        s,h,b,ns=self.post(url,id,token,update(i))
        assert s==204 and not b,(s,b[:200])
        receipt=self.receipt(url,id)
        assert receipt["previous_version"]==token,receipt
        self.record("write",index=i,wire_ns=ns,receipt=receipt)
        return receipt

    @contextmanager
    def server(self,cap,queue,label,*,environment=None,observer=None,interval=.2):
        log=self.logdir/f"{label}.server.log"
        args=["prlimit",f"--as={cap*MIB}:{cap*MIB}","--","taskset","-c",self.server_cpus,
             os.fspath(Path(os.sys.executable)),"-m","triplebit_http.server",str(self.db),
             "--binary",str(self.binary),"--port","0","--dataset","--allow-update","--dataset-disk-reads",
             "--dataset-scope-default-reads","--dataset-reuse-default-reads","--dataset-bounded-data-writes",
             "--dataset-coordinate-writes","--dataset-write-receipts","--memory-mib","8","--timeout-ms","10000",
             "--workers","5","--queue-size",str(queue),"--auth-config",str(self.config)]
        stats={"samples":0,"peak_rss_sum":0,"peak_processes":0,"peak_parent_vms":0,
               "peak_parent_threads":0,"peak_child_vms":0,"guard":None}
        stop=Event()
        if environment is None:
            environment=self.operator_environment
        env=dict(os.environ) if environment is None else dict(environment)
        env["PYTHONPATH"]=str(ROOT/"python")
        with log.open("wb") as stream:
            p=subprocess.Popen(args,stdout=stream,stderr=subprocess.STDOUT,
                cwd=self.work,env=env,start_new_session=True)
            self.probe_pid=p.pid
            def monitor():
                while not stop.is_set():
                    try:
                        root=psutil.Process(p.pid)
                        processes=[root,*root.children(recursive=True)]
                        rss=0
                        for proc in processes:
                            try:
                                mi=proc.memory_info()
                                rss+=mi.rss
                                if proc.pid==root.pid:
                                    stats["peak_parent_vms"]=max(stats["peak_parent_vms"],mi.vms)
                                    stats["peak_parent_threads"]=max(stats["peak_parent_threads"],proc.num_threads())
                                else:
                                    stats["peak_child_vms"]=max(stats["peak_child_vms"],mi.vms)
                            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                        stats["samples"]+=1
                        stats["peak_rss_sum"]=max(stats["peak_rss_sum"],rss)
                        stats["peak_processes"]=max(stats["peak_processes"],len(processes))
                        if rss>RSS_CAP:raise RuntimeError("sampled aggregate RSS >512 MiB")
                        if observer is not None:observer(p.pid,label)
                        self.remaining();self.disk()
                    except psutil.NoSuchProcess:
                        return
                    except (RuntimeError,TimeoutError) as err:
                        stats["guard"]=str(err);self.abort.set()
                        try:os.killpg(p.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        return
                    stop.wait(interval)
            sampler=Thread(target=monitor,daemon=True);sampler.start()
            try:
                until=min(monotonic()+15,self.deadline)
                url=None
                while p.poll() is None and monotonic()<until:
                    with log.open("r",errors="replace") as f:
                        lines=[line.strip() for line in f]
                    match=next((line for line in lines if re.fullmatch(r"http://127\.0\.0\.1:[0-9]+",line)),None)
                    if match:
                        url=match;break
                    sleep(.025)
                if url is None:
                    raise RuntimeError(("server startup failed",label,p.poll()))
                self.record("server_start",label=label,per_process_as_mib=cap,queue=queue,
                            malloc_arena_max=env.get("MALLOC_ARENA_MAX"))
                yield url
                assert stats["guard"] is None,stats
            finally:
                stop.set();sampler.join(timeout=2)
                if p.poll() is None:
                    os.killpg(p.pid,signal.SIGTERM)
                    try:p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=3)
                self.record("server_resources",label=label,cap_mib=cap,queue=queue,**stats,
                            disk_peak=self.disk_peak,free_min=self.disk_free_min)
                self.probe_pid=None

    def smoke(self,url,version):
        token,_=self.metadata(url);assert token==version
        status,n,_=self.pinned(url,token);assert (status,n)==(200,0)
        self.point(url,0)
        n,_=self.union(url);assert n==0
        usage=self.usage(url);assert usage["version"]==version and usage["used"]==0
        self.record("cap_smoke",version=version,status="exact_read_only_ok")

    def prewrite_concurrent_smoke(self,url,initial,stale_version,cap,*,smoke_id=None):
        """Exercise both executor paths concurrently before tracked writes.
        The one writer request is intentionally fenced to a prior catalog,
        never a legitimate commit. Verify absent receipt and unchanged HEAD.
        """
        assert initial!=stale_version
        if smoke_id is None:smoke_id=self.id(WRITES+10+int(cap==768))
        barrier=Barrier(5,timeout=8)
        def read(i):
            barrier.wait()
            token,_=self.metadata(url)
            assert token==initial
            assert self.pinned(url,token)[:2]==(200,0)
            self.point(url,i)
            assert self.union(url)[0]==0
        def stale():
            barrier.wait()
            status,h,body,ns=self.post(url,smoke_id,stale_version,update(WRITES+10+int(cap==768)))
            data=json.loads(body)
            assert (status,data["code"],data["write_outcome"])==(409,"stale_write_catalog","not_committed"),data
            self.receipt(url,smoke_id,absent=True)
            self.record("prewrite_smoke_stale",cap=cap,status=status,receipt_absent=True,request_id=smoke_id)
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures=[pool.submit(read,i) for i in range(4)]+[pool.submit(stale)]
            for f in futures:f.result(timeout=self.remaining())
        self.record("prewrite_concurrent_smoke",cap=cap,readers=4,stale_writer=1,exact=True)

    def mixed(self,url,version):
        chain=[]; observed=[];writer_done=Event();barrier=Barrier(5,timeout=10)
        def writer():
            current=version
            barrier.wait()
            try:
                for i in range(WRITES):
                    if self.abort.is_set():raise RuntimeError("pilot aborted")
                    receipt=self.accept(url,i,current)
                    chain.append(receipt)
                    current=receipt["committed_version"]
                return current
            finally:
                writer_done.set()

        def reader(index):
            barrier.wait()
            iteration=0
            try:
                while (not writer_done.is_set() or iteration==0) and iteration<1000:
                    if self.abort.is_set():raise RuntimeError("pilot aborted")
                    token,mns=self.metadata(url)
                    status,n,gns=self.pinned(url,token)
                    point_ns=self.point(url,(index*10007+iteration*7919)%1_000_000)
                    u,uns=self.union(url)
                    obs=dict(reader=index,iteration=iteration,token=token,graph_status=status,
                             pinned_prefix=n,union_prefix=u,metadata_ns=mns,graph_ns=gns,
                             point_ns=point_ns,union_ns=uns)
                    observed.append(obs);self.record("read",**obs)
                    iteration+=1
                assert iteration>0 and writer_done.is_set(),"reader iteration budget exhausted before writer"
            except BaseException:
                self.abort.set()
                raise
        start=monotonic()
        with ThreadPoolExecutor(max_workers=5) as pool:
            future_writer=pool.submit(writer)
            futures=[pool.submit(reader,i) for i in range(4)]
            try:
                final=future_writer.result(timeout=self.remaining())
                for f in futures:f.result(timeout=self.remaining())
            except BaseException:
                self.abort.set()
                raise
        assert len(chain)==WRITES
        expected={version:0,**{r["committed_version"]:i+1 for i,r in enumerate(chain)}}
        assert len(expected)==WRITES+1
        for row in observed:
            token=row["token"];assert token in expected,row
            if row["graph_status"]==200:assert row["pinned_prefix"]==expected[token],row
            else:assert row["graph_status"]==409,row
            assert 0<=row["union_prefix"]<=WRITES,row
        # Fresh stable positive pin after writer+readers quiesce, not a
        # retry of any deliberate stale response.
        token,_=self.metadata(url);assert token==final
        status,count,_=self.pinned(url,token);assert (status,count)==(200,WRITES)
        u,_=self.union(url);assert u==WRITES
        use=self.usage(url);assert use["version"]==final and use["used"]==WRITES
        self.record("mixed_summary",writes=len(chain),reader_cycles=len(observed),
                    pinned_ok=sum(x["graph_status"]==200 for x in observed),
                    pinned_stale=sum(x["graph_status"]==409 for x in observed),
                    elapsed_s=round(monotonic()-start,3),final_version=final,
                    per_reader={str(i):sum(x["reader"]==i for x in observed) for i in range(4)})
        return chain,final

    def control(self,url,initial,chain,current):
        # One held fresh write reaches the native coordinator; writer
        # admission has queue0. Second fresh write must be explicitly
        # refused before any native receipt, not retried.
        busy_id=self.id(WRITES+1)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with (self.db/"WRITERS").open("rb") as hold:
                fcntl.flock(hold,fcntl.LOCK_EX)
                try:
                    future=pool.submit(self.post,url,self.id(WRITES),current,update(WRITES))
                    until=min(monotonic()+3,self.deadline)
                    while True:
                        try:
                            with (self.db/"HTTP-WRITER").open("rb") as observe:
                                fcntl.flock(observe,fcntl.LOCK_SH|fcntl.LOCK_NB)
                        except BlockingIOError:
                            break
                        assert monotonic()<until,"held writer did not reach coordinator"
                        sleep(.01)
                    s,h,b,ns=self.post(url,busy_id,current,update(WRITES+1))
                    err=json.loads(b)
                    assert s==503 and err["code"]=="busy" and h.get_all("Retry-After")==["1"],(s,err)
                    self.record("controlled_busy",status=s,code=err["code"],wire_ns=ns,request_id=busy_id)
                finally:
                    fcntl.flock(hold,fcntl.LOCK_UN)
                s,h,b,ns=future.result(timeout=self.remaining())
        assert s==204 and not b,(s,b[:200])
        receipt=self.receipt(url,self.id(WRITES));assert receipt["previous_version"]==current
        chain.append(receipt);final=receipt["committed_version"]
        self.receipt(url,busy_id,absent=True)
        # Fresh stale ID and stale read, separately; replay exact first
        # ID only as explicit idempotency verification, never retries.
        stale=self.id(WRITES+2)
        s,h,b,ns=self.post(url,stale,initial,update(WRITES+2))
        data=json.loads(b)
        assert (s,data["code"],data["write_outcome"])==(409,"stale_write_catalog","not_committed"),data
        self.receipt(url,stale,absent=True)
        assert self.pinned(url,initial)[0]==409
        s,h,b,ns=self.post(url,self.id(0),initial,update(0));assert s==204 and not b
        assert self.receipt(url,self.id(0))==chain[0]
        s,h,b,ns=self.post(url,self.id(0),initial,update(WRITES+3))
        data=json.loads(b)
        assert s==409 and data["code"]=="write_request_mismatch",data
        use=self.usage(url);assert use["version"]==final and use["used"]==WRITES+1
        token,_=self.metadata(url);assert token==final
        assert self.pinned(url,token)[:2]==(200,WRITES+1)
        assert self.union(url)[0]==WRITES+1
        self.record("control_done",busy_receipt_absent=True,stale_receipt_absent=True,stale_pin=409,
                    replay_same_receipt=True,changed_body=409,accepted=WRITES+1,final_version=final)
        return final

    def execute(self):
        before=manifest(self.seed)
        self.record("seed_manifest",files=before)
        try:
            assert sum(x["size"] for x in before.values())<DISK_CAP
            shutil.copytree(self.seed,self.db)
            assert manifest(self.db)==before
            self.disk()
            seed_info=self.info()
            assert seed_info["graphs"]==[dict(graph=None,triples=SEED_COUNT,wal_segments=0)],seed_info
            seed_sorted,seed_hash=self.export("seed",seed_info["version"])
            assert seed_hash==(SEED_COUNT,SEED_SHA),seed_hash
            self.cli("dataset-update",self.db,"-",body=f"CREATE GRAPH <{GRAPH}>".encode())
            version=self.info()["version"]
            self.cli("dataset-write-receipt-policy",self.db,"--require-fenced","--expect-version",version)
            start=self.info();initial=start["version"]
            assert {g["graph"]:g["triples"] for g in start["graphs"]}=={None:SEED_COUNT,GRAPH:0}
            initial_head=digest(self.db/"HEAD")
            cap=512
            # A semantic mismatch is not a memory-smoke fallback reason.
            # Only startup/transport failure before tracked writes may
            # try 768, and HEAD must remain unchanged. Reuse successful
            # prewrite smoke's process for load to preserve warmed pools.
            passed=False
            try:
                with self.server(cap,2,"cap512-smoke-and-mixed") as url:
                    self.smoke(url,initial)
                    self.prewrite_concurrent_smoke(url,initial,version,cap)
                    assert digest(self.db/"HEAD")==initial_head
                    passed=True
                    chain,current=self.mixed(url,initial)
            except (RuntimeError,OSError,http.client.HTTPException) as err:
                if passed or self.operator_environment is not None:raise
                assert not self.abort.is_set() and digest(self.db/"HEAD")==initial_head
                self.record("cap_smoke_failed",cap=cap,exception=type(err).__name__,initial_head_unchanged=True)
                cap=768
                with self.server(cap,2,"cap768-smoke-and-mixed") as url:
                    self.smoke(url,initial)
                    self.receipt(url,self.id(WRITES+10),absent=True)
                    self.prewrite_concurrent_smoke(url,initial,version,cap)
                    assert digest(self.db/"HEAD")==initial_head
                    passed=True
                    chain,current=self.mixed(url,initial)
            with self.server(cap,0,"control") as url:final=self.control(url,initial,chain,current)
            assert len(chain)==WRITES+1
            assert [r["previous_version"] for r in chain]==[initial]+[r["committed_version"] for r in chain[:-1]]
            info=self.info();assert info["version"]==final
            assert {g["graph"]:g["triples"] for g in info["graphs"]}=={None:SEED_COUNT+WRITES+1,GRAPH:WRITES+1}
            actual_sorted,actual=self.export("final",final)
            additions=self.work/"additions.nq";sorted_add=self.work/"additions.sorted.nq";expected_sorted=self.work/"expected.sorted.nq"
            with additions.open("w") as f:
                for i in range(WRITES+1):
                    f.write(row(i)+" .\n"+row(i)+f" <{GRAPH}> .\n")
            self.run("sort","-S","16M","-T",self.work,"-o",sorted_add,additions)
            self.run("sort","-m","-S","16M","-T",self.work,"-o",expected_sorted,seed_sorted,sorted_add)
            expected=sorted_hash(expected_sorted)
            assert actual==expected and expected[0]==SEED_COUNT+2*(WRITES+1),(actual,expected)
            self.record("final_exact_model",rows=actual[0],sha256=actual[1],expected_sha256=expected[1],
                        receipts=WRITES+1,cap_mib=cap,disk_peak=self.disk_peak,free_min=self.disk_free_min,
                        elapsed_s=round(240-self.remaining(),3))
        finally:
            assert manifest(self.seed)==before,"original synthetic seed changed"
            self.record("original_seed_unchanged",verified=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path);p.add_argument("seed",type=Path)
    p.add_argument("--scratch",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    p.add_argument("--server-cpus",default="4-7")
    p.add_argument("--arena-max2",action="store_true",
                   help="explicit Linux/glibc operator trial; cap512 only, fresh tracked-ID namespace")
    a=p.parse_args()
    binary=a.binary.resolve(); seed=a.seed.resolve()
    assert digest(binary)==NATIVE_SHA
    assert seed.is_dir() and not a.seed.is_symlink()
    # Only explicit canonical private synthetic seed, not a live catalog
    # selected from elsewhere. All files independently verified below.
    assert seed.name=="seed-1000000" and seed.parent.name=="seeds" and seed.parent.parent.name=="p2-lexical-validation"
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    start=monotonic()
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-managed-http-pilot-",dir=dest) as tmp:
        work=Path(tmp);assert work.stat().st_mode&0o077==0
        if a.arena_max2:
            assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc "), "Linux/glibc operator test only"
        operator_env={**os.environ,"MALLOC_ARENA_MAX":"2"} if a.arena_max2 else None
        pilot=Pilot(binary,seed,work,a.logs,out,a.server_cpus,operator_environment=operator_env,
                    id_namespace=3 if a.arena_max2 else 1)
        pilot.record("setup",operator_arena_max=2 if a.arena_max2 else None,
                     synthetic_id_namespace=pilot.id_namespace,
                     libc=os.confstr("CS_GNU_LIBC_VERSION"),
                     native_sha256=NATIVE_SHA,source_revision="576cef6b1d060fb585fc1ff80b8dcf764ba14e8f",
                     python_sha256={str(p.relative_to(ROOT)):digest(p) for p in sorted((ROOT/"python/triplebit_http").glob("*.py"))},
                     client_affinity=sorted(os.sched_getaffinity(0)),server_affinity=a.server_cpus,
                     limits=dict(overall_s=240,cli_as_mib=128,aggregate_rss_guard_mib=512,private_disk_bytes=DISK_CAP,
                                 initial_free_bytes=shutil.disk_usage(dest).free))
        try:pilot.execute()
        except BaseException as err:
            pilot.record("failed",exception=type(err).__name__,detail=str(err)[:1000])
            raise
    print("managed HTTP pilot exact, private fixture cleaned",round(monotonic()-start,3),flush=True)


if __name__=="__main__":main()
