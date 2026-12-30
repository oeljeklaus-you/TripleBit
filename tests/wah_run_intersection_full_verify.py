#!/usr/bin/env python3
"""WRI full nohook correctness evidence. No timing or performance claims."""
import argparse,hashlib,json,pathlib,re,shlex
import xml.etree.ElementTree as ET
P=argparse.ArgumentParser()
P.add_argument("phase",choices=["abi","links","receipt","stock"])
P.add_argument("--mode",choices=["off","on"],required=True)
P.add_argument("--max-stack",type=int,choices=[0,1],required=True)
P.add_argument("--san",type=int,choices=[0,1],required=True)
P.add_argument("--compiler",required=True)
P.add_argument("--out",type=pathlib.Path,required=True)
P.add_argument("--expected-sha256",required=True)
A=P.parse_args()
def need(ok,why):
    if not ok:raise SystemExit("HOLD: "+why)
root=pathlib.Path.cwd().resolve()
raw=(root/"tests/wah_run_intersection_expected.json").read_bytes()
need(hashlib.sha256(raw).hexdigest()==A.expected_sha256,"exact focused oracle retained")
E=json.loads(raw)
MAX=("TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY","TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA","TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION")
SAN=("wah_run_intersection_exact","engine","checked_cursor_interior","exact_pair_replay","eager_factorized_star","frozen_dictionary_generations","memory_session_generations","memory_generation_owner","swar_decode_default","swar_decode_scalar")
TARGETS=("triplebit_wri_test","triplebit_checked_cursor_interior_test","triplebit_exact_pair_replay_test","triplebit_swar_decode_test")
SAN_TARGETS=TARGETS+("triplebit_tests","triplebit_eager_factorized_star_test","triplebit_frozen_dictionary_test","triplebit_memory_session_test","triplebit_memory_generation_test","triplebit_swar_decode_scalar_test")
need(not A.san or (A.mode=="on" and A.max_stack),"scope of sanitizer")
def read(n):return (A.out/n).read_text()
def flags(argv,scalar=False):
    want=set()
    if A.mode=="on":want.add("-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION=1")
    if A.max_stack:want.update("-D"+n+"=1" for n in MAX)
    if scalar:want.add("-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1")
    got=[x for x in argv if x.startswith(("-DTRIPLEBIT_","-UTRIPLEBIT_"))]
    need(len(got)==len(set(got)) and set(got)==want,"exact nohook/optional stack flags")
    san=[x for x in argv if x.startswith("-fsanitize=")]
    need(bool(san)==bool(A.san) and all(x=="-fsanitize=address,undefined" for x in san),"exact sanitizer flags")
def driver(argv):
    need(argv and argv[0]==A.compiler,"literal compiler driver")
    need(pathlib.Path(A.compiler).resolve()==pathlib.Path(read("compiler.resolved.txt").strip()),"resolved compiler identity")
    if A.san:need(pathlib.Path(A.compiler).name=="clang++","literal clang++")
def statuses(n):
    need(read(n+"-pipestatus.txt").split()==["0","0"],"actual "+n+" status")
def configured():
    commands=json.loads(read("compile_commands.json"));need(len(commands)==63,"exact configured TU count")
    rows=[];recipes={}
    for item in commands:
        path=str(pathlib.Path(item["file"]).resolve().relative_to(root));out=item["output"]
        argv=shlex.split(item["command"]);driver(argv)
        flags(argv,out.startswith("CMakeFiles/triplebit_swar_decode_scalar_test.dir/"))
        fault=out=="CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o"
        need((("-fPIC" in argv and not any(v.startswith("-std=") for v in argv)) if fault else "-std=c++20" in argv),"exact configured language mode")
        need(argv.count("-c")==1 and argv[argv.index("-c")+1]==item["file"] and argv.count("-o")==1 and argv[argv.index("-o")+1]==out,"configured exact TU")
        rows.append([path,out]);recipes[out]=argv
    need(sorted(rows)==E["configured_compile"] and len(recipes)==63,"exact configured source/output inventory")
    need(sum(r[1].startswith("CMakeFiles/triplebit_core.dir/") for r in rows)==21,"exact core count")
    need(sum(r[1].startswith("CMakeFiles/triplebit_swar_decode_scalar_test.dir/") for r in rows)==2,"exact scalar count")
    return recipes
def links():
    statuses("build");recipes=configured();raw=read("build.log").splitlines()
    actual={};linked={};targets=SAN_TARGETS if A.san else TARGETS
    for line in raw:
        if not line.startswith(A.compiler+" "):continue
        argv=shlex.split(line);driver(argv)
        if "-c" in argv:
            out=argv[argv.index("-o")+1];need(out not in actual,"duplicate TU compile")
            if "-MD" in argv:argv.remove("-MD")
            for dep in ("-MT","-MF"):
                if dep in argv:
                    at=argv.index(dep);del argv[at:at+2]
            need(out in recipes and argv==recipes[out],"actual compile equals pinned recipe")
            actual[out]=argv
        elif "-o" in argv:
            target=argv[argv.index("-o")+1]
            if target in targets:
                need(target not in linked,"duplicate link")
                pin=shlex.split(read("link-"+target+".txt"));need(argv==pin,"actual link equals recipe")
                flags(argv);need(any(v.endswith("libtriplebit_core.a") for v in argv),"links core")
                linked[target]=argv
    need(sum(x.startswith("CMakeFiles/triplebit_core.dir/") for x in actual)==21 and set(linked)==set(targets),"real core and named link evidence")
    for t in targets:need(sum(x.startswith("CMakeFiles/"+t+".dir/") for x in actual)==(2 if t=="triplebit_swar_decode_scalar_test" else 1),"actual selected target compile count")
    (A.out/"actual-links.json").write_text(json.dumps({"actual_compile_outputs":sorted(actual),"actual_links":linked},sort_keys=True)+"\n")
    print("WRI_FULL_ACTUAL_LINKS",len(actual),len(linked))
def receipt():
    statuses("ctest");registry=json.loads(read("ctest-inventory.json"))
    reg=[t["name"] for t in registry["tests"]];need(sorted(reg)==E["configured_tests"],"exact 75 configured CTest names")
    selected=sorted(SAN if A.san else reg)
    cases=ET.fromstring(read("ctest.junit.xml")).findall(".//testcase")
    need(sorted(t.attrib.get("name","") for t in cases)==selected,"exact raw named JUnit")
    need(all(not any(t.find(x) is not None for x in ("failure","error","skipped")) for t in cases),"all actual native tests passed")
    log=read("last-test.log");parts=re.split(r"(?m)^(\d+)/75 Testing: ([^\n]+)\n",log)
    need(len(parts)==1+3*len(selected),"exact native raw scopes")
    scopes={}
    for i in range(1,len(parts),3):
        index,name,body=parts[i:i+3];need(name in selected and name not in scopes and int(index)==reg.index(name)+1,"raw registry index")
        need(body.count("Test Passed.")==1 and body.count("<end of output>")==1,"native pass "+name)
        scopes[name]=body
    need(sorted(scopes)==selected,"raw scope names")
    for name,marker in E["prior_markers"].items():need(scopes[name].splitlines().count(marker)==1,"exact unchanged marker "+name)
    body=scopes["wah_run_intersection_exact"]
    need("WRI_WORK " not in body and "WRI_CANCEL " not in body,"no diagnostic hook receipts in nohook")
    cursor=440 if A.mode=="off" else 504
    need(body.splitlines().count("WRI_EXACT mode "+A.mode.upper()+" cursor_bytes "+str(cursor))==1,"exact nohook fixture assertions and cursor size")
    (A.out/"result.json").write_text(json.dumps({"mode":A.mode,"max_stack":bool(A.max_stack),"san":bool(A.san),"registry":reg,"names":selected,"cursor_bytes":cursor,"nohook":True},sort_keys=True)+"\n")
    print("WRI_FULL_NATIVE_EXACT",len(selected),cursor)
def stock():
    need(A.san==1,"stock sanitizer scope");statuses("stock")
    lines=read("stock-sanitizer.log").splitlines()
    expected=['triplebit_frozen_dictionary_test','triplebit_receipt_page_test','triplebit_vacuum_prepare','triplebit_tests','triplebit_recovery_rounds','triplebit_contention --smoke --phases','triplebit_contention --smoke --admission','triplebit_embedded_admission','triplebit_personalized_rank_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_memory_generation_test']
    actual=[];compiles=[];linked=[]
    for line in lines:
        line=re.sub(r"^(?:(?:ASAN|UBSAN)_OPTIONS=\S+ )+","",line)
        if line.startswith("build-stock-sanitize/triplebit"):actual.append(line.removeprefix("build-stock-sanitize/"))
        elif line.startswith(A.compiler+" "):
            argv=shlex.split(line);driver(argv)
            if "-c" in argv:
                out=argv[argv.index("-o")+1]
                flags(argv,out.endswith(("/storage_scalar.o","/swar_decode_scalar.o")))
                need("-fno-omit-frame-pointer" in argv,"stock sanitizer frame")
                compiles.append(out)
            elif "-o" in argv:
                flags(argv);linked.append(argv[argv.index("-o")+1])
    need(actual==expected and len(compiles)==len(set(compiles))==36 and len(linked)==len(set(linked))==14,"exact stock native commands/compiles/links")
    (A.out/"stock-proof.json").write_text(json.dumps({"commands":actual,"compile_outputs":compiles,"link_outputs":linked},sort_keys=True)+"\n")
    print("WRI_STOCK_SANITIZER_EXACT 15 36 14")
if A.phase=="abi":configured();print("WRI_FULL_ABI_EXACT 63 21 2")
elif A.phase=="links":links()
elif A.phase=="receipt":receipt()
else:stock()
