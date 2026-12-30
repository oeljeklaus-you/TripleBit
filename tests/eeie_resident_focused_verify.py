"""Exact distinct resident analyzed EEIE focused evidence. No timing."""
import sys,json,re,shlex,xml.etree.ElementTree as ET
from pathlib import Path
import eeie_focused_verify as f
NEW_TARGET='triplebit_endpoint_incidence_resident_test'
NEW_NAME='endpoint_incidence_resident_exact'
NEW_OBJECT='CMakeFiles/'+NEW_TARGET+'.dir/tests/endpoint_incidence_resident.cpp.o'
OBJECTS=f.OBJECTS+[NEW_OBJECT]
TARGETS=f.TARGETS+[NEW_TARGET]
NAMES=f.NAMES+[NEW_NAME]
SELECTED=f.CORE+[o for o in OBJECTS if any(o.startswith('CMakeFiles/'+t+'.dir/') for t in TARGETS)]
INVENTORY=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","endpoint_incidence_exact","endpoint_incidence_resident_exact","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]
assert len(OBJECTS)==64 and len(SELECTED)==30 and len(TARGETS)==8
# Only the verifier's recipe witness inventory extends. Existing focused
# verifier source, product and old focused fixture remain byte unchanged.
f.OBJECTS=OBJECTS
EXPECTED_RESULTS={
  "chain2": [
    "6",
    "0:1:1",
    "1",
    "14295492661310828637",
    "14295492661310828637"
  ],
  "chain8": [
    "5",
    "0:1:1",
    "1",
    "18401262455784810495",
    "18401262455784810495"
  ],
  "chain15": [
    "5",
    "0:1:1",
    "1",
    "11318479799309132233",
    "11318479799309132233"
  ],
  "chain16": [
    "5",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "forced-index": [
    "4",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "forced-candidate": [
    "5",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "nested-optional": [
    "8",
    "-",
    "1",
    "6277651087348112330",
    "6277651087348112330"
  ],
  "no-stats": [
    "5",
    "-",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "missing": [
    "0",
    "-",
    "0",
    "14695981039346656037",
    "14695981039346656037"
  ],
  "known-bound-endpoint": [
    "5",
    "-",
    "1",
    "10143073904269499140",
    "10143073904269499140"
  ],
  "variable-predicate": [
    "5",
    "-",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "same-endpoint": [
    "5",
    "-",
    "0",
    "14695981039346656037",
    "14695981039346656037"
  ],
  "chain17": [
    "5",
    "0:1:1",
    "1",
    "17779555637426739827",
    "17779555637426739827"
  ],
  "chain31": [
    "5",
    "0:1:1",
    "1",
    "14096970404580338015",
    "14096970404580338015"
  ],
  "chain32": [
    "5",
    "0:1:1",
    "1",
    "6925349034094673648",
    "6925349034094673648"
  ],
  "cycle32": [
    "5",
    "0:1:1",
    "1",
    "7222555086483488135",
    "7222555086483488135"
  ],
  "disjoint32": [
    "5",
    "-",
    "1",
    "12307042467116861238",
    "12307042467116861238"
  ],
  "disjoint33-old-cutoff": [
    "5",
    "-",
    "1",
    "7297429912387065112",
    "7297429912387065112"
  ],
  "star16": [
    "6",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "forced-merge": [
    "6",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "star32": [
    "6",
    "0:1:1",
    "1",
    "6925349034094673648",
    "6925349034094673648"
  ],
  "two-hubs32": [
    "5",
    "0:2:1",
    "1",
    "12583163669459519125",
    "12583163669459519125"
  ],
  "identical-reversed32": [
    "6",
    "-",
    "1",
    "7222555086483488135",
    "7222555086483488135"
  ],
  "repeated-predicate": [
    "6",
    "-",
    "1",
    "7222555086483488135",
    "7222555086483488135"
  ],
  "dense-repeated-opposite": [
    "6",
    "0:1:1",
    "1",
    "14295492661310828637",
    "14295492661310828637"
  ],
  "skew-chain16": [
    "5",
    "1:0:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "budget-full": [
    "5",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "duplicate-input": [
    "5",
    "0:1:1",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "budget-partial": [
    "5",
    "-",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ],
  "budget-empty": [
    "5",
    "-",
    "1",
    "5043365477244702422",
    "5043365477244702422"
  ]
}
EXPECTED_STATS={
  "chain2": [
    "2",
    "2",
    "2",
    "2",
    "9530025005803311079"
  ],
  "chain8": [
    "8",
    "8",
    "8",
    "8",
    "17106362836307600165"
  ],
  "chain15": [
    "15",
    "15",
    "15",
    "15",
    "2533937776285748858"
  ],
  "chain16": [
    "16",
    "16",
    "16",
    "16",
    "5922148173113487077"
  ],
  "chain17": [
    "17",
    "17",
    "17",
    "17",
    "8840777303291480324"
  ],
  "chain31": [
    "31",
    "31",
    "31",
    "31",
    "9293941190688313370"
  ],
  "chain32": [
    "32",
    "32",
    "32",
    "32",
    "6087305638442472613"
  ],
  "cycle32": [
    "32",
    "32",
    "32",
    "32",
    "1441123562694812901"
  ],
  "disjoint32": [
    "32",
    "32",
    "32",
    "32",
    "5356716554151918085"
  ],
  "disjoint33-old-cutoff": [
    "33",
    "33",
    "33",
    "33",
    "13520984817389667236"
  ],
  "star16": [
    "16",
    "16",
    "16",
    "16",
    "15077905353912043237"
  ],
  "star32": [
    "32",
    "32",
    "32",
    "32",
    "12419713502559627045"
  ],
  "two-hubs32": [
    "32",
    "32",
    "32",
    "32",
    "11749744824970869859"
  ],
  "identical-reversed32": [
    "32",
    "32",
    "32",
    "32",
    "9128768438398368516"
  ],
  "dense-repeated-opposite": [
    "16",
    "16",
    "16",
    "16",
    "8433514677345054209"
  ],
  "skew-chain16": [
    "16",
    "64",
    "16",
    "64",
    "18277626524519906261"
  ],
  "nested-optional": [
    "17",
    "17",
    "17",
    "17",
    "6559971475414402209"
  ],
  "budget-full": [
    "16",
    "16",
    "16",
    "16",
    "5922148173113487077"
  ],
  "budget-partial": [
    "16",
    "16",
    "1",
    "1",
    "15526033065364554020"
  ],
  "budget-empty": [
    "16",
    "16",
    "0",
    "0",
    "14695981039346656037"
  ],
  "duplicate-input": [
    "16",
    "16",
    "16",
    "16",
    "5922148173113487077"
  ]
}
EXPECTED_DIAG={
  "offdiag": {
    "chain2": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "1"
    ],
    "chain8": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "28",
      "7"
    ],
    "chain15": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "105",
      "14"
    ],
    "chain16": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "chain17": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "136",
      "16"
    ],
    "chain31": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "465",
      "30"
    ],
    "chain32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "31"
    ],
    "cycle32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "32"
    ],
    "disjoint32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "0"
    ],
    "star16": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "120"
    ],
    "star32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "496"
    ],
    "two-hubs32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "240"
    ],
    "identical-reversed32": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "0"
    ],
    "dense-repeated-opposite": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "119"
    ],
    "skew-chain16": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "forced-index": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "forced-candidate": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "budget-full": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "duplicate-input": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "15"
    ],
    "forced-merge": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "120",
      "120"
    ],
    "repeated-predicate": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "496",
      "0"
    ],
    "nested-optional": [
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "no-stats": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "known-bound-endpoint": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "variable-predicate": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "same-endpoint": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "budget-partial": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "budget-empty": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "missing": [
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "disjoint33-old-cutoff": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ]
  },
  "ondiag": {
    "chain2": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "1"
    ],
    "chain8": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "28",
      "7"
    ],
    "chain15": [
      "1",
      "0",
      "1",
      "0",
      "0",
      "0",
      "0",
      "105",
      "14"
    ],
    "chain16": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "chain17": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "16",
      "16"
    ],
    "chain31": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "30",
      "30"
    ],
    "chain32": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "31",
      "31"
    ],
    "cycle32": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "32",
      "32"
    ],
    "disjoint32": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "0",
      "0"
    ],
    "star16": [
      "1",
      "0",
      "1",
      "1",
      "0",
      "0",
      "0",
      "120",
      "120"
    ],
    "star32": [
      "1",
      "0",
      "1",
      "1",
      "0",
      "0",
      "0",
      "496",
      "496"
    ],
    "two-hubs32": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "240",
      "240"
    ],
    "identical-reversed32": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "0"
    ],
    "dense-repeated-opposite": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "119",
      "119"
    ],
    "skew-chain16": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "forced-index": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "forced-candidate": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "budget-full": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "duplicate-input": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "15",
      "15"
    ],
    "forced-merge": [
      "1",
      "0",
      "1",
      "1",
      "0",
      "0",
      "0",
      "120",
      "120"
    ],
    "repeated-predicate": [
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "1",
      "0",
      "0"
    ],
    "nested-optional": [
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "no-stats": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "known-bound-endpoint": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "variable-predicate": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "same-endpoint": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "budget-partial": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "budget-empty": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "missing": [
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ],
    "disjoint33-old-cutoff": [
      "1",
      "1",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0",
      "0"
    ]
  }
}
PATTERN_COUNT={name:int(name[5:]) for name in EXPECTED_RESULTS if re.fullmatch(r'chain[0-9]+',name)}
PATTERN_COUNT.update({'cycle32':32,'disjoint32':32,'disjoint33-old-cutoff':33,'star16':16,'star32':32,'two-hubs32':32,'identical-reversed32':32,'dense-repeated-opposite':16,'skew-chain16':16,'forced-index':16,'forced-candidate':16,'forced-merge':16,'nested-optional':0,'missing':16,'known-bound-endpoint':16,'variable-predicate':16,'same-endpoint':16,'no-stats':16,'repeated-predicate':32,'budget-full':16,'budget-partial':16,'budget-empty':16,'duplicate-input':16})
assert set(PATTERN_COUNT)==set(EXPECTED_RESULTS) and len(EXPECTED_STATS)==21 and len(EXPECTED_RESULTS)==30
def configured(commands,mode,compiler):
    assert len(commands)==64 and len({x['directory'] for x in commands})==1
    build=Path(commands[0]['directory']);assert build.is_absolute() and build.name=='build'
    result={}
    for x in commands:
        a=shlex.split(x['command']);assert a[0]==compiler and a.count('-o')==a.count('-c')==1
        obj=a[a.index('-o')+1]
        assert obj in OBJECTS and obj not in result and x.get('output',obj)==obj
        src=obj.split('.dir/',1)[1][:-2]
        assert x['file']==a[a.index('-c')+1]==str(build.parent/src)
        assert '-std=c++20' in a or obj.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/')
        f.macro_check(a,obj,mode);result[obj]=a
    assert set(result)==set(OBJECTS)
    return result
def build_witness(commands,log,links,mode,compiler):
    recipe=configured(commands,mode,compiler)
    actual,grammar=f.parse_build_log(log,compiler,commands[0]['directory'],TARGETS,SELECTED)
    assert len(actual['driver'])==38 and len(actual['ar'])==len(actual['ranlib'])==1
    used=[]
    for obj in SELECTED:
        a=recipe[obj];xs=[b for b in actual['driver'] if b.count('-o')==1 and '-c' in b and b[b.index('-o')+1]==obj]
        assert len(xs)==1;b=xs[0];k=b.index('-MD')
        assert b.count('-c')==1 and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
        assert b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d'] and b[:k]+b[k+5:]==a
        used.append(b)
    assert set(links)==set(TARGETS)|{'triplebit_core'}
    for t in TARGETS:
        a=shlex.split(links[t]);assert len(links[t].splitlines())==1 and a==f.expected_link(t,mode,compiler)
        assert actual['driver'].count(a)==1;used.append(a)
    assert len(used)==38 and sorted(used)==sorted(actual['driver'])
    ar,ran=(shlex.split(x) for x in links['triplebit_core'].splitlines())
    assert (ar[0],ran[0])==(('/usr/bin/ar','/usr/bin/ranlib') if mode=='san' else ('/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib'))
    assert ar[1:]==['qc','libtriplebit_core.a']+f.CORE and ran[1:]==['libtriplebit_core.a']
    assert actual['ar']==[ar] and actual['ranlib']==[ran]
    return {'configured':64,'actual_compiles':30,'actual_links':8,'archive_members':21,'complete_line_categories':grammar}
def resident_receipt(raw,mode):
    uint=r'(?:0|[1-9][0-9]*)'
    results={};stats={};counts={};nested=[];final=0;cap=0
    for line in raw.splitlines():
        if 'EEIE' not in line:continue
        assert line==line.lstrip()
        if line=='EEIE genuine analyzed resident vs old analyzed eager reference exact PASS; no protected disk or timing claim':final+=1;continue
        if line=='EEIE_RESIDENT_CAP_CANCEL exact':cap+=1;continue
        m=re.fullmatch(r'EEIE_RESIDENT_RESULT ([a-z0-9-]+) ('+uint+r') ([-0-9:]+) ('+uint+r') ('+uint+r') ('+uint+r') ('+uint+r')',line)
        if m:
            label,route,estimate,rows,ordered,bag,pattern_count=m.groups()
            assert label in EXPECTED_RESULTS and label not in results
            assert [route,estimate,rows,ordered,bag]==EXPECTED_RESULTS[label] and int(pattern_count)==PATTERN_COUNT[label]
            results[label]=[route,estimate,rows,ordered,bag,pattern_count];continue
        m=re.fullmatch(r'EEIE_RESIDENT_STATS ([a-z0-9-]+)((?: '+uint+r'){5})',line)
        if m:
            label,values=m.groups()
            assert label in EXPECTED_STATS and label not in stats and values.split()==EXPECTED_STATS[label]
            stats[label]=values.split();continue
        m=re.fullmatch(r'EEIE_RESIDENT_COUNT ([a-z0-9-]+)((?: '+uint+r'){9})',line)
        if m:
            label,values=m.groups()
            assert mode in EXPECTED_DIAG and label in EXPECTED_DIAG[mode] and label not in counts and values.split()==EXPECTED_DIAG[mode][label]
            counts[label]=values.split();continue
        m=re.fullmatch(r'EEIE_RESIDENT_NESTED((?: '+uint+r'){9})',line)
        if m:
            assert mode in EXPECTED_DIAG and not nested and m.group(1).split()==EXPECTED_DIAG[mode]['chain16']
            nested=m.group(1).split();continue
        raise AssertionError(('unknown resident marker',line))
    assert final==cap==1 and set(results)==set(EXPECTED_RESULTS) and set(stats)==set(EXPECTED_STATS)
    if mode in EXPECTED_DIAG:assert set(counts)==set(EXPECTED_DIAG[mode]) and nested
    else:assert not counts and not nested
    return {'mode':mode,'results':results,'stats':stats,'counts':counts,'nested':nested,'cap_cancel':True}
def all_sections(raw,mode):
    markers=list(re.finditer(r'(?m)^([0-9]+)/([0-9]+) Testing: ([a-z0-9_]+)$',raw))
    assert len(markers)==8 and sorted(m.group(3) for m in markers)==sorted(NAMES)
    assert all(int(m.group(2))==76 and int(m.group(1))==INVENTORY.index(m.group(3))+1 for m in markers)
    before=raw[:markers[0].start()];assert 'EEIE' not in before
    old=[];resident=None
    for i,m in enumerate(markers):
        sec=raw[m.start():markers[i+1].start() if i+1<len(markers) else len(raw)]
        if m.group(3)!=NEW_NAME:
            assert 'EEIE_RESIDENT' not in sec and 'EEIE genuine analyzed resident' not in sec
            old.append(sec);continue
        assert resident is None
        assert re.search(r'(?m)^'+re.escape(m.group(1)+'/'+m.group(2)+' Test: '+NEW_NAME)+r'$',sec)
        assert sec.splitlines().count('Test Passed.')==1 and '<end of output>' in sec
        assert re.search(r'(?m)^"'+NEW_NAME+r'" start time: .+$',sec) and re.search(r'(?m)^"'+NEW_NAME+r'" end time: .+$',sec) and re.search(r'(?m)^"'+NEW_NAME+r'" time elapsed: .+$',sec)
        b=sec.index('Output:\n');e=sec.index('<end of output>');assert 'EEIE' not in sec[:b]+sec[e:]
        resident=sec[b:e]
    assert resident is not None
    return {'old':f.verify_native(f.lasttest_section(''.join(old)),mode),'resident':resident_receipt(resident,mode)}
def main():
    mode,compiler,stage,out=sys.argv[1:];out=Path(out)
    assert mode in ('off','on','offdiag','ondiag','san')
    if mode=='san':assert compiler=='/usr/bin/clang++'
    commands=json.loads((out/'compile_commands.json').read_text());configured(commands,mode,compiler)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=build_witness(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n');return
    assert stage=='receipt' and (out/'ctest-pipe-status.txt').read_text().split()==['0','0']
    inventory=json.loads((out/'ctest-inventory.json').read_text())['tests']
    assert [x['name'] for x in inventory]==INVENTORY
    x=ET.parse(out/'ctest.junit.xml').getroot();cases=x.findall('.//testcase')
    assert x.attrib['tests']=='8' and x.attrib['failures']=='0' and x.attrib['skipped']=='0' and sorted(c.attrib['name'] for c in cases)==sorted(NAMES)
    assert all(c.attrib['status']=='run' and not c.findall('failure') and not c.findall('error') and not c.findall('skipped') for c in cases)
    result=all_sections((out/'last-test.log').read_text(),mode)
    (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
if __name__=='__main__':main()
