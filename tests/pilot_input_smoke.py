"""Run only TripleBit's built-in tiny synthetic pilot bundle, in a disposable catalog.

No manifest/endpoint/data input, no production access, no performance claim.
Exact artifact pin, local Linux/glibc execution, bounded resources and explicit
recorded write -> backup cut -> separate restore. Never retries a write.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import tarfile
from threading import Event, Lock, Thread
from time import monotonic, perf_counter_ns, sleep


ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from pilot_input import (preflight, decode_json, open_directory, read_file, relative, result_oracle, HEX40, HEX64, SEGMENT)
from pilot_input_fixture import create_fixture
from bsbm_reads import term

BASE="afacf84487a972f02830b646773edb21b6c1b2f2"
NATIVE_SHA="49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5"
MIB=1024*1024
WALL_S=120
RSS_CAP=512*MIB
DISK_CAP=64*MIB
MIN_FREE=2*1024*MIB
CLI_AS=128
SERVER_AS=512
FILE_CAP=16*MIB
VERSION=re.compile(r"[0-9]+-[0-9]+\Z")
JSON_RESULTS="application/sparql-results+json"

class Failure(RuntimeError):pass

def need(ok,message):
    if not ok:raise Failure(message)

def sha(data):return hashlib.sha256(data).hexdigest()

def require_psutil():
    # Offline validation and mock oracle tests do not inspect the host or run
    # a process. Actual guarded execution must have the real dependency.
    try:
        import psutil
    except ImportError as error:
        raise Failure("psutil required for guarded synthetic execution") from error
    return psutil


def host_profile(scratch):
    psutil=require_psutil()
    need(platform.system()=="Linux" and platform.machine()=="x86_64",
         "synthetic smoke requires Linux x86_64")
    need((os.confstr("CS_GNU_LIBC_VERSION") or "").startswith("glibc "),"glibc profile required")
    need(os.sched_getaffinity(0) and len(os.sched_getaffinity(0))>=2,"two effective CPUs required")
    need(psutil.virtual_memory().total>=1024*MIB,"host RAM below required envelope")
    need(shutil.disk_usage(scratch).free>=MIN_FREE,"insufficient scratch disk headroom")
    limit=shutil.which("prlimit");need(limit is not None,"prlimit required")
    # Actual mount label from longest path prefix of local mounted filesystems.
    mounts=[p for p in psutil.disk_partitions(all=True)
            if scratch.is_relative_to(Path(p.mountpoint))]
    need(bool(mounts),"scratch filesystem not identified")
    fs=max(mounts,key=lambda p:len(p.mountpoint)).fstype
    need(fs in ("ext4","xfs","btrfs","tmpfs"),"unsupported scratch filesystem")
    return dict(os="linux",architecture="x86_64",cpu_count=len(os.sched_getaffinity(0)),
                ram_mib=min(psutil.virtual_memory().total//MIB,1<<24),
                disk_free_mib=min(shutil.disk_usage(scratch).free//MIB,1<<30),
                filesystem=fs,sdk="http"),str(Path(limit).resolve())

def binary_bytes(path,expected):
    need(type(expected) is str and HEX64.fullmatch(expected) is not None and expected==NATIVE_SHA,
         "unsupported native artifact SHA")
    # Canonicalize only literal caller path spelling; reject symlink ancestors
    # using the preflight descriptor helper.
    p=Path(os.path.abspath(path))
    fd=open_directory(p.parent)
    try:raw,_=read_file(fd,[p.name],64*MIB,"native artifact",expected_sha=expected)
    finally:os.close(fd)
    return raw

def source_identity(expected):
    need(type(expected) is str and HEX40.fullmatch(expected) is not None,"invalid source revision")
    def git(*args,quiet=False):
        return subprocess.run(["git",*args],cwd=ROOT,capture_output=True,timeout=5,check=not quiet)
    need(git("rev-parse","HEAD").stdout.decode().strip()==expected,"source revision mismatch")
    need(git("diff","--no-ext-diff","--quiet",BASE,"HEAD","--","src","include","python",quiet=True).returncode==0,
         "native/service source differs from qualified base")
    need(git("diff","--no-ext-diff","--quiet","HEAD","--","src","include","python",quiet=True).returncode==0 and
         not git("ls-files","--others","--exclude-standard","python","src","include").stdout,
         "uncommitted native/service source")
    return {"source_revision":expected,"native_sha256":NATIVE_SHA,"distribution":"source"}

def private_scratch(path):
    literal = Path(path)
    need(".." not in literal.parts, "scratch path traversal refused")
    p = Path(os.path.abspath(literal))
    fd = open_directory(p)
    try:
        info = os.fstat(fd)
        need(info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
             "scratch directory must be owner-only and owned by caller")
    finally:
        os.close(fd)
    return p


def private_service_source(work, source=BASE):
    # Execute a private copy of the exact committed service source,
    # not importable ignored files or stale pycache in the working tree.
    archive=subprocess.check_output(["git","archive","--format=tar",source,"python"],
                                    cwd=ROOT,timeout=5)
    need(len(archive)<=8*MIB,"service source archive cap")
    target=work/"service-src"
    target.mkdir(mode=0o700)
    total=0;seen=set()
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:") as stream:
        for entry in stream:
            parts=Path(entry.name).parts
            need(parts and parts[0]=="python" and all(p not in (".","..","/") for p in parts)
                 and entry.name not in seen,"unexpected service archive path")
            seen.add(entry.name)
            output=target.joinpath(*parts)
            if entry.isdir():
                output.mkdir(parents=True,exist_ok=True)
                continue
            need(entry.isfile() and 0<=entry.size<=MIB,"unexpected service archive member")
            total+=entry.size
            need(total<=8*MIB and len(seen)<=256,"service source archive budget")
            source=stream.extractfile(entry)
            need(source is not None,"service archive member unavailable")
            data=source.read(entry.size+1)
            need(len(data)==entry.size,"truncated service archive")
            output.parent.mkdir(parents=True,exist_ok=True)
            with output.open("xb") as f:f.write(data)
    need((target/"python/triplebit_http/server.py").is_file(),"missing private server source")
    return sha(archive)


@contextmanager
def report_file(scratch,path):
    p=Path(os.path.abspath(path))
    need(p.parent==scratch and SEGMENT.fullmatch(p.name) is not None and p.name not in (".",".."),
         "report must be a new direct child of the selected scratch directory")
    fd=open_directory(scratch)
    try:
        info=os.fstat(fd)
        need(info.st_uid==os.geteuid() and info.st_mode & 0o077==0,
             "report scratch must remain caller-owned and owner-only")
        leaf=os.open(p.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        with os.fdopen(leaf,"w") as stream:yield stream
    finally:os.close(fd)


def refs(value):
    if isinstance(value,dict):
        if set(value)=={"path","bytes","sha256"}:yield value
        else:
            for v in value.values():yield from refs(v)
    elif isinstance(value,list):
        for v in value:yield from refs(v)

def copy_fixture(source,dest,expected):
    summary=preflight(source/"pilot.json")
    fd=open_directory(source)
    try:
        raw,manifest_sha=read_file(fd,["pilot.json"],MIB,"synthetic manifest",expected_sha=summary["manifest_sha256"])
        need(decode_json(raw,"synthetic manifest")==expected,"synthetic manifest has changed")
        need(expected["metadata"]["classification"]=="synthetic","synthetic fixture only")
        dest.mkdir(mode=0o700)
        (dest/"pilot.json").write_bytes(raw)
        seen=set()
        for ref in refs(expected):
            if ref["path"] in seen:continue
            seen.add(ref["path"]);parts=relative(ref["path"],"fixture reference")
            data,_=read_file(fd,parts,64*MIB,"synthetic fixture",ref["bytes"],ref["sha256"])
            target=dest.joinpath(*parts);target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as fp:fp.write(data)
    finally:os.close(fd)
    copied=preflight(dest/"pilot.json")
    need(copied==summary and copied["manifest_sha256"]==manifest_sha,"copied fixture differs")
    return copied

def reread(bundle,ref):
    fd=open_directory(bundle)
    try:return read_file(fd,relative(ref["path"],"fixture reference"),64*MIB,
                         "copied fixture",ref["bytes"],ref["sha256"])[0]
    finally:os.close(fd)

class Guard:
    def __init__(self,work,output,prlimit,started,*,expected_sha=NATIVE_SHA,wall_s=WALL_S,rss_cap=RSS_CAP,disk_cap=DISK_CAP,free_floor=MIN_FREE,tmp_floor=0):
        require_psutil()
        self.work=work;self.output=output;self.prlimit=prlimit;self.deadline=started+wall_s
        self.expected_sha=expected_sha;self.rss_cap=rss_cap;self.disk_cap=disk_cap;self.free_floor=free_floor;self.tmp_floor=tmp_floor
        self.procs=[];self.members={};self.identities={};self.lock=Lock();self.log_lock=Lock();self.stop=Event();self.failure=None
        self.peak_rss=0;self.disk_peak=0;self.free_min=shutil.disk_usage(work).free;self.samples=0;self.serial=0
        self.binary=work/"native";self.env={"PATH":os.defpath,"HOME":str(work),"LC_ALL":"C.UTF-8","TZ":"UTC",
            "PYTHONPATH":str(work/"service-src/python"),"PYTHONNOUSERSITE":"1","PYTHONPYCACHEPREFIX":str(work/"pycache"),
            "PYTHONDONTWRITEBYTECODE":"1","MALLOC_ARENA_MAX":"2"}
        self.monitor=Thread(target=self.observe,daemon=True);self.monitor.start()
    def record(self,kind,**v):
        with self.log_lock:self.output.write(json.dumps(dict(kind=kind,**v),sort_keys=True)+"\n");self.output.flush()
    def remaining(self):
        if self.failure:raise Failure(self.failure)
        left=self.deadline-monotonic()
        need(left>0,"overall synthetic smoke deadline")
        return left
    def same_session_members(self, proc):
        psutil=require_psutil()
        # Linux children of our start_new_session leader retain the session
        # ID. Recover short-lived-parent descendants even if observation
        # missed them; never send a group signal solely by a vanished PID.
        with self.lock:
            identity=self.identities.get(proc.pid)
        need(identity is not None,"private process identity missing")
        original_started=identity
        try:
            current=psutil.Process(proc.pid)
            need(current.create_time()==original_started,"private session leader PID reused")
        except psutil.NoSuchProcess:pass
        result=set()
        for child in psutil.process_iter(["pid","create_time","uids"]):
            try:
                if child.pid==proc.pid or getattr(child.info["uids"],"effective",None)!=os.geteuid():
                    continue
                started=child.info["create_time"]
                if started is None or started < original_started or child.status()==psutil.STATUS_ZOMBIE:
                    continue
                if os.getsid(child.pid)==proc.pid and os.getpgid(child.pid)==proc.pid and child.is_running():
                    result.add(child)
            except (ProcessLookupError,PermissionError,psutil.NoSuchProcess,psutil.AccessDenied):
                continue
        return result
    def terminate(self,proc):
        psutil=require_psutil()
        # Capture child identities before the leader exits, and inspect
        # the private group afterwards to catch children the monitor missed.
        # Never send a signal to a vanished/recycled group solely by ID.
        with self.lock:
            children=set(self.members.get(proc.pid,set()))
        children.update(self.same_session_members(proc))
        if proc.poll() is None:
            try:children.update(psutil.Process(proc.pid).children(recursive=True))
            except psutil.NoSuchProcess:pass
            try:os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait(timeout=3)
        # Discover any still-live members of this original private
        # session, including those not sampled before the leader exited.
        # Individual signals use creation-time-checked psutil identities.
        children.update(self.same_session_members(proc))
        live=[]
        for child in children:
            try:
                if child.is_running() and child.status()!=psutil.STATUS_ZOMBIE and os.getpgid(child.pid)==proc.pid:
                    child.kill();live.append(child)
            except (ProcessLookupError,psutil.NoSuchProcess):pass
        _,alive=psutil.wait_procs(live,timeout=3)
        need(not any(c.is_running() and c.status()!=psutil.STATUS_ZOMBIE for c in alive)
             and not self.same_session_members(proc), "private descendant did not terminate")
        proc.wait(timeout=3)
        if proc.stdin is not None and not proc.stdin.closed:proc.stdin.close()
        with self.lock:self.members.pop(proc.pid,None)

    def observe(self):
        psutil=require_psutil()
        while not self.stop.is_set():
            try:
                self.remaining()
                with self.lock:active=[p for p in self.procs if p.poll() is None]
                children={}
                for p in active:
                    try:
                        proc=psutil.Process(p.pid)
                        descendants=proc.children(recursive=True)
                        with self.lock:
                            if p.pid in self.members:self.members[p.pid].update(descendants)
                        for member in [proc,*descendants]:children[member.pid]=member
                    except psutil.NoSuchProcess:pass
                rss=0
                for member in children.values():
                    try:rss+=member.memory_info().rss
                    except psutil.NoSuchProcess:pass
                self.samples+=1;self.peak_rss=max(self.peak_rss,rss)
                need(rss<=self.rss_cap and len(children)<=16,"aggregate sampled process guard exceeded")
                size=files=0
                for parent,dirs,names in os.walk(self.work,followlinks=False):
                    for name in dirs:
                        need(not (Path(parent)/name).is_symlink(),"unexpected directory symlink in private fixture")
                    for n in names:
                        try:
                            p=Path(parent)/n;st=p.lstat()
                            if p.is_symlink():raise Failure("unexpected symlink in private fixture")
                            size+=st.st_size;files+=1
                        except FileNotFoundError:pass
                self.disk_peak=max(self.disk_peak,size)
                free=shutil.disk_usage(self.work).free;self.free_min=min(self.free_min,free)
                need(size<=self.disk_cap and files<=256 and free>=self.free_floor and
                     (not self.tmp_floor or shutil.disk_usage("/tmp").free>=self.tmp_floor),"private disk guard exceeded")
            except (Failure, OSError, psutil.Error) as e:
                self.failure=str(e) if isinstance(e,Failure) else "resource monitor failed"
                with self.lock:active=[p for p in self.procs if p.poll() is None]
                for p in active:
                    try:os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                return
            self.stop.wait(.05)
    def spawn(self,args,cap,out,err):
        psutil=require_psutil()
        self.remaining()
        need(sha(self.binary.read_bytes())==self.expected_sha,"private executable digest changed")
        # Defer the hard-wall signal while the newly spawned leader is
        # registered; a pending alarm is delivered only after the cleanup
        # bookkeeping is installed.
        previous=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM})
        try:
            proc=subprocess.Popen([self.prlimit,f"--as={cap*MIB}:{cap*MIB}",
                f"--fsize={FILE_CAP}:{FILE_CAP}","--",*map(str,args)],cwd=self.work,env=self.env,
                stdin=subprocess.PIPE,stdout=out,stderr=err,start_new_session=True,close_fds=True)
            with self.lock:
                self.procs.append(proc)
                self.members[proc.pid]=set()
                self.identities[proc.pid]=psutil.Process(proc.pid).create_time()
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK,previous)
        return proc
    def cli(self,*args,body=None,parse=False):
        self.serial+=1;stem=self.work/f"cli-{self.serial}"
        with stem.with_suffix(".out").open("xb") as out,stem.with_suffix(".err").open("xb") as err:
            proc=self.spawn([self.binary,*args],CLI_AS,out,err)
            try:
                proc.communicate(body,timeout=min(15,self.remaining()))
                if proc.returncode!=0:
                    # Synthetic-only CLI text; strip private workspace paths.
                    diagnostic=stem.with_suffix(".err").read_text(errors="replace")[-512:].replace(str(self.work),"<private>")
                    self.record("native_cli_failure",operation=str(args[0]),exit=proc.returncode,diagnostic=diagnostic)
                    raise Failure("native CLI failed: "+str(args[0]))
                self.remaining()
            finally:self.terminate(proc)
        raw=stem.with_suffix(".out").read_bytes()
        need(len(raw)<=MIB,"native CLI output cap")
        return decode_json(raw,"native reply") if parse else raw
    def finish(self):
        self.stop.set();self.monitor.join(timeout=3)
        with self.lock:procs=list(self.procs)
        # Completed processes were terminated/reaped by their owning context.
        # Only an exceptional still-running private group needs cleanup here.
        for p in procs:
            if p.poll() is None or p.pid in self.members:self.terminate(p)
        self.record("resources",sampled_peak_service_and_cli_rss=self.peak_rss,peak_private_disk_bytes=self.disk_peak,
                    minimum_free_bytes=self.free_min,samples=self.samples,monitor_failure=self.failure)
        need(not self.monitor.is_alive(),"resource monitor did not terminate")
        need(all(p.poll() is not None for p in procs),"private process did not terminate")
        if self.failure:raise Failure(self.failure)

class Smoke:
    def __init__(self,guard,bundle,doc,summary):
        self.g=guard;self.bundle=bundle;self.doc=doc;self.summary=summary
        self.db=guard.work/"catalog";self.backup=guard.work/"archive";self.restore=guard.work/"restored"
        self.tokens={role:secrets.token_urlsafe(32) for role in ("read","write")}
        self.auth=guard.work/"auth.json"
        fd=os.open(self.auth,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,"w") as out:
            json.dump({"version":1,"tokens":[{"role":r,"sha256":sha(t.encode())} for r,t in self.tokens.items()]},out)
        self.read_timings={};self.writes=[];self.nonce=secrets.token_hex(16);self.service_serial=0
    @contextmanager
    def server(self,db,version):
        self.service_serial+=1;log=self.g.work/f"server-{self.service_serial}.log"
        cli=[sys.executable,"-m","triplebit_http.server",db,"--binary",self.g.binary,"--port","0",
             "--dataset","--allow-update","--dataset-disk-reads","--dataset-bounded-data-writes",
             "--dataset-coordinate-writes","--dataset-write-receipts","--memory-mib","8",
             "--timeout-ms","10000","--workers","2","--queue-size","1","--auth-config",self.auth,
             "--expect-startup-version",version,"--require-receipt-headroom","1"]
        with log.open("xb") as out:
            proc=self.g.spawn(cli,SERVER_AS,out,out)
            try:
                until=monotonic()+min(10,self.g.remaining());port=None
                while proc.poll() is None and monotonic()<until:
                    for line in log.read_text(errors="replace").splitlines():
                        m=re.fullmatch(r"http://127\.0\.0\.1:([0-9]+)",line.strip())
                        if m:port=int(m[1]);break
                    if port:break
                    sleep(.025)
                need(port is not None and 0<port<65536,"loopback service startup failed")
                self.g.record("service_started",profile="numeric-loopback",ordinal=self.service_serial)
                yield port
                self.g.remaining()
            finally:
                self.g.terminate(proc)
    def request(self,port,method,path,role,body=None,headers=None):
        self.g.remaining()
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=min(10,self.g.remaining()))
        started=perf_counter_ns()
        try:
            h={"Connection":"close"}
            if role is not None:h["Authorization"]="Bearer "+self.tokens[role]
            if headers:h.update(headers)
            conn.request(method,path,body=body,headers=h)
            resp=conn.getresponse()
            need(resp.headers.get_all("X-TripleBit-API-Version")==["1"],"bad API version header")
            need(resp.headers.get_all("Cache-Control")==["no-store"],"bad cache policy")
            need(not any(resp.headers.get_all(field) for field in
                         ("Transfer-Encoding","Content-Encoding","Location")),
                 "unexpected response encoding or redirect")
            if resp.status==204:
                need(resp.headers.get_all("Content-Length") is None and
                     resp.headers.get_all("Content-Type") is None and resp.read(1)==b"", "invalid 204 framing")
                data=b""
            else:
                length=resp.headers.get_all("Content-Length")
                media=resp.headers.get_all("Content-Type")
                need(media is not None and len(media)==1,"reply requires one content type")
                need(length is not None and len(length)==1 and re.fullmatch(r"[0-9]{1,10}",length[0]),
                     "reply requires one content length")
                n=int(length[0]);need(n<=self.doc["execution"]["response_max_bytes"],"response cap exceeded")
                data=resp.read(n+1);need(len(data)==n,"partial response")
            return resp.status,resp.headers,data,perf_counter_ns()-started
        finally:conn.close()
    @staticmethod
    def roster(state):return {x["graph"]:x["triples"] for x in state["graphs"]}
    def info(self,db):return self.g.cli("dataset-info",db,"--graph-memory-mib","8","--with-version",parse=True)
    def usage(self,db,version,n):
        reply=self.g.cli("dataset-write-receipts",db,parse=True)
        need(reply["version"]==version and reply["used"]==n and reply["used"]+reply["remaining"]==reply["limit"],"receipt inventory wrong")
    def verify(self,db,state,version,count,label):
        i=self.info(db)
        need(i["version"]==version and self.roster(i)==self.roster(state),"catalog version/roster mismatch")
        self.g.cli("dataset-verify",db,"--expect-version",version)
        export=self.g.work/("export-"+label+".nq")
        need(not export.exists(),"export target already exists")
        self.g.cli("dataset-export",db,"nquads","--graph-memory-mib","8","--expect-version",version,
                    "--sequential-graphs","--output",export)
        need(export.stat().st_size<=MIB,"RDF export cap")
        rows=export.read_bytes().splitlines(keepends=True)
        expected=reread(self.bundle,state["nquads"]["file"])
        need(all(row.endswith(b"\n") for row in rows) and len(rows)==state["nquads"]["rows"] and
             b"".join(sorted(rows))==expected,"exact independent full RDF mismatch")
        self.usage(db,version,count)
        self.g.record("state_exact",state=label,version=version,rows=len(rows),graphs=len(i["graphs"]),receipts=count,
                      sorted_sha256=sha(expected))
    def readiness(self,port,state,version,count):
        s,_,raw,_=self.request(port,"GET","/v1/graphs","read")
        data=decode_json(raw,"graph metadata")
        need(s==200 and data["version"]==version and set(data["graphs"])==set(self.roster(state)) and data["next_offset"] is None,
             "authenticated graph readiness mismatch")
        s,_,raw,_=self.request(port,"GET","/v1/write-receipts","write")
        data=decode_json(raw,"receipt inventory")
        need(s==200 and data["version"]==version and data["used"]==count and data["limit"]==data["used"]+data["remaining"],
             "authenticated receipt readiness mismatch")
        s,_,_,_=self.request(port,"GET","/v1/graphs",None)
        need(s==401,"anonymous metadata was not denied")
        s,_,_,_=self.request(port,"GET","/v1/write-receipts","read")
        need(s==403,"read credential unexpectedly accessed write receipts")
    def read(self,port,read):
        q=reread(self.bundle,read["query"]);oracle=reread(self.bundle,read["oracle"]["file"])
        s,h,raw,ns=self.request(port,"POST","/v1/sparql","read",q,
                               {"Content-Type":"application/sparql-query","Accept":JSON_RESULTS})
        need(s==200 and h.get_content_type()==JSON_RESULTS,"read reply failed")
        mode=read["oracle"]["mode"];n=read["oracle"]["rows"]
        result_oracle(raw,mode,n,"actual result")
        a=decode_json(raw,"actual result");b=decode_json(oracle,"expected result")
        if mode=="boolean":need(a["boolean"]==b["boolean"],"ASK result mismatch")
        else:
            cols=a["head"]["vars"];need(cols==b["head"]["vars"],"columns mismatch")
            def tuples(v):return [tuple(term(r.get(c)) for c in cols) for r in v["results"]["bindings"]]
            x,y=tuples(a),tuples(b)
            need(x==y if mode=="ordered" else Counter(x)==Counter(y),"exact RDF result mismatch")
        return ns
    def read_group(self,port,read,label,measure=True):
        for _ in range(read["warmups"]):self.read(port,read)
        with ThreadPoolExecutor(max_workers=read["concurrency"]) as pool:
            calls=[pool.submit(self.read,port,read) for _ in range(read["repetitions"])]
            timings=[f.result(timeout=self.g.remaining()) for f in calls]
        if measure:self.read_timings[read["id"]]=timings
        self.g.record("reads_exact",label=label,case=read["id"],mode=read["oracle"]["mode"],
                      warmups=read["warmups"],measured=len(timings),concurrency=read["concurrency"],
                      wire_ns=timings)
    def write(self,port,write,version):
        body=reread(self.bundle,write["request"])
        need(write["form"]=="INSERT" and write["expected_inserted"]==1 and write["expected_deleted"]==0,
             "nonfixture write refused")
        self.g.record("original_write_fence",request_id=self.nonce,previous_version=version,body_sha256=sha(body))
        try:
            status,_,raw,ns=self.request(port,"POST","/v1/recorded-sparql","write",body,
                 {"Content-Type":"application/sparql-update","X-TripleBit-Write-ID":self.nonce,
                  "X-TripleBit-Write-Expect-Version":version})
            need(status==204 and not raw,"recorded write not acknowledged")
            s,_,raw,_=self.request(port,"GET","/v1/write-receipts/"+self.nonce,"write")
            data=decode_json(raw,"write receipt")
            need(s==200 and data["status"]=="committed" and data["request_id"]==self.nonce and
                 data["previous_version"]==version and VERSION.fullmatch(data["committed_version"]) and
                 data["committed_version"]!=version and (data["inserted"],data["deleted"])==(1,0),"write receipt mismatch")
        except BaseException:
            self.g.record("write_outcome_not_qualified",request_id=self.nonce,action="stop_without_retry")
            raise
        self.writes.append(ns)
        self.g.record("receipt_exact",receipt=data,wire_ns=ns)
        return data["committed_version"]
    def execute(self):
        before,after=self.doc["epochs"];initial=self.doc["initial"]
        need(len(self.doc["epochs"])==2 and before["write"] is None and after["write"] is not None,"fixed fixture topology only")
        self.g.cli("dataset-create",self.db)
        self.g.cli("dataset-update",self.db,"-",body=b"CREATE GRAPH <urn:g>; CREATE GRAPH <urn:empty>")
        # Re-check exact input hashes immediately before passing the paths
        # within the newly owned, disposable root to the native loader.
        for row in initial["graphs"]:
            if row["file"] is not None:reread(self.bundle,row["file"])
        script=b"BEGIN GRAPH EDITS\nINSERT DEFAULT input/default.nt\nINSERT <urn:g> input/named.nt\nCOMMIT\n"
        self.g.cli("dataset-transaction",self.db,"-","--graph-memory-mib","8",body=script)
        v=self.info(self.db)["version"]
        policy=self.g.cli("dataset-write-receipt-policy",self.db,"--require-fenced","--expect-version",v,parse=True)
        need(policy["require_fenced_receipts"] is True and policy["receipt_usage"]["used"]==0,"fenced policy failed")
        v=policy["receipt_usage"]["version"];self.verify(self.db,initial,v,0,"initial")
        with self.server(self.db,v) as port:
            self.readiness(port,before["state"],v,0)
            for read in before["reads"]:self.read_group(port,read,"before")
            self.verify(self.db,before["state"],v,0,"before")
            cut=monotonic()
            b=self.g.cli("dataset-backup",self.db,self.backup,"--expect-version",v,"--with-archive-id",parse=True)
            need(b["status"]=="backed_up" and b["source_version"]==v and b["graphs"]==3,"backup receipt mismatch")
            archive=b["archive_id"];need(type(archive) is str and VERSION.fullmatch(archive),"invalid archive ID")
            checked=self.g.cli("dataset-backup-verify",self.backup,"--expect-archive-id",archive,
                               "--with-receipt-usage","--with-graph-counts",parse=True)
            need(checked["status"]=="verified" and checked["archive_id"]==archive and checked["graphs"]==3 and
                 checked["receipt_usage_after_restore"]["used"]==0 and
                 {x["graph"]:x["triples"] for x in checked["graph_counts"]}==self.roster(before["state"]),
                 "backup inventory mismatch")
            self.g.record("backup_exact",archive_id=archive,source_version=v,rows=2,receipts=0)
            final=self.write(port,after["write"],v);later=monotonic()
            self.readiness(port,after["state"],final,1)
            for read in after["reads"]:self.read_group(port,read,"after")
            self.verify(self.db,after["state"],final,1,"after")
        began=monotonic()
        restored=self.g.cli("dataset-restore",self.backup,self.restore,"--expect-archive-id",archive,
                            "--with-receipt","--with-receipt-usage",parse=True)
        need(restored["status"]=="restored" and restored["archive_id"]==archive and restored["graphs"]==3 and
             restored["receipt_usage_after_restore"]["used"]==0,"restore receipt mismatch")
        rv=restored["restored_version"]
        need(VERSION.fullmatch(rv) and rv not in (v,final),"restored version not distinct")
        self.verify(self.restore,before["state"],rv,0,"restored")
        with self.server(self.restore,rv) as port:
            self.readiness(port,before["state"],rv,0)
            s,_,raw,_=self.request(port,"GET","/v1/write-receipts/"+self.nonce,"write")
            missing=decode_json(raw,"restored receipt absence")
            need(s==404 and missing["code"]=="receipt_not_observed","future receipt unexpectedly present")
            for read in before["reads"]:self.read_group(port,read,"restored",measure=False)
            rto=(monotonic()-began)*1000
        self.verify(self.db,after["state"],final,1,"original_final")
        self.g.record("recovery_observed",selected_backup_version=v,final_version=final,restored_version=rv,
                      acknowledged_receipts_after_cut_absent=1,backup_cut_age_ms=(later-cut)*1000,
                      restore_to_verified_ready_ms=rto)
        return (later-cut)*1000,rto

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary",type=Path,required=True)
    ap.add_argument("--expect-binary-sha256",required=True)
    ap.add_argument("--expect-source",required=True)
    ap.add_argument("--scratch",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    # Host and artifact gates before even creating synthetic input or starting a native child.
    scratch=private_scratch(a.scratch)
    host,prlimit=host_profile(scratch)
    native=binary_bytes(a.binary,a.expect_binary_sha256)
    artifact=source_identity(a.expect_source)
    started=monotonic()
    def alarm(*_):raise TimeoutError("synthetic smoke hard wall deadline")
    signal.signal(signal.SIGALRM,alarm);signal.alarm(WALL_S)
    try:
        with report_file(scratch,a.output) as output, tempfile.TemporaryDirectory(prefix="tb-pilot-smoke-",dir=scratch) as tmp:
            work=Path(tmp);source=work/"source";source.mkdir(mode=0o700)
            doc=create_fixture(source,artifact=artifact,host=host,extra_bag=True)
            bundle=work/"input";summary=copy_fixture(source,bundle,doc)
            with (work/"native").open("xb") as f:f.write(native)
            (work/"native").chmod(0o500);need(sha((work/"native").read_bytes())==NATIVE_SHA,"copied native digest mismatch")
            service_archive_sha=private_service_source(work)
            guard=Guard(work,output,prlimit,started)
            try:
                guard.record("setup",synthetic_only=True,artifact=artifact,host=host,preflight=summary,
                             service_source_archive_sha256=service_archive_sha,
                             limits={"wall_s":WALL_S,"cli_as_mib":CLI_AS,"server_as_mib":SERVER_AS,
                                     "file_cap_bytes":FILE_CAP,"disk_cap_bytes":DISK_CAP,"sampled_rss_cap_bytes":RSS_CAP})
                smoke=Smoke(guard,bundle,doc,summary)
                age,rto=smoke.execute()
                need(preflight(source/"pilot.json")==summary==preflight(bundle/"pilot.json"),"fixture changed")
                guard.record("input_exact",source_and_copy_unchanged=True,manifest_sha256=summary["manifest_sha256"])
                wall=(monotonic()-started)*1000
                def p95(samples):return sorted(samples)[math.ceil(.95*len(samples))-1]/1e6
                reads={k:{"samples":len(ns),"p95_ms":p95(ns)} for k,ns in smoke.read_timings.items()}
                writes={"samples":len(smoke.writes),"p95_ms":p95(smoke.writes)}
                targets=doc["targets"]
                checks={"read_p95":all(x["p95_ms"]<=targets["read_p95_max_ms"] for x in reads.values()),
                        "write_p95":writes["p95_ms"]<=targets["write_p95_max_ms"],
                        "errors":True,"sampled_rss":guard.peak_rss<=targets["sampled_rss_max_mib"]*MIB,
                        "disk":guard.disk_peak<=targets["private_disk_max_mib"]*MIB,
                        "rpo_receipts":1<=targets["rpo_max_acknowledged_receipts_lost"],
                        "rpo_age":age<=targets["rpo_max_age_ms"],"rto":rto<=targets["rto_max_ms"],"wall":wall<=targets["wall_max_ms"]}
                guard.record("synthetic_observations",reads=reads,writes=writes,wall_ms=wall,illustrative_targets=checks,
                             interpretation="tiny synthetic smoke only, not representative latency/RPO/RTO SLA")
                need(all(checks.values()),"one or more synthetic fixture target observations exceeded")
            except BaseException as e:
                guard.record("failed",exception=type(e).__name__,reason=str(e)[:200] if isinstance(e,(Failure,TimeoutError)) else "unexpected fixture failure")
                raise
            finally:
                signal.alarm(0);guard.finish()
            guard.record("complete",status="synthetic_smoke_only",exact=True,launched_leaders_reaped_and_private_session_members_terminated=True)
    finally:signal.alarm(0)
    print("Synthetic pilot smoke exact; no application qualification",flush=True)

if __name__=="__main__":
    main()
