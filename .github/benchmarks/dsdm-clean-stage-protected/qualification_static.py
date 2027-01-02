"""Pure exact dual-state MDNP qualifier-entry static custody. No launcher or native authority."""
import hashlib,io,json,stat,zipfile,re
CAP=32*1024*1024
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def unique(raw):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,"bounded strict JSON")
    def pairs(rows):
        d={}
        for k,v in rows:need(k not in d,"duplicate key");d[k]=v
        return d
    def bad(_):raise ValueError("nonfinite JSON")
    def finite(t):
        v=float(t);need(v==v and v not in (float("inf"),float("-inf")),"finite JSON");return v
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def _validate_pair_zip(raw,p,state):
    a=p["artifact"]
    need(type(p["s2"]) is int and p["s2"]==state and all(p[k] is None for k in ("current_inherited_stock","renewed_current_benign_authority","current_exact_provider_projection","runtime_authority","root_external")),"HARD source exact fixed S2 pair")
    need(type(raw) is bytes and len(raw)<=CAP and canon(pin(raw))==canon({k:a[k] for k in ("bytes","sha256")}),"exact actual MDNP static ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(type(a["members"]) is type(a["raw_bytes"]) is int and len(names)==len(set(names))==a["members"]==63 and set(names)==set(p["member_pins"]) and sum(x.file_size for x in xs)==a["raw_bytes"]<=CAP,"closed raw 63 member inventory/cap")
        need(all(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and 0<x.file_size<=16*1024*1024 and not x.filename.startswith("/") and ".." not in x.filename.split("/") and "\\" not in x.filename for x in xs),"bounded ordinary unencrypted raw members")
        f={x.filename:z.read(x.filename) for x in xs}
    need(all(canon(pin(b))==canon(p["member_pins"][n]) for n,b in f.items()),"actual CRC and raw typed member identity")
    need(f["SHA256SUMS"]=="".join(sha(b)+"  "+n+"\n" for n,b in sorted(f.items()) if n!="SHA256SUMS").encode(),"exact raw checksum closure")
    def doc(n):
        b=f[n];v=unique(b);need(b==canon(v)+b"\n","canonical typed exact static receipt");return v
    source,identity,summary=doc("source.json"),doc("identity.json"),doc("summary.json")
    need(canon(source)==canon(p["source"]) and source["macro"]=="TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE" and source["head"]==p["parent"] and source["tree"]==p["parent_tree"] and type(source["provider"]["run_id"]) is int and type(p["run"]) is int and p["run"]>0 and source["provider"]["run_id"]==p["run"] and type(source["s2"]) is int and source["s2"]==p["s2"] and source["native_executed"] is source["timing_executed"] is source["data_acquired"] is False,"exact source-only same-host S2 provider")
    need(canon(identity)==canon(p["identity"]) and type(identity["s2"]) is int and identity["s2"]==p["s2"] and identity["same_helper_dependencies"] is identity["role_specific_entry"] is identity["same_prior_role_core"] is True and identity["native_executed"] is False and identity["changed_core"]==["src/storage/storage.cpp","src/storage/snapshot.cpp"] and len(identity["same_core"])==19,"exact independently reviewed static identity")
    need(canon(summary)==canon(p["summary"]) and canon(summary)==canon({"status":"PASS_MATCHED_COMPILER_ONLY","native_executed":False,"data_acquired":False,"timing_executed":False,"performance_claim":False,"cleanup_verified":True}) and canon(doc("cleanup.json"))==canon({"work_absent":True,"native_executed":False}),"exact compiler-only terminal")
    for i,role in enumerate(("off","on")):
        r=doc(role+"/role.json");q=p["roles"][role];e=r["entry"]
        need(type(r["mode"]) is type(q["mode"]) is int and r["mode"]==q["mode"]==i and type(r["s2"]) is type(q["s2"]) is int and r["s2"]==q["s2"]==p["s2"] and r["phase"]=="compiler-only" and len(r["recipes"])==25 and sum("-c" in a for a in r["recipes"])==22 and len(r["objects"])==21,"exact MDNP macro and fixed S2 core/helper")
        need(canon(r["clean_source"])==canon(r["source_before"])==canon(r["source_after"])==canon(q["source_before"]) and canon(r["archive"])==canon(q["archive"])==canon(pin(f[role+"/libtriplebit_core.a"])),"exact projected source and archived bytes")
        prior=PRIOR_ROLE[str(state)][role]
        deps=unique(canon(e["dependencies"]))
        need(deps["repo"][HELPER]==HELPER_BLOB[str(state)],"exact new helper source dependency")
        deps["repo"][HELPER]=prior["old_helper_blob"]
        need(canon(r["archive"])==canon(prior["archive"]) and sha(canon(r["objects"]))==prior["objects_sha256"] and sha(canon(r["recipes"]))==prior["recipes_sha256"] and sha(canon(deps))==prior["entry_deps_sha256"] and r["needed"]==prior["needed"],"exact same-state old core archive recipes and normalized sole helper dependency")
        need(e["sha256"]!=prior["old_entry"]["sha256"] and r["binary"]["sha256"]!=prior["old_binary"]["sha256"] and b"--qualify\0" in f[role+"/performance"],"new unexecuted qualifier entry and ELF")
        need(canon(r["binary"])==canon(q["elf"])==canon(pin(f[role+"/performance"])) and canon({k:e[k] for k in ("bytes","sha256")})==canon(q["entry"])==canon(pin(f[role+"/performance.o"])),"exact raw role-specific qualifier entry and ELF role pins")
    need(f["off/performance.o"]!=f["on/performance.o"] and f["off/performance.o.d"]==f["on/performance.o.d"] and f["off/performance"]!=f["on/performance"],"exact distinct role-specific qualifier entries, identical deps and distinct ELFs")
    return {"static_only":True,"zip":pin(raw),"roles":p["roles"],"selected_helper":"performance","argv":["--qualify"],"qualification_only":True,"runtime_authority":None}

# Exact static raw identities from independent prior and new actual receipts.
ROLE_PINS_SHA256="33006bed60a33c5d5d847ada0888600d2c5fbdcb644f568368742210fd79b23b"
ROLE_PINS_BYTES=24588
HELPER=".github/benchmarks/mdnp-clean-performance/performance.cpp"
HELPER_BLOB=json.loads("{\"0\":\"c9ddd7a28925447ffe9d99f30dab500b26aed909\",\"1\":\"70168455f6c17394e239f03b0db4c9f5be000750\"}")
PRIOR_ROLE=json.loads("{\"0\":{\"off\":{\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"old_entry\":{\"bytes\":197480,\"sha256\":\"3512e3d05815ccf9ba92b431aad7503c5f120dae295d7fba555224cf1128ab85\"},\"old_binary\":{\"bytes\":2862720,\"sha256\":\"4442c5b63383da98be13b87216fb9fe63857f997fdbaec0068fc32b6198bf107\"},\"objects_sha256\":\"50ceecf978e0b81eb4000f818715f5072e2b75056e0edb8cea0883ec3b2ea2b5\",\"recipes_sha256\":\"c00f493c2879ff177cc4abe3d037af3ae56972eda57585bdafede6638ff8c1b0\",\"entry_deps_sha256\":\"4bd03f91cd892597e77ef54f12e35fcc75b2440631e62b0551ddf61b768c0108\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"phase\":\"compiler-only\",\"mode\":0,\"s2\":0,\"old_helper_blob\":\"dc1498009f2a336aea84b639e372c57ae9d2d063\"},\"on\":{\"archive\":{\"bytes\":5397570,\"sha256\":\"478efa153a8e3245b404bf920941e380be1d42cd81f1e0efa5342f436d25f015\"},\"old_entry\":{\"bytes\":197480,\"sha256\":\"3512e3d05815ccf9ba92b431aad7503c5f120dae295d7fba555224cf1128ab85\"},\"old_binary\":{\"bytes\":2876768,\"sha256\":\"fd054db156303a1956cda4f2ec8c2489b2a1b569a9cd2777233527085f46e76c\"},\"objects_sha256\":\"bf33c5453d290c0844e5ec2216bb78c22664099be753391beb4a294529a9421e\",\"recipes_sha256\":\"dbd4a344bd7ac331eb73eadadd9fa4165a7a3fa5c4fc84a76a8fc11cf6cf9145\",\"entry_deps_sha256\":\"4bd03f91cd892597e77ef54f12e35fcc75b2440631e62b0551ddf61b768c0108\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"phase\":\"compiler-only\",\"mode\":1,\"s2\":0,\"old_helper_blob\":\"dc1498009f2a336aea84b639e372c57ae9d2d063\"}},\"1\":{\"off\":{\"archive\":{\"bytes\":5389514,\"sha256\":\"a4f5a8038136a6ded3597b56fb0cfbadab20feb5cec6b1ea35cdcfeeea788ccd\"},\"old_entry\":{\"bytes\":197480,\"sha256\":\"3512e3d05815ccf9ba92b431aad7503c5f120dae295d7fba555224cf1128ab85\"},\"old_binary\":{\"bytes\":2868816,\"sha256\":\"b793db851613c2045812779c3f387d7958879de233ab643e5915a5f4bfba7015\"},\"objects_sha256\":\"5cfa8f45731a2ac95c2d7135ced98bbce69fc71aa57f7b588bf639d62876977e\",\"recipes_sha256\":\"5773b0e8ead5825609aee4b31823cc914268c0cbd00dc5ee2183428844f8b837\",\"entry_deps_sha256\":\"efb114d5f3d80e35caf85c5fa8cdeac3a4a9c36bc1b31650738572678a190658\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"phase\":\"compiler-only\",\"mode\":0,\"s2\":1,\"old_helper_blob\":\"18f17c79896b53292afc395fbde87aa9f3b28bb3\"},\"on\":{\"archive\":{\"bytes\":5408258,\"sha256\":\"f21c2a989b1af4d1a9197460b1f0b8d7c21bf74a6c0099fda155c44216790681\"},\"old_entry\":{\"bytes\":197480,\"sha256\":\"3512e3d05815ccf9ba92b431aad7503c5f120dae295d7fba555224cf1128ab85\"},\"old_binary\":{\"bytes\":2882864,\"sha256\":\"404596de984fb7d08d3ce72980aed0f315a1611a8f39020747a19a9b38d4b5d3\"},\"objects_sha256\":\"d906f7b734d11edc740f14e3d0b591336c429b6d1a36b08b9c4d1626efc78980\",\"recipes_sha256\":\"2733d777901108e3cfcab5706567b55a1dd5e3cda4cfd15da295090bbf6f92f6\",\"entry_deps_sha256\":\"efb114d5f3d80e35caf85c5fa8cdeac3a4a9c36bc1b31650738572678a190658\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"phase\":\"compiler-only\",\"mode\":1,\"s2\":1,\"old_helper_blob\":\"18f17c79896b53292afc395fbde87aa9f3b28bb3\"}}}")

def load_frozen_pins(raw):
    need(type(raw) is bytes and len(raw)==ROLE_PINS_BYTES and sha(raw)==ROLE_PINS_SHA256,"exact frozen dual static role pins")
    p=unique(raw)
    need(raw==canon(p)+b"\n" and set(p)=={"kind","pairs"} and p["kind"]=="MDNP_STATIC_PAIR_HARD_CUSTODY" and set(p["pairs"])=={"0","1"},"exact canonical two-state role custody")
    return p

def validate_selected(raw,role_pin_raw,state):
    need(type(state) is int and state in (0,1),"exact selected S2 state; no cross-state roles")
    return _validate_pair_zip(raw,load_frozen_pins(role_pin_raw)["pairs"][str(state)],state)
