"""Run only the reviewed synthetic helper after the workflow source guard.
No timing measurements, performance statistics or product data.
"""
import pathlib,re,subprocess,sys
ROOT=pathlib.Path(sys.argv[1]).resolve()
assert len(sys.argv)==2 and ROOT.is_dir()
rows={}
for role in ("resident","eager","disk"):
    rows[role+"-direct"]=4
    for w in (1,2,4,8):
        rows[f"{role}-scan-{w}"]=4
        rows[f"{role}-chain-{w}"]=3
        rows[f"{role}-star-{w}"]=4
rows.update({"all-triples":8,"same-endpoint":0,"fixed-s":2,"missing-p":0,"bag":4,"distinct":3,
             "order-window":2,"limit-zero":0,"optional":4,"union":3,"values":2,
             "aggregate":1,"profile-rows":3,"construct":4,"describe":3,
             "cancel-prefix":1,"final-prefix":1,"reentrant-outer":4,"reentrant-inner":3,
             "reassigned-pinned":4,"dense-repeat-cycle":2})
for k in (2,7,8,16,32,33):
    rows[f"long-chain-{k}"]=35-k
    rows[f"long-star-{k}"]=34
passes={"ask","wrong-form-first","worker-zero-first","worker-65-first","stop-before-projection",
        "missing-p-invalid-projection","dataset-rejected","callback-throw-no-replay","cancel-after-first",
        "cancel-at-final","replacement-graph","COMPLETE-S0-NO-RCC-CORRECTNESS"}
assert len(rows)==72 and len(passes)==12

def checked(raw):
    assert len(raw)<=262144 and raw.endswith(b"\n")
    text=raw.decode("ascii","strict")
    seen_rows=set();seen_pass=set();plan=False
    for line in text.splitlines():
        fields=line.split(" ")
        assert all(fields),line
        kind=fields[0]
        if kind=="PASS":
            assert len(fields)==2 and fields[1] in passes and fields[1] not in seen_pass
            seen_pass.add(fields[1])
        elif kind=="PLAN":
            assert not plan and len(fields)==8
            assert all(re.fullmatch(r"0|[1-9][0-9]*",f) for f in fields[1:4]+fields[5:]) and re.fullmatch(r"-|0|[1-9][0-9]*",fields[4])
            assert fields[2]=="1" and fields[3]=="2" and fields[6]=="1" and fields[-1]=="3"
            plan=True
        elif kind=="ROWS":
            assert len(fields)>=3 and fields[1] in rows and fields[1] not in seen_rows
            name=fields[1];seen_rows.add(name)
            assert re.fullmatch(r"0|[1-9][0-9]*",fields[2]); count=int(fields[2])
            assert (count==rows[name] if rows[name] is not None else count>0)
            assert len(fields)==3+count
            for record in fields[3:]:
                parts=record.split(":")
                assert re.fullmatch(r"0|[1-9][0-9]*",parts[0])
                assert len(parts)==1+2*int(parts[0])
                for length,value in zip(parts[1::2],parts[2::2]):
                    assert re.fullmatch(r"0|[1-9][0-9]*",length)
                    assert re.fullmatch(r"[0-9a-f]*",value) and len(value)==2*int(length)
        else:raise AssertionError(line)
    assert seen_rows==set(rows) and seen_pass==passes and plan
    assert text.splitlines()[-1]=="PASS COMPLETE-S0-NO-RCC-CORRECTNESS"
    return raw

def run(role):
    binary=ROOT/(role+"-build")/"select_seam_focus"
    fixture=ROOT/(role+"-fixture")
    assert binary.is_file() and not binary.is_symlink() and not fixture.exists()
    result=subprocess.run([str(binary),str(fixture)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          cwd=ROOT,timeout=120,check=False)
    if result.returncode or result.stderr:
        sys.stderr.buffer.write(result.stderr)
        raise RuntimeError(f"{role} helper did not finish cleanly: {result.returncode}")
    value=checked(result.stdout)
    print("ROLE "+role,flush=True);sys.stdout.buffer.write(value);sys.stdout.flush()
    return value
old=run("old");seam=run("seam")
assert old==seam,"exact old versus S0 canonical receipts differ"
print("S0_FOCUSED_EXACT_OLD_SEAM_PASS 72 row groups 12 event receipts 1 plan; no RCC or timing")
