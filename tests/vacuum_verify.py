"""Verify-before-reclamation resource evidence; only synthetic disposable copies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from static_verify import build, call, manifest, mutate_os
from live_wal_verify import active


def fixture(binary, root, rows, mode):
    build(binary, root, rows, mode)
    # Checkpoint retained obsolete initial version and ingestion segment.
    call(binary, root, "dataset-update", "-", data=(
        "DELETE DATA { <urn:s:a> <urn:p:a> <urn:o:a> }; "
        "INSERT DATA { <urn:released:a> <urn:p:a> <urn:o:a> }"))
    call(binary, root, "dataset-update", "-", data=(
        "INSERT DATA { <urn:released:b> <urn:p:b> <urn:o:b> }"))
    info = json.loads(call(binary, root, "dataset-info", "--with-version").stdout)
    assert info["graphs"] == [{"graph": None, "triples": rows+3, "wal_segments": 2}], info
    (root/"foreign-user-note.txt").write_text("keep this unrelated file\n")
    return info["version"]


def flags(version, prepared=True, preview=True):
    return ["--expect-version",version] + (["--verify-before-exclusive"] if prepared else []) + (["--dry-run"] if preview else [])


def safety(reference,candidate,root,version):
    original=manifest(root)
    base = max((p for p in root.glob("graph-*.tb") if p.name.encode() in (root/"HEAD").read_bytes()),key=lambda p:p.stat().st_size)
    wal = active(root)[-1]
    snapshot = base.read_bytes()
    wal_raw=wal.read_bytes()
    binaries=[reference,candidate] if reference!=candidate else [candidate]
    refusals=0; previews={}
    for prepared in (False,True):
        for binary in binaries:
            preview=json.loads(call(binary,root,"dataset-vacuum",*flags(version,prepared)).stdout)
            assert preview["version"]==version and preview["reclaimable_files"]>0,preview
            assert manifest(root)==original
            previews[prepared]=previews.get(prepared,preview)
            assert preview==previews[prepared]
            for path,content in ((wal,wal_raw[:-1]+bytes([wal_raw[-1]^1])),
                                 (base,mutate_os(snapshot))):
                saved=path.read_bytes()
                try:
                    path.write_bytes(content); corrupted=manifest(root)
                    for dry in (True,False):
                        p=call(binary,root,"dataset-vacuum",*flags(version,prepared,dry),check=False)
                        assert p.returncode==1 and not p.stdout,(p,path,dry)
                        assert manifest(root)==corrupted
                        refusals+=1
                finally: path.write_bytes(saved)
            stale=call(binary,root,"dataset-vacuum",*flags("0-0",prepared,False),check=False)
            assert stale.returncode==4 and not stale.stdout and manifest(root)==original,stale
    assert previews[False]==previews[True]
    # Each real reclamation acts on its OWN synthetic copy. Compare whole
    # surviving file bytes, actual count, exact RDF, and unchanged token.
    expected=None
    rdf=sorted(call(reference,root,"dataset-export","nquads").stdout.splitlines())
    for binary in binaries:
        for prepared in (False,True):
            with tempfile.TemporaryDirectory(prefix="tb-vacuum-actual-") as t:
                copy=Path(t)/"graph"
                shutil.copytree(root,copy)
                assert manifest(copy)==original
                p=call(binary,copy,"dataset-vacuum",*flags(version,prepared,False))
                assert p.stdout==f'removed\t{previews[prepared]["reclaimable_files"]} files\n',p
                remaining=manifest(copy)
                assert all(original.get(name)==sha for name,sha in remaining.items())
                protected = {base.name, "HEAD", "READERS", "WRITERS", "foreign-user-note.txt"} | {p.name for p in active(root)}
                assert all(remaining.get(name)==original[name] for name in protected), (protected, remaining.keys())
                assert sorted(call(binary,copy,"dataset-export","nquads").stdout.splitlines())==rdf
                assert json.loads(call(binary,copy,"dataset-verify","--with-version").stdout)["version"]==version
                assert call(binary,copy,"dataset-vacuum",*flags(version,prepared,False)).stdout=="removed\t0 files\n"
                if expected is None: expected=remaining
                else: assert remaining==expected
    assert manifest(root)==original
    return refusals


def measure(binary,root,version,cap=None):
    kwargs={}
    if cap:
        import resource
        def lower():
            soft,hard=resource.getrlimit(resource.RLIMIT_AS)
            n=cap*1024*1024
            resource.setrlimit(resource.RLIMIT_AS,(n if soft==resource.RLIM_INFINITY else min(soft,n),hard))
        kwargs["preexec_fn"]=lower
    command=[str(binary),"dataset-vacuum",str(root),*flags(version)]
    with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
        start=time.perf_counter()
        peak=None
        with subprocess.Popen(command,stdout=stdout,stderr=stderr,**kwargs) as proc:
            while True:
                if sys.platform.startswith("linux"):
                    try:
                        if Path(f"/proc/{proc.pid}/exe").resolve(strict=True)==binary:
                            for field in Path(f"/proc/{proc.pid}/status").read_text().splitlines():
                                if field.startswith("VmHWM:"):
                                    peak=max(peak or 0,int(field.split()[1]));break
                    except (FileNotFoundError,ProcessLookupError):pass
                done,status,usage=os.wait4(proc.pid,os.WNOHANG)
                if done:
                    proc.returncode=os.waitstatus_to_exitcode(status);break
                if time.perf_counter()-start>240:
                    proc.kill();_,status,_=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status);raise TimeoutError(command)
                time.sleep(.005)
        elapsed=time.perf_counter()-start
        stdout.seek(0);stderr.seek(0);raw=stdout.read()
        return {"seconds":elapsed,"sampled_executable_hwm_kib":peak,
                "wait4_rss_kib":usage.ru_maxrss//(1024 if sys.platform=="darwin" else 1),
                "code":proc.returncode,"receipt":json.loads(raw) if raw else None,
                "stderr":stderr.read().decode().strip()}


def run(candidate,baseline,scales,out):
    reference=baseline or candidate
    reports={}
    with tempfile.TemporaryDirectory(prefix="tb-vacuum-proof-") as tmp:
        for mode,rows in scales or [("wide",70000),("dense",70000)]:
            label=f"{mode}-{rows}";root=Path(tmp)/label
            version=fixture(reference,root,rows,mode)
            original=manifest(root)
            failure_count=0 if scales else safety(reference,candidate,root,version)
            expected=json.loads(call(reference,root,"dataset-vacuum",*flags(version)).stdout)
            assert expected["reclaimable_files"]>0,expected
            result={}
            for name in ("baseline","candidate","candidate","baseline") if baseline else ("candidate",):
                p=measure(candidate if name=="candidate" else baseline,root,version)
                assert p["code"]==0 and p["receipt"]==expected,p
                result.setdefault(name,[]).append(p)
            if sys.platform.startswith("linux"):
                for name,binary in (("candidate",candidate),("baseline",baseline)):
                    if binary is None: continue
                    p=measure(binary,root,version,128)
                    if name=="candidate" or p["code"]==0:
                        assert p["code"]==0 and p["receipt"]==expected,p
                    else: assert p["receipt"] is None,p
                    result[name+"_inherited_128mib"]=p
            assert manifest(root)==original
            reports[label]={"triples":rows+3,"version":version,"corruption_refusals":failure_count,"samples":result}
            print(json.dumps({label:reports[label]}),flush=True)
    if out: out.write_text(json.dumps(reports,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate",type=Path)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--scale",action="append",nargs=2,metavar=("MODE","ROWS"))
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    run(a.candidate.resolve(),a.baseline.resolve() if a.baseline else None,
        [(mode,int(n)) for mode,n in a.scale] if a.scale else None,a.output)
