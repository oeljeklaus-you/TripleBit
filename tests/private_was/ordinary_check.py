"""Exact ordinary source qualification for WAS, no native timing."""
import argparse, json, pathlib, platform, re, shlex, subprocess
P=pathlib.Path
NAMES={"Linux":["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_was_oracle"],"Darwin":["worker_deadline","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test","private_was_oracle"]}
MACRO="-DTRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP=1"
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def expected(mode): return [MACRO] if mode=="on" else []
def source():
    pins={"src/storage/graph.hpp":"7236c29becfe43c6b5fc9b4bf57994e05ac51728","src/storage/scan.cpp":"024d023dad259846a424045f2771984139ffa0d6","src/storage/storage.cpp":"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d","src/storage/snapshot.cpp":"fc8329302a1c93db32e651ebcd4153dcadd6b75b","tests/private_was/oracle.cpp":"574e07ff74fc93c88fe7aeeea0d76121b143157f"}
    for n,h in pins.items():
        need(subprocess.check_output(["git","hash-object",n],text=True).strip()==h,"exact source "+n)
def compile_db(mode):
    source()
    root=P.cwd().resolve(); db=json.loads((root/"build/compile_commands.json").read_text())
    found=set()
    for e in db:
        path=P(e["file"]).resolve(strict=True).relative_to(root).as_posix()
        tokens=e.get("arguments") or shlex.split(e["command"])
        need([x for x in tokens if "TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP" in x or "TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS" in x]==expected(mode),"wrong uniform CXX feature macro: "+path)
        found.add(path)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","tests/private_was/oracle.cpp"}<=found,"missing changed source or test TU")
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
    print("WAS_ORDINARY_MODE",mode,ident,version,platform.machine(),"uniform",len(db),"TUs PASS")
def inventory():
    expected_names=NAMES[platform.system()]
    j=json.loads(subprocess.check_output(["ctest","--test-dir","build","--show-only=json-v1"],text=True))
    tests=j["tests"];actual=[x["name"] for x in tests]
    need(len(actual)==len(set(actual))==len(expected_names) and set(actual)==set(expected_names),"exact CTest inventory mismatch: "+str(sorted(set(actual)^set(expected_names))))
    for t in tests:
        need(not any(p["value"] for p in t.get("properties",[]) if p["name"]=="DISABLED"),"disabled "+t["name"])
    print("WAS_ORDINARY_INVENTORY",len(actual),"PASS")
def receipt(raw,mode):
    lines=raw.decode("ascii").splitlines()
    need(len(lines)==59 and lines[-3]=="WAS_SORTED_SPARSE PASS 128 exact vector cases" and lines[-2]==f"WAS_PRODUCT_MODE {mode.upper()} exact" and lines[-1]=="WAS_PRODUCT_ORACLE PASS 26 exact graph groups; no timing","complete exact product output inventory")
    pure=[x for x in lines if x.startswith("WAS_DIAGNOSTIC ")]
    integrated=[x for x in lines if x.startswith("WAS_PRODUCT ")]
    reset=[x for x in lines if x.startswith("WAS_CROSS_RESET ")]
    cancel=[x for x in lines if x.startswith("WAS_PUBLIC_CANCEL ")]
    need(len(pure)==len(integrated)==26 and len(reset)==2 and len(cancel)==1 and lines.count("WAS_PUBLIC_COMPATIBILITY PASS exact old pin/eager/disk/WAL/legacy/cancellation")==1,"complete actual graph, reuse, compatibility and cancellation inventory")
    ncancel=int(cancel[0].split()[1]);need(0<ncancel<=11,"actual bounded public cancellation")
    rows=[];at=0
    for reverse in (0,1):
      for n,shape in [(n,shape) for n in (32,1024,2048) for shape in (0,1,2)]+[(32,5),(2,3),(1024,4),(32,6)]:
        tok=pure[at].split()
        need(len(tok)==16 and tok[:2]==["WAS_DIAGNOSTIC",f"{n}:{shape}"] and all(re.fullmatch(r"0|[1-9][0-9]{0,12}",x) for x in tok[2:]),"canonical fixed diagnostic row")
        rev,admit,candidates,other,bytes_,matches,exact,so,oo,bw,bc,sw,sc,state=map(int,tok[2:])
        yes=int(shape not in (3,4))
        need(rev==reverse and admit==yes and candidates==n and other>=n and matches<=n and exact<=matches and so+oo==matches and state<=32,"actual shape/ABI/cardinality")
        if shape==0 or shape==5 or shape==4:need(matches==n,"all positive membership")
        if shape in (1,6):need(matches==0 and exact==0,"all negative membership")
        if shape==6:need(bw==sw==0,"below first WAH group exact zero code work")
        if shape==2:need(matches==n//2,"mixed membership")
        if shape==3:need(matches==2,"tiny fallback membership")
        if yes:need(bytes_>=256 and sw<=bytes_+n and sw<=bw and sc==0,"bounded monotone actual posting replay")
        else:need((bw,bc)==(sw,sc),"fallback work unchanged")
        row=integrated[at].split();at+=1
        need(len(row)==9 and row[:4]==["WAS_PRODUCT",f"{n}:{shape}",str(rev),str(admit)] and all(re.fullmatch(r"0|[1-9][0-9]{0,12}",x) for x in row[4:]),"exact actual integrated cursor receipt")
        visits,rows_count,chunks,decoded,cursor_bytes=map(int,row[4:])
        need(rows_count==exact and chunks==so+oo and cursor_bytes>0 and visits==(sw if mode=="on_diag" and yes else 0),"actual integrated exact visits and result")
        rows.append(dict(n=n,shape=shape,reverse=rev,admit=admit,other=other,wah_bytes=bytes_,matches=matches,exact=exact,so=so,os=oo,old_wah=bw,old_cmp=bc,new_wah=sw,new_cmp=sc,state_bytes=state,actual_product_visits=visits,rows=rows_count,chunks=chunks,decoded=decoded,cursor_bytes=cursor_bytes))
    resets=[]
    for rev,l in enumerate(reset):
        tok=l.split();need(len(tok)==6 and tok[:2]==["WAS_CROSS_RESET",str(rev)],"exact cross-reset inventory")
        a,b,late,early=map(int,tok[2:]);need(a==10 and b==11 and ((late>early>0) if mode=="on_diag" else late==early==0),"actual late→early different endpoint pair reset proof")
        resets.append(dict(reverse=rev,late_rows=a,early_rows=b,late_visits=late,early_visits=early))
    return dict(rows=rows,cross_reset=resets,cancel=ncancel)
def oracle(mode,log):
    selected=[l for l in log.splitlines() if l.startswith("WAS_")]
    rec=receipt(("\n".join(selected)+"\n").encode("ascii"),mode)
    need(len(rec["rows"])==26 and len(rec["cross_reset"])==2 and rec["cancel"]>0,"actual integrated native oracle")
    # No diagnostic macros in ordinary: exact nohook mode and original result/work oracle.
    need(all(r["actual_product_visits"]==0 for r in rec["rows"]),"ordinary nohook")
    print("WAS_ORDINARY_ROWS",mode,json.dumps(rec,separators=(",",":")),flush=True)
    print("WAS_ORDINARY_ORACLE",mode,"26 graph groups, cross reset 2, exact cancel",rec["cancel"],"cursor bytes",rec["rows"][0]["cursor_bytes"],"PASS")
def post(mode):
    expected_names=NAMES[platform.system()];nt=len(expected_names)
    log=P("build/Testing/Temporary/LastTest.log").read_text()
    parts=re.split(r"(?m)^\d+/"+str(nt)+r" Testing: (\S+)\s*$",log)
    need(len(parts)==2*nt+1 and len(set(parts[1::2]))==nt and set(parts[1::2])==set(expected_names),"wrong actual CTest names")
    need(all(len(re.findall(r"(?m)^Test Passed\.$",p))==1 for p in parts[2::2]),"missing actual pass")
    oracle(mode,parts[2+2*parts[1::2].index("private_was_oracle")])
    print("WAS_ORDINARY_ACTUAL",nt,"named PASS")
def make_plan(mode,path):
    source()
    rows=[]
    for line in P(path).read_text().splitlines():
        tokens=shlex.split(line)
        if "-c" not in tokens or not tokens or not tokens[0].endswith("clang++"):continue
        source=tokens[tokens.index("-c")+1]
        if not source.endswith(".cpp"):continue
        need([x for x in tokens if "TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP" in x or "TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS" in x]==expected(mode),"wrong Make macro: "+source)
        need("-fsanitize=address,undefined" in tokens and "-fno-omit-frame-pointer" in tokens,"wrong sanitizer flags")
        rows.append(source)
    need({"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","tests/private_was/oracle.cpp"}<=set(rows),"missing Make source")
    print("WAS_MAKE_SANITIZER_MODE",mode,"uniform",len(rows),"TUs PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("off","on"));p.add_argument("action",choices=("pre","post","make-plan","make-oracle"));p.add_argument("path",nargs="?");a=p.parse_args()
    if a.action=="pre":compile_db(a.mode);inventory()
    elif a.action=="post":post(a.mode)
    elif a.action=="make-plan":make_plan(a.mode,a.path)
    else:oracle(a.mode,P(a.path).read_text())
