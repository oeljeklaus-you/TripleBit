#!/usr/bin/env python3
"""Compact WRI full nohook correctness evidence. No timing or performance claims."""
import argparse,hashlib,json,pathlib,re,shlex
import xml.etree.ElementTree as ET
P=argparse.ArgumentParser()
P.add_argument("phase",choices=["abi","links","receipt","stock"])
P.add_argument("--mode",choices=["original","compact"],required=True)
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
need(not A.san or (A.mode=="compact" and A.max_stack),"scope of sanitizer")
def read(n):return (A.out/n).read_text()
def flags(argv,scalar=False):
    want=set()
    want.add("-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION=1")
    if A.mode=="compact":want.add("-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION_COMPACT=1")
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
ACTUAL_INVENTORY={"release":[["CMakeFiles/lubm_scale.dir/tests/lubm_scale.cpp.o","CMakeFiles/memory_probe.dir/experiments/memory/memory_adjacency.cpp.o","CMakeFiles/memory_probe.dir/experiments/memory/probe.cpp.o","CMakeFiles/memory_worker.dir/experiments/memory/memory_adjacency.cpp.o","CMakeFiles/memory_worker.dir/experiments/memory/worker.cpp.o","CMakeFiles/triplebit.dir/src/cli/main.cpp.o","CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o","CMakeFiles/triplebit_contention.dir/tests/p2_managed_contention.cpp.o","CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o","CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o","CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o","CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o","CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o","CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o","CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o","CMakeFiles/triplebit_dataset_create_atomic_test.dir/tests/dataset_create_atomic.cpp.o","CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o","CMakeFiles/triplebit_embedded_admission.dir/tests/embedded_graph_write_admission.cpp.o","CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o","CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o","CMakeFiles/triplebit_late_enospc.dir/tests/managed_wal_overlap_fault.cpp.o","CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o","CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o","CMakeFiles/triplebit_overlay_estimates_test.dir/tests/overlay_estimates.cpp.o","CMakeFiles/triplebit_personalized_rank_test.dir/tests/personalized_rank.cpp.o","CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o","CMakeFiles/triplebit_receipt_archive_test.dir/tests/receipt_archive.cpp.o","CMakeFiles/triplebit_receipt_cold_vacuum_test.dir/tests/receipt_cold_vacuum.cpp.o","CMakeFiles/triplebit_receipt_page_test.dir/tests/receipt_page.cpp.o","CMakeFiles/triplebit_receipt_policy_test.dir/tests/receipt_policy.cpp.o","CMakeFiles/triplebit_receipt_rotation_test.dir/tests/receipt_rotation.cpp.o","CMakeFiles/triplebit_recorded_write_phases.dir/tests/p2_recorded_write_phases.cpp.o","CMakeFiles/triplebit_recovery_rounds.dir/tests/managed_recovery_rounds.cpp.o","CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o","CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o","CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o","CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o","CMakeFiles/triplebit_vacuum_prepare.dir/tests/vacuum_prepare.cpp.o","CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o","CMakeFiles/triplebit_wri_test.dir/tests/wah_run_intersection.cpp.o"],["libtriplebit_post_publish_fsync_fault.so","lubm_scale","memory_probe","memory_worker","triplebit","triplebit_checked_cursor_interior_test","triplebit_contention","triplebit_dataset_create_atomic_test","triplebit_eager_factorized_star_test","triplebit_embedded_admission","triplebit_exact_pair_replay_test","triplebit_frozen_dictionary_test","triplebit_late_enospc","triplebit_memory_generation_test","triplebit_memory_session_test","triplebit_overlay_estimates_test","triplebit_personalized_rank_test","triplebit_receipt_archive_test","triplebit_receipt_cold_vacuum_test","triplebit_receipt_page_test","triplebit_receipt_policy_test","triplebit_receipt_rotation_test","triplebit_recorded_write_phases","triplebit_recovery_rounds","triplebit_swar_decode_scalar_test","triplebit_swar_decode_test","triplebit_tests","triplebit_vacuum_prepare","triplebit_worker_deadline_test","triplebit_wri_test"]],"san":[["CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o","CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o","CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o","CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o","CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o","CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o","CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o","CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o","CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o","CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o","CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o","CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o","CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o","CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o","CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o","CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o","CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o","CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o","CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o","CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o","CMakeFiles/triplebit_wri_test.dir/tests/wah_run_intersection.cpp.o"],["triplebit_checked_cursor_interior_test","triplebit_eager_factorized_star_test","triplebit_exact_pair_replay_test","triplebit_frozen_dictionary_test","triplebit_memory_generation_test","triplebit_memory_session_test","triplebit_swar_decode_scalar_test","triplebit_swar_decode_test","triplebit_tests","triplebit_wri_test"]]}
def links():
    statuses("build");recipes=configured();raw=read("build.log").splitlines()
    expected_compile,expected_links=ACTUAL_INVENTORY["san" if A.san else "release"]
    actual={};linked={};all_link_pins={}
    for pin in sorted((A.out/"all-links").glob("*.txt")):
        for line in pin.read_text().splitlines():
            argv=shlex.split(line)
            if argv and argv[0]==A.compiler and "-o" in argv:
                t=argv[argv.index("-o")+1]
                need(t not in all_link_pins,"unique configured compiler link output")
                all_link_pins[t]=argv
    for line in raw:
        if not line.startswith(A.compiler+" "):continue
        argv=shlex.split(line);driver(argv)
        if "-c" in argv:
            out=argv[argv.index("-o")+1];need(out not in actual,"duplicate TU compile")
            need(argv.count("-MD")==argv.count("-MT")==argv.count("-MF")==1 and argv[argv.index("-MT")+1]==out and argv[argv.index("-MF")+1]==out+".d","exact actual dependency flags")
            argv.remove("-MD")
            for dep in ("-MT","-MF"):
                at=argv.index(dep);del argv[at:at+2]
            need(out in recipes and argv==recipes[out],"actual compile equals pinned recipe")
            actual[out]=argv
        elif "-o" in argv:
            target=argv[argv.index("-o")+1]
            need(target in expected_links and target not in linked,"unexpected or duplicate actual compiler link")
            need(target in all_link_pins and argv==all_link_pins[target],"actual link equals recipe")
            flags(argv);linked[target]=argv
        else:need(False,"unrecognized compiler invocation")
    need(sorted(actual)==expected_compile and sorted(linked)==expected_links,"exact prior actual complete compile/link inventory")
    core=[row["output"] for row in json.loads(read("compile_commands.json")) if row["output"].startswith("CMakeFiles/triplebit_core.dir/")]
    pin=[shlex.split(x) for x in (A.out/"all-links"/"triplebit_core.txt").read_text().splitlines()]
    need(len(core)==21 and len(pin)==2 and pin[0][1:]==["qc","libtriplebit_core.a"]+core and pin[1][1:]==["libtriplebit_core.a"],"exact archive recipe")
    for argv in pin:need(sum(shlex.split(x)==argv for x in raw if x.startswith(argv[0]+" "))==1,"actual archive and ranlib invocation")
    (A.out/"actual-links.json").write_text(json.dumps({"actual_compile_outputs":sorted(actual),"actual_links":linked,"archive_recipe":pin},sort_keys=True)+"\n")
    print("WRI_COMPACT_FULL_ACTUAL_LINKS",len(actual),len(linked),21)
def receipt():
    statuses("ctest");registry=json.loads(read("ctest-inventory.json"))
    reg=[t["name"] for t in registry["tests"]];need(sorted(reg)==E["configured_tests"],"exact 75 configured CTest names")
    selected=sorted(SAN if A.san else reg)
    suite=ET.fromstring(read("ctest.junit.xml"))
    need(suite.tag=="testsuite" and int(suite.attrib["tests"])==len(selected) and all(suite.attrib.get(k)=="0" for k in ("failures","disabled","skipped")),"actual complete JUnit aggregate")
    cases=suite.findall("testcase")
    need(len(cases)==len(selected) and sorted(t.attrib.get("name","") for t in cases)==selected,"exact raw named JUnit")
    need(all(t.attrib.get("status")=="run" and not any(t.find(x) is not None for x in ("failure","error","skipped")) for t in cases),"all actual native tests passed")
    log=read("last-test.log");headers=list(re.finditer(r"(?m)^(\d+)/75 Testing: ([^\n]+)\n\1/75 Test: \2\n",log))
    need(len(headers)==len(selected),"exact native raw scopes")
    scopes={};indices=[]
    for i,h in enumerate(headers):
        index,name=int(h[1]),h[2];need(name in selected and name not in scopes and index==reg.index(name)+1 and (not indices or index>indices[-1]),"raw registry index")
        indices.append(index)
        section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
        marker="Output:\n"+"-"*58+"\n";need(section.count(marker)==1,"complete native output boundary")
        body=section.split(marker,1)[1]
        end=re.compile(r"(?m)^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n"+"-"*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:')
        ends=list(end.finditer(body));need(len(ends)==1,"complete raw native pass boundary "+name)
        scopes[name]=body[:ends[0].start()].splitlines()
    need(sorted(scopes)==selected,"raw scope names")
    for name,marker in E["prior_markers"].items():need(scopes[name]==[marker],"exact unchanged marker "+name)
    body=scopes["wah_run_intersection_exact"]
    cursor=440 if A.mode=="compact" else 504
    life=[["copy_ctor",1852],["copy_assign",1852],["move_ctor",1852],["move_assign",1852],["legacy_copy_assign",2720],["legacy_move_assign",2720],["reset_subject",2721],["reset_object",2722],["reset_fixed",1],["reset_predicate",5],["reset_all",25568],["reset_missing",0],["reset_declined",8],["reset_graph",8]]
    exact=["WRI_LIFETIME "+name+" "+str(count) for name,count in life]+["WRI_LAYOUT "+A.mode+" "+str(cursor)+" 8","WRI_EXACT mode ON cursor_bytes "+str(cursor)]
    need(body==exact,"exact nohook lifetime, result assertions and layout; no diagnostic work receipts")
    (A.out/"result.json").write_text(json.dumps({"mode":A.mode,"max_stack":bool(A.max_stack),"san":bool(A.san),"registry":reg,"names":selected,"cursor_bytes":cursor,"cursor_alignment":8,"actual_lifetime":life,"LastTest_indices":indices,"nohook":True},sort_keys=True)+"\n")
    print("WRI_COMPACT_FULL_NATIVE_EXACT",len(selected),cursor,8,14)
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
