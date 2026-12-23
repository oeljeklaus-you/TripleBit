"""Exercise managed cold-catalog compatibility, not a production rotation API.

A test-only backup fixture binds a previously verified segment and removes
the corresponding inline rows. All receipts are actual installed HTTP writes.
Restore, lookup, writes, vacuum, backup and second restore use public APIs.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import secrets
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import zlib

sys.path.append(str(Path(__file__).resolve().parent))
from installed_http_crash_receipts import service
from triplebit_http import Client, ServiceError, __file__ as wheel_module


def graph_end(body):
    pos = 9
    def varint():
        nonlocal pos
        result, shift = 0, 0
        while True:
            byte = body[pos]
            pos += 1
            result |= (byte & 127) << shift
            if byte < 128:
                return result
            shift += 7
    def text():
        nonlocal pos
        size = varint()
        pos += size
    text() # catalog ID
    for _ in range(varint()):
        text()
        text()
        pos += 24
        text()
        text()
        for _ in range(varint()):
            text()
    return pos


def seal(path, body):
    path.write_bytes(body + struct.pack("<I", zlib.crc32(body)))


def rehearse(binary, launcher, root, bounded):
    assert Path(wheel_module).is_relative_to(sys.prefix)
    token = secrets.token_urlsafe(32)
    auth = root / "auth.json"
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"version": 1, "tokens": [{"role": "write",
                  "sha256": hashlib.sha256(token.encode()).hexdigest()}]}, stream)
    live, archive, candidate, fixture, restored, portable, second = (
        root / n for n in ("live", "archive", "candidate", "fixture", "restored", "portable", "second"))
    def cli(*args, wanted=0):
        proc = subprocess.run([binary, *map(str,args)], capture_output=True, timeout=30)
        assert proc.returncode == wanted, (args, proc.returncode, proc.stdout, proc.stderr)
        return proc.stdout
    def obj(*args):
        return json.loads(cli(*args))
    def rdf(path):
        return sorted(cli("dataset-export", path, "nquads").splitlines())
    def version(path):
        return obj("dataset-write-receipts", path)["version"]
    def archive_id(path):
        return obj("dataset-backup-verify", path, "--with-archive-id")["archive_id"]
    cli("dataset-create", live)
    old = [("1"*32, "INSERT DATA { <urn:cold:one> <urn:p> <urn:o> }"),
           ("2"*32, "INSERT DATA { <urn:cold:two> <urn:p> <urn:o> }")]
    known = {}
    with service(launcher,binary,live,auth,bounded) as (_, port):
        client = Client(f"http://127.0.0.1:{port}", token=token)
        for rid, query in old:
            v = client.write_receipt_usage().version
            client.update_recorded_at(query, request_id=rid, expected_version=v)
            known[rid] = v, client.write_receipt(rid)
    cli("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version(live))
    cli("dataset-backup",live,archive)
    v, aid = version(live), archive_id(archive)
    candidate_id = obj("dataset-write-receipt-segment-stage",live,archive,candidate,
                       "--expect-version",v,"--expect-archive-id",aid)["segment_id"]
    shutil.copytree(archive,fixture)
    for p in candidate.glob("cold-receipt-*"):
        shutil.copy2(p,fixture/p.name)
    original = (fixture/"BACKUP").read_bytes()[:-4]
    assert original.startswith(b"TBDBAK05")
    end = graph_end(original)
    assert original[end] == 2
    prefix = b"TBDBAK06"+original[8:end]
    trailer = b"\x01"+candidate_id.encode()
    # Prove duplicate active/cold references in a fabricated catalog are invalid.
    seal(fixture/"BACKUP",b"TBDBAK06"+original[8:]+trailer)
    cli("dataset-backup-verify",fixture,wanted=1)
    # Test-only fixture: no live publication or actual receipt removal is enabled.
    seal(fixture/"BACKUP",prefix+b"\x00"+trailer)
    cli("dataset-backup-verify",fixture)
    seal(fixture/"BACKUP",prefix+b"\x00\x02"+candidate_id.encode()*2)
    cli("dataset-backup-verify",fixture,wanted=1)
    seal(fixture/"BACKUP",prefix+b"\x00"+trailer)
    cli("dataset-restore",fixture,restored)
    assert (restored/"HEAD").read_bytes().startswith(b"TBDSET08")
    assert rdf(restored) == rdf(live)
    assert obj("dataset-write-receipts",restored)["used"] == 0
    shutil.rmtree(candidate)
    shutil.rmtree(fixture)
    fresh = "3"*32
    with service(launcher,binary,restored,auth,bounded) as (_, port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        for rid, query in old:
            prior, record = known[rid]
            assert client.write_receipt(rid) == record
            client.update_recorded_at(query,request_id=rid,expected_version=prior)
            assert client.write_receipt(rid) == record
        try:
            client.update_recorded_at("INSERT DATA { <urn:wrong> <urn:p> <urn:o> }",
                                      request_id=old[0][0],expected_version=client.write_receipt_usage().version)
        except ServiceError as err:
            assert err.status == 409, err
        else:
            raise AssertionError("cold ID reused with different content")
        assert client.write_receipt_usage().used == 0
        client.update_recorded_at("INSERT DATA { <urn:new> <urn:p> <urn:o> }",
                                  request_id=fresh,expected_version=client.write_receipt_usage().version)
        fresh_receipt = client.write_receipt(fresh)
        assert client.write_receipt_usage().used == 1
    original_rdf = rdf(restored)
    assert len(original_rdf) == 3
    files = {p.name: p.read_bytes() for p in restored.glob("cold-receipt-*")}
    cli("dataset-verify",restored)
    live_leaf = next(restored.glob("cold-receipt-leaf-*"))
    live_saved = live_leaf.read_bytes()
    head = (restored/"HEAD").read_bytes()
    with service(launcher,binary,restored,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        original_version = client.write_receipt_usage().version
        live_leaf.unlink()
        cli("dataset-write-receipt",restored,old[0][0],wanted=1)
        cli("dataset-verify",restored,wanted=1)
        cli("dataset-vacuum",restored,wanted=1)
        try:
            client.update_recorded_at("INSERT DATA { <urn:bad> <urn:p> <urn:o> }",
                                      request_id="15"+"0"*30,expected_version=original_version)
        except ServiceError as err:
            assert err.status >= 400
        else:
            raise AssertionError("a missing relevant cold leaf allowed a recorded write")
        assert (restored/"HEAD").read_bytes() == head
        live_leaf.write_bytes(live_saved)
        manifest = next(restored.glob("cold-receipt-segment-*"))
        saved_manifest = manifest.read_bytes()
        manifest.unlink()
        try:
            client.update_recorded_at("INSERT DATA { <urn:bad> <urn:p> <urn:o> }",
                                      request_id="f"*32,expected_version=original_version)
        except ServiceError as err:
            assert err.status >= 400
        else:
            raise AssertionError("a missing manifest allowed a fresh recorded write")
        assert (restored/"HEAD").read_bytes() == head
        manifest.write_bytes(saved_manifest)
    cli("dataset-vacuum",restored)
    assert files == {p.name:p.read_bytes() for p in restored.glob("cold-receipt-*")}
    cli("dataset-backup",restored,portable)
    assert (portable/"BACKUP").read_bytes().startswith(b"TBDBAK06")
    assert files == {p.name:p.read_bytes() for p in portable.glob("cold-receipt-*")}
    new_stage = root/"new-stage"
    new_proof = obj("dataset-write-receipt-segment-stage",restored,portable,new_stage,
                    "--expect-version",version(restored),"--expect-archive-id",archive_id(portable))
    assert new_proof["matched_receipts"] == 1
    next_id = new_proof["segment_id"]
    leaf = next(portable.glob("cold-receipt-leaf-*"))
    saved = leaf.read_bytes()
    leaf.write_bytes(b"corrupt")
    cli("dataset-backup-verify",portable,wanted=1)
    cli("dataset-restore",portable,root/"corrupt-restore",wanted=1)
    assert not (root/"corrupt-restore").exists()
    leaf.write_bytes(saved)
    cli("dataset-restore",portable,second)
    shutil.rmtree(restored)
    # A second synthetic binding exercises two generations and full disjointness.
    multi = root/"multi"
    shutil.copytree(portable,multi)
    for p in new_stage.glob("cold-receipt-*"):
        shutil.copy2(p,multi/p.name)
    body = (multi/"BACKUP").read_bytes()[:-4]
    end = graph_end(body)
    assert body[end] == 1 and body[-65:] == trailer
    seal(multi/"BACKUP",body[:end]+b"\x00\x02"+candidate_id.encode()+next_id.encode())
    cli("dataset-backup-verify",multi)
    multi_live = root/"multi-live"
    cli("dataset-restore",multi,multi_live)
    assert obj("dataset-write-receipts",multi_live)["used"] == 0
    assert rdf(multi_live) == original_rdf
    with service(launcher,binary,multi_live,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        assert client.write_receipt(fresh) == fresh_receipt
        for rid, query in old:
            assert client.write_receipt(rid) == known[rid][1]
    shutil.rmtree(portable)
    assert rdf(second) == original_rdf
    with service(launcher,binary,second,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        assert client.write_receipt_usage().used == 1
        assert client.write_receipt(fresh) == fresh_receipt
        for rid, query in old:
            prior, record = known[rid]
            assert client.write_receipt(rid) == record
            client.update_recorded_at(query,request_id=rid,expected_version=prior)
    assert rdf(second) == original_rdf
    print(f"bounded={bounded}: catalog fixture preserves real cold IDs, one new active receipt, portable double restore and corruption rejection")


def real_rotation(binary, launcher, root, bounded):
    token = secrets.token_urlsafe(32)
    auth = root/"auth.json"
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd,"w") as stream:
        json.dump({"version":1,"tokens":[{"role":"write",
                  "sha256":hashlib.sha256(token.encode()).hexdigest()}]},stream)
    live = root/"live"
    def cli(*args, wanted=0):
        proc = subprocess.run([binary,*map(str,args)],capture_output=True,timeout=30)
        assert proc.returncode == wanted,(args,proc.returncode,proc.stdout,proc.stderr)
        if wanted != 0: assert not proc.stdout, proc.stdout
        return proc.stdout
    def obj(*args): return json.loads(cli(*args))
    def rdf(path): return sorted(cli("dataset-export",path,"nquads").splitlines())
    def version(path): return obj("dataset-write-receipts",path)["version"]
    def status(path): return obj("dataset-write-receipt-segment-status",path)
    cli("dataset-create",live)
    cli("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version(live))
    known, segments = {}, []
    with service(launcher,binary,live,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        for batch in range(2):
            for i in range(2):
                rid = f"{batch*2+i+1:032x}"
                query = f"INSERT DATA {{ <urn:actual:{rid}> <urn:p> <urn:o> }}"
                v = client.write_receipt_usage().version
                client.update_recorded_at(query,request_id=rid,expected_version=v)
                known[rid] = (query,v,client.write_receipt(rid))
            backup,candidate = root/f"backup-{batch}",root/f"candidate-{batch}"
            v = version(live)
            cli("dataset-backup",live,backup)
            aid = obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"]
            stage = ["dataset-write-receipt-segment-stage",live,backup,candidate,
                     "--expect-version",v,"--expect-archive-id",aid]
            proof = obj(*stage)
            args = ["dataset-write-receipt-rotate",*stage[1:],"--expect-segment-id",proof["segment_id"]]
            before = (live/"HEAD").read_bytes()
            # Wrong candidate contents and stale version are failures, never retirement.
            leaf = next(candidate.glob("cold-receipt-leaf-*"))
            saved = leaf.read_bytes()
            leaf.write_bytes(b"tampered")
            cli(*args,wanted=1)
            assert (live/"HEAD").read_bytes()==before and client.write_receipt_usage().used==2
            leaf.write_bytes(saved)
            prior_rdf = rdf(live)
            commit = obj(*args)
            segments.append(proof["segment_id"])
            assert commit["previous_version"]==v and commit["rotated_receipts"]==2
            assert commit["receipt_usage"]["used"]==0 and commit["cold_segment_count"]==batch+1
            assert status(live)=={"receipt_usage":commit["receipt_usage"],"segment_ids":segments,
                "cold_usage":{"segments_used":batch+1,"segments_limit":64,"segments_remaining":63-batch,
                              "archived_receipts":2*(batch+1),"entries_per_segment_limit":4096}}
            cli(*args,wanted=4)
            for rid,(query,ver,receipt) in known.items():
                assert client.write_receipt(rid)==receipt
                client.update_recorded_at(query,request_id=rid,expected_version=ver)
            assert rdf(live)==prior_rdf and client.write_receipt_usage().version==commit["receipt_usage"]["version"]
            shutil.rmtree(candidate)
        before=version(live)
        consolidated=obj("dataset-write-receipt-segments-compact",live,"--expect-version",before)
        assert consolidated["status"]=="committed" and consolidated["segments_before"]==2
        assert consolidated["segments_after"]==1 and consolidated["merged_receipts"]==4
        assert consolidated["receipt_usage"]["used"]==0
        segments=status(live)["segment_ids"]
        assert len(segments)==1
        cli("dataset-write-receipt-segments-compact",live,"--expect-version",before,wanted=4)
        for rid,(query,ver,receipt) in known.items():
            assert client.write_receipt(rid)==receipt
            client.update_recorded_at(query,request_id=rid,expected_version=ver)
        assert version(live)==consolidated["receipt_usage"]["version"]
    latest = rdf(live)
    cli("dataset-vacuum",live)
    gc_version = version(live)
    head = (live/"HEAD").read_bytes()
    files_before = {p.name:p.stat().st_size for p in live.iterdir() if p.is_file()}
    gc_args = ("dataset-vacuum",live,"--expect-version",gc_version,"--reclaim-cold","--verify-before-exclusive")
    preview = obj(*gc_args,"--dry-run")
    assert preview["reclaimable_cold_files"] >= 2 and preview["unverified_cold_files"] == 0
    assert (live/"HEAD").read_bytes()==head and files_before=={p.name:p.stat().st_size for p in live.iterdir() if p.is_file()}
    result=cli(*gc_args)
    assert int(result.decode().split()[1])==preview["reclaimable_files"]
    files_after={p.name:p.stat().st_size for p in live.iterdir() if p.is_file()}
    removed={name:size for name,size in files_before.items() if name not in files_after}
    assert len(removed)==preview["reclaimable_files"] and sum(removed.values())==preview["reclaimable_logical_bytes"]
    assert sum(v for k,v in removed.items() if k.startswith("cold-receipt-"))==preview["reclaimable_cold_logical_bytes"]
    assert (live/"HEAD").read_bytes()==head and status(live)["segment_ids"]==segments and rdf(live)==latest
    portable, restored = root/"portable", root/"restored"
    cli("dataset-backup",live,portable)
    cli("dataset-restore",portable,restored)
    assert status(restored)["segment_ids"]==segments and not status(restored)["receipt_usage"]["used"]
    shutil.rmtree(live)
    shutil.rmtree(portable)
    with service(launcher,binary,restored,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        for rid,(query,ver,receipt) in known.items():
            assert client.write_receipt(rid)==receipt
            client.update_recorded_at(query,request_id=rid,expected_version=ver)
        try:
            client.update_recorded_at("INSERT DATA { <urn:changed> <urn:p> <urn:o> }",
                                      request_id=next(iter(known)),expected_version=version(restored))
        except ServiceError as err:
            assert err.status==409 and err.code=="write_request_mismatch"
        else:
            raise AssertionError("cold ID reused")
    assert rdf(restored)==latest and len(latest)==4
    historical=root/"historical"
    cli("dataset-restore",root/"backup-0",historical)
    with service(launcher,binary,historical,auth,bounded) as (_,port):
        client = Client(f"http://127.0.0.1:{port}",token=token)
        rid = f"{3:032x}"
        query, ver, receipt = known[rid]
        assert client.write_receipt(rid) is None
        try:
            client.update_recorded_at(query,request_id=rid,expected_version=ver)
        except ServiceError as err:
            assert err.status==409 and err.code=="stale_write_catalog"
        else:
            raise AssertionError("historical restore admitted later request")
    print(f"bounded={bounded}: two actual rotations and 2-to-1 compaction while serving, verified cold GC; four real receipts retained; stale/replay/corruption/historical restore validated")


def rotation_race(binary, launcher, root, bounded):
    """Prepared archive proof cannot retire a newly confirmed receipt."""
    assert Path(wheel_module).is_relative_to(sys.prefix)
    token = secrets.token_urlsafe(32)
    auth = root/"auth.json"
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"version":1,"tokens":[{"role":"write",
                  "sha256":hashlib.sha256(token.encode()).hexdigest()}]},stream)
    live = root/"live"
    def run(*args):
        return subprocess.run([binary,*map(str,args)], capture_output=True, timeout=30)
    def cli(*args):
        result=run(*args)
        assert result.returncode==0,(args,result.returncode,result.stderr)
        return result.stdout
    def obj(*args): return json.loads(cli(*args))
    def version(): return obj("dataset-write-receipts",live)["version"]
    def rdf(): return sorted(cli("dataset-export",live,"nquads").splitlines())
    def prepare(name):
        pin=version()
        archive,candidate=root/("archive-"+name),root/("candidate-"+name)
        cli("dataset-backup",live,archive,"--expect-version",pin)
        aid=obj("dataset-backup-verify",archive,"--with-archive-id")["archive_id"]
        args=[live,archive,candidate,"--expect-version",pin,"--expect-archive-id",aid]
        segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"]
        return pin,["dataset-write-receipt-rotate",*args,"--expect-segment-id",segment]

    cli("dataset-create",live)
    cli("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version())
    known={}
    absent=[]
    expected=[]
    def query(i): return f"INSERT DATA {{ <urn:race:{i}> <urn:p> <urn:o> }}"
    def request(i): return f"{i:032x}"
    def remember(client,i,pin):
        rid=request(i)
        receipt=client.write_receipt(rid)
        assert receipt is not None and receipt.previous_version==pin and receipt.inserted==1
        known[rid]=(query(i),pin,receipt)
        expected.append(f"<urn:race:{i}> <urn:p> <urn:o> .".encode())

    with service(launcher,binary,live,auth,bounded) as (_,port):
        client=Client(f"http://127.0.0.1:{port}",token=token,timeout=20)
        for i in (1,2):
            pin=version()
            client.update_recorded_at(query(i),request_id=request(i),expected_version=pin)
            remember(client,i,pin)
        # Prepare a real archive and then commit one more write; the reviewed
        # version is obsolete even though the original receipts still exist.
        pin,old=prepare("stale")
        client.update_recorded_at(query(3),request_id=request(3),expected_version=pin)
        remember(client,3,pin)
        before=(live/"HEAD").read_bytes()
        stale=run(*old)
        assert stale.returncode==4 and not stale.stdout,stale
        assert (live/"HEAD").read_bytes()==before and client.write_receipt_usage().used==3

        pin,args=prepare("race")
        ready=Barrier(2,timeout=10)
        def rotate():
            ready.wait()
            return run(*args)
        def write():
            ready.wait()
            try:
                client.update_recorded_at(query(4),request_id=request(4),expected_version=pin)
                return None
            except ServiceError as err:
                return err
        with ThreadPoolExecutor(max_workers=2) as pool:
            rotation=pool.submit(rotate)
            writer=pool.submit(write)
            result,error=rotation.result(timeout=35),writer.result(timeout=25)
        if result.returncode==0:
            rotation_report=json.loads(result.stdout)
            assert rotation_report["previous_version"]==pin and rotation_report["rotated_receipts"]==3
            assert error is not None and error.status==409 and error.code in ("stale_write_catalog","conflict")
            assert error.write_outcome=="not_committed"
            assert client.write_receipt(request(4)) is None
            absent.append(request(4))
            assert client.write_receipt_usage().used==0
            # The rejected intent is explicitly reviewed again with a new ID
            # and current pin. This is not an automatic retry of the stale ID.
            fresh=version()
            client.update_recorded_at(query(5),request_id=request(5),expected_version=fresh)
            remember(client,5,fresh)
            outcome="rotation won"
        else:
            assert result.returncode==4 and not result.stdout and error is None,(result,error)
            remember(client,4,pin)
            assert client.write_receipt_usage().used==4
            outcome="write won"
        # Re-review all remaining active receipts before retiring them.
        pin,args=prepare("finish")
        remaining=client.write_receipt_usage().used
        report=obj(*args)
        assert report["previous_version"]==pin and report["rotated_receipts"]==remaining
        assert report["receipt_usage"]["used"]==0
        final=version()
        # A fresh write from the pre-rotation version cannot bypass the fence.
        try:
            client.update_recorded_at(query(6),request_id=request(6),expected_version=pin)
        except ServiceError as err:
            assert (err.status,err.code,err.write_outcome)==(409,"stale_write_catalog","not_committed")
        else:
            raise AssertionError("rotation did not invalidate an obsolete write fence")
        absent.append(request(6))
        for rid,(body,old_pin,receipt) in known.items():
            assert client.write_receipt(rid)==receipt
            client.update_recorded_at(body,request_id=rid,expected_version=old_pin)
        for rid in absent: assert client.write_receipt(rid) is None
        assert version()==final and rdf()==sorted(expected)
    assert obj("dataset-verify",live,"--expect-version",final)["version"]==final
    with service(launcher,binary,live,auth,bounded) as (_,port):
        client=Client(f"http://127.0.0.1:{port}",token=token)
        assert client.write_receipt_usage().version==final
        for rid,(_,_,receipt) in known.items(): assert client.write_receipt(rid)==receipt
        for rid in absent: assert client.write_receipt(rid) is None
    assert rdf()==sorted(expected)
    print(f"bounded={bounded}: stale staged archive refused, concurrent {outcome}; all {len(known)} receipts retained and replayed, precise RDF after reopen")


if __name__ == "__main__":
    binary,launcher = (Path(p).absolute() for p in sys.argv[1:3])
    for bounded in (False, True):
        with TemporaryDirectory(prefix="triplebit-cold-fixture-") as root:
            rehearse(binary,launcher,Path(root),bounded)
        with TemporaryDirectory(prefix="triplebit-real-rotation-") as root:
            real_rotation(binary,launcher,Path(root),bounded)
        with TemporaryDirectory(prefix="triplebit-rotation-race-") as root:
            rotation_race(binary,launcher,Path(root),bounded)
