"""Exact ordinary source qualification for PFR, no native timing."""
import argparse, json, pathlib, platform, re, shlex, subprocess
P=pathlib.Path
NAMES={"Linux":["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_pfr_oracle"],"Darwin":["worker_deadline","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_pfr_oracle"]}
RECEIPTS={"off":[{"chunks":4,"decoded":180,"early":0,"found":0,"key_range":4,"orientation":"SO","unavailable":0},{"chunks":4,"decoded":103,"early":1,"found":0,"key_range":4,"orientation":"SO","unavailable":0},{"chunks":5,"decoded":210,"early":0,"found":1,"key_range":5,"orientation":"SO","unavailable":0},{"chunks":5,"decoded":137,"early":1,"found":1,"key_range":5,"orientation":"SO","unavailable":0},{"chunks":4,"decoded":180,"early":0,"found":0,"key_range":4,"orientation":"OS","unavailable":0},{"chunks":4,"decoded":103,"early":1,"found":0,"key_range":4,"orientation":"OS","unavailable":0},{"chunks":5,"decoded":210,"early":0,"found":1,"key_range":5,"orientation":"OS","unavailable":0},{"chunks":5,"decoded":137,"early":1,"found":1,"key_range":5,"orientation":"OS","unavailable":0}],"on":[{"chunks":0,"decoded":0,"early":0,"found":0,"key_range":4,"orientation":"SO","unavailable":0},{"chunks":4,"decoded":180,"early":0,"found":0,"key_range":4,"orientation":"SO","unavailable":1},{"chunks":1,"decoded":22,"early":1,"found":0,"key_range":4,"orientation":"SO","unavailable":0},{"chunks":4,"decoded":103,"early":1,"found":0,"key_range":4,"orientation":"SO","unavailable":1},{"chunks":1,"decoded":30,"early":0,"found":1,"key_range":5,"orientation":"SO","unavailable":0},{"chunks":5,"decoded":210,"early":0,"found":1,"key_range":5,"orientation":"SO","unavailable":1},{"chunks":1,"decoded":22,"early":1,"found":1,"key_range":5,"orientation":"SO","unavailable":0},{"chunks":5,"decoded":137,"early":1,"found":1,"key_range":5,"orientation":"SO","unavailable":1},{"chunks":0,"decoded":0,"early":0,"found":0,"key_range":4,"orientation":"OS","unavailable":0},{"chunks":4,"decoded":180,"early":0,"found":0,"key_range":4,"orientation":"OS","unavailable":1},{"chunks":1,"decoded":22,"early":1,"found":0,"key_range":4,"orientation":"OS","unavailable":0},{"chunks":4,"decoded":103,"early":1,"found":0,"key_range":4,"orientation":"OS","unavailable":1},{"chunks":1,"decoded":30,"early":0,"found":1,"key_range":5,"orientation":"OS","unavailable":0},{"chunks":5,"decoded":210,"early":0,"found":1,"key_range":5,"orientation":"OS","unavailable":1},{"chunks":1,"decoded":22,"early":1,"found":1,"key_range":5,"orientation":"OS","unavailable":0},{"chunks":5,"decoded":137,"early":1,"found":1,"key_range":5,"orientation":"OS","unavailable":1}]}
MACRO="-DTRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING=1"
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def expected(mode): return [MACRO] if mode=="on" else []
def compile_db(mode):
    root=P.cwd().resolve(); db=json.loads((root/"build/compile_commands.json").read_text())
    found=set()
    for e in db:
        path=P(e["file"]).resolve(strict=True).relative_to(root).as_posix()
        tokens=e.get("arguments") or shlex.split(e["command"])
        need([x for x in tokens if "TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING" in x]==expected(mode),"wrong uniform CXX feature macro: "+path)
        found.add(path)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","tests/private_pfr/oracle.cpp"}<=found,"missing changed source or test TU")
    paths=list(P("build/CMakeFiles").glob("*/CMakeCXXCompiler.cmake"))
    need(len(paths)==1,"actual compiler identity file")
    s=paths[0].read_text()
    def prop(key):
        a=re.findall(r'^set\('+key+r' "([^"]+)"\)$',s,re.M);need(len(a)==1,"compiler property "+key);return a[0]
    ident,version,compiler=[prop(k) for k in ("CMAKE_CXX_COMPILER_ID","CMAKE_CXX_COMPILER_VERSION","CMAKE_CXX_COMPILER")]
    if platform.system()=="Darwin":
        need(platform.machine()=="arm64" and ident=="AppleClang" and version=="21.0.0.21000101","exact prior-qualified arm64 Mac compiler")
        target=subprocess.check_output([compiler,"-dumpmachine"],text=True).strip()
        need(target.startswith("arm64-apple-darwin"),"actual compiler arm64 target")
    print("PFR_ORDINARY_MODE",mode,ident,version,platform.machine(),"uniform",len(db),"TUs PASS")
def inventory():
    expected_names=NAMES[platform.system()]
    j=json.loads(subprocess.check_output(["ctest","--test-dir","build","--show-only=json-v1"],text=True))
    tests=j["tests"];actual=[x["name"] for x in tests]
    need(len(actual)==len(set(actual))==len(expected_names) and set(actual)==set(expected_names),"exact CTest inventory mismatch: "+str(sorted(set(actual)^set(expected_names))))
    for t in tests:
        need(not any(p["value"] for p in t.get("properties",[]) if p["name"]=="DISABLED"),"disabled "+t["name"])
    print("PFR_ORDINARY_INVENTORY",len(actual),"PASS")
def oracle(mode,log):
    need(log.count("PFR_LAYOUT 72 8")==1 and log.count("PFR_ORACLE PASS 26 exact groups")==1,"exact actual PFR layout and oracle")
    raw=re.findall(r"(?m)^PFR_WORK (\S+) (\d+) (\d+) (\d+) (\d+) (\d+)$",log)
    want=[(r["orientation"],str(r["found"]),str(r["unavailable"]),str(r["key_range"]),str(r["chunks"]),str(r["decoded"])) for r in RECEIPTS[mode]]
    need(raw==want,"exact original native PFR orientation/fallback work receipts")
    print("PFR_ORDINARY_ORACLE",mode,"26 groups, ABI72/8 and",len(raw),"work receipts PASS")
def post(mode):
    expected_names=NAMES[platform.system()];nt=len(expected_names)
    log=P("build/Testing/Temporary/LastTest.log").read_text()
    parts=re.split(r"(?m)^\d+/"+str(nt)+r" Testing: (\S+)\s*$",log)
    need(len(parts)==2*nt+1 and len(set(parts[1::2]))==nt and set(parts[1::2])==set(expected_names),"wrong actual CTest names")
    need(all(len(re.findall(r"(?m)^Test Passed\.$",p))==1 for p in parts[2::2]),"missing actual pass")
    oracle(mode,parts[2+2*parts[1::2].index("private_pfr_oracle")])
    print("PFR_ORDINARY_ACTUAL",nt,"named PASS")
def make_plan(mode,path):
    rows=[]
    for line in P(path).read_text().splitlines():
        tokens=shlex.split(line)
        if "-c" not in tokens or not tokens or not tokens[0].endswith("clang++"):continue
        source=tokens[tokens.index("-c")+1]
        if not source.endswith(".cpp"):continue
        need([x for x in tokens if "TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING" in x]==expected(mode),"wrong Make macro: "+source)
        need("-fsanitize=address,undefined" in tokens and "-fno-omit-frame-pointer" in tokens,"wrong sanitizer flags")
        rows.append(source)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","tests/private_pfr/oracle.cpp"}<=set(rows),"missing Make source")
    print("PFR_MAKE_SANITIZER_MODE",mode,"uniform",len(rows),"TUs PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("off","on"));p.add_argument("action",choices=("pre","post","make-plan","make-oracle"));p.add_argument("path",nargs="?");a=p.parse_args()
    if a.action=="pre":compile_db(a.mode);inventory()
    elif a.action=="post":post(a.mode)
    elif a.action=="make-plan":make_plan(a.mode,a.path)
    else:oracle(a.mode,P(a.path).read_text())
