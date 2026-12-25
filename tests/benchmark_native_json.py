"""Paired exact HTTP JSON benchmark for opportunistic internal J frames.

Run original and candidate CLI/HTTP source trees; only server.py and the
native CLI translation unit may differ, core engine objects are identical.
Both services are warm and sequential with the same immutable synthetic
snapshot and same SPARQL bytes. Keep their logs
on failure. Wire time excludes JSON decoding/verification.
"""
import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from benchmark_reference_reads import CASES, NS, data_file
from bsbm_reads import COUNT_QUERY, XSD, result
from lubm_scale import digest, run

JSON = "application/sparql-results+json"
CAP = 16 * 1024 * 1024
QUERIES = {
    "point": CASES["point"], "properties": CASES["properties"],
    "three_hop": CASES["three_hop"], "numeric_42": CASES["numeric_join"],
    "category_pair": f"SELECT ?s ?v WHERE {{ ?s <{NS}category> <{NS}group:42> . ?s <{NS}value> ?v }}",
    "unique_label": f"SELECT ?s ?label WHERE {{ ?s <{NS}category> <{NS}group:42> . ?s <{NS}name> ?label }}",
    "group_count": CASES["group_count"],
}


def uri(x): return "uri", NS+x
def integer(x): return "literal", str(x), XSD+"integer", ""
def bag(cols, rows): return tuple(cols), Counter(rows), None


def truth(n):
    return {
        "point": bag(("value",), [(integer(42),)]),
        "properties": bag(("name", "value", "peer", "tag"),
                          [(("literal", "item 42", XSD+"string", ""), integer(42),
                            uri("item:43"), uri("tag:3"))]),
        "three_hop": bag(("target", "value"), [(uri("item:45"), integer(45))]),
        "numeric_42": bag(("other", "value"),
                          ((uri(f"item:{i}"), integer(i%997)) for i in range(42,n,64)
                           if i!=42 and -58<i%997<142)),
        "category_pair": bag(("s", "v"),
                             ((uri(f"item:{i}"), integer(i%997)) for i in range(42,n,64))),
        "unique_label": bag(("s", "label"),
                             ((uri(f"item:{i}"), ("literal", f"item {i}", XSD+"string", ""))
                              for i in range(42,n,64))),
        "group_count": bag(("category", "n"),
                            ((uri(f"group:{i}"), integer(len(range(i,n,64)))) for i in range(64))),
        "count": bag(("count",), [(integer(n*4+(n+1)//2),)]),
    }


def manifest(path):
    return {str(p.relative_to(path)): digest(p) for p in sorted(
        (path/"triplebit_http").rglob("*.py"))}


@contextmanager
def server(binary, snapshot, python, logfile, opener, *, force_q=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    root = f"http://127.0.0.1:{port}"
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with logfile.open("wb") as log:
        entry = ["-c", "from triplebit_http import server; "
                 "server._native_json_identity=lambda binary: None; server.main()"] if force_q else [
                 "-m", "triplebit_http.server"]
        p = subprocess.Popen([sys.executable, *entry,
            str(snapshot), "--binary", str(binary), "--workers", "1",
            "--memory-mib", "64", "--timeout-ms", "30000", "--port", str(port)],
            stdout=log, stderr=subprocess.STDOUT, env={**os.environ,"PYTHONPATH":str(python)},
            start_new_session=True, cwd=snapshot.parent)
        try:
            until = monotonic() + 60
            while p.poll() is None and monotonic() < until:
                try:
                    with opener.open(root+"/v1/metrics", timeout=2) as resp:
                        resp.read()
                    break
                except (URLError, TimeoutError):
                    sleep(.05)
            else:
                raise RuntimeError(f"server readiness failure: {logfile}")
            yield root+"/v1/sparql"
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()


def fetch(opener, url, query):
    request = Request(url, data=query, headers={"Content-Type":"application/sparql-query",
                                               "Accept":JSON,"Connection":"close"})
    start = perf_counter_ns()
    with opener.open(request, timeout=60) as resp:
        header = perf_counter_ns()
        assert resp.status == 200 and resp.headers.get_content_type() == JSON
        payload = resp.read(CAP+1)
        done = perf_counter_ns()
        assert len(payload) <= CAP and int(resp.headers["Content-Length"]) == len(payload)
    return payload, done-start, header-start


def compare(work, binaries, roots, n, samples, warmup, out, logdir):
    src=work/"data.nt"; snap=work/"snapshot.tb"
    assert data_file(src,n)==n*4+(n+1)//2
    run(binaries["old"],"build",src,snap)
    hashes=(digest(src),digest(snap))
    oracle=truth(n)
    opener=build_opener(ProxyHandler({}))
    for r,startup in enumerate((("old","new"),("new","old"))):
        with ExitStack() as stack:
            urls={name:stack.enter_context(server(binaries[name],snap,roots[name],
                logdir/f"{n}-{r}-{name}.log",opener)) for name in startup}
            for step in range(samples+warmup+2):
                if step in (0,samples+warmup+1):
                    cases={"count":COUNT_QUERY.decode()}
                else:
                    cases=QUERIES
                order=startup if step%2==0 else startup[::-1]
                for shape,query in cases.items():
                    payloads={}; wire={}; header={}
                    for name in order:
                        payloads[name],wire[name],header[name]=fetch(opener,urls[name],query.encode())
                        assert result(json.loads(payloads[name]))==oracle[shape],(n,r,step,shape,name)
                    assert payloads["old"]==payloads["new"],(n,r,step,shape,"byte mismatch")
                    if shape!="count" and step>warmup:
                        out.write(json.dumps(dict(kind="timing",items=n,round=r,shape=shape,
                            index=step-warmup-1,order=order,wire_ns=wire,header_ns=header,
                            bytes=len(payloads["old"]),sha256=hashlib.sha256(payloads["old"]).hexdigest()))+"\n")
                out.flush()
        assert (digest(src),digest(snap))==hashes
        out.write(json.dumps(dict(kind="fixture",items=n,round=r,source_sha256=hashes[0],
                    snapshot_sha256=hashes[1],calls=2*(len(QUERIES)*(samples+warmup)+2)))+"\n")
        out.flush()
        print(f"{n} order {r}: exact HTTP JSON bytes and arithmetic bags, unchanged snapshot",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_binary",type=Path); p.add_argument("new_binary",type=Path)
    p.add_argument("old_python",type=Path)
    p.add_argument("new_python",type=Path)
    p.add_argument("--items",type=int,nargs="+",default=[65536,222222])
    p.add_argument("--samples",type=int,default=50); p.add_argument("--warmup",type=int,default=3)
    p.add_argument("--output",type=Path,required=True); p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args()
    assert min(a.items)>=1024 and a.samples>=1 and a.warmup>=1
    roots={"old":a.old_python.resolve(),"new":a.new_python.resolve()}
    hashed={name:manifest(root) for name,root in roots.items()}
    assert set(hashed["old"])==set(hashed["new"])
    assert [k for k in hashed["old"] if hashed["old"][k]!=hashed["new"][k]]==["triplebit_http/server.py"]
    binaries={name:getattr(a,name+"_binary").resolve() for name in ("old","new")}
    with a.output.open("x") as out:
        out.write(json.dumps(dict(kind="setup",binary_sha256={name:digest(path) for name,path in binaries.items()},python_sha256=hashed,
                    samples=a.samples,warmup=a.warmup,affinity=sorted(os.sched_getaffinity(0))))+"\n")
        for n in a.items:
            with TemporaryDirectory(prefix="tb-json-pair-") as tmp:
                compare(Path(tmp),binaries,roots,n,a.samples,a.warmup,out,a.logs.resolve())


if __name__=="__main__":
    main()
