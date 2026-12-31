"""HARD source-only qualification controller for independent W and R diagnostics.
No compiler, native helper, ref, provider, or network authority. Static and
native evidence are separately pinned externally before any future admission.
"""
import hashlib,json,re
from pathlib import PurePosixPath
import phase_receive as receiver
CAP=65536;TOTAL=1024*1024;LOG=2000000
BINARY_CAP=16*1024*1024;SCRATCH_CAP=1280*1024*1024
AS=(268435456,1073741824);FSIZE=(65536,65536)
BODY_S=175;CLEANUP_S=5;ARM_S=180;BATCH_S=720
WORK_MIN=5*1024*1024*1024;TMP_MIN=2*1024*1024*1024
CXX="/usr/bin/x86_64-linux-gnu-g++-13"
AR="/usr/bin/x86_64-linux-gnu-ar";RANLIB="/usr/bin/x86_64-linux-gnu-ranlib"
LIBS=["/usr/lib/x86_64-linux-gnu/libpcre2-8.so","/usr/lib/x86_64-linux-gnu/libcrypto.so"]
PARENT="c488ccf8c06819e51d739878225f368909c0ad56"
PARENT_TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
CODE=".github/benchmarks/b1-phase-diagnostic"
BRANCH={"W":"validation/b1-phase-W-route-diagnostic-20270101","R":"validation/b1-phase-R-route-diagnostic-20270101"}
CORE="src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp".split()
NATIVE={"inherited-limits.json","actual-process-limits.txt","observed-cgroup.txt","process-group-cleanup.json","exit-status.txt","binary-after.sha256","stdout","stderr","resource.txt","receipt.json"}
ROOT={"source.json","static-binding.json","cleanup.json","summary.json","SHA256SUMS"}
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def strict(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded raw event or receipt JSON')
    def pairs(items):
        out={}
        for k,v in items:
            need(k not in out,'duplicate raw JSON key');out[k]=v
        return out
    def bad(_):raise ValueError('nonfinite raw JSON')
    def finite_float(token):
        v=float(token);need(v==v and v not in (float('inf'),float('-inf')),'finite raw JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite_float)

def actual_limit_rows(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded complete raw limit receipt')
    lines=raw[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        # Detect malformed horizontal whitespace variants too; only exact kernel labels may pass.
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full AS/FSIZE raw limit row')
    return True

def resource_ok(raw):
    txt=raw.decode('utf-8','strict')
    rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): ([0-9]+)\s*$',txt,re.M)
    exits=re.findall(r'^\s*Exit status: ([0-9]+)\s*$',txt,re.M)
    need(len(rss)==len(exits)==1 and 0<int(rss[0])<=1048576 and exits==['0'],'exact bounded positive resource')
    return int(rss[0])
def roles(phase):
    need(type(phase) is str and phase in BRANCH,"exact diagnostic phase")
    return (0,1) if phase=="W" else (1,)
def label(role):
    need(type(role) is int and role in (0,1),"exact B1 presence role")
    return "off" if role==0 else "on"
def flags(phase,role):
    need(type(role) is int and role in roles(phase),"exact W/R role")
    return ["-DTRIPLEBIT_B1_PHASE_DIAGNOSTIC=1","-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1",
            "-DTRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK=0"]+(["-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1"] if role else [])+["-O3","-DNDEBUG","-std=c++20","-pthread"]
def compiler_plan(phase,role,src,build):
    need(type(src) is str and type(build) is str and src.startswith("/") and build.startswith("/") and ".." not in PurePosixPath(src).parts and ".." not in PurePosixPath(build).parts,"exact staged absolute paths")
    fs=flags(phase,role);helper=CODE+("/qualify_w.cpp" if phase=="W" else "/qualify_r.cpp")
    work=PurePosixPath(build);source=PurePosixPath(src)
    def recipe(p,o):
        return [CXX,"-I"+str(source/"include"),"-I"+str(source/"src"),*fs,"-MD","-MF",str(o)+".d","-c",str(source/p),"-o",str(o)]
    objs=[work/(PurePosixPath(p).name+".o") for p in CORE]
    entry=work/"focused.o";archive=work/"libtriplebit_core.a"
    commands=[recipe(p,o) for p,o in zip(CORE,objs)]
    commands.extend([[AR,"qc",str(archive),*[str(v) for v in objs]],[RANLIB,str(archive)],recipe(helper,entry),
        [CXX,"-O3","-DNDEBUG","-pthread","-pie","-Wl,-z,noexecstack",str(entry),"-o",str(work/"focused"),str(archive),*LIBS]])
    need(len(commands)==25 and sum("-c" in v for v in commands)==22,"exact 21 core + separate fixed helper")
    return commands
def event_projection(phase,event,head):
    need(type(event) is dict and type(head) is str and re.fullmatch("[0-9a-f]{40}",head) is not None and head!="0"*40 and
         phase in BRANCH and event.get("created") is True and event.get("deleted") is False and event.get("forced") is False and
         event.get("before")=="0"*40 and event.get("after")==head and event.get("ref")=="refs/heads/"+BRANCH[phase] and
         type(event.get("repository")) is dict and event["repository"].get("full_name")=="oeljeklaus-you/TripleBit","strict future first-created event only")
    return {"ref":event["ref"],"before":event["before"],"after":head,"created":True,"deleted":False,"forced":False,"repository":"oeljeklaus-you/TripleBit"}
def pin_shape(v,limit):
    need(type(v) is dict and set(v)=={"bytes","sha256"} and type(v["bytes"]) is int and 0<v["bytes"]<=limit and
         type(v["sha256"]) is str and re.fullmatch("[0-9a-f]{64}",v["sha256"]) is not None,"strict positive byte/hash pin")
def expected_names(phase):
    return ROOT|{label(r)+"/"+n for r in roles(phase) for n in NATIVE}
def static_binding(phase,raw,expected):
    # Independently reviewed actual compiler-only artifact exact externally supplied.
    # This function is never authority, and does not fetch or execute the helper.
    v=strict(raw)
    need(canon(v)==canon(expected) and type(v) is dict and set(v)=={"phase","source_sha256","head","tree","provider","roles","compiler_only","native_authority"} and
         v["phase"]==phase and v["compiler_only"] is True and v["native_authority"] is False and type(v["source_sha256"]) is str and
         re.fullmatch("[0-9a-f]{64}",v["source_sha256"]) is not None and set(v["roles"])=={label(r) for r in roles(phase)},"exact independently qualified static binding")
    need(type(v["head"]) is type(v["tree"]) is str and all(re.fullmatch("[0-9a-f]{40}",v[k]) is not None and v[k]!="0"*40 for k in ("head","tree")),"exact independently reviewed static source")
    p=v["provider"];need(type(p) is dict and set(p)=={"repository","run_id","run_attempt","job","artifact_id"} and p["repository"]=="oeljeklaus-you/TripleBit" and type(p["run_id"]) is type(p["run_attempt"]) is type(p["artifact_id"]) is int and p["run_id"]>0 and p["artifact_id"]>0 and p["run_attempt"]==1 and p["job"]=="compile","exact prior static provider scope")
    for r in roles(phase):
        q=v["roles"][label(r)]
        need(type(q) is dict and set(q)=={"role","elf","src","build","commands","static_receipt_sha256"} and
             type(q["role"]) is int and q["role"]==r and type(q["static_receipt_sha256"]) is str and re.fullmatch("[0-9a-f]{64}",q["static_receipt_sha256"]) is not None and
             q["commands"]==compiler_plan(phase,r,q["src"],q["build"]),"exact independently qualified role and uniform recipes")
        pin_shape(q["elf"],BINARY_CAP)
    return v
def verify_packet(phase,files,expected_source,expected_static,projection,prior):
    """Pure receiver for a future bounded no-file actual qualification artifact."""
    rr=roles(phase);need(type(files) is dict and set(files)==expected_names(phase) and
        all(type(v) is bytes and (0 if n.endswith("/stderr") else 1)<=len(v)<=CAP for n,v in files.items()) and
        sum(map(len,files.values()))<=TOTAL,"exact 15 or 25-member raw closure")
    need(files["SHA256SUMS"]=="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items()) if n!="SHA256SUMS").encode(),"exact raw checksum closure")
    s=strict(files["source.json"])
    need(canon(s)==canon(expected_source) and type(s) is dict and set(s)=={"phase","roles","head","tree","parent","parent_tree","event","source_set_sha256","provider","native_authority","benchmark"} and
         s["phase"]==phase and canon(s["roles"])==canon(list(rr)) and s["parent"]=="fa7ebe8e9738bcb58ed6a86db18a8389a6c91e5c" and s["parent_tree"]=="317fac15c990439f1d4ab1184be4d11361cecae7" and
         type(s["head"]) is type(s["tree"]) is str and all(re.fullmatch("[0-9a-f]{40}",s[k]) is not None and s[k]!="0"*40 for k in ("head","tree")) and s["native_authority"] is s["benchmark"] is False,"exact independently pinned source identity")
    p=s["provider"];need(type(p) is dict and set(p)=={"repository","run_id","run_attempt","job"} and p["repository"]=="oeljeklaus-you/TripleBit" and type(p["run_id"]) is type(p["run_attempt"]) is int and p["run_id"]>0 and p["run_attempt"]==1 and p["job"]=="focused","exact actual protected diagnostic provider")
    e=s["event"];need(type(e) is dict and set(e)=={"ref","before","after","created","deleted","forced","repository"} and
      canon(e)==canon({"ref":"refs/heads/"+BRANCH[phase],"before":"0"*40,"after":s["head"],"created":True,"deleted":False,"forced":False,"repository":"oeljeklaus-you/TripleBit"}),"exact source first-event projection")
    st=static_binding(phase,files["static-binding.json"],expected_static);import runtime_projection as projection_gate
    need(projection_gate.bind_source(phase,s,st,projection,prior) is True,"exact immutable compiler-to-runtime source projection, never substituted identities")
    need(canon(strict(files["cleanup.json"]))==canon({"static_pair_verified":True,"native_group_started":True,"process_group_absence_verified":True,"work_absent":True,"static_input_absent":True}),"exact cleanup")
    pids=[];summ=[]
    for r in rr:
        n=label(r);f=lambda k:files[n+"/"+k]
        q=strict(f("process-group-cleanup.json"));need(type(q) is dict and set(q)=={"pid","body_completed","term_sent","kill_sent","initial_survivors","leader_reaped","absence_verified","status"} and type(q["pid"]) is int and q["pid"]>0 and
          type(q["initial_survivors"]) is int and q["initial_survivors"]==0 and q["body_completed"] is q["leader_reaped"] is q["absence_verified"] is True and q["term_sent"] is q["kill_sent"] is False and q["status"]=="CLEAN","exact owned group cleanup")
        pids.append(q["pid"]);lim=strict(f("inherited-limits.json"))
        need(type(lim) is dict and set(lim)=={"as","fsize"},"exact inherited limits")
        for key,want in (("as",AS),("fsize",FSIZE)):
            rec=lim[key];need(type(rec) is dict and set(rec)=={"inherited","requested"} and type(rec["requested"]) is list and all(type(x) is int for x in rec["requested"]) and rec["requested"]==list(want) and
              type(rec["inherited"]) is list and len(rec["inherited"])==2 and all(type(x) is int and (x==-1 or x>=y) for x,y in zip(rec["inherited"],want)),"exact nonraised original caps")
            soft,hard=rec["inherited"];need(hard==-1 or (soft!=-1 and soft<=hard),"possible inherited soft/hard ordering")
        actual_limit_rows(f("actual-process-limits.txt"))
        lines=f("observed-cgroup.txt").splitlines(keepends=True);need(len(lines)==4 and all(re.fullmatch(k+rb"=[0-9a-z ]+\n",v) and len(v)<=160 for k,v in zip((b"memory.max",b"memory.swap.max",b"cpu.max",b"pids.max"),lines)),"exact observed cgroup tokens")
        q=st["roles"][n]["elf"];need(f("exit-status.txt")==b"0\n" and f("stderr")==b"" and f("binary-after.sha256")==(q["sha256"]+"\n").encode(),"exact regular EOF, exit and selected ELF")
        v=receiver.receive(f("stdout"),phase,r)
        wanted={"phase":phase,"role":r,"s2":1,"mcs":0,"binary":q,"stdout":pin(f("stdout")),"verification":v,"exit":0,
          "max_rss_kib":resource_ok(f("resource.txt")),"resource_only":True,"benchmark":False,"argv_count":0,"no_file_write":True,"status":"PASS_FOCUSED_CORRECTNESS_ONLY"}
        need(canon(strict(f("receipt.json")))==canon(wanted),"exact typed normal raw receipt")
        summ.append(v)
    need(len(set(pids))==len(rr),"distinct same-job role groups")
    want={"phase":phase,"roles":summ,"status":"PASS_B1_PHASE_DIAGNOSTIC_CORRECTNESS_ONLY","benchmark":False,"timing":False,"native_authority":False}
    need(canon(strict(files["summary.json"]))==canon(want),"exact typed phase summary")
    return want
def compile_role(*_args,**_kwargs):
    raise RuntimeError("HARD HOLD: diagnostic compiler source not authorized")
def main():
    raise RuntimeError("HARD HOLD: no native, provider, ref, or external root authority")
if __name__=="__main__":main()
