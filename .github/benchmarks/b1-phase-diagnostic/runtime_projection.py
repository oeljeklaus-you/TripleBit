"""Pure exact compiler-to-runtime tree projection; no process, provider or native permission.
The caller must provide actual current source identity and exact independently frozen prior pins.
"""
import hashlib,re,json,stat,io,zipfile
from pathlib import PurePosixPath
import controller as c
STATIC_HEAD="fa7ebe8e9738bcb58ed6a86db18a8389a6c91e5c"
STATIC_TREE="317fac15c990439f1d4ab1184be4d11361cecae7"
STATIC_SET="36e7a00b5a28f4d9d9841fc358e2afb92d0d0754d311852c2e1af5f9d44124f3"
PARENT_CONTROLLER="748700048a4e702674c20921bdc8751e6f787030"
PARENT_GUARD="5bffcbde6b952fc4a228d56538a4e35f18a0fe18"
ACTIVE_GUARD="d3c9ce5d521fb92fb7469102f9471ad6612dae37"
ADD={c.CODE+"/runtime_projection.py",c.CODE+"/runtime_controller.py",c.CODE+"/PRIOR-WR-STATIC.json",".github/workflows/b1-phase-route-diagnostic-protected.yml"}
MOD={c.CODE+"/controller.py",c.CODE+"/no_file_guard.py"}
ARTIFACT_LIMIT=33554432
MEMBER_LIMIT=16777216
RAW_LIMIT=33554432

def need(ok,why):c.need(ok,why)
def githex(x):return type(x) is str and re.fullmatch("[0-9a-f]{40}",x) is not None and x!="0"*40
def gitobj(kind,raw):return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def safe_path(p):
    need(type(p) is str and p and "\\" not in p and "\0" not in p and p.isascii() and not p.startswith("/") and all(x not in ("",".","..") for x in p.split("/")) and str(PurePosixPath(p))==p,"ordinary exact tracked path")
    return p.split("/")
def leaf_map(rows):
    need(type(rows) is list and 0<len(rows)<=1600,"exact bounded tracked leaf inventory")
    out={}
    for row in rows:
        need(type(row) is list and len(row)==3,"closed leaf tuple")
        p,mode,blob=row;safe_path(p)
        need(mode=="100644" and githex(blob) and p not in out,"unique exact ordinary mode and blob")
        out[p]=blob
    need([x[0] for x in rows]==sorted(out),"canonical ordered leaf inventory")
    return out
def tree(rows):
    leaves=leaf_map(rows);root={}
    for p,h in leaves.items():
        bits=safe_path(p);node=root
        for k in bits[:-1]:
            v=node.setdefault(k,{})
            need(type(v) is dict,"no leaf/directory alias")
            node=v
        need(bits[-1] not in node,"no duplicate tree entry");node[bits[-1]]=h
    def descend(node):
        raw=b""
        for k,v in sorted(node.items(),key=lambda z:z[0]+("/" if type(z[1]) is dict else "")):
            mode,h=("40000",descend(v)) if type(v) is dict else ("100644",v)
            raw+=mode.encode()+b" "+k.encode()+b"\0"+bytes.fromhex(h)
        return gitobj("tree",raw)
    return descend(root)
def source_projection(compiler_rows,runtime_rows):
    before=leaf_map(compiler_rows);after=leaf_map(runtime_rows)
    need(len(before)==1503 and len(after)==1507 and tree(compiler_rows)==STATIC_TREE,"exact full immutable compiled parent tree")
    need(before.get(c.CODE+"/controller.py")==PARENT_CONTROLLER,"exact original compiler-side controller")
    need(before.get(c.CODE+"/no_file_guard.py")==PARENT_GUARD and after.get(c.CODE+"/no_file_guard.py")==ACTIVE_GUARD,"only exact one guard HARD sentinel removed; physical body unchanged")
    added=set(after)-set(before);removed=set(before)-set(after);modified={p for p in set(before)&set(after) if before[p]!=after[p]}
    need(added==ADD and removed==set() and modified==MOD,"only reviewed runtime controller link, one exact runtime guard sentinel removal and four runtime-only additions; compiled product/helper/static workflows unchanged")
    changes={p:{"before":before.get(p),"after":after[p]} for p in sorted(added|modified)}
    return {"compiler_head":STATIC_HEAD,"compiler_tree":STATIC_TREE,"compiler_source_set_sha256":STATIC_SET,"runtime_tree":tree(runtime_rows),"runtime_source_set_sha256":c.sha(c.canon(runtime_rows)),"changes":changes}
# Exact already-observed compiler-only provider envelope. The digest excludes only
# ordinary_stock, whose current absence is checked separately and must be re-pinned
# by a later reviewed activation. It binds all immutable prior static content.
PRIOR_PHASE={
    "W":{"run":53047509083,"artifact":18364745170,"expires_at":"2027-01-01T22:22:52Z","raw_total":19379634,"stock":53047509179,"immutable_sha256":"e1b7f381d3807dedc5b2e64a37db70539bde4e90913ba8d2c10664921e4c0d8d"},
    "R":{"run":53047513503,"artifact":18363462236,"expires_at":"2027-01-01T22:21:53Z","raw_total":9702865,"stock":53047513451,"immutable_sha256":"3f27b563c3982c7491a134b4c85e35572a351df80027af4a83f3e7736bb3f6f2"}
}
STOCK_PROOFS={"W":{"run_id":53047509179,"proof":{"bytes":44177,"sha256":"c55c85f735292f0966b40d2527397e918defcf651199ad9206872b6010804a19"}},"R":{"run_id":53047513451,"proof":{"bytes":44177,"sha256":"47525575efbe9f2fc12518aeced626b288a51668834f9168230593c515fe9616"}}}
def validate_prior_envelope(prior):
    need(type(prior) is dict and set(prior)=={"W","R"},"exact two frozen prior phase envelopes")
    for phase in ("W","R"):
        p=prior[phase];want=PRIOR_PHASE[phase]
        need(type(p) is dict and set(p)=={"artifact","source","binding","members","raw_total","ordinary_stock"},"closed exact immutable phase fields")
        a=p["artifact"]
        need(type(a) is dict and set(a)=={"bytes","sha256","id","expires_at"} and type(a["id"]) is int and a["id"]==want["artifact"] and type(a["expires_at"]) is str and a["expires_at"]==want["expires_at"] and type(p["raw_total"]) is int and p["raw_total"]==want["raw_total"] and 0<p["raw_total"]<=RAW_LIMIT,"exact prior artifact ID, expiry and raw byte total")
        c.pin_shape({k:a[k] for k in ("bytes","sha256")},ARTIFACT_LIMIT)
        source_provider={"repository":"oeljeklaus-you/TripleBit","run_id":want["run"],"run_attempt":1,"job":"compile"}
        need(c.canon(p["source"]["provider"])==c.canon(source_provider) and c.canon(p["binding"]["provider"])==c.canon({**source_provider,"artifact_id":a["id"]}),"exact cached source provider and selected static binding provider crosslink")
        need(c.canon(p["ordinary_stock"])==c.canon(STOCK_PROOFS[phase]) and type(p["ordinary_stock"]["run_id"]) is int and p["ordinary_stock"]["run_id"]==want["stock"],"exact independently proved current ordinary stock hash-only pins")
        immutable={k:p[k] for k in ("artifact","source","binding","members","raw_total")}
        need(c.sha(c.canon(immutable))==want["immutable_sha256"],"exact immutable original independent phase envelope")
    return True

def bind_source(phase,source,static,projection,prior):
    need(validate_prior_envelope(prior),"exact prior compiler envelope before source binding")
    need(type(projection) is dict and set(projection)=={"compiler_rows","runtime_rows"},"closed exact full source identity projection inputs")
    q=source_projection(projection["compiler_rows"],projection["runtime_rows"])
    need(phase in ("W","R") and source["parent"]==q["compiler_head"] and source["parent_tree"]==q["compiler_tree"] and source["tree"]==q["runtime_tree"] and source["source_set_sha256"]==q["runtime_source_set_sha256"] and githex(source["head"]) and source["head"]!=STATIC_HEAD,"real runtime head/tree/source remains distinct from compiler")
    need(c.canon(static)==c.canon(prior[phase]["binding"]) and static["head"]==STATIC_HEAD and static["tree"]==STATIC_TREE and static["source_sha256"]==STATIC_SET and static["phase"]==phase,"exact independently verified original static head/tree/source and selected phase")
    need(source["provider"]["run_id"] not in {v["binding"]["provider"]["run_id"] for v in prior.values()},"runtime cannot reuse either compiler job")
    return True
def validate_static_zip(phase,raw,prior):
    need(validate_prior_envelope(prior),"exact prior compiler envelope before raw ZIP validation")
    need(phase in ("W","R") and type(raw) is bytes and 0<len(raw)<=ARTIFACT_LIMIT,"bounded selected original static ZIP")
    p=prior[phase]
    need(c.canon(c.pin(raw))==c.canon({k:p["artifact"][k] for k in ("bytes","sha256")}),"exact frozen original actual artifact bytes")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(len(names)==len(set(names))==(63 if phase=="W" else 34) and set(names)==set(p["members"]) and sum(x.file_size for x in xs)==p["raw_total"]<=RAW_LIMIT,"closed exact original actual ZIP inventory and cap")
        got={}
        for x in xs:
            safe_path(x.filename);mode=stat.S_IFMT(x.external_attr>>16);want=p["members"][x.filename]
            c.pin_shape(want,MEMBER_LIMIT)
            need(not x.is_dir() and mode in (0,stat.S_IFREG) and x.flag_bits&1==0 and x.file_size==want["bytes"],"ordinary exact bounded raw static member")
            b=z.read(x.filename);need(c.canon(c.pin(b))==c.canon(want),"exact CRC and full raw static member identity");got[x.filename]=b
    need(got["SHA256SUMS"]=="".join(c.sha(v)+"  "+n+"\n" for n,v in sorted(got.items()) if n!="SHA256SUMS").encode(),"closed exact original static checksum file")
    need(c.canon(c.strict(got["source.json"]))==c.canon(p["source"]),"exact original actual static source, no rewritten identity")
    st=p["binding"];c.static_binding(phase,c.canon(st),st)
    for role in c.roles(phase):
        n=c.label(role);q=st["roles"][n];rec=c.strict(got[n+"/role.json"])
        need(c.canon(c.pin(got[n+"/focused"]))==c.canon(q["elf"]) and c.sha(got[n+"/role.json"])==q["static_receipt_sha256"] and c.canon(rec["commands"])==c.canon(q["commands"]) and rec["role"]==role and rec["phase"]==phase,"exact selected prior ELF and original role receipt")
    return st,{c.label(r):got[c.label(r)+"/focused"] for r in c.roles(phase)}

def require_actual_authority():
    raise RuntimeError("HARD HOLD: source-only projection, stock/live/root/native authority absent")
