"""Opt-in 10M compact synthetic sustained managed HTTP workload.

Never reads a supplied dataset. Setup is separately bounded, then one
paced recorded writer and concurrent exact-model readers across periodic
full checkpoints. No external data, automatic retries or performance comparison.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import http.client
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from threading import Barrier, Event, Lock, Thread
from time import monotonic, perf_counter_ns, sleep
from urllib.parse import quote, urlsplit

import psutil

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024**2
GIB = 1024**3
NS = "urn:tb:grid:"
REL = f"<{NS}rel>"
SLOT = f"<{NS}slot>"
STATE = f"<{NS}state>"
MIRROR = f"{NS}mirror"
VERSION = re.compile(r"[0-9]+-[0-9]+\Z")
NATIVE_SHA = "4194049aebe4ca42c89b22ceb2d9e2c9c2a69a746f79090cdd9b94464dd9467e"
SOURCE = "3b5c04cddbfe53f359c5b630b8a6fa23d9b0913e"
NATIVE_TREE = "3fd35f74f04040a5f8ef43e15da26ee57ddea2ce"
PYTHON_TREE = "febe70f1449fafb80f395d7207584228c233e7c0"
DISK_CAP = 3 * GIB
FREE_MIN = 2 * GIB
SETUP_RSS = 4 * GIB
LIVE_RSS = 1 * GIB
SETUP_AS = 4 * GIB
CLI_AS = 1 * GIB
SERVICE_AS = 512 * MIB
OVERALL_S = 900
WRITE_LIMIT = 120
INTERVAL = 1.0
CHECKPOINT_EVERY = 30


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(MIB), b""):
            h.update(block)
    return h.hexdigest()


def subject(i):
    return f"<{NS}s:{i:05d}>"


def obj(j):
    return f"<{NS}o:{j:04d}>"


def epoch(i):
    return f"<{NS}epoch:{i:04d}>"


def marker(i):
    return f"{SLOT} {STATE} {epoch(i)}"


def model_rows(i):
    return sorted((marker(i) + " .\n", marker(i) + f" <{MIRROR}> .\n"))


def body(before, after):
    def group(i):
        return f"{marker(i)} . GRAPH <{MIRROR}> {{ {marker(i)} . }}"
    return f"DELETE DATA {{ {group(before)} }}; INSERT DATA {{ {group(after)} }}".encode()


def request_id(i, namespace):
    return f"{(namespace << 124) + i:032x}"


def exact_file(path):
    d, n = sha256(), 0
    with path.open("rb") as f:
        for line in f:
            assert line.endswith(b"\n")
            n += 1
            d.update(line)
    return n, d.hexdigest()


def expected(base, base_count, current):
    # Fixed-width lexical order: all generated :s: rows sort before :slot.
    h = sha256()
    with base.open("rb") as f:
        for block in iter(lambda: f.read(MIB), b""):
            h.update(block)
    for row in model_rows(current):
        h.update(row.encode())
    return base_count + 2, h.hexdigest()


class Trial:
    def __init__(self, binary, work, output, logs, cpu, rows, writes):
        self.binary, self.work, self.output, self.logs, self.cpu = binary, work, output, logs, cpu
        self.rows, self.writes = rows, writes
        self.subjects = rows // 1000
        self.namespace = 0xb if rows == 1_000_000 else 0xa
        self.db = work / "catalog"
        self.base = work / "base.nt"
        self.stop = Event()
        self.abort = Event()
        self.lock = Lock()
        self.process_lock = Lock()
        self.processes = set()
        self.deadline = monotonic() + OVERALL_S
        self.rss_cap = SETUP_RSS
        self.disk_peak = 0
        self.free_min = shutil.disk_usage(work).free
        self.rss_peak = 0
        self.phase = "setup"
        self.phase_peak = {}
        self.samples = 0
        self.guard_reason = None
        self.versions = {}
        self.pins = []
        self.observed = []
        self.receipts = []
        self.timings = {}
        self.read_intervals = []
        self.checkpoint_intervals = []
        self.tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        config = work / "auth.json"
        fd = os.open(config, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"version": 1, "tokens": [{"role": r, "sha256": sha256(t.encode()).hexdigest()}
                                                for r,t in self.tokens.items()]}, f)
        self.config = config

    def record(self, kind, **values):
        with self.lock:
            self.output.write(json.dumps(dict(kind=kind, **values), ensure_ascii=True) + "\n")
            self.output.flush()

    def remaining(self):
        left = self.deadline - monotonic()
        if self.abort.is_set():
            raise RuntimeError(self.guard_reason or "qualification aborted")
        if left <= 0:
            raise TimeoutError("overall 900s deadline")
        return left

    def launch(self, argv, *, cap, **kwargs):
        self.remaining()
        command = ["prlimit", f"--as={cap}:{cap}", "--", "taskset", "-c", self.cpu, *map(str, argv)]
        child = subprocess.Popen(command, cwd=self.work, start_new_session=True, **kwargs)
        with self.process_lock:
            self.processes.add(child)
        return child

    def kill_owned(self, child, sig=signal.SIGKILL):
        # Own a process group created by this test; never target unrelated
        # native processes or another fixture. Parent wait is mandatory.
        if child.poll() is None:
            try:
                os.killpg(child.pid, sig)
            except ProcessLookupError:
                pass

    def monitor(self):
        while not self.stop.is_set():
            try:
                rss = 0
                procset = {}
                with self.process_lock:
                    parents = tuple(self.processes)
                for child in parents:
                    try:
                        parent = psutil.Process(child.pid)
                        for process in [parent, *parent.children(recursive=True)]:
                            procset[process.pid] = process
                    except psutil.NoSuchProcess:
                        continue
                for process in procset.values():
                    try:
                        rss += process.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                disk = 0
                for path in self.work.rglob("*"):
                    try:
                        info = path.lstat()
                    except FileNotFoundError:
                        continue
                    if stat.S_ISREG(info.st_mode):
                        disk += info.st_size
                free = shutil.disk_usage(self.work).free
                self.rss_peak = max(self.rss_peak, rss)
                self.phase_peak[self.phase] = max(self.phase_peak.get(self.phase, 0), rss)
                self.disk_peak = max(self.disk_peak, disk)
                self.free_min = min(self.free_min, free)
                self.samples += 1
                if rss > self.rss_cap:
                    raise RuntimeError("sampled child process-tree RSS guard")
                if disk > DISK_CAP or free < FREE_MIN:
                    raise RuntimeError("private disk/headroom guard")
                if monotonic() >= self.deadline:
                    raise TimeoutError("overall wall-clock guard")
                if self.samples % 5 == 0:
                    self.record("resource", phase=self.phase, rss=rss, disk=disk, free=free, processes=len(procset))
            except Exception as exc:
                self.guard_reason = str(exc)
                self.abort.set()
                self.record("guard_stop", phase=self.phase, reason=self.guard_reason)
                with self.process_lock:
                    for child in self.processes:
                        self.kill_owned(child)
                return
            self.stop.wait(.2)

    def run(self, argv, *, cap=CLI_AS, payload=None, timeout=100):
        start = monotonic()
        env = {**os.environ, "LC_ALL": "C", "MALLOC_ARENA_MAX": "2"}
        child = self.launch(argv, cap=cap, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            try:
                out, err = child.communicate(input=payload, timeout=min(timeout, self.remaining()))
            except subprocess.TimeoutExpired:
                self.kill_owned(child)
                child.communicate()
                self.record("cli_timeout", operation=str(argv[1]))
                raise
            self.record("cli", operation=str(argv[1]), exit=child.returncode,
                        elapsed_s=round(monotonic()-start, 6))
            if child.returncode:
                self.record("cli_failure", operation=str(argv[1]), stderr=err.decode("utf8","replace")[-1000:])
                raise RuntimeError(f"native command failed: {argv[1]} exit {child.returncode}")
            self.remaining()
            return out
        finally:
            if child.poll() is None:
                self.kill_owned(child)
                child.wait()
            with self.process_lock:
                self.processes.discard(child)

    def cli(self, *argv, **kwargs):
        return self.run([self.binary, *argv], **kwargs)

    def catalog(self):
        view = json.loads(self.cli("dataset-list", self.db, "--json"))
        assert set(view["graphs"]) == {None, MIRROR} and view["next_offset"] is None
        assert VERSION.fullmatch(view["version"])
        return view["version"]

    def export(self, current, version, label):
        raw = self.work / "export.nq"
        ordered = self.work / "export.sorted.nq"
        self.cli("dataset-export", self.db, "nquads", "--expect-version", version,
                 "--graph-memory-mib", "64", "--sequential-graphs", "--output", raw, timeout=120)
        self.run(["sort", "-S", "64M", "--parallel=1", "-T", self.work, "-o", ordered, raw], timeout=120)
        raw.unlink()
        actual = exact_file(ordered)
        wanted = expected(self.base, self.rows, current)
        self.record("exact_export", phase=label, rows=actual[0], actual_sha256=actual[1],
                    expected_rows=wanted[0], expected_sha256=wanted[1], version=version)
        assert actual == wanted, "independent full RDF model mismatch"
        ordered.unlink()
        return actual

    def initialize(self):
        with self.base.open("x") as f:
            for i in range(self.subjects):
                if i % 100 == 0:
                    self.remaining()
                f.writelines(f"{subject(i)} {REL} {obj(j)} .\n" for j in range(1000))
        assert exact_file(self.base)[0] == self.rows
        self.record("generated", rows=self.rows, sha256=digest(self.base), bytes=self.base.stat().st_size)
        self.cli("dataset-create", self.db)
        # Only local synthetic explicit LOAD source; no network inputs.
        self.cli("dataset-update", self.db, "-", "--load-source", f"<{NS}input>", self.base,
                 payload=f"LOAD <{NS}input>".encode(), cap=SETUP_AS, timeout=180)
        self.cli("dataset-update", self.db, "-", payload=(
            f"CREATE GRAPH <{MIRROR}>; INSERT DATA {{ {marker(0)} . GRAPH <{MIRROR}> {{ {marker(0)} . }} }}"
        ).encode(), cap=SETUP_AS, timeout=120)
        self.cli("dataset-checkpoint", self.db, "--memory-mib", "64", "--timeout-ms", "120000",
                 timeout=140, cap=SETUP_AS)
        initial = self.catalog()
        self.cli("dataset-write-receipt-policy", self.db, "--require-fenced", "--expect-version", initial)
        initial = self.catalog()
        self.export(0, initial, "initial")
        self.versions[initial] = 0
        return initial

    def request(self, url, method, path, role, *, payload=None, headers=None):
        self.remaining()
        address = urlsplit(url)
        assert address.hostname == "127.0.0.1"
        conn = http.client.HTTPConnection(address.hostname, address.port, timeout=min(30,self.remaining()))
        wire = {"Authorization": "Bearer "+self.tokens[role], "Connection": "close", **(headers or {})}
        started = perf_counter_ns()
        try:
            conn.request(method,path,body=payload,headers=wire)
            reply = conn.getresponse()
            length = reply.getheader("Content-Length")
            data = reply.read(MIB+1)
            ended = perf_counter_ns()
            timing = (ended-started, started, ended)
            if reply.status == 204:
                assert length is None and not data
            else:
                assert length is not None and 0 <= int(length) == len(data) <= MIB
            assert reply.headers.get_all("X-TripleBit-API-Version") == ["1"]
            assert reply.getheader("Cache-Control") == "no-store"
            return reply.status, reply.headers, data, timing
        finally:
            conn.close()

    def measured(self, shape, timing, **metadata):
        ns, start, end = timing
        with self.lock:
            self.timings.setdefault(shape, []).append(ns)
            if shape in ("point_ask","adjacency_1000","atomic_witness","catalog","pinned_ok","pinned_stale"):
                self.read_intervals.append((shape,start,end))
            elif shape=="checkpoint":
                self.checkpoint_intervals.append((start,end))
        self.record("sample", shape=shape, duration_ns=ns, start_ns=start, end_ns=end, **metadata)

    def metadata(self,url):
        st,h,data,ns = self.request(url,"GET","/v1/graphs","read",headers={"Accept":"application/json"})
        doc=json.loads(data)
        assert st==200 and set(doc["graphs"])=={None,MIRROR} and doc["next_offset"] is None
        assert VERSION.fullmatch(doc["version"])
        self.measured("catalog",ns,version=doc["version"])
        return doc["version"]

    def pinned(self,url, ident, index):
        v=self.metadata(url)
        st,h,data,ns=self.request(url,"GET","/v1/data?graph="+quote(MIRROR,safe=""),"read",
                                  headers={"Accept":"application/n-triples","X-TripleBit-Expect-Version":v})
        if st==409:
            assert json.loads(data)["code"]=="stale_dataset"
            self.measured("pinned_stale",ns,reader=ident,index=index,version=v)
            return
        assert st==200 and h.get_all("X-TripleBit-Dataset-Version")==[v] and h.get_content_type()=="application/n-triples"
        match=re.fullmatch(rb"<urn:tb:grid:slot> <urn:tb:grid:state> <urn:tb:grid:epoch:([0-9]{4})> \.\n",data)
        assert match,data[:120]
        n=int(match[1])
        assert 0<=n<=self.writes
        with self.lock:
            self.pins.append((v,n))
        self.measured("pinned_ok",ns,reader=ident,index=index,version=v,epoch=n)

    def read(self,url,ident,index):
        s=(ident*977+index*7919)%self.subjects
        shape=index%4
        if shape==3:
            self.pinned(url,ident,index)
            return
        if shape==0:
            # Repeating exact fixed endpoint positive and negative probes.
            j=(ident*17+index*23)%1000
            exists=index%8==0
            q=f"ASK {{ {subject(s)} {REL} {obj(j if exists else 1000)} }}"
        elif shape==1:
            q=f"SELECT ?o WHERE {{ {subject(s)} {REL} ?o }}"
        else:
            q=f"SELECT ?x ?y WHERE {{ {SLOT} {STATE} ?x . GRAPH <{MIRROR}> {{ {SLOT} {STATE} ?y }} }}"
        st,h,data,ns=self.request(url,"POST","/v1/sparql","read",payload=q.encode(),
                                  headers={"Content-Type":"application/sparql-query","Accept":
                                           "application/sparql-results+json" if shape==0 else "text/tab-separated-values"})
        assert st==200,(shape,st,data[:160])
        qhash=sha256(q.encode()).hexdigest()
        if shape==0:
            assert json.loads(data)["boolean"] is exists
            self.measured("point_ask",ns,reader=ident,index=index,query_sha256=qhash,result=exists)
        elif shape==1:
            lines=data.decode().splitlines()
            assert lines[0]=="?o" and Counter(lines[1:])==Counter(obj(j) for j in range(1000))
            self.measured("adjacency_1000",ns,reader=ident,index=index,query_sha256=qhash,rows=1000)
        else:
            match=re.fullmatch(rb"\?x\t\?y\n<urn:tb:grid:epoch:([0-9]{4})>\t<urn:tb:grid:epoch:([0-9]{4})>\n",data)
            assert match and match[1]==match[2],data[:160]
            n=int(match[1]);assert 0<=n<=self.writes
            with self.lock:
                self.observed.append(n)
            self.measured("atomic_witness",ns,reader=ident,index=index,query_sha256=qhash,epoch=n)

    def id(self,i):
        return request_id(i,self.namespace)

    def write(self,url,i,v,replay=False):
        payload=body(i-1,i)
        self.record("intent", index=i, request_id=self.id(i), original_version=v, body_sha256=sha256(payload).hexdigest(),
                    replay=replay)
        st,h,data,ns=self.request(url,"POST","/v1/recorded-sparql","write",payload=payload,
                                  headers={"Content-Type":"application/sparql-update","X-TripleBit-Write-ID":self.id(i),
                                           "X-TripleBit-Write-Expect-Version":v})
        assert st==204,(st,data[:300])
        if not replay:self.measured("write",ns,index=i)
        st,h,data,ns=self.request(url,"GET","/v1/write-receipts/"+self.id(i),"write")
        receipt=json.loads(data)
        assert st==200 and receipt["request_id"]==self.id(i) and receipt["status"]=="committed"
        assert receipt["previous_version"]==v and VERSION.fullmatch(receipt["committed_version"])
        assert receipt["committed_version"]!=v and (receipt["inserted"],receipt["deleted"])==(2,2)
        if not replay:self.measured("receipt",ns,index=i)
        self.record("receipt",index=i,replay=replay,receipt=receipt)
        return receipt

    def serve(self):
        env={**os.environ,"LC_ALL":"C","MALLOC_ARENA_MAX":"2","PYTHONPATH":str(ROOT/"python")}
        args=[sys.executable,"-m","triplebit_http.server",self.db,"--binary",self.binary,"--port","0",
              "--dataset","--allow-update","--dataset-disk-reads","--dataset-scope-default-reads",
              "--dataset-reuse-default-reads","--dataset-bounded-data-writes","--dataset-coordinate-writes",
              "--dataset-write-receipts","--recorded-write-execution-timeout-ms","20000",
              "--memory-mib","16","--timeout-ms","15000","--workers","5","--queue-size","2","--auth-config",self.config]
        log=self.logs/"server.log"
        stream=log.open("xb")
        child=self.launch(args,cap=SERVICE_AS,env=env,stdout=stream,stderr=subprocess.STDOUT)
        try:
            until=monotonic()+15
            while child.poll() is None and monotonic()<until:
                line=log.read_text(errors="replace").splitlines()
                url=next((x for x in line if re.fullmatch(r"http://127\.0\.0\.1:[0-9]+",x)),None)
                if url:return child,stream,url
                sleep(.05)
            raise RuntimeError("server startup failed")
        except BaseException:
            self.kill_owned(child)
            child.wait()
            stream.close()
            raise

    def mixed(self, initial):
        self.phase="mixed"
        self.rss_cap=LIVE_RSS
        child,stream,url=self.serve()
        done=Event()
        barrier=Barrier(5,timeout=10)
        started=monotonic()
        reader_counts=[0]*4

        def reader(ident):
            try:
                barrier.wait()
                index=0
                while not done.is_set() and not self.abort.is_set():
                    self.read(url,ident,index)
                    index+=1
                    reader_counts[ident]=index
                    done.wait(.1)
            except BaseException as exc:
                self.record("reader_failure",reader=ident,index=reader_counts[ident],error=type(exc).__name__)
                self.abort.set()
                done.set()
                raise

        def writer():
            v=initial
            barrier.wait()
            for i in range(1,self.writes+1):
                self.remaining()
                target=started+(i-1)*INTERVAL
                while monotonic()<target:
                    if self.abort.wait(min(.1,target-monotonic())):self.remaining()
                receipt=self.write(url,i,v)
                self.receipts.append(receipt)
                v=receipt["committed_version"]
                with self.lock:
                    self.versions[v]=i
                if i % CHECKPOINT_EVERY == 0 or i == self.writes:
                    before=v
                    when=perf_counter_ns()
                    result=json.loads(self.cli("dataset-checkpoint",self.db,"--memory-mib","64",
                               "--expect-version",before,"--timeout-ms","45000","--timing",timeout=50))
                    ended=perf_counter_ns()
                    timing=(ended-when,when,ended)
                    v=self.catalog()
                    assert v!=before and result["compacted_graphs"]==2,result
                    with self.lock:
                        self.versions[v]=i
                    self.measured("checkpoint",timing,index=i,from_version=before,to_version=v,
                                  report=result)
            return v

        try:
            with ThreadPoolExecutor(max_workers=5) as pool:
                readers=[pool.submit(reader,i) for i in range(4)]
                write=pool.submit(writer)
                try:
                    final=write.result(timeout=min(240,self.remaining()))
                except BaseException:
                    self.abort.set()
                    raise
                finally:
                    done.set()
                for thread in readers:thread.result(timeout=min(30,self.remaining()))
            elapsed=monotonic()-started
            assert len(self.receipts)==self.writes and all(reader_counts)
            assert all(v in self.versions and self.versions[v]==n for v,n in self.pins)
            assert all(0<=n<=self.writes for n in self.observed)
            assert self.pins and self.observed
            self.mixed_timings={k:list(v) for k,v in self.timings.items()}
            read_requests=sum(len(self.mixed_timings.get(k,[])) for k in
                              ("point_ask","adjacency_1000","atomic_witness","catalog","pinned_ok","pinned_stale"))
            self.read_throughput=read_requests/elapsed
            overlaps=Counter(shape for shape,start,end in self.read_intervals
                             if any(start<ce and end>cs for cs,ce in self.checkpoint_intervals))
            per_checkpoint=[sum(start<ce and end>cs for _,start,end in self.read_intervals)
                            for cs,ce in self.checkpoint_intervals]
            assert len(per_checkpoint)==math.ceil(self.writes/CHECKPOINT_EVERY)
            assert all(per_checkpoint), "no measured reader overlapped a checkpoint"
            self.record("mixed_done",elapsed_s=elapsed,writes=self.writes,reader_cycles=reader_counts,
                        read_requests=read_requests,pinned_successes=len(self.pins),checkpoint_overlap_reads=dict(overlaps),checkpoint_read_counts=per_checkpoint,
                        distinct_observed_epochs=len(set(self.observed)),final_version=final)
            head=digest(self.db/"HEAD")
            assert self.write(url,1,initial,replay=True)==self.receipts[0]
            self.record("replay",first_id=self.id(1),head_unchanged=digest(self.db/"HEAD")==head)
            assert digest(self.db/"HEAD")==head
            st,h,data,ns=self.request(url,"GET","/v1/write-receipts","write")
            assert st==200 and json.loads(data)["used"]==self.writes
            st,h,data,ns=self.request(url,"POST","/v1/recorded-sparql","write",payload=body(0,1),
                headers={"Content-Type":"application/sparql-update","X-TripleBit-Write-ID":self.id(self.writes+1),
                         "X-TripleBit-Write-Expect-Version":initial})
            assert st==409 and json.loads(data)["code"]=="stale_write_catalog"
            st,h,data,ns=self.request(url,"GET","/v1/write-receipts/"+self.id(self.writes+1),"write")
            assert st==404 and json.loads(data)["code"]=="receipt_not_observed"
            assert digest(self.db/"HEAD")==head
            self.record("stale_fence",absent_receipt=True,head_unchanged=True)
            # Read the stable terminal witness and pinned mirror exactly.
            self.read(url,0,2)
            self.pinned(url,0,3)
            assert self.observed[-1]==self.writes and self.pins[-1]==(final,self.writes)
            return final,elapsed
        finally:
            done.set()
            if child.poll() is None:
                child.terminate()  # genuine graceful stop; no signal to pooled workers
            try:
                child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.kill_owned(child)
                child.wait()
            stream.close()
            with self.process_lock:
                self.processes.discard(child)
            self.record("server_exit",exit=child.returncode)
            if not self.abort.is_set():
                assert child.returncode==0

    def execute(self):
        sampler=Thread(target=self.monitor,daemon=True)
        sampler.start()
        try:
            initial=self.initialize()
            final,elapsed=self.mixed(initial)
            self.phase="verify"
            self.rss_cap=SETUP_RSS
            actual=self.export(self.writes,final,"final")
            proof=json.loads(self.cli("dataset-verify",self.db,"--expect-version",final,timeout=160))
            assert proof["version"]==final
            self.record("final_verify",version=final,rows=actual[0],sha256=actual[1])
            def quantile(items,p):
                return sorted(items)[math.ceil(len(items)*p)-1]/1e6
            self.record("summary",outcome="passed",mixed_seconds=elapsed,
                        timings={k:dict(n=len(v),p50_ms=quantile(v,.5),p95_ms=quantile(v,.95),
                                        p99_ms=quantile(v,.99) if len(v)>=100 else None,max_ms=max(v)/1e6)
                                 for k,v in self.mixed_timings.items()},
                        throughput={"writes_per_second":self.writes/elapsed,"read_http_requests_per_second":self.read_throughput},
                        peak_child_tree_rss=self.rss_peak,phase_peaks=self.phase_peak,
                        private_disk_peak=self.disk_peak,min_free=self.free_min,samples=self.samples)
        finally:
            self.stop.set()
            sampler.join(timeout=3)
            with self.process_lock:
                for child in self.processes:
                    self.kill_owned(child)
                    child.wait()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--scratch",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    p.add_argument("--server-cpus",default="4-8")
    scales=p.add_mutually_exclusive_group()
    scales.add_argument("--smoke",action="store_true",help="separate tiny control (10k rows, four writes), not qualification")
    scales.add_argument("--one-million",action="store_true",help="distinct fresh 1M/120-write qualification at same caps")
    a=p.parse_args()
    binary=a.binary.resolve()
    assert digest(binary)==NATIVE_SHA
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    # The harness and evidence are committed separately from the product;
    # permit only the exact known native/Python source trees, not a new build
    # merely carrying the same version string. Also fail on local source edits.
    native_tree=subprocess.check_output(["git","rev-parse","HEAD:src"],cwd=ROOT,text=True).strip()
    python_tree=subprocess.check_output(["git","rev-parse","HEAD:python"],cwd=ROOT,text=True).strip()
    assert (native_tree,python_tree)==(NATIVE_TREE,PYTHON_TREE), "qualify exact product source trees"
    assert not subprocess.check_output(["git","status","--porcelain","--","src","python"],cwd=ROOT,text=True)
    assert shutil.disk_usage(a.scratch).free>=DISK_CAP+FREE_MIN
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    a.logs.mkdir(exist_ok=False)
    with a.output.open("x") as out, tempfile.TemporaryDirectory(prefix="tb-grid-pilot-",dir=a.scratch) as path:
        work=Path(path)
        rows,writes=(10_000,4) if a.smoke else (1_000_000 if a.one_million else 10_000_000,WRITE_LIMIT)
        trial=Trial(binary,work,out,a.logs,a.server_cpus,rows,writes)
        trial.record("setup",source_revision=revision,product_source=SOURCE,native_tree=native_tree,
                     python_tree=python_tree,harness_sha256=digest(Path(__file__)),native_sha256=NATIVE_SHA,
                     rows=rows,writes=writes,
                     smoke=a.smoke,client_affinity=sorted(os.sched_getaffinity(0)),native_affinity=a.server_cpus,
                     limits={"setup_as":SETUP_AS,"live_service_as":SERVICE_AS,"cli_as":CLI_AS,
                             "setup_rss":SETUP_RSS,"live_rss":LIVE_RSS,"disk":DISK_CAP,"free_min":FREE_MIN,
                             "overall_s":OVERALL_S,"fixed_write_interval_s":INTERVAL,"checkpoint_every":CHECKPOINT_EVERY},
                     malloc_arena_max=2)
        try:trial.execute()
        except BaseException as error:
            trial.record("failed",phase=trial.phase,error=type(error).__name__,detail=str(error)[:500],
                         guard=trial.guard_reason,rss_peak=trial.rss_peak,phase_peaks=trial.phase_peak,
                         disk_peak=trial.disk_peak,free_min=trial.free_min,accepted=len(trial.receipts))
            raise
    print("Sustained synthetic grid pilot passed; private fixture removed",flush=True)


if __name__=="__main__":
    main()
