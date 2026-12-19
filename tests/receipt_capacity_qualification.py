"""Opt-in, disposable acceptance for per-dataset receipt quota and larger-archive recovery."""
import argparse
import sys
import hashlib
import json
import random
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from http.client import HTTPConnection

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from http_service import serving
from triplebit_http import Client
from triplebit_http.auth import AuthPolicy

def cli(binary, *args):
    return subprocess.check_output([str(binary), *map(str,args)], timeout=50)

def usage(binary, root):
    info=json.loads(cli(binary, "dataset-write-receipts", root))
    return info["used"], info["limit"], info["remaining"]

def monitor_usage(url, token):
    c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
    try:
        c.request("GET", "/v1/write-receipts", headers={"Authorization": f"Bearer {token}"})
        response = c.getresponse()
        data = json.loads(response.read())
        assert response.status == 200, data
        return data["used"], data["limit"], data["remaining"]
    finally:
        c.close()

def post_raw(url,key,content, token=None):
    c=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=10)
    try:
        headers = {"Content-Type":"application/sparql-update", "X-TripleBit-Write-ID":key}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        c.request("POST", "/v1/sparql", body=content, headers=headers)
        response = c.getresponse()
        return response.status, json.loads(response.read() or b"null")
    finally:
        c.close()

def disk(root):
    pages=list(root.glob("receipt-*.tbp"))
    return {"pages":len(pages), "receipt_bytes":sum(p.stat().st_size for p in pages),
            "head_bytes":(root/"HEAD").stat().st_size}

def main(base, prior):
    profile=dict(dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True,timeout_ms=5000)
    with tempfile.TemporaryDirectory() as d:
        t=Path(d)
        root, legacy = t/"dataset", t/"prior-read"
        archives = {size: t/f"backup-{size}" for size in (1024, 1025, 4096)}
        tokens = {role: secrets.token_urlsafe(32) for role in ("write", "receipt_monitor")}
        config = t/"auth.json"
        config.write_text(json.dumps({"version": 2, "tokens": [
            {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
            for role, token in tokens.items()
        ]}))
        config.chmod(0o600)
        protected = dict(profile, auth_policy=AuthPolicy.load(config))
        cli(base, "dataset-create", root)
        assert usage(base, root) == (0, 1024, 1024)
        initial = (root/"HEAD").read_bytes()
        bad = subprocess.run([base, "dataset-write-receipt-limit", root, "2048"], capture_output=True)
        assert bad.returncode != 0 and (root/"HEAD").read_bytes() == initial
        empty = t/"expanded-empty"
        cli(base, "dataset-create", empty)
        cli(base, "dataset-write-receipt-limit", empty, "4096")
        assert (empty/"HEAD").read_bytes().startswith(b"TBDSET06")
        assert usage(base, empty) == (0, 4096, 4096)
        prior_check = subprocess.run([prior, "dataset-verify", empty], capture_output=True)
        assert prior_check.returncode != 0 and b"invalid dataset head" in prior_check.stderr
        expanded = (empty/"HEAD").read_bytes()
        cli(base, "dataset-write-receipt-limit", empty, "4096")
        assert (empty/"HEAD").read_bytes() == expanded
        cli(base, "dataset-write-receipt-limit", empty, "1024")
        assert (empty/"HEAD").read_bytes().startswith(b"TBDSET03")
        cli(prior, "dataset-verify", empty)
        # Fixed shuffled distribution exercises non-monotonic page insertions.
        ids=[hashlib.sha256(("test:" + str(i)).encode()).hexdigest()[:32] for i in range(4097)]
        assert len(set(ids))==len(ids)
        random.Random(4096).shuffle(ids)
        updates={i:f"INSERT DATA {{ _:item <urn:commit> <urn:number:{i}> }}" for i in (0,1023,1024,4095)}
        noop="PREFIX ex: <urn:example:> # no graph mutation"
        start=time.monotonic()
        with serving(base, root, True, **protected) as u1, serving(base, root, True, **protected) as u2:
            write, read = (Client(url, token=tokens["write"]) for url in (u1,u2))
            for i in range(4096):
                content=updates.get(i,noop)
                write.update_recorded(content,request_id=ids[i])
                if i in (0,1023,1024,2047,3071,4095):
                    receipt=read.write_receipt(ids[i])
                    assert receipt is not None and receipt.inserted==int(i in updates)
                    limit = 1024 if i < 1024 else 4096
                    assert usage(base, root) == (i+1, limit, limit-i-1)
                    for url in (u1, u2):
                        assert monitor_usage(url, tokens["receipt_monitor"]) == (i+1, limit, limit-i-1)
                    print(f"{i+1} receipts confirmed in {time.monotonic()-start:.1f}s",flush=True)
                if i+1 in archives:
                    cli(base, "dataset-backup", root, archives[i+1])
                if i == 1023:
                    status, body = post_raw(u2, ids[1024], updates[1024], tokens["write"])
                    assert (status, body["code"]) == (507, "write_receipt_capacity")
                    assert read.write_receipt(ids[1024]) is None
                    cli(base, "dataset-write-receipt-limit", root, "4096")
                    assert (root/"HEAD").read_bytes().startswith(b"TBDSET06")
            first=read.write_receipt(ids[0])
            final=read.write_receipt(ids[4095])
            assert first is not None and final is not None
            status,_=post_raw(u2,ids[0],updates[0],tokens["write"])
            assert status==204
            assert read.write_receipt(ids[0])==first
            status,body=post_raw(u2,ids[4095],updates[4095]+" ",tokens["write"])
            assert (status,body["code"])==(409,"write_request_mismatch")
            status,body=post_raw(u2,ids[4096],"INSERT DATA { <urn:failed> <urn:p> <urn:o> }",tokens["write"])
            assert (status,body["code"])==(507,"write_receipt_capacity")
            assert read.write_receipt(ids[4096]) is None
            assert usage(base,root)==(4096,4096,0)
            cli(base, "dataset-write-receipt-limit", root, "1024")
            for url in (u1, u2):
                assert monitor_usage(url, tokens["receipt_monitor"]) == (4096, 1024, 0)
            assert (root/"HEAD").read_bytes().startswith(b"TBDSET05")
            assert read.write_receipt(ids[4095]) == final
            status, body = post_raw(u1, ids[4096], noop, tokens["write"])
            assert (status, body["code"]) == (507, "write_receipt_capacity")
            # Prove reset changes only admission, not unrelated graph updates.
            write.update("INSERT DATA { <urn:ordinary> <urn:p> <urn:o> }")
            assert usage(base, root) == (4096, 1024, 0)
        print("before vacuum",disk(root),flush=True)
        cli(base,"dataset-vacuum",root)
        print("after vacuum",disk(root),flush=True)
        cli(base,"dataset-verify",root)
        for count, archive in archives.items():
            magic = b"TBDBAK03" if count == 1024 else b"TBDBAK04"
            assert (archive/"BACKUP").read_bytes().startswith(magic)
            prior_check = subprocess.run([prior, "dataset-backup-verify", archive],
                                         capture_output=True, timeout=20)
            if count == 1024:
                assert prior_check.returncode == 0, prior_check.stderr
                cli(prior, "dataset-restore", archive, legacy)
                assert usage(prior, legacy) == (1024, 1024, 0)
            else:
                assert prior_check.returncode != 0, prior_check.stdout
                assert b"invalid dataset head" in prior_check.stderr, prior_check.stderr
            target = t/f"restored-{count}"
            cli(base, "dataset-backup-verify", archive)
            cli(base, "dataset-restore", archive, target)
            cli(base, "dataset-verify", target)
            restored = (target/"HEAD").read_bytes()
            assert restored.startswith(b"TBDSET04" if count == 1024 else b"TBDSET05")
            assert usage(base, target) == (count, 1024, 0)
            with serving(base, target, True, **protected) as url:
                c = Client(url, token=tokens["write"])
                assert monitor_usage(url, tokens["receipt_monitor"]) == (count, 1024, 0)
                assert c.write_receipt(ids[0]) == first
                earlier = c.write_receipt(ids[count-1])
                assert earlier is not None and earlier.inserted == 1
                if count == 4096:
                    assert earlier == final
                elif count == 1024:
                    assert c.write_receipt(ids[1024]) is None
                args = url, ids[count-1], updates[count-1]
                status, _ = post_raw(*args, token=tokens["write"])
                assert status == 204 and c.write_receipt(ids[count-1]) == earlier
                status, body = post_raw(url, ids[count-1], updates[count-1]+" ", tokens["write"])
                assert (status, body["code"]) == (409, "write_request_mismatch")
                status, body = post_raw(url, ids[4096],
                                        "INSERT DATA { <urn:failed> <urn:p> <urn:o> }", tokens["write"])
                assert (status, body["code"]) == (507, "write_receipt_capacity")
                assert c.write_receipt(ids[4096]) is None
            assert (target/"HEAD").read_bytes() == restored
            rows = cli(base, "dataset-export", target, "nquads").splitlines()
            expected = {i for i in updates if i < count}
            assert len(rows) == len(expected) and all(
                sum(f"<urn:number:{i}>".encode() in row for row in rows) == 1 for i in expected)
            print(f"{count}: {magic.decode()} restored; monitor/CLI limit=1024, remaining=0; replay/409/507 verified")
        # A restored compatible archive initially has inline receipts; expansion
        # must migrate those receipts before publishing the new policy.
        inline = t/"restored-1024"
        cli(base, "dataset-write-receipt-limit", inline, "4096")
        assert (inline/"HEAD").read_bytes().startswith(b"TBDSET06")
        assert usage(base, inline) == (1024, 4096, 3072)
        cli(base, "dataset-verify", inline)
        with serving(base, inline, True, **profile) as url:
            assert Client(url).write_receipt(ids[0]) == first
        target = t/"restored-4096"
        again = t/"rebacked-up"
        cli(base, "dataset-backup", target, again)
        assert (again/"BACKUP").read_bytes().startswith(b"TBDBAK04")
        cli(base, "dataset-backup-verify", again)
        copy = t/"restored-again"
        cli(base, "dataset-restore", again, copy)
        assert usage(base, copy) == (4096, 1024, 0)
        with serving(base, copy, True, **profile) as url:
            assert Client(url).write_receipt(ids[4095]) == final
        print("PASS: large receipt backup and rebackup preserve all receipts under lower write quota", flush=True)

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help="candidate with persisted dataset quotas")
    parser.add_argument("baseline", type=Path, help="earlier paged receipt executable without TBDBAK04 support")
    args = parser.parse_args()
    main(args.candidate.resolve(), args.baseline.resolve())
