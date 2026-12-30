"""Authenticate exact actual C1 focused+full correctness and compile-only pair provider evidence."""
import hashlib,json,pathlib,sys,os
HERE=pathlib.Path(__file__).resolve().parent
SOURCE_GREEN='72f8a359506d0d8ea8d7b2e7bfff54a2bb25b91bbffbf6bc13e99f87ccd55a00'
PAIR_PROOF='48597def466a32f2783b8c91270d6f0fbcee4615d7170214cf62a4fd99091777'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
PAIR_RUN=52696985617;PAIR_JOB=163087040198
PAIR_HEAD='c8b5931285917ffabf1f66733afa4e9776368ca0';PAIR_TREE='0a5ea8d0024b665fd223a9effacc2caf49573856'
PAIR_BRANCH='validation/psdc-c1-nohook-pair-build-20261230';ART_ID=18218446637
ZIP_SHA='229728f4a7794686ebc702ba689c6e5dc37fa0fd9c8ea4b79983a1f888d43f8e';ZIP_SIZE=2357874
def need(x,m):
    if not x:raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(pairs):
    d={}
    for k,v in pairs:need(k not in d,'duplicate provider JSON key');d[k]=v
    return d
def load(p,pin=None):
    need(p.is_file() and not p.is_symlink(),'regular exact metadata file')
    b=p.read_bytes();need(0<len(b)<=8*1024*1024 and (pin is None or sha(b)==pin),'bounded exact provider/source JSON')
    return json.loads(b,object_pairs_hook=unique)
def run_shape(x,id_,head,branch):
    need(x['id']==id_ and x['head_sha']==head and x['head_branch']==branch and x['event']=='push' and x['run_attempt']==1 and x['status']=='completed' and x['conclusion']=='success','exact actual provider first attempt successful run')
def job_shape(j,id_,head,name,steps):
    need(j['run_id']==id_ and j['head_sha']==head and j['name']==name and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==steps,'exact provider job, ordered steps, terminal success')
    for s in j['steps']:
        expected='skipped' if s['name']=='Verify actual prior-qualified Apple toolchain and C++20 capability' and 'ubuntu-24.04' in name else 'success'
        need(s['status']=='completed' and s['conclusion']==expected,'exact applicable successful provider gate')
def artifact_shape(a,expected,run,head,branch):
    need(a['id']==expected['id'] and a['name']==expected['name'] and a['digest']==expected['digest'] and a['size_in_bytes']==expected['size'] and a['expired'] is False and a['workflow_run']['id']==run and a['workflow_run']['head_sha']==head and a['workflow_run']['head_branch']==branch,'exact actual artifact metadata')
def verify(d):
    d=pathlib.Path(d);need(d.is_dir() and not d.is_symlink(),'exact metadata directory')
    cohort=os.environ.get('PSDC_C1_COHORT','');need(cohort in {'single-write','small-write','single-point1','single-point8','single-scan1','single-scan8'},'fixed CI matrix cohort')
    green=load(HERE/'source-green.json',SOURCE_GREEN);proof=load(HERE/'pair-proof.json',PAIR_PROOF)
    source_ids={}
    for phase,count in (('focused',4),('full',10)):
        x=green[phase];rid,head,branch,tree=x['run'],x['head'],x['branch'],x['tree']
        run_shape(load(d/(phase+'-run.json')),rid,head,branch)
        jj=load(d/(phase+'-jobs.json'));aa=load(d/(phase+'-artifacts.json'))
        jobs={j['id']:j for j in jj['jobs']};arts={a['id']:a for a in aa['artifacts']}
        need(jj['total_count']==aa['total_count']==len(jobs)==len(arts)==count and set(jobs)=={y['job_id'] for y in x['jobs']} and set(arts)=={y['artifact']['id'] for y in x['jobs']},'exact all applicable source gate inventory')
        cc=load(d/(phase+'-commit.json'));need(cc['sha']==head and cc['tree']['sha']==tree and [q['sha'] for q in cc['parents']]==[BASE],'exact sole source parent')
        for y in x['jobs']:
            j=jobs[y['job_id']];job_shape(j,rid,head,y['name'],y['steps']);artifact_shape(arts[y['artifact']['id']],y['artifact'],rid,head,branch)
            r=y['result'];m=r['mode'];n=3 if phase=='focused' else 9 if m.endswith('sanitize') else 64 if 'macos-latest' in j['name'] else 74
            need(len(r['tests'])==n and len(set(r['tests']))==n and r['after_stream']==r['before_stream']==49028 and r['after_restarts']==r['before_restarts']==4096,'exact actual independent receipt')
            need((r['shared'],r['shared_stream'],r['shared_restarts'])==((0,0,0) if m in ('default','b1') else (14,43010,3584)),'exact ownership witness')
            need(r['faults']==([['cancel','1','16'],['allocation','1','16']] if m=='fault' else []),'exact fault receipt only focused lane')
        source_ids[phase]=sorted(jobs)
    run_shape(load(d/'pair-run.json'),PAIR_RUN,PAIR_HEAD,PAIR_BRANCH)
    pj=load(d/'pair-jobs.json');need(pj['total_count']==len(pj['jobs'])==1 and pj['jobs'][0]['id']==PAIR_JOB,'exact single first attempt compile-only job')
    job_shape(pj['jobs'][0],PAIR_RUN,PAIR_HEAD,'build-pair',['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact qualified source and fixed static oracle','Compile exact OFF and ON pair without launching either executable','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'])
    pa=load(d/'pair-artifacts.json');need(pa['total_count']==len(pa['artifacts'])==1,'exact pair artifact inventory')
    artifact_shape(pa['artifacts'][0],dict(id=ART_ID,name='psdc-c1-exact-matched-pair-build-'+PAIR_HEAD,digest='sha256:'+ZIP_SHA,size=ZIP_SIZE),PAIR_RUN,PAIR_HEAD,PAIR_BRANCH)
    pc=load(d/'pair-commit.json');need(pc['sha']==PAIR_HEAD and pc['tree']['sha']==PAIR_TREE and [q['sha'] for q in pc['parents']]==[green['full']['head']],'exact pair source parent')
    m=proof['manifest'];need(proof['artifact_id']==ART_ID and proof['zip_bytes']==ZIP_SIZE and proof['zip_sha256']==ZIP_SHA and proof['native_executions']==0 and m['source_commit']==PAIR_HEAD and m['source_tree']==PAIR_TREE and m['parent']==green['full']['head'] and m['parent_tree']==green['full']['tree'] and proof['normalized_compile_and_link_equal'] is True and proof['exact_core_dependency_sets_equal'] is True and len(proof['different_core_objects'])==6,'actual exact compile-only pair')
    return dict(kind='psdc-c1-exact-provider-full-source-admission-v1',source_conclusion='success',full_source_qualification=True,cohort=cohort,source_jobs=source_ids,pair_run=PAIR_RUN,pair_job=PAIR_JOB,pair_head=PAIR_HEAD,pair_tree=PAIR_TREE,artifact=ART_ID,zip_sha256=ZIP_SHA,source_green_sha256=SOURCE_GREEN,pair_proof_sha256=PAIR_PROOF,native_executions=0)
if __name__=='__main__':
    need(len(sys.argv)==2,'provider metadata directory only')
    print(json.dumps(verify(sys.argv[1]),sort_keys=True))
