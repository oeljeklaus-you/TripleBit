"""Portable archive verification, count receipts and exact CRC-resigned corruption."""
import argparse
import json
from pathlib import Path
import struct
import sys
import tempfile

from static_verify import build, call, manifest, measured_verify, mutate_os, sign_record, table


def build_archive(binary, root, rows, mode):
    live = root.with_name(root.name + "-live")
    build(binary, live, rows, mode)
    call(binary, live, "dataset-update", "-", data=(
        "CREATE GRAPH <urn:other>; INSERT DATA { GRAPH <urn:other> { <urn:a> <urn:p> <urn:b> } }"))
    archive_id = json.loads(call(binary, live, "dataset-backup", root, "--with-archive-id").stdout)["archive_id"]
    return archive_id


def checks(binaries, root, archive_id, rows):
    whole = ["--expect-archive-id", archive_id, "--with-graph-counts", "--with-receipt-usage"]
    scoped = ["--graph", "DEFAULT", "--expect-archive-id", archive_id, "--with-triple-count"]
    other = ["--graph", "<urn:other>", "--expect-archive-id", archive_id, "--with-triple-count"]
    default = max(root.glob("graph-*.tb"), key=lambda p: p.stat().st_size)
    raw = default.read_bytes()
    original = manifest(root)
    original_whole = {"status":"verified", "archive_id":archive_id, "graphs":2,
                      "receipt_usage_after_restore":{"used":0,"limit":1024,"remaining":1024},
                      "graph_counts":[{"graph":None,"triples":rows+2},{"graph":"urn:other","triples":1}]}
    original_scoped = {"status":"verified","scope":"single_graph","archive_id":archive_id,
                       "graph":None,"triples":rows+2}
    original_other = {**original_scoped,"graph":"urn:other","triples":1}
    for binary in binaries:
        for args, expected in ((whole,original_whole),(scoped,original_scoped),(other,original_other)):
            assert json.loads(call(binary, root, "dataset-backup-verify", *args).stdout)==expected
    variants = []
    for t, field in ((0,4),(1,0),(2,1),(3,4),(4,2),(5,2)):
        start,n,stride = table(raw,t)
        assert n > 1
        damaged = bytearray(raw)
        at = start+field*8
        replacement = struct.unpack_from("<Q",raw,start+stride)[0] if t==1 else struct.unpack_from("<Q",raw,at)[0]^1
        struct.pack_into("<Q",damaged,at,replacement)
        sign_record(damaged,start,stride)
        variants.append((f"table{t}",damaged))
    variants.append(("SO/OS inequality", mutate_os(raw)))
    failures = 0
    for label, payload in variants:
        try:
            default.write_bytes(payload)
            for binary in binaries:
                for args in (whole,scoped):
                    r=call(binary,root,"dataset-backup-verify",*args,check=False)
                    assert r.returncode==1 and not r.stdout,(label,r)
                    if label=="SO/OS inequality":
                        assert "SO and OS contain different triples" in r.stderr,r.stderr
                    failures+=1
                # A damaged unrelated graph must not scuttle the selected scope.
                assert json.loads(call(binary,root,"dataset-backup-verify",*other).stdout)==original_other
        finally:
            default.write_bytes(raw)
    assert manifest(root)==original
    for binary in binaries:
        assert json.loads(call(binary,root,"dataset-backup-verify",*whole).stdout)==original_whole
    return failures


def run(candidate, baseline=None, scales=None, out=None):
    binaries=(candidate,) if baseline is None else (baseline,candidate)
    results={}
    with tempfile.TemporaryDirectory(prefix="tb-archive-static-verify-") as tmp:
        fixtures=(("dense",70000),("wide",70000)) if scales is None else scales
        for mode,rows in fixtures:
            label=f"{mode}-{rows}"
            root=Path(tmp)/label
            archive_id=build_archive(binaries[0],root,rows,mode)
            before=manifest(root)
            failures=0 if scales else checks(binaries,root,archive_id,rows)
            whole=["--expect-archive-id",archive_id,"--with-graph-counts","--with-receipt-usage"]
            scoped=["--graph","DEFAULT","--expect-archive-id",archive_id,"--with-triple-count"]
            expected_whole=json.loads(call(binaries[0],root,"dataset-backup-verify",*whole).stdout)
            expected_scoped=json.loads(call(binaries[0],root,"dataset-backup-verify",*scoped).stdout)
            assert expected_whole["graph_counts"]==[{"graph":None,"triples":rows+2},{"graph":"urn:other","triples":1}]
            assert expected_scoped["triples"]==rows+2
            row={"triples":rows+3,"archive_id":archive_id,"corruption_refusals":failures,"samples":{}}
            scope_sequence=("whole","scoped")
            for scope in scope_sequence:
                args,expected=(whole,expected_whole) if scope=="whole" else (scoped,expected_scoped)
                result={}
                sequence=("candidate",) if baseline is None else ("baseline","candidate","candidate","baseline")
                for name in sequence:
                    binary=candidate if name=="candidate" else baseline
                    trial=measured_verify(binary,root,"dataset-backup-verify",args)
                    assert trial["code"]==0 and trial["receipt"]==expected,trial
                    result.setdefault(name,[]).append(trial)
                if sys.platform.startswith("linux"):
                    for name,binary in (("candidate",candidate),("baseline",baseline)):
                        if binary is not None:
                            trial=measured_verify(binary,root,"dataset-backup-verify",args,128)
                            if name=="candidate":
                                assert trial["code"]==0 and trial["receipt"]==expected,trial
                            else:
                                assert trial["code"]!=0 or trial["receipt"]==expected,trial
                            result[name+"_128mib"]=trial
                row["samples"][scope]=result
            assert manifest(root)==before
            results[label]=row
            print(json.dumps({label:row}),flush=True)
    if out:
        out.write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate",type=Path)
    p.add_argument("--baseline",type=Path)
    p.add_argument("--scale",action="append",nargs=2,metavar=("MODE","ROWS"))
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    run(a.candidate.resolve(),a.baseline.resolve() if a.baseline else None,
        [(mode,int(n)) for mode,n in a.scale] if a.scale else None,a.output)
