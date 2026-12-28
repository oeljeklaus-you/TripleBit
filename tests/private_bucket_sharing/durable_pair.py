"""Synthetic cross-arm durable compatibility, not comparison with an older binary."""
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

def main():
    require(len(sys.argv)==3,"expected two CLI binaries")
    off,on=(Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    deadline=time.monotonic()+120
    def run(bin,cmd,root,*args,data=None,code=0):
        remaining=deadline-time.monotonic()
        require(remaining>0,"durable pair wall limit")
        result=subprocess.run([str(bin),cmd,str(root),*map(str,args)],
                              input=data,capture_output=True,text=True,timeout=min(30,remaining))
        require(result.returncode==code and (code!=0 or not result.stderr),
                f"{cmd} exit={result.returncode}: {result.stderr[:1024]}")
        return result.stdout
    def exact(bin,root,rows):
        got=run(bin,"dataset-export",root,"nquads").splitlines()
        require(len(got)==len(rows) and set(got)==rows,"RDF mismatch")
        version=json.loads(run(bin,"dataset-list",root,"--json"))["version"]
        run(bin,"dataset-verify",root,"--expect-version",version)
        return version
    a="<urn:a> <urn:p> <urn:b> ."
    b="<urn:b> <urn:q> <urn:c> ."
    n="<urn:x> <urn:p> <urn:y> <urn:g> ."
    new="<urn:a> <urn:p> <urn:new> ."
    with tempfile.TemporaryDirectory(prefix="s1-durable-pair-") as temp:
        work=Path(temp)
        for idx,(writer,reader) in enumerate(((off,on),(on,off))):
            root=work/f"db{idx}";archive=work/f"backup{idx}";restored=work/f"restored{idx}"
            run(writer,"dataset-create",root)
            run(writer,"dataset-update",root,"-",data=f"INSERT DATA {{ {a} {b} }}")
            run(writer,"dataset-checkpoint",root,"--memory-mib","64")
            ver=exact(writer,root,{a,b}); stable=inventory(root)
            require(exact(reader,root,{a,b})==ver,"checkpoint cross read")
            require(inventory(root)==stable,"read modified snapshot")
            run(reader,"dataset-update",root,"-","--expect-version",ver,
                data=f"DELETE DATA {{ {a} }}; INSERT DATA {{ {new} }}; CREATE GRAPH <urn:g>; INSERT DATA {{ GRAPH <urn:g> {{ <urn:x> <urn:p> <urn:y> . }} }}")
            expected={new,b,n}
            version=exact(reader,root,expected); stable=inventory(root)
            require(version!=ver and exact(writer,root,expected)==version,"cross WAL version/RDF")
            require(inventory(root)==stable,"WAL read modified source")
            run(writer,"dataset-update",root,"-","--expect-version",ver,
                data="INSERT DATA { <urn:bad> <urn:p> <urn:bad> . }",code=4)
            require(inventory(root)==stable and exact(reader,root,expected)==version,"stale write mutated source")
            run(writer,"dataset-checkpoint",root,"--expect-version",version,"--memory-mib","64")
            final=exact(reader,root,expected)
            stable=inventory(root)
            aid=json.loads(run(reader,"dataset-backup",root,archive,"--expect-version",final,"--with-archive-id"))["archive_id"]
            run(writer,"dataset-backup-verify",archive,"--expect-archive-id",aid)
            archived=inventory(archive)
            restored_version=json.loads(run(writer,"dataset-restore",archive,restored,"--expect-archive-id",aid,"--with-receipt"))["restored_version"]
            require(exact(reader,restored,expected)==restored_version,"cross restore version/RDF")
            require(inventory(root)==stable and inventory(archive)==archived,"backup/restore changed inputs")
    print("PASS S1 macro-off/on two-way managed checkpoint/WAL/stale/backup/restore exact RDF")
if __name__=="__main__":
    main()
