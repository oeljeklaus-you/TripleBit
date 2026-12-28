"""Private, read-only doctor prototype; no server, mutation, or receipt/graph records."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time

MIB=1024**2
GIB=1024*MIB
SHA=re.compile(r"[0-9a-f]{64}\Z")
REV=re.compile(r"[0-9a-f]{40}\Z")
VERSION=re.compile(r"[0-9]+-[0-9]+\Z")
VERNUM=re.compile(r"[0-9]+(?:\.[0-9]+){1,3}\Z")
MAX_OUTPUT=64*1024

def exact_json(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("duplicate JSON key")
            d[k]=v
        return d
    x=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid constant")))
    if not isinstance(x,dict):raise ValueError("expected JSON object")
    return x

def digest(path,maximum):
    h=hashlib.sha256()
    with path.open("rb") as f:
        total=0
        while True:
            data=f.read(MIB)
            if not data:break
            total+=len(data)
            if total>maximum:raise ValueError("file exceeds bound")
            h.update(data)
    return h.hexdigest()

def file_state(p,kind):
    try:
        s=p.lstat()
        if stat.S_ISLNK(s.st_mode):return "symlink_refused"
        if not ((kind=="dir" and stat.S_ISDIR(s.st_mode)) or (kind=="file" and stat.S_ISREG(s.st_mode))):return "wrong_type"
        if not os.access(p,os.R_OK|(os.X_OK if kind=="dir" else 0)):return "permission_denied"
        return "ok"
    except FileNotFoundError:return "missing"
    except PermissionError:return "permission_denied"
    except (OSError,ValueError):return "unavailable"

def count(v):
    if type(v) is not int or not 0<=v<2**64:raise ValueError("invalid count")
    return v

def receipt_usage(v,version=None):
    if type(v) is not dict:raise ValueError("invalid receipt usage")
    if version is not None and v.get("version")!=version:raise ValueError("inconsistent catalog token")
    used,limit,remaining=map(count,(v["used"],v["limit"],v["remaining"]))
    # Validate internal consistency; native remains the authority.
    if limit not in (1024,4096) or remaining!=max(0,limit-used):raise ValueError("invalid capacity response")
    return dict(used=used,limit=limit,remaining=remaining)

def cold_usage(v,full=False):
    if type(v) is not dict:raise ValueError("invalid cold usage")
    used,limit,remaining=map(count,(v["segments_used"],v["segments_limit"],v["segments_remaining"]))
    if used>limit or remaining!=limit-used:raise ValueError("inconsistent segment headroom")
    out=dict(segments_used=used,segments_limit=limit,segments_remaining=remaining,verified=full)
    if full:
        out["archived_receipts"]=count(v["archived_receipts"])
        out["entries_per_segment_limit"]=count(v["entries_per_segment_limit"])
    elif v.get("verified") is not False:raise ValueError("metadata was not labelled unverified")
    return out

def numver(v):
    if not isinstance(v,str) or not VERNUM.fullmatch(v):raise ValueError("invalid version")
    return tuple((list(map(int,v.split(".")))+[0]*4)[:4])

def bounded_run(args,timeout=5):
    """Capture stdout/stderr to bounded memory, never emit either raw stream."""
    p=None;complete=False;sel=selectors.DefaultSelector();data=[bytearray(),bytearray()]
    try:
        # No shell, user environment, credentials, server, or file output.
        p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,
                           env={"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C"},start_new_session=True)
        for i,pipe in enumerate((p.stdout,p.stderr)):sel.register(pipe,selectors.EVENT_READ,i)
        end=time.monotonic()+timeout
        while sel.get_map():
            rem=end-time.monotonic()
            if rem<=0:raise TimeoutError
            for key,_ in sel.select(rem):
                chunk=os.read(key.fd,8192)
                if not chunk:sel.unregister(key.fileobj);continue
                buf=data[key.data]
                if len(buf)+len(chunk)>MAX_OUTPUT:raise OverflowError
                buf.extend(chunk)
        rc=p.wait(timeout=max(0.01,end-time.monotonic()))
        complete=True
        return ("ok",rc,bytes(data[0]),bytes(data[1]))
    except (TimeoutError,subprocess.TimeoutExpired):return ("timeout",None,b"",b"")
    except OverflowError:return ("output_limit",None,b"",b"")
    except PermissionError:return ("permission_denied",None,b"",b"")
    except (OSError,ValueError):return ("unavailable",None,b"",b"")
    finally:
        if p is not None:
            if not complete:
                # Only the independent process group created by this call.
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait()
            for pipe in (p.stdout,p.stderr):pipe.close()
        sel.close()

def probe_json(args,runner,timeout):
    state,rc,out,err=runner(args,timeout)
    if state!="ok":return state,None
    if rc==4:return "stale_catalog",None
    try:v=exact_json(out)
    except (ValueError,UnicodeError):return ("probe_failed" if rc else "malformed_response"),None
    if rc:
        # The CLI explicitly emits not_ready metadata on health errors.
        if v.get("status")=="not_ready" and v.get("check")=="metadata":
            return ("timeout" if v.get("reason")=="timeout" else "not_ready"),None
        return "probe_failed",None
    return "ok",v

class Report:
    def __init__(self):self.checks={}
    def put(self,name,status,reason=None,**data):
        assert name not in self.checks and status in ("pass","warn","unknown","fail")
        self.checks[name]=dict(status=status,**({"reason":reason} if reason else {}),**data)
    def result(self):
        states={x["status"] for x in self.checks.values()}
        overall="not_ready" if "fail" in states else "review_required" if states & {"warn","unknown"} else "preflight_checks_passed"
        return dict(schema="triplebit-doctor-preflight-v1",read_only=True,production_certification=False,overall=overall,checks=self.checks)

def host_support(manifest,host):
    target=manifest.get("target")
    if target=="linux-x86_64":
        if (host["os"],host["arch"]) not in (("Linux","x86_64"),("Linux","amd64")):return "fail","target_mismatch"
        try:
            wanted=manifest["libc"].split()
            actual=host["libc"].split()
            if wanted[0]!=actual[0] or wanted[0]!="glibc":return "unknown","libc_compatibility_unverified"
            if numver(actual[1])<numver(wanted[1]):return "warn","host_libc_older_than_build"
        except (KeyError,IndexError,ValueError,AttributeError):return "unknown","libc_compatibility_unverified"
        return "pass","target_and_glibc_metadata_match"
    if target=="macos-arm64":
        if (host["os"],host["arch"]) not in (("Darwin","arm64"),("Darwin","aarch64")):return "fail","target_mismatch"
        try:
            if numver(host["macos"])<numver(manifest["minimum_os"]):return "fail","macos_below_linker_minimum"
        except (KeyError,ValueError):return "unknown","macos_minimum_unverified"
        return "pass","target_and_macos_minimum_match"
    return "unknown","outside_declared_platform_profile"

def actual_host():
    try:libc=os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (OSError,ValueError):libc=""
    return dict(os=platform.system(),arch=platform.machine(),libc=libc,macos=platform.mac_ver()[0])

def dependency_report(host,cli,runner):
    # ldd is only permitted after the explicit binary and manifest digests match.
    if host["os"]=="Linux":
        tool=Path("/usr/bin/ldd")
        if not tool.is_file():return "unknown","ldd_unavailable"
        state,rc,out,err=runner([str(tool),str(cli)],5)
        if state!="ok":return "unknown",state
        if b"not found" in (out+err).lower():return "fail","linked_dependency_unresolved"
        if rc: return "unknown","dependency_probe_failed"
        return "pass","ldd_reports_resolved_not_full_dependency_or_abi_certification"
    if host["os"]=="Darwin":
        tool=Path("/usr/bin/otool")
        if not tool.is_file():return "unknown","otool_unavailable"
        state,rc,_,_=runner([str(tool),"-L",str(cli)],5)
        # A load-command declaration is not evidence all dyld dependencies resolve.
        return ("unknown","mach_o_dependencies_declared_not_runtime_checked") if state=="ok" and rc==0 else ("unknown","dependency_probe_failed")
    return "unknown","dependency_probe_unsupported"

def space(r,name,p,floor):
    # /tmp can be a platform-managed symlink (macOS); stat only the resolved directory.
    try:p=p.resolve(strict=True)
    except (OSError,RuntimeError,ValueError):r.put(name,"unknown","space_path_unavailable",threshold_bytes=floor);return
    st=file_state(p,"dir")
    if st!="ok":r.put(name,"unknown",st,threshold_bytes=floor);return
    try:
        v=os.statvfs(p);available=v.f_bavail*v.f_frsize
        r.put(name,"pass" if available>=floor else "warn","available_space_meets_threshold" if available>=floor else "available_space_below_threshold",available_bytes=available,threshold_bytes=floor)
    except (OSError,ValueError):r.put(name,"unknown","space_probe_unavailable",threshold_bytes=floor)

def evaluate(a,runner=bounded_run,host=None):
    r=Report();host=host or actual_host()
    # No raw absolute path, manifest command output, credentials, graph names, receipt IDs,
    # version tokens, archive IDs or arbitrary stderr in public JSON.
    install=Path(a.install).absolute();m=install/"manifest.json";cli=install/"bin/triplebit"
    space(r,"workspace_space",Path(a.workspace).absolute(),a.workspace_mib*MIB)
    space(r,"tmp_space",Path(a.tmp).absolute(),a.tmp_mib*MIB)
    paths=[file_state(install,"dir"),file_state(install/"bin","dir"),file_state(m,"file"),file_state(cli,"file")]
    if any(x!="ok" for x in paths):
        r.put("package_identity","fail","package_path_"+next(x for x in paths if x!="ok"));return r.result()
    try:
        if digest(m,MAX_OUTPUT)!=a.manifest_sha256 or digest(cli,128*MIB)!=a.binary_sha256:
            r.put("package_identity","fail","expected_digest_mismatch");return r.result()
        raw=m.read_bytes()
        if len(raw)>MAX_OUTPUT or hashlib.sha256(raw).hexdigest()!=a.manifest_sha256:raise ValueError
        manifest=exact_json(raw)
        if not REV.fullmatch(manifest.get("source","")) or not isinstance(manifest.get("version"),str) or not VERNUM.fullmatch(manifest["version"]) or type(manifest.get("api_major")) is not int or manifest["api_major"]!=1:
            raise ValueError
    except (OSError,ValueError,TypeError,UnicodeError):
        r.put("package_identity","fail","manifest_or_binary_unreadable_or_malformed");return r.result()
    r.put("package_identity","pass","exact_explicit_hashes_verified",release_version=manifest["version"],source_commit=manifest["source"],binary_sha256=a.binary_sha256,manifest_sha256=a.manifest_sha256)
    state,reason=host_support(manifest,host);r.put("platform_profile",state,reason)
    if state!="pass":
        r.put("native_probes","unknown","platform_compatibility_not_established");return r.result()
    state,reason=dependency_report(host,cli,runner);r.put("native_dependencies",state,reason)
    if state=="fail" or not os.access(cli,os.X_OK):
        r.put("native_probes","fail","executable_or_dependencies_unavailable");return r.result()
    # Only exact preverified executable on a compatible target. No --version command exists.
    # Mac dependency declaration is not actual load verification; native invocation is
    # permitted only on explicit managed input, never on a production discovery scan.
    def invoke(cmd,args,deep=False):
        flags=["--timeout-ms",str(a.timeout_ms)]
        if deep and host["os"]!="Linux":return "full_verification_memory_bound_unavailable",None
        if deep:flags+=["--address-space-mib","512"]
        try:
            if file_state(cli,"file")!="ok" or digest(cli,128*MIB)!=a.binary_sha256:return "package_changed",None
        except (OSError,ValueError):return "package_changed",None
        return probe_json([str(cli),cmd,*map(str,args),*flags],runner,a.timeout_ms/1000+1)
    if not a.dataset:
        r.put("dataset_metadata","unknown","no_dataset_requested");return r.result()
    db=Path(a.dataset).absolute();d=file_state(db,"dir")
    if d!="ok":
        r.put("dataset_metadata","unknown" if d=="permission_denied" else "fail",d);return r.result()
    code,meta=invoke("dataset-health",[db,"--with-receipt-headroom"])
    if code!="ok":
        r.put("dataset_metadata","fail" if code=="not_ready" else "unknown",code);return r.result()
    try:
        pin=meta["version"]
        if meta["status"]!="ready" or meta["check"]!="metadata" or not isinstance(pin,str) or not VERSION.fullmatch(pin):raise ValueError
        usage=receipt_usage(meta["receipt_usage"],pin);cold=cold_usage(meta["cold_headroom"])
        graphs,named,wal=map(count,(meta["graphs"],meta["named_graphs"],meta["wal_segments"]))
        if named>graphs:raise ValueError
    except (KeyError,ValueError,TypeError):
        r.put("dataset_metadata","unknown","malformed_response");return r.result()
    r.put("dataset_metadata","pass","metadata_ready_not_payload_integrity",graphs=graphs,named_graphs=named,wal_segments=wal)
    r.put("active_receipt_headroom","warn" if usage["remaining"]<=a.receipt_warning else "pass","advisory_threshold_not_reservation",**usage,warning_threshold=a.receipt_warning)
    r.put("cold_segment_headroom","warn" if cold["segments_remaining"]<=a.cold_warning else "pass","metadata_only_not_archive_integrity",**cold,warning_threshold=a.cold_warning)
    if a.verify:
        code,v=invoke("dataset-verify",[db,"--expect-version",pin],True)
        if code=="ok" and v.get("status")=="verified" and v.get("scope")=="dataset" and v.get("version")==pin and v.get("graphs")==graphs:
            r.put("payload_verification","pass","verified_at_original_pin_not_current_lock")
        else:r.put("payload_verification","unknown","malformed_response" if code=="ok" else code)
        code,v=invoke("dataset-write-receipt-segment-status",[db,"--expect-version",pin],True)
        try:
            if code!="ok":raise ValueError
            full=cold_usage(v["cold_usage"],True)
            if receipt_usage(v["receipt_usage"],pin)!=usage or any(full[k]!=cold[k] for k in ("segments_used","segments_limit","segments_remaining")):raise ValueError
            r.put("receipt_integrity","pass","fully_verified_at_original_pin",**full)
        except (ValueError,KeyError,TypeError):r.put("receipt_integrity","unknown","malformed_response" if code=="ok" else code)
    else:
        r.put("payload_verification","unknown","not_requested")
        r.put("receipt_integrity","unknown","not_requested")
    if a.verify:
        state,late=invoke("dataset-health",[db,"--expect-version",pin,"--with-receipt-headroom"])
        if state=="ok" and late==meta:r.put("observation_consistency","pass","original_pin_rechecked_not_locked")
        else:r.put("observation_consistency","unknown","changed_or_unverified_snapshot" if state=="ok" else state)
    if a.backup_target:
        target=Path(a.backup_target).absolute();parent=target.parent
        d=file_state(parent,"dir")
        try:target.lstat();exists=True
        except FileNotFoundError:exists=False
        except (PermissionError,OSError):exists=None
        if d!="ok" or exists is None:
            r.put("backup_target","unknown","parent_or_target_unavailable")
        elif exists:
            r.put("backup_target","fail","target_must_be_absent")
        elif target.resolve().is_relative_to(db.resolve()) or db.resolve().is_relative_to(target.resolve()):
            r.put("backup_target","fail","target_must_be_separate_from_live_dataset")
        elif not os.access(parent,os.W_OK|os.X_OK):
            r.put("backup_target","warn","parent_not_writable_by_current_process")
        else:
            r.put("backup_target","pass","absent_target_writable_parent_not_reserved")
            if a.backup_mib:space(r,"backup_target_space",parent,a.backup_mib*MIB)
            else:r.put("backup_target_space","unknown","required_backup_size_not_supplied")
    else:r.put("backup_target","unknown","not_requested")
    if a.backup:
        backup=Path(a.backup).absolute();d=file_state(backup,"dir")
        if d!="ok":r.put("backup_archive","unknown","backup_"+d)
        elif not a.verify:r.put("backup_archive","unknown","full_verification_not_requested")
        else:
            args=[backup,"--with-receipt-usage","--restore-receipt-limit",str(a.restore_limit)]
            if a.archive_id:args+=["--expect-archive-id",a.archive_id]
            code,v=invoke("dataset-backup-verify",args,True)
            try:
                if code!="ok" or v["status"]!="verified" or not VERSION.fullmatch(v["archive_id"]) or (a.archive_id and v["archive_id"]!=a.archive_id):raise ValueError
                b=receipt_usage(v["receipt_usage_after_restore"])
                r.put("backup_archive","warn" if b["remaining"]<=a.receipt_warning else "pass","archive_verified_not_restore_or_source_cut_proof",restore_receipt_usage=b,graphs=count(v["graphs"]),original_archive_pin_supplied=bool(a.archive_id))
            except (ValueError,KeyError,TypeError):r.put("backup_archive","unknown","malformed_response" if code=="ok" else code)
    else:r.put("backup_archive","unknown","not_requested")
    return r.result()

def integer(lo,hi):
    def parse(s):
        v=int(s)
        if not lo<=v<=hi:raise argparse.ArgumentTypeError("outside bounded range")
        return v
    return parse
def valid(pattern):
    def check(s):
        if not pattern.fullmatch(s):raise argparse.ArgumentTypeError("invalid identifier")
        return s
    return check
def parser():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--install",required=True);p.add_argument("--binary-sha256",required=True,type=valid(SHA));p.add_argument("--manifest-sha256",required=True,type=valid(SHA))
    p.add_argument("--dataset");p.add_argument("--workspace",required=True);p.add_argument("--tmp",required=True)
    p.add_argument("--workspace-mib",type=integer(1,1048576),default=5120);p.add_argument("--tmp-mib",type=integer(1,1048576),default=2048)
    p.add_argument("--receipt-warning",type=integer(0,4096),default=320);p.add_argument("--cold-warning",type=integer(0,64),default=2)
    p.add_argument("--timeout-ms",type=integer(100,30000),default=5000);p.add_argument("--verify",action="store_true",help="explicit bounded full verification; may read entire payload")
    p.add_argument("--backup");p.add_argument("--backup-target");p.add_argument("--backup-mib",type=integer(1,1048576));p.add_argument("--archive-id",type=valid(VERSION));p.add_argument("--restore-limit",type=int,choices=(1024,4096),default=1024)
    return p
if __name__=="__main__":
    a=parser().parse_args();report=evaluate(a);print(json.dumps(report,indent=2,sort_keys=True))
    sys.exit({"preflight_checks_passed":0,"review_required":1,"not_ready":2}[report["overall"]])
