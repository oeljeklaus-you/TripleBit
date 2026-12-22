"""Opt-in POSIX qualification: stop a real candidate stage after synced
leaves but before its manifest, commit an ordinary write, then resume.
The 4096 rows are a synthetic archive fixture, not recorded HTTP commits.
Require the witnessed race boundary rather than counting a missed race.
Use: python3 tests/receipt_candidate_race.py /path/to/triplebit
"""
import hashlib, json, signal, struct, subprocess, tempfile, time, os, zlib, sys
from pathlib import Path
binary=Path(sys.argv[1]).resolve()
def run(*args,data=None):
    return subprocess.check_output([binary,*args],input=data,stderr=subprocess.PIPE,timeout=30)
def use(path):return json.loads(run("dataset-write-receipts",path))
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); empty=root/"empty"; blob=root/"source-archive"; live=root/"live"; backup=root/"backup"
    run("dataset-create",empty)
    run("dataset-write-receipt-policy",empty,"--require-fenced","--expect-version",use(empty)["version"])
    run("dataset-backup",empty,blob)
    raw=(blob/"BACKUP").read_bytes()
    rows=b"".join(format(n,"032x").encode()+hashlib.sha256(str(n).encode()).hexdigest().encode()+b"\x031-1\x031-2\0\0" for n in range(4096))
    sealed=raw[:-5]+b"\x80\x20"+rows
    (blob/"BACKUP").write_bytes(sealed+struct.pack("<I",zlib.crc32(sealed)))
    run("dataset-restore",blob,live,"--restore-receipt-limit","4096")
    run("dataset-backup",live,backup)
    aid=json.loads(run("dataset-backup-verify",backup,"--with-archive-id"))["archive_id"]
    for n in range(3):
        v=use(live)["version"]; dest=root/f"candidate-{n}"
        p=subprocess.Popen([binary,"dataset-write-receipt-segment-stage",live,backup,dest,"--expect-version",v,"--expect-archive-id",aid],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            deadline=time.monotonic()+15
            while not list(dest.glob("cold-receipt-leaf-*.tbp")):
                assert p.poll() is None and time.monotonic()<deadline,"stage ended before witness"
                time.sleep(.001)
            os.kill(p.pid,signal.SIGSTOP)
            _,status=os.waitpid(p.pid,os.WUNTRACED)
            assert os.WIFSTOPPED(status),"did not stop stage while running"
            assert list(dest.glob("cold-receipt-leaf-*.tbp")) and not list(dest.glob("cold-receipt-segment-*.tbr")),"stage passed manifest publish boundary"
            leaves=len(list(dest.glob("cold-receipt-leaf-*.tbp")))
            run("dataset-update",live,"-",data=f"INSERT DATA {{ <urn:concurrent:{n}> <urn:p> <urn:o> }}".encode())
            latest=use(live); assert latest["version"]!=v and latest["used"]==4096
            os.kill(p.pid,signal.SIGCONT)
            out,err=p.communicate(timeout=30)
            assert p.returncode==4 and not out and b"candidate version is stale" in err,(p.returncode,out,err)
            assert len(list(dest.glob("cold-receipt-segment-*.tbr")))==1 # unbound staged old candidate is allowed
            print(f"round {n+1}: stopped after {leaves} leaves; ordinary write committed; stage returned 4 and no report; capacity unchanged")
        finally:
            if p.poll() is None:
                p.kill();p.wait()
    rdf=run("dataset-export",live,"nquads")
    assert all(f"<urn:concurrent:{n}>".encode() in rdf for n in range(3))
    print("all three committed graph writes preserved")
