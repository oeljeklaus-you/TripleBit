"""Exact provider source OFF/ON and current compile-only artifact gate; no native."""
import argparse,hashlib,json,pathlib,stat,zipfile,io
D=pathlib.Path(__file__).resolve().parent
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':')).encode()
def load(p,pin=None):
    need(p.is_file() and not p.is_symlink(),'regular metadata');b=p.read_bytes()
    need(0<len(b)<=8*1024*1024 and (pin is None or sha(b)==pin),'bounded pinned metadata')
    def unique(items):
        q={}
        for k,v in items:need(k not in q,'unique JSON fields');q[k]=v
        return q
    return json.loads(b,object_pairs_hook=unique)
def plan():return load(D/'dpr-plan.json')
def verify(d):
    d=pathlib.Path(d);p=plan();pins=load(D/'source-jobs.json',p['source_jobs_sha256']);pair=load(D/'pair-proof.json',p['pair_proof_sha256'])
    need(set(pins)=={'full','build'},'exact source and pair gate inventory')
    for mode,s in pins.items():
        r=load(d/(mode+'-run.json'));j=load(d/(mode+'-jobs.json'))
        need((r['id'],r['workflow_id'],r['path'],r['head_sha'],r['head_branch'],r['event'],r['run_attempt'],r['status'],r['conclusion'])==(s['run'],s['workflow'],s['path'],s['head'],s['branch'],'push',1,'completed','success'),'exact successful source/compile run')
        need(j['total_count']==len(s['jobs']) and len(j['jobs'])==len(s['jobs']) and len({x['id'] for x in j['jobs']})==len(s['jobs']),'exact provider job inventory')
        lookup={x['id']:x for x in j['jobs']}
        for known in s['jobs']:
            x=lookup[known['id']]
            need((x['name'],x['status'],x['conclusion'],x['run_id'],x['head_sha'])==(known['name'],'completed','success',s['run'],s['head']),'exact successful actual job')
            steps=[{k:t[k] for k in ('name','status','conclusion')} for t in x['steps']]
            need(steps==known['steps'] and all(y['status']=='completed' and y['conclusion'] in ('success','skipped') for y in steps),'exact actual full step inventory')
    for name,want in [('qualified-commit.json',p['qualified']),('build-commit.json',p['source'])]:
        x=load(d/name);need(x['sha']==want['head'] and x['tree']['sha']==want['tree'] and [y['sha'] for y in x['parents']]==[want['parent']],'exact source ancestry')
    full=load(d/'full-artifacts.json');known=pins['full']['artifacts'];need(len(full['artifacts'])==full['total_count']==len(known)==7,'exact actual full seven correctness artifacts')
    byid={x['id']:x for x in full['artifacts']};rawproof=load(D/'source-proof.json',p['source_proof_sha256'])
    evidence={x['id']:x for x in rawproof['actual_completed_artifacts']}
    need(set(byid)==set(evidence)=={x['id'] for x in known},'exact independent raw full source artifact inventory')
    for x in known:
        a=byid[x['id']];b=evidence[x['id']]
        need(a['name']==x['name'] and a['digest']==x['digest']=='sha256:'+b['zip_sha256'] and a['size_in_bytes']==x['size'] and a['expired'] is False and a['workflow_run']['id']==pins['full']['run'] and a['workflow_run']['head_sha']==p['qualified']['head'],'exact source correctness artifact')
        need(b['tests'] in (10,65,75) and (b['mode']=='off' or b['independent_model_match'] is True),'independent native exact full source proof')
    need(sum(x['tests'] for x in evidence.values())==430,'exact 430 full correctness checks')
    x=load(d/'build-artifacts.json');need(x['total_count']==len(x['artifacts'])==1,'one actual compile-only artifact')
    a=x['artifacts'][0];pin=p['artifact']
    need(a['id']==pin['id'] and a['name']==pin['name'] and a['digest']=='sha256:'+pin['sha256'] and a['size_in_bytes']==pin['size'] and a['expired'] is False and a['workflow_run']['id']==pins['build']['run'] and a['workflow_run']['head_sha']==p['source']['head'] and a['workflow_run']['head_branch']==pins['build']['branch'],'exact current pinned provider artifact')
    need(pair['artifact_id']==pin['id'] and pair['zip_sha256']==pin['sha256'] and pair['zip_bytes']==pin['size'] and pair['source']==p['source']['head'] and pair['tree']==p['source']['tree'] and pair['native_executions']==0 and pair['different_core_objects']==['src/query/algebra.cpp.o','src/query/execution.cpp.o','src/query/explore.cpp.o','src/query/parallel/parallel_scan.cpp.o','src/storage/scan.cpp.o','src/storage/snapshot.cpp.o','src/storage/storage.cpp.o'] and pair['normalized_compile_and_link_equal'] is True and pair['exact_core_dependency_sets_equal'] is True,'exact independently verified actual pair')
    return {'kind':'dpr-exact-provider-v1','source':p['source'],'qualified':p['qualified'],'source_full_run':pins['full']['run'],'source_proof_sha256':p['source_proof_sha256'],'build_run':pins['build']['run'],'artifact':pin,'source_jobs_sha256':p['source_jobs_sha256'],'pair_proof_sha256':p['pair_proof_sha256'],'native_executions_build':0}
def archive(raw,p):
    need(len(raw)==p['artifact']['size'] and sha(raw)==p['artifact']['sha256'],'exact archive bytes')
    files={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(p['files'])==17 and set(z.namelist())==set(p['files']),'exact 17 members')
        for i in z.infolist():
            pin=p['files'][i.filename];need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==pin['size'] and 0<i.file_size<=16*1024*1024,'exact bounded member')
            b=z.read(i);need(sha(b)==pin['sha256'],'exact member hash');files[i.filename]=b
    return files
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);x=ap.parse_args()
    p=plan();v=verify(pathlib.Path(x.metadata));archive(pathlib.Path(x.zip).read_bytes(),p)
    print(canon(v).decode())
