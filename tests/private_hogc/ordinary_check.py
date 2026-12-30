"""Exact ordinary no-hook HOGC source qualification; no native timing."""
import argparse, hashlib, json, os, pathlib, platform, re, shlex, subprocess
P=pathlib.Path
NAMES={"Darwin":["worker_deadline","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_hogc_oracle"],"Linux":["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_hogc_oracle"]}
FIXTURES=[('single8k', 8192, 1), ('single64k', 65536, 1), ('aligned32', 32768, 32), ('mixed2', 14340, 3), ('mixed3', 11267, 4), ('late-mixed', 33795, 33), ('group-cap', 8262, 71), ('sparse', 8192, 8192), ('tiny', 1024, 1), ('density', 7169, 1), ('huge', 65537, 1), ('partial-tail', 8193, 2), ('lex-budget', 8193, 2)]
SOURCE={"src/query/algebra.cpp":"17fc515abce4b5f178d692a08b75638d2b9f3b13","src/storage/graph.hpp":"8f8adb9c0dd2b65b01c2c8c95e99d5dd270369fa","src/storage/storage.cpp":"c20701d1150f66d969a520f6983189f5bbfe1f34","tests/private_hogc/oracle.cpp":"72585e4ccb703e8ecc49c05e0d2767609ac5da82"}
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
FILES=set(SOURCE)|{"CMakeLists.txt","Makefile",".github/workflows/ci.yml","tests/private_hogc/ordinary_check.py"}
MACRO="-DTRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT=1"
MAX=["-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1","-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1","-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1"]
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def expected(mode):
    return sorted(([MACRO] if mode in ("on","max_on") else [])+(MAX if mode.startswith("max") else []))
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def git(*args):return subprocess.check_output(["git",*args])
def source_check():
    head=git("rev-parse","HEAD").decode().strip()
    need(os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","first validation push only")
    need(git("rev-list","--parents","-n1",head).decode().split()==[head,BASE],"exact sole qualification parent")
    need(set(git("diff","--name-only","-z",BASE,head).decode().split("\0"))-{""}==FILES,"exact qualification paths")
    need(all(blob(P(n).read_bytes())==h for n,h in SOURCE.items()),"exact actual product/test source")
    print("HOGC_ORDINARY_SOURCE",head,"PASS")
# Stock static CMake builds intentionally compile three sources for two
# distinct targets. Each required pair must retain its exact scalar policy.
STOCK_DUPLICATE_TARGETS={
    "src/storage/storage.cpp":{"triplebit_core", "triplebit_swar_decode_scalar_test"},
    "tests/swar_decode.cpp":{"triplebit_swar_decode_test", "triplebit_swar_decode_scalar_test"},
    "experiments/memory/memory_adjacency.cpp":{"memory_worker", "memory_probe"},
}
def compile_inventory(root,db,mode):
    found={}; outputs=set()
    build=(root/"build").resolve()
    for e in db:
        directory=P(e["directory"]).resolve(strict=True)
        path=(directory/P(e["file"])).resolve(strict=True).relative_to(root).as_posix()
        tokens=e.get("arguments") or shlex.split(e["command"])
        need(sorted(x for x in tokens if "TRIPLEBIT_PRIVATE_" in x)==expected(mode),"wrong uniform nohook CXX flags: "+path)
        need(tokens.count("-o")==1 and tokens.count("-c")==1,"exact compile object/source arguments: "+path)
        source=(directory/P(tokens[tokens.index("-c")+1])).resolve(strict=True)
        need(source==(root/path).resolve(strict=True),"exact compile source: "+path)
        target_output=(directory/P(tokens[tokens.index("-o")+1])).resolve().relative_to(build).as_posix()
        match=re.fullmatch(r"CMakeFiles/([^/]+)\.dir/"+re.escape(path)+r"\.o",target_output)
        need(match is not None,"exact CMake target object: "+path)
        if e.get("output") is not None:
            need((directory/P(e["output"])).resolve()==build/target_output,"compile database output mismatch: "+path)
        need(target_output not in outputs,"duplicate compile output: "+target_output);outputs.add(target_output)
        target=match.group(1)
        scalar=target=="triplebit_swar_decode_scalar_test"
        need([x for x in tokens if "TRIPLEBIT_FORCE_SCALAR_ID_DECODE" in x]==(["-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1"] if scalar else []),"wrong scalar policy: "+target_output)
        need(not scalar or path in ("src/storage/storage.cpp","tests/swar_decode.cpp"),"unexpected scalar TU: "+path)
        seen=found.setdefault(path,set())
        need(target not in seen,"duplicate source/target: "+target_output);seen.add(target)
        if path not in STOCK_DUPLICATE_TARGETS:
            need(len(seen)==1,"unexpected duplicate source: "+path)
    for path,targets in STOCK_DUPLICATE_TARGETS.items():
        need(found.get(path)==targets,"exact stock source/target multiplicity: "+path)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/query/algebra.cpp","src/query/execution.cpp","tests/private_hogc/oracle.cpp"}<=set(found),"missing changed source/test TU")
    print("HOGC_ORDINARY_TARGET_OBJECTS",len(outputs),"unique",len(found),"sources; 3 exact stock duplicate pairs PASS")
def compile_db(mode):
    root=P.cwd().resolve();db=json.loads((root/"build/compile_commands.json").read_text())
    compile_inventory(root,db,mode)
    paths=list(P("build/CMakeFiles").glob("*/CMakeCXXCompiler.cmake"));need(len(paths)==1,"actual compiler identity file")
    s=paths[0].read_text()
    def prop(key):
        a=re.findall(r'^set\('+key+r' "([^"]+)"\)$',s,re.M);need(len(a)==1,"compiler property "+key);return a[0]
    ident,version,compiler=[prop(k) for k in ("CMAKE_CXX_COMPILER_ID","CMAKE_CXX_COMPILER_VERSION","CMAKE_CXX_COMPILER")]
    if platform.system()=="Darwin":
        need(platform.machine()=="arm64" and ident=="AppleClang" and version=="21.0.0.21000101","exact prior-qualified AppleClang arm64")
        need(subprocess.check_output([compiler,"-dumpmachine"],text=True).strip().startswith("arm64-apple-darwin"),"actual arm64 target")
    print("HOGC_ORDINARY_MODE",mode,ident,version,platform.machine(),"uniform",len(db),"TUs PASS")
def inventory():
    names=NAMES[platform.system()]
    j=json.loads(subprocess.check_output(["ctest","--test-dir","build","--show-only=json-v1"],text=True))
    tests=j["tests"];actual=[x["name"] for x in tests]
    need(len(actual)==len(set(actual))==len(names) and set(actual)==set(names),"exact named CTest inventory")
    for x in tests:need(not any(p["value"] for p in x.get("properties",[]) if p["name"]=="DISABLED"),"disabled "+x["name"])
    print("HOGC_ORDINARY_INVENTORY",len(actual),"PASS")
def oracle(mode,log):
    tag="ON" if mode in ("on","max_on") else "OFF"
    expected_rows=[(label,o,str(rows),str(groups)) for o in ("SO","OS") for label,rows,groups in FIXTURES]
    raw=re.findall(r"(?m)^HOGC_CASE (\S+) (\S+) (\d+) (\d+)$",log)
    need(raw==expected_rows and log.count("HOGC_MODE "+tag)==1 and log.count("HOGC_ORACLE PASS 26 fixtures 26 controls")==1,"exact actual 26 lexical fixtures and 26 controls")
    need("HOGC_WORK " not in log and "HOGC_CANCEL PASS" not in log,"no diagnostic hooks in ordinary mode")
    print("HOGC_ORDINARY_ORACLE",mode,"26 fixtures 26 controls nohook PASS")
def post(mode):
    names=NAMES[platform.system()];nt=len(names)
    log=P("build/Testing/Temporary/LastTest.log").read_text()
    parts=re.split(r"(?m)^\d+/"+str(nt)+r" Testing: (\S+)\s*$",log)
    need(len(parts)==2*nt+1 and len(set(parts[1::2]))==nt and set(parts[1::2])==set(names),"wrong actual CTest names")
    need(all(len(re.findall(r"(?m)^Test Passed\.$",p))==1 for p in parts[2::2]),"missing actual pass")
    oracle(mode,parts[2+2*parts[1::2].index("private_hogc_oracle")])
    print("HOGC_ORDINARY_ACTUAL",nt,"named PASS")
def make_plan(mode,path):
    rows=[]
    for line in P(path).read_text().splitlines():
        tokens=shlex.split(line)
        if "-c" not in tokens or not tokens or not tokens[0].endswith("clang++"):continue
        source=tokens[tokens.index("-c")+1]
        if not source.endswith(".cpp"):continue
        need(sorted(x for x in tokens if "TRIPLEBIT_PRIVATE_" in x)==expected(mode),"wrong nohook Make flags: "+source)
        need("-fsanitize=address,undefined" in tokens and "-fno-omit-frame-pointer" in tokens,"wrong sanitizer flags")
        rows.append(source)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/query/algebra.cpp","src/query/execution.cpp","tests/private_hogc/oracle.cpp"}<=set(rows),"missing Make source")
    print("HOGC_MAKE_SANITIZER_MODE",mode,"uniform",len(rows),"TUs PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("off","on","max_off","max_on"));p.add_argument("action",choices=("pre","post","make-plan","make-oracle"));p.add_argument("path",nargs="?");a=p.parse_args()
    source_check()
    if a.action=="pre":compile_db(a.mode);inventory()
    elif a.action=="post":post(a.mode)
    elif a.action=="make-plan":make_plan(a.mode,a.path)
    else:oracle(a.mode,P(a.path).read_text())
