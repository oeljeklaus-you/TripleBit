"""Fixed dual timed static ZIP selector. Identity only; never runtime authority."""
import hashlib,json,stat,zipfile,io
from pathlib import Path
PIN_SHA='19825effbd8863be9c8d7ac093110d1852c01838abac69235d0d2356cd450907'
MEMBER_CAP=16*1024*1024
RAW_CAP=32*1024*1024
def need(x,m):
    if not x:raise ValueError(m)
def info(b):return {'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
def parse(b):
    def unique(pairs):
        d={}
        for k,v in pairs:
            need(k not in d,'duplicate JSON key');d[k]=v
        return d
    return json.loads(b,object_pairs_hook=unique)
def pins(raw):
    need(type(raw) is bytes and len(raw)<=65536 and info(raw)['sha256']==PIN_SHA,'exact public-safe all-member pin projection')
    p=parse(raw)
    need(p['compiler_head_stock'] is None and p['launch_enabled'] is False,'source hard HOLD remains')
    return p
def select(raw,pin_raw):
    p=pins(pin_raw)
    need(type(raw) is bytes and info(raw)==p['zip'],'exact matched timed compiler ZIP')
    files={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist();names=[x.filename for x in rows]
        need(len(rows)==len(set(names))==72 and set(names)==set(p['members']),'closed exact raw role inventory')
        need(sum(i.file_size for i in rows)==p['raw_total']==20250019 and p['raw_total']<=RAW_CAP,'bounded total static raw')
        for i in rows:
            n=i.filename
            need(not i.is_dir() and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and 0<i.file_size<=MEMBER_CAP and i.file_size==p['members'][n]['bytes'],'regular bounded exact member')
            b=z.read(i);need(info(b)==p['members'][n],'exact static member pin');files[n]=b
        need(z.testzip() is None,'all member CRCs')
    sums=files['SHA256SUMS'].decode('ascii').splitlines()
    need(len(sums)==71 and len(set(sums))==71 and set(sums)=={info(b)['sha256']+'  '+n for n,b in files.items() if n!='SHA256SUMS'},'exact complete raw checksums')
    m=parse(files['manifest.json']);need(m['kind']=='riverbench-typed-historical-timed-matched-compile-only' and m['head']==p['head'] and m['tree']==p['tree'] and m['native_executed'] is False and m['real_data_used'] is False and m['timed_executed'] is False and m['new_timed_runtime_qualified'] is False and m['performance_claim'] is False and m['old_typed_correctness_prior_pass'] is True and m['both_role_individual_prior_members_exact'] is True and m['new_timed_helper_distinct'] is True and m['new_timed_elfs_not_prior_correctness'] is True,'actual matched static receipt, no launch')
    ans={}
    for r,k in p['roles'].items():
        role='riverbench-'+r;rec=m[r]
        need(all(rec[n]==k[n] for n in ('commit','archive','helper','binary')) and len(rec['core_objects'])==21 and len(rec['configured_recipes'])==27,'exact matched role source/compiler receipt')
        for n,f in (('archive','libtriplebit_core.a'),('helper','common.o'),('binary','riverbench-typed-timed-read')):
            need(info(files[r+'/'+f])==k[n],'exact raw selected role '+n)
        ans[role]={'kind':'riverbench-timed-static-role-identity-v1','role':role,'wire_mode':0,'source_commit':k['commit'],'compile_head':p['head'],'compile_tree':p['tree'],'artifact_id':p['artifact'],'artifact_sha256':p['zip']['sha256'],'binary_sha256':k['binary']['sha256'],'binary_bytes':k['binary']['bytes'],'binary':files[r+'/riverbench-typed-timed-read'],'identity_only':True,'guard_admission':False}
    need(files['old/common.o']==files['current/common.o'] and p['roles']['old']['binary']!=p['roles']['current']['binary'],'byte-identical common timed helper and distinct exact ELFs')
    return ans
def runtime_authority(*args,**kwargs):raise ValueError('HARD HOLD: static identity is not runtime authority')
if __name__=='__main__':raise SystemExit(78)
