"""Synthetic cross-arm durable compatibility: pinned c659 stock and opt-in candidate's default durable path."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def inventory(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}

def check_result(result,cmd,code=0,stdout=None,stderr=""):
    require(result.returncode==code and result.stderr==stderr,
            f"{cmd} exit={result.returncode}: {result.stderr[:1024]}")
    if stdout is not None:
        require(result.stdout==stdout,f"{cmd} unexpected stdout: {result.stdout[:1024]}")
def self_test():
    from types import SimpleNamespace
    for rc,err in [(0,"deleted 0, inserted 2 triples\n"),
                   (0,"deleted 1, inserted 2 triples\n"),
                   (4,"triplebit: dataset changed before the transaction began\n")]:
        check_result(SimpleNamespace(returncode=rc,stdout="",stderr=err),"dataset-update",rc,"",err)
        for wrong in [SimpleNamespace(returncode=rc,stdout="",stderr=err+"warning\n"),
                      SimpleNamespace(returncode=rc,stdout="",stderr=""),
                      SimpleNamespace(returncode=rc,stdout="extra",stderr=err),
                      SimpleNamespace(returncode=rc+1,stdout="",stderr=err)]:
            try:check_result(wrong,"dataset-update",rc,"",err)
            except RuntimeError:continue
            raise AssertionError("wrong CLI output accepted")
    try:check_result(SimpleNamespace(returncode=0,stdout="",stderr="warning\n"),"dataset-create",0,"","")
    except RuntimeError:pass
    else:raise AssertionError("unknown stderr accepted")
def main():
    self_test()
    require(len(sys.argv)==3,"expected two CLI binaries")
    off,on=(Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    deadline=time.monotonic()+120
    def run(bin,cmd,root,*args,data=None,code=0,stdout=None,stderr=""):
        remaining=deadline-time.monotonic()
        require(remaining>0,"durable pair wall limit")
        result=subprocess.run([str(bin),cmd,str(root),*map(str,args)],
                              input=data,capture_output=True,text=True,timeout=min(30,remaining))
        check_result(result,cmd,code,stdout,stderr)
        return result.stdout
    def exact(bin,root,rows):
        got=run(bin,"dataset-export",root,"nquads").splitlines()
        require(len(got)==len(rows) and set(got)==rows,"RDF mismatch")
        catalog=json.loads(run(bin,"dataset-list",root,"--json"))
        version=catalog["version"]
        require(isinstance(version,str) and bool(version),"invalid catalog version")
        names=[None,"urn:g"] if n in rows else [None]
        require(catalog=={"version":version,"graphs":names,"next_offset":None},"catalog graph identities")
        verified=json.loads(run(bin,"dataset-verify",root,"--expect-version",version))
        require(verified=={"status":"verified","scope":"dataset","version":version,"graphs":len(names)},
                "versioned verification receipt")
        return version
    a="<urn:a> <urn:p> <urn:b> ."
    b="<urn:b> <urn:q> <urn:c> ."
    n="<urn:x> <urn:p> <urn:y> <urn:g> ."
    new="<urn:a> <urn:p> <urn:new> ."
    with tempfile.TemporaryDirectory(prefix="s1-durable-pair-") as temp:
        work=Path(temp)
        for idx,(writer,reader) in enumerate(((off,on),(on,off))):
            root=work/f"db{idx}";archive=work/f"backup{idx}";restored=work/f"restored{idx}"
            run(writer,"dataset-create",root,stdout="")
            run(writer,"dataset-update",root,"-",data=f"INSERT DATA {{ {a} {b} }}",
                stdout="",stderr="deleted 0, inserted 2 triples\n")
            run(writer,"dataset-checkpoint",root,"--memory-mib","64",stdout="checkpointed\t1 graphs\n")
            ver=exact(writer,root,{a,b}); stable=inventory(root)
            require(exact(reader,root,{a,b})==ver,"checkpoint cross read")
            require(inventory(root)==stable,"read modified snapshot")
            run(reader,"dataset-update",root,"-","--expect-version",ver,
                data=f"DELETE DATA {{ {a} }}; INSERT DATA {{ {new} }}; CREATE GRAPH <urn:g>; INSERT DATA {{ GRAPH <urn:g> {{ <urn:x> <urn:p> <urn:y> . }} }}",
                stdout="",stderr="deleted 1, inserted 2 triples\n")
            expected={new,b,n}
            version=exact(reader,root,expected); stable=inventory(root)
            require(version!=ver and exact(writer,root,expected)==version,"cross WAL version/RDF")
            require(inventory(root)==stable,"WAL read modified source")
            run(writer,"dataset-update",root,"-","--expect-version",ver,
                data="INSERT DATA { <urn:bad> <urn:p> <urn:bad> . }",code=4,stdout="",
                stderr="triplebit: dataset changed before the transaction began\n")
            require(inventory(root)==stable and exact(reader,root,expected)==version,"stale write mutated source")
            run(writer,"dataset-checkpoint",root,"--expect-version",version,"--memory-mib","64",
                stdout="checkpointed\t1 graphs\n")
            final=exact(reader,root,expected)
            stable=inventory(root)
            backup=json.loads(run(reader,"dataset-backup",root,archive,"--expect-version",final,"--with-archive-id"))
            aid=backup["archive_id"]
            require(isinstance(aid,str) and bool(aid) and
                    backup=={"status":"backed_up","source_version":final,"archive_id":aid,"graphs":2},
                    "versioned backup receipt")
            verified=json.loads(run(writer,"dataset-backup-verify",archive,"--expect-archive-id",aid))
            require(verified=={"status":"verified","archive_id":aid,"graphs":2},"archive verification receipt")
            archived=inventory(archive)
            receipt=json.loads(run(writer,"dataset-restore",archive,restored,"--expect-archive-id",aid,"--with-receipt"))
            restored_version=receipt["restored_version"]
            require(isinstance(restored_version,str) and bool(restored_version) and
                    receipt=={"status":"restored","archive_id":aid,"restored_version":restored_version,"graphs":2},
                    "restore receipt")
            require(exact(reader,restored,expected)==restored_version,"cross restore version/RDF")
            require(inventory(root)==stable and inventory(archive)==archived,"backup/restore changed inputs")
    print("PASS S2 stock/candidate two-way managed checkpoint/WAL/stale/backup/restore exact RDF")
if __name__=="__main__":
    main()
