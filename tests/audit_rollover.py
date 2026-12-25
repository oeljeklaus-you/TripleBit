"""Bounded opt-in authorization-journal rollover and fail-closed native writes."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

from http_service import serving
from triplebit_http.auth import AuthPolicy, Credential
from triplebit_http.auth_audit import AuthorizationAudit, AuditUnavailable
from triplebit_http.audit_verify import verify_audit

CLOCK = 1234567890123000000


def record(audit):
    audit.record("write", "write", "allow", "authorized")


def refused(audit):
    try:
        record(audit)
    except AuditUnavailable:
        return
    raise AssertionError("broken audit accepted record")


def unchanged(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


def check(binary):
    with tempfile.TemporaryDirectory(prefix="tb-audit-rollover-") as temp, patch(
            "triplebit_http.auth_audit.time.time_ns", return_value=CLOCK):
        work=Path(temp)
        sample=work/"sample"
        with AuthorizationAudit(sample) as audit:
            record(audit)
        line=sample.read_bytes(); cap=len(line)

        # Existing default cap, journal mode and metrics are exactly unchanged.
        default=work/"default"
        with AuthorizationAudit(default,max_bytes=cap) as audit:
            record(audit);refused(audit);refused(audit)
            assert audit.capacity_status()=={"records":1,"bytes":cap,"limit":cap}
        assert stat.S_IMODE(default.stat().st_mode)==0o600 and default.read_bytes()==line
        assert not (work/"default.000002").exists()

        for segments,limit in ((True,cap),(1,cap),(65,cap),(2,None),(2,2**63-1),(2.0,cap)):
            invalid=work/"invalid"
            try:
                AuthorizationAudit(invalid,max_bytes=limit,max_segments=segments)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid rollover config accepted")
            assert not invalid.exists()

        path=work/"exact"
        with AuthorizationAudit(path,max_bytes=cap,max_segments=3) as audit:
            for expected in range(1,4):
                record(audit)
                try:
                    audit.record("invalid", "write", "allow", "authorized")
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid record accepted")
                names=[path,*[work/f"exact.{i:06d}" for i in range(2,expected+1)]]
                assert all(p.read_bytes()==line for p in names)
                assert all(stat.S_IMODE(p.stat().st_mode)==0o400 for p in names[:-1])
                assert stat.S_IMODE(names[-1].stat().st_mode)==0o600
                assert audit.capacity_status()=={"records":expected,"bytes":cap*expected,
                    "limit":3*cap,"segments":expected,"segment_limit":3,
                    "segment_bytes":cap,"segment_byte_limit":cap,"remaining":(3-expected)*cap}
                assert not (work/f"exact.{expected+1:06d}").exists()
            refused(audit);refused(audit)
        assert all(verify_audit(p,cap)["records"]==1 for p in names)
        try:
            AuthorizationAudit(path,max_bytes=cap,max_segments=3)
        except ValueError:
            pass
        else:
            raise AssertionError("restart reused existing audit base")

        # V2 principal survives ordinary independent verifier validation;
        # unused space in a sealed segment never counts as usable again.
        sample2=work/"sample-v2"
        with AuthorizationAudit(sample2,version=2) as audit:
            audit.record("write","write","allow","authorized",principal_id="test-principal")
        cap2=sample2.stat().st_size
        path2=work/"v2"
        with AuthorizationAudit(path2,version=2,max_bytes=cap2+3,max_segments=2) as audit:
            for _ in range(2):
                audit.record("write","write","allow","authorized",principal_id="test-principal")
            assert audit.capacity_status()["remaining"]==3
            assert audit.capacity_status()["limit"]-audit.capacity_status()["bytes"]==6
            try:
                audit.record("write","write","allow","authorized",principal_id="test-principal")
            except AuditUnavailable:
                pass
            else:
                raise AssertionError("exhausted v2 rollover accepted")
        for p in [path2,work/"v2.000002"]:
            assert verify_audit(p,cap2+3)["version"]==2

        # Maximum supported bounded history: 64 tracked names, no 65th.
        maximum=work/"maximum"
        with AuthorizationAudit(maximum,max_bytes=cap,max_segments=64) as audit:
            for _ in range(64): record(audit)
            assert len(audit._sealed)==63 and audit.capacity_status()["segments"]==64
            refused(audit)
            assert not (work/"maximum.000065").exists()

        # Simultaneous requests serialize into valid independently verifiable files.
        concurrent=work/"concurrent"
        with AuthorizationAudit(concurrent,max_bytes=4*cap,max_segments=4) as audit:
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda _:record(audit),range(16)))
            refused(audit)
            assert audit.capacity_status()["records"]==16
        for p in [concurrent,*[work/f"concurrent.{i:06d}" for i in range(2,5)]]:
            assert verify_audit(p,4*cap)["records"]==4
            assert [json.loads(row)["sequence"] for row in p.read_text().splitlines()]==[1,2,3,4]

        oversized=work/"oversized"
        with AuthorizationAudit(oversized,max_bytes=cap-1,max_segments=2) as audit:
            refused(audit);refused(audit)
            assert oversized.read_bytes()==b"" and not (work/"oversized.000002").exists()

        # Existing names are never removed or altered, including symlinks.
        for kind in ("regular","symlink","hardlink"):
            old=work/f"collision-{kind}";target=work/(old.name+".000002")
            sentinel=work/f"sentinel-{kind}"; sentinel.write_bytes(b"keep")
            sentinel.chmod(0o600)
            if kind=="regular": target.write_bytes(b"preexisting")
            elif kind=="symlink": target.symlink_to(sentinel)
            else: os.link(sentinel,target)
            before=target.lstat(); data=target.read_bytes()
            with AuthorizationAudit(old,max_bytes=cap,max_segments=2) as audit:
                record(audit);refused(audit);refused(audit)
                assert audit.capacity_status()["records"]==1
            assert old.read_bytes()==line and target.read_bytes()==data
            assert target.lstat().st_ino==before.st_ino and sentinel.read_bytes()==b"keep"

        # Faults at each durable rollover boundary are sticky, not retries.
        real_sync=os.fsync
        real_write=os.write
        for phase in ("seal","new-file","directory","short-write","record-sync"):
            old=work/f"fault-{phase}"; target=work/(old.name+".000002")
            with AuthorizationAudit(old,max_bytes=cap,max_segments=2) as audit:
                record(audit); old_fd=audit._fd; directory_fd=audit._directory
                count=0
                def fsync(fd):
                    nonlocal count
                    count+=1
                    if ((phase=="seal" and fd==old_fd)
                            or (phase=="new-file" and fd not in (old_fd,directory_fd))
                            or (phase=="directory" and fd==directory_fd)
                            or (phase=="record-sync" and count==4)):
                        raise OSError("synthetic sync failure")
                    return real_sync(fd)
                def short(fd,data):
                    return real_write(fd,data[:-1]) if phase=="short-write" else real_write(fd,data)
                with patch("triplebit_http.auth_audit.os.fsync",side_effect=fsync), patch(
                        "triplebit_http.auth_audit.os.write",side_effect=short):
                    refused(audit)
                assert old.read_bytes()==line and audit.capacity_status()["records"]==1
                # A newly-created failed file is retained for diagnosis.
                existed=target.exists(); raw=target.read_bytes() if existed else b""
                refused(audit)
                assert target.exists()==existed and (not existed or target.read_bytes()==raw)
                if phase in ("new-file","directory"): assert existed and not raw
                if phase=="short-write": assert existed and raw==line[:-1]
                if phase=="record-sync": assert existed and raw==line
                if phase=="seal": assert not existed

        for tamper in ("active-same-size","sealed-same-size","sealed-replaced","sealed-hardlink","directory"):
            folder=work/tamper; folder.mkdir(mode=0o700)
            old=folder/"journal"; target=folder/"journal.000002"
            with AuthorizationAudit(old,max_bytes=cap,max_segments=3) as audit:
                record(audit)
                if tamper.startswith("sealed"):
                    record(audit)
                if tamper=="active-same-size":
                    old.write_bytes(line.replace(b'"write"',b'"read!"',1))
                elif tamper=="sealed-same-size":
                    old.chmod(0o600);old.write_bytes(line.replace(b'"write"',b'"read!"',1));old.chmod(0o400)
                elif tamper=="sealed-replaced":
                    old.rename(folder/"old-evidence");old.write_bytes(line);old.chmod(0o400)
                elif tamper=="sealed-hardlink":
                    os.link(old,folder/"alias")
                else:
                    folder.rename(work/"moved");folder.mkdir(mode=0o700)
                refused(audit);refused(audit)
                assert not (folder/"journal.000003").exists()
                if tamper.startswith("sealed"): assert target.read_bytes()==line
        print("Audit rollover: exact cap, per-file verifier, concurrency, collisions, sync/short-write and tamper refusal")

        db=work/"database"; binary=Path(binary).resolve()
        subprocess.run([binary,"dataset-create",db],check=True,timeout=20)
        tokens={role:secrets.token_urlsafe(32) for role in ("write","operator","read")}
        policy=AuthPolicy(1,tuple((hashlib.sha256(token.encode()).digest(),Credential(role))
                                 for role,token in tokens.items()))

        def call(url, role, method, target, body=None, rid=None):
            conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=10)
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            if body is not None: headers["Content-Type"]="application/sparql-update"
            if rid is not None: headers["X-TripleBit-Write-ID"]=rid
            try:
                conn.request(method,target,body=body,headers=headers)
                response=conn.getresponse()
                return response.status,response.getheader("Cache-Control"),response.read()
            finally:
                conn.close()

        profile=dict(dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True,
                     auth_policy=policy,timeout_ms=5000)
        data=b"INSERT DATA { <urn:sample> <urn:p> <urn:once> }"
        cfg=work/"cli-config"
        cfg.touch(mode=0o600)
        cfg.write_text(json.dumps({"version":1,"tokens":[{"role":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
                                                        for role,token in tokens.items()]}))
        invalid_path=work/"cli-invalid"
        command=[sys.executable,"-m","triplebit_http.server",db,"--binary",binary,"--dataset","--port","0",
                 "--auth-config",cfg,"--auth-audit-log",invalid_path]
        for flags in (["--auth-audit-max-segments","2"],["--auth-audit-max-segments","1","--auth-audit-max-bytes","100"],
                      ["--auth-audit-max-segments","65","--auth-audit-max-bytes","100"],
                      ["--auth-audit-max-segments","2","--auth-audit-max-bytes",str(2**63-1)]):
            proc=subprocess.run([*command,*flags],capture_output=True,timeout=10)
            assert proc.returncode==2 and b"--auth-audit-max-segments" in proc.stderr and not invalid_path.exists()
        # Actual launcher, not just Endpoint constructor; valid opt-in rotates
        # on the second same-sized denied write and leaves data unchanged.
        import select
        denied_sample=work/"deny-size"
        with AuthorizationAudit(denied_sample) as probe:
            probe.record("write","read","deny","write_required")
        denied_cap=denied_sample.stat().st_size
        launcher=subprocess.Popen([*command,"--allow-update","--auth-audit-max-segments","2",
                                   "--auth-audit-max-bytes",str(denied_cap)],
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready,_,_=select.select([launcher.stdout],[],[],10)
            assert ready,"launcher did not begin"
            url=launcher.stdout.readline().strip();assert url.startswith("http://127.0.0.1:")
            before=unchanged(db)
            for _ in range(2):
                status,_,raw=call(url,"read","POST","/v1/sparql",data)
                assert (status,json.loads(raw)["code"])==(403,"forbidden")
            status,_,raw=call(url,"read","POST","/v1/sparql",data)
            assert (status,json.loads(raw)["code"])==(503,"audit_unavailable")
            assert unchanged(db)==before
        finally:
            if launcher.poll() is None: launcher.terminate()
            launcher.communicate(timeout=10)
        assert verify_audit(invalid_path,denied_cap)["records"]==1
        assert verify_audit(work/"cli-invalid.000002",denied_cap)["records"]==1
        path=work/"live"
        # Separate cap large enough for operator metrics and one write.
        operator_sample=work/"operator"
        with AuthorizationAudit(operator_sample) as probe:
            probe.record("operator","operator","allow","authorized")
        operator_line=operator_sample.stat().st_size
        seg_cap=max(cap,operator_line)
        with AuthorizationAudit(path,max_bytes=seg_cap,max_segments=3) as audit,serving(
                binary,db,True,**profile,auth_audit=audit) as url:
            status,cache,raw=call(url,"write","POST","/v1/sparql",data,"1"*32)
            assert status==204,(status,raw)
            first=unchanged(db)
            # Metrics authorization causes rotation and reports exact totals.
            status,cache,raw=call(url,"operator","GET","/v1/metrics")
            assert (status,cache)==(200,"no-store"),(status,raw)
            prefix="triplebit_authorization_audit_"
            metrics={k.removeprefix(prefix):int(v) for l in raw.decode().splitlines()
                     if l.startswith(prefix) for k,v in [l.split()]}
            assert metrics["records_total"]==2 and metrics["segments"]==2
            assert metrics["recorded_bytes"]==cap+operator_line
            assert metrics["limit_bytes"]==3*seg_cap
            assert metrics["segment_bytes"]==operator_line
            assert metrics["remaining_bytes"]==2*seg_cap-operator_line
            assert str(work).encode() not in raw and all(v.encode() not in raw for v in tokens.values())
            status,_,raw=call(url,"operator","GET","/v1/metrics")
            assert status==200
            # Budget exhausted. A fresh recorded write must fail before any
            # receipt or dataset mutation, and no later action may recover.
            second=unchanged(db);assert first==second
            for role in ("write","read"):
                status,cache,raw=call(url,role,"POST","/v1/sparql",data,"2"*32)
                assert (status,cache,json.loads(raw)["code"])==(503,"no-store","audit_unavailable")
                assert unchanged(db)==second
            assert call(url,None,"GET","/v1/live")[0]==200
            assert unchanged(db)==second
        for p in [path,work/"live.000002",work/"live.000003"]:
            assert verify_audit(p,seg_cap)["records"]==1
        print("Audit rollover HTTP: exact cumulative metrics, recorded-write refusal and unchanged receipts/data")


if __name__=="__main__":
    check(sys.argv[1])
