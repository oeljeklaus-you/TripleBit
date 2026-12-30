#!/usr/bin/env python3
"""Exact untimed compact WRI qualification; both modes enable original WRI."""
import argparse, collections, hashlib, json, pathlib, re, shlex
import xml.etree.ElementTree as ET
P=argparse.ArgumentParser()
P.add_argument("phase",choices=["configured","receipt"])
P.add_argument("--mode",choices=["original","compact"],required=True)
P.add_argument("--san",type=int,choices=[0,1],required=True)
P.add_argument("--compiler",required=True)
P.add_argument("--out",type=pathlib.Path,required=True)
P.add_argument("--expected-sha256",required=True)
A=P.parse_args()
def need(ok,why):
    if not ok:raise SystemExit("HOLD: "+why)
root=pathlib.Path.cwd().resolve()
raw=(root/"tests/wah_run_intersection_expected.json").read_bytes()
need(hashlib.sha256(raw).hexdigest()==A.expected_sha256,"exact expected fixture source")
E=json.loads(raw)
def read(n):return (A.out/n).read_text()
def flags(argv,scalar=False):
    expected={"-DTRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS=1"}
    expected.add("-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION=1")
    if A.mode=="compact":expected.add("-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION_COMPACT=1")
    if scalar:expected.add("-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1")
    actual=[x for x in argv if x.startswith(("-DTRIPLEBIT_","-UTRIPLEBIT_"))]
    need(len(actual)==len(set(actual)) and set(actual)==expected,"exact uniform feature flags")
    san=[x for x in argv if x.startswith("-fsanitize=")]
    need(bool(san)==bool(A.san) and all(x=="-fsanitize=address,undefined" for x in san),"exact sanitizer flags")
def compiler(argv):
    need(argv and argv[0]==A.compiler,"literal compiler driver")
    need(pathlib.Path(A.compiler).resolve()==pathlib.Path(read("compiler.resolved.txt").strip()),"resolved compiler identity")
    if A.san:need(pathlib.Path(A.compiler).name=="clang++","literal clang++")
commands=json.loads(read("compile_commands.json"))
need(len(commands)==63,"exact configured TU count")
rows=[];recipes={}
for row in commands:
    path=str(pathlib.Path(row["file"]).resolve().relative_to(root))
    out=row["output"];argv=shlex.split(row["command"])
    compiler(argv)
    scalar=out.startswith("CMakeFiles/triplebit_swar_decode_scalar_test.dir/")
    flags(argv,scalar)
    fault=out=="CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o"
    need((("-fPIC" in argv and not any(v.startswith("-std=") for v in argv)) if fault else "-std=c++20" in argv),"exact configured language mode")
    need(argv.count("-c")==1 and argv[argv.index("-c")+1]==row["file"],"exact TU compile input")
    need(argv.count("-o")==1 and argv[argv.index("-o")+1]==out,"exact TU output")
    need(out not in recipes,"unique configured output")
    recipes[out]=argv
    rows.append([path,out])
need(sorted(rows)==E["configured_compile"],"exact configured compile inventory")
need(sum(r[1].startswith("CMakeFiles/triplebit_core.dir/") for r in rows)==21,"exact core TU inventory")
need(sum(r[1].startswith("CMakeFiles/triplebit_swar_decode_scalar_test.dir/") for r in rows)==2,"exact scalar TU inventory")
registry=json.loads(read("ctest-inventory.json"))
need(sorted(t["name"] for t in registry["tests"])==E["configured_tests"],"exact 75 configured CTest names")
if A.phase=="configured":
    print("WRI_CONFIGURED_EXACT 63 21 2 75")
    raise SystemExit(0)
targets=("triplebit_wri_test","triplebit_checked_cursor_interior_test","triplebit_exact_pair_replay_test","triplebit_swar_decode_test")
linked={}
for t in targets:
    argv=shlex.split(read(t+".link.txt"));compiler(argv);flags(argv)
    need("-o" in argv and argv[argv.index("-o")+1]==t,"exact linked target")
    need(any(x.endswith("libtriplebit_core.a") for x in argv),"linked core archive")
    linked[t]=argv
for n in ("build","ctest"):need(read(n+"-pipestatus.txt").split()==["0","0"],"actual "+n+" return and tee status")
actual={};actual_links={}
for line in read("build.log").splitlines():
    if not line.startswith(A.compiler+" "):continue
    argv=shlex.split(line);compiler(argv)
    if "-c" in argv:
        need(argv.count("-o")==1,"actual unique object output")
        out=argv[argv.index("-o")+1];need(out not in actual,"duplicate actual TU compile")
        if "-MD" in argv:argv.remove("-MD")
        for dep in ("-MT","-MF"):
            if dep in argv:
                at=argv.index(dep);del argv[at:at+2]
        need(out in recipes and argv==recipes[out],"actual compile exact configured recipe")
        actual[out]=argv
    elif "-o" in argv:
        target=argv[argv.index("-o")+1]
        need(target in linked and target not in actual_links,"unexpected or duplicate linked target")
        need(argv==linked[target],"actual link exact pinned recipe")
        actual_links[target]=argv
expected_outputs={out for out in recipes if out.startswith("CMakeFiles/triplebit_core.dir/") or any(out.startswith("CMakeFiles/"+target+".dir/") for target in targets)}
need(len(expected_outputs)==25 and set(actual)==expected_outputs and set(actual_links)==set(targets),"actual exact 21 core + 4 focused TUs and four links")
tree=ET.fromstring(read("ctest.junit.xml"))
cases=tree.findall(".//testcase")
need(sorted(t.attrib.get("name","") for t in cases)==E["focused_tests"],"exact four actual JUnit tests")
need(all(not any(t.find(x) is not None for x in ("failure","error","skipped")) for t in cases),"all native tests passed")
log=read("last-test.log")
parts=re.split(r"(?m)^\d+/75 Testing: ([^\n]+)\n",log)
need(len(parts)==9 and sorted(parts[1::2])==E["focused_tests"],"exact four raw LastTest scopes")
scopes=dict(zip(parts[1::2],parts[2::2]))
for name,body in scopes.items():
    need(body.count("Test Passed.")==1 and body.count("<end of output>")==1,"actual raw native test pass "+name)
    need("ERROR: AddressSanitizer" not in body and "runtime error:" not in body,"no sanitizer failure "+name)
for name,marker in E["prior_markers"].items():need(scopes[name].splitlines().count(marker)==1,"exact unchanged native marker "+name)
body=scopes["wah_run_intersection_exact"]
rows=[]
for line in body.splitlines():
    if line.startswith("WRI_WORK "):
        t=line.split();need(len(t)==15,"exact raw WRI work fields")
        rows.append([t[1],*[int(v) for v in t[2:]]])
need(rows==E["receipts"]["on"],"exact 11 natural result/route/counter receipts")
cancel=[line.split()[1:] for line in body.splitlines() if line.startswith("WRI_CANCEL ")]
need(cancel==[["select",str(E["cancel"]["on"]),"0"],["ask",str(E["cancel"]["on"]),"0"]],"actual deterministic mid-cursor cancellation receipts")
matches=re.findall(r"(?m)^WRI_EXACT mode (ON|OFF) cursor_bytes (\d+)$",body)
need(len(matches)==1 and matches[0][0]=="ON" and int(matches[0][1])==(440 if A.mode=="compact" else 504),"actual cursor size evidence, no invented ABI proof")
life=[line.split()[1:] for line in body.splitlines() if line.startswith("WRI_LIFETIME ")]
expected_life=[["copy_ctor",1852],["copy_assign",1852],["move_ctor",1852],["move_assign",1852],["legacy_copy_assign",2720],["legacy_move_assign",2720],["reset_subject",2721],["reset_object",2722],["reset_fixed",1],["reset_predicate",5],["reset_all",25568],["reset_missing",0],["reset_declined",8],["reset_graph",8]]
need(life==[[name,str(count)] for name,count in expected_life],"exact native lifetime and route receipts")
layout=[line.split()[1:] for line in body.splitlines() if line.startswith("WRI_LAYOUT ")]
need(layout==[[A.mode,str(440 if A.mode=="compact" else 504),"8"]],"exact predeclared x86_64 Linux actual layout")
proof={"actual_compile_outputs":sorted(actual),"actual_links":actual_links,"actual_lifetime":life,"actual_layout":layout,"configured_tus":63,"core_tus":21,"scalar_tus":2,"configured_tests":75,"focused_tests":E["focused_tests"],"mode":A.mode,"sanitizer":bool(A.san),"actual_cursor_bytes":int(matches[0][1]),"actual_work":rows,"actual_cancel":cancel}
(A.out/"verified-receipts.json").write_text(json.dumps(proof,sort_keys=True,indent=2)+"\n")
print("WRI_COMPACT_RAW_EXACT 11 2 14 4",A.mode,A.san,matches[0][1])
