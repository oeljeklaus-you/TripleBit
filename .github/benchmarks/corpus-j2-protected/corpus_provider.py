"""J2 separate current provider authority. Historic raw proof replay never grants current authority."""
from pathlib import Path
import json,sys,time,subprocess,os
import recovery_guard as g
import live_authority as live
import pair_archive as pair
import verify_history as history
import historical_external_review as external
CODE=Path(__file__).resolve(strict=True).parent
RENEWED=Path('/bench-code') if CODE==Path('/bench-db') else CODE.parent/'corpus-j2-renewed'
RENEWED_BUILD_PIN='8a445150acfc815dc2fc6f7ff16af1acdc21e82989d6426fbb7ec0a5c8eb0fbe'
RENEWED_KERNEL_PIN='c1b7700b309e66917d47e8f71280b5e16797edaac1d358db6881c2d635787ef8'
RAW_GROUPS=('renewed_build','renewed_kernel','pair','on_actual','off_actual','on_static','off_static')
META_ONLY_GROUPS={'full_source','stable_stock','current_stock','current_stock_original_attempt','candidate_source_stock','candidate_focused'}
def expected_files():
    p=live.pins()
    g.need(set(p)==set(RAW_GROUPS)|META_ONLY_GROUPS,'exact raw and metadata-only historical source/stock groups')
    g.need(all(len(p[k]['artifacts'])==1 for k in RAW_GROUPS),'exact one raw ZIP per fixed provider group')
    return {k+'.zip':{n:p[k]['artifacts'][0][n] for n in ('id','digest','size_in_bytes')} for k in RAW_GROUPS}
def evaluate_all(stage,moment):
    r=live.evaluate(stage,moment);a=[x for x in r['artifacts'] if x['id']==r['earliest_live_container']][0]
    return {'earliest':{'artifact_id':a['id'],'created_utc':a['created_utc'],'expires_utc':a['expires_utc'],'stage':stage,'observed_utc_epoch_ns':moment,'remaining_ns':a['remaining_ns'],'required_headroom_s':r['required_headroom_s']},'later_artifacts':[{'id':x['id'],'created':x['created_utc'],'expires':x['expires_utc']} for x in r['artifacts'] if x['id']!=a['id']], 'current_benign_authority':r['current_benign_authority'],'current_kernel_qualification':r['current_kernel_qualification'],'historical_original_not_current_authority':r['historical_original_not_current_authority']}
def all_live(stage):
    external.require_authenticated_review()
    return evaluate_all(stage,time.time_ns())
def raw_files(root):
    root=Path(root);g.need(root.resolve(strict=True)==root and not root.is_symlink() and root.is_dir(),'canonical fixed verified provider workspace')
    names=expected_files();g.need({x.name for x in root.iterdir()}==set(names),'exact all current raw artifact containers')
    out={}
    for n,v in names.items():
        b=g.read_regular(root/n,32*g.MIB,v['digest'].split(':')[1]);g.need(len(b)==v['size_in_bytes'],'exact pinned provider ZIP length');out[n]=b
    return out
def renewed_python(script):
    r=subprocess.run([sys.executable,'-B','-c',script],cwd=RENEWED,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=True)
    g.need(r.stderr==b'' and 0<len(r.stdout)<=g.MIB,'exact pure renewed observer independent recheck');return g.unique_json(r.stdout)
def renewed_raw(root):
    # New exact verifier in separate source module process; common historical old verifier untouched.
    text='from pathlib import Path; import json,sys,verify_renewed_raw as p; print(json.dumps(p.verify(*(Path(x).read_bytes() for x in sys.argv[1:]))))'
    paths=[str(root/'renewed_kernel.zip'),str(root/'renewed_build.zip'),str(CODE/'RENEWED-KERNEL-PROOF.json')]
    r=subprocess.run([sys.executable,'-B','-c',text,*paths],cwd=RENEWED,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=True)
    g.need(r.stderr==b'' and 0<len(r.stdout)<=65536,'exact pure renewed kernel revalidation actual evidence')
    return g.unique_json(r.stdout)
def verify_artifacts(root):
    files=raw_files(root);pairfiles=pair.verify_pair(files['pair.zip'],g.read_regular(CODE/'INITIAL-BUILD-B-PAIR-STATIC-PROOF.json',g.MIB,pair.PROOF_SHA))
    nr=renewed_raw(root);g.need(nr['artifact']==18297405093 and nr['actual_renewed_benign_only'] is True and nr['actual_native_product_executed'] is False,'actual renewed current harmless qualification only')
    return files,pairfiles,nr
def expected_history():
    on=g.unique_json(g.read_regular(CODE/'ON-ACTUAL-PROOF.json',g.MIB,history.PINS['on']['prior_proof']))
    off=g.unique_json(g.read_regular(CODE/'OFF-ACTUAL-PROOF.json',g.MIB,history.PINS['off']['prior_proof']))
    g.need(on['offline_verifier']['db_receipt']['classes']==off['offline_verifier']['db_receipt']['classes'] and off['same_analyzed_actual_full_ordinal_class_stream_hashes'] is True,'actual prior exact historical class streams')
    return {'actual_historical_ordinary_and_analyzed_correctness_only':True,'current_launch_authority':False,'on':on['offline_verifier'],'off':off['offline_verifier']}
def verify_history_host(root,on_source,off_source):
    h=history.both({'on':(on_source,root/'on_actual.zip',root/'on_static.zip',CODE/'ON-ACTUAL-PROOF.json'),'off':(off_source,root/'off_actual.zip',root/'off_static.zip',CODE/'OFF-ACTUAL-PROOF.json')})
    g.need(h==expected_history(),'exact full independent historical OFF/ON raw proof replay')
    return h
def expected_candidate_source():
    stable=g.unique_json(g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,external.identity.STABLE_HISTORY_PROOF_SHA))
    current=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-B-SOURCE-STOCK-PROOF.json',g.MIB,external.CANDIDATE_SOURCE_STOCK_SHA))
    focused=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-B-FOCUSED-PROOF.json',g.MIB,external.CANDIDATE_FOCUSED_SHA))
    g.need(stable['commit']==external.identity.STABLE and stable['tree']==external.identity.STABLE_HISTORY_TREE and stable['provider']['run_id']==51893052003 and stable['provider']['all_six_actual_success'] is True and stable['current_launch_authority'] is False and stable['ctest']['160438730657']['count']==57 and stable['ctest']['160438730661']['count']==50 and len(stable['sanitizer']['actual_invocations'])==8 and stable['sanitizer']['engine_pass_marker'] is True and stable['container']['verified_checkpoint_backup_restore_exact_rdf'] is True,'exact historical stable stock raw independent proof')
    g.need(current['kind']=='independent actual inherited stock raw review' and current['status']=='PASS_STOCK_ONLY' and current['run_id']==52967065833 and current['head']==external.identity.PRODUCT_COMMIT and current['tree']==external.identity.PRODUCT_TREE and current['workflow_actual_blob']=='400d60f38585b653ba43669643e69bf5716bd361' and current['artifacts']=={'artifacts':[]},'exact independently reviewed B V4 product-source stock')
    jobs={j['id']:j for j in current['provider_jobs']};raw={j['id']:j for j in current['jobs']}
    success={163993659296,163993659511,163993659616,163993659628};skip={163993660919,164002719768}
    g.need(len(current['provider_jobs'])==len(current['jobs'])==6 and set(jobs)==set(raw)==success|skip and all(jobs[k]['conclusion']==raw[k]['conclusion']=='success' and jobs[k]['run_id']==52967065833 and not raw[k]['bad_steps'] for k in success) and all(jobs[k]['conclusion']==raw[k]['conclusion']=='skipped' and jobs[k]['steps'] is None and raw[k]['steps'] is None for k in skip),'exact four V4 ordinary jobs and zero-step release skips')
    g.need(len(raw[163993659616]['ctest_names'])==74 and len(raw[163993659296]['ctest_names'])==64 and raw[163993659616]['ctest_exact'] is True and raw[163993659296]['ctest_exact'] is True and len(raw[163993659511]['invocations'])==15 and not raw[163993659511]['errors'] and len(raw[163993659628]['witnesses'])==10,'actual V4 raw exact named stock scope')
    q=focused['run'];a=focused['artifact'];w=focused['raw']
    g.need(q['id']==52967065847 and q['head']==external.identity.PRODUCT_COMMIT and q['tree']==external.identity.PRODUCT_TREE and q['run_attempt']==1 and q['conclusion']=='success' and len(focused['jobs'])==1 and focused['jobs'][0]['id']==163993658837 and focused['jobs'][0]['conclusion']=='success' and len(a)==1 and a[0]['id']==18331775104 and a[0]['size']==8468 and a[0]['digest']=='sha256:81afe4e8144375d81a8fa3a7a39212cee81de77924e7b58bbfb9bfa1da68f0d4','exact B V4 focused actual source and artifact')
    g.need(w['identity']['all_21_core_each'] is True and w['identity']['both_verified_before_either_native'] is True and w['identity']['same_job'] is True and w['cleanup']['process_group_absence_verified'] is True and len(w['expected_rows'])==27 and w['expected_rows'][-1]=='natural 1025 2 2 129 129','exact B synthetic-only actual raw focused proof; not performance')
    return {'stable_run':51893052003,'stable_proof_sha256':external.identity.STABLE_HISTORY_PROOF_SHA,'candidate_source_stock_run':52967065833,'candidate_source_stock_proof_sha256':external.CANDIDATE_SOURCE_STOCK_SHA,'candidate_focused_run':52967065847,'candidate_focused_job':163993658837,'candidate_focused_artifact':18331775104,'candidate_focused_proof_sha256':external.CANDIDATE_FOCUSED_SHA,'scope':'actual independently reviewed product-source stock and focused synthetic correctness only; not native launch authority'}
def stock_attempt_record(r):
    return {'id':r['id'],'attempt':r['run_attempt'],'event':r['event'],'head':r['head_sha'],'conclusion':r['conclusion'],'created_at':r['created_at'],'run_started_at':r['run_started_at'],'updated_at':r['updated_at']}
def stock_job_record(j):
    # Independent actual proof hashed provider step rows in the original field order.
    keys=('name','status','conclusion','number','started_at','completed_at')
    steps=[{k:s[k] for k in keys} for s in j['steps']]
    result={}
    for x in steps:result[x['conclusion']]=result.get(x['conclusion'],0)+1
    shaped={k:j[k] for k in ('id','name','conclusion','head_sha','run_id','started_at','completed_at','runner_id','runner_name','labels')}
    return {**shaped,'attempt':j['run_attempt'],'step_count':len(steps),'step_status':result,'steps_sha256':g.sha(json.dumps(steps,ensure_ascii=False,separators=(',',':')).encode('utf-8'))}
def matched_stock_projection(q,p):
    g.need(q['kind']=='Independent actual inherited ordinary stock multi-attempt raw review' and q['status']=='PASS_STOCK_ONLY_MULTI_ATTEMPT' and q['run_id']==52971221723 and q['head']==external.identity.COMPILE_HEAD and q['tree']==external.identity.COMPILE_TREE and q['parent']==external.identity.PRODUCT_COMMIT and q['branch']=='validation/initial-build-restart-reserve-real-uniprot-compile-only-20261231','exact independently reviewed same matched compiler child stock')
    g.need(q['workflow_actual_blob']==q['workflow_parent_actual_blob']=='400d60f38585b653ba43669643e69bf5716bd361' and q['workflow_sha256']==q['workflow_parent_sha256']=='8a5e2cf9550dc39caa5bdaa1e2d15cd6ce17590b037d3d8c17399ccefba824f4' and q['artifacts']=={'total_count':0,'artifacts':[]},'exact unchanged ordinary workflow and no artifacts')
    a,b=p['current_stock_original_attempt'],p['current_stock']
    g.need(a['commit']==b['commit']=={'sha':external.identity.COMPILE_HEAD,'tree':external.identity.COMPILE_TREE,'parents':[external.identity.PRODUCT_COMMIT]} and a['artifacts']==b['artifacts']==[],'same exact child source and no artifacts either attempt')
    g.need(q['provider_attempts']==[stock_attempt_record(a['run']),stock_attempt_record(b['attempt2_run'])] and a['run']['run_attempt']==1 and a['run']['conclusion']=='failure' and b['run']['run_attempt']==b['attempt2_run']['run_attempt']==2 and b['run']['conclusion']==b['attempt2_run']['conclusion']=='success','exact original failed and compensating terminal run; actual explicit attempt2 metadata')
    g.need(q['provider_jobs_attempt1']==[stock_job_record(j) for j in a['jobs']] and q['provider_jobs_attempt2']==[stock_job_record(j) for j in b['jobs']],'exact both six-job provider projections and full provider step digests')
    aj={j['id']:j for j in a['jobs']};bj={j['id']:j for j in b['jobs']}
    original={164007428722,164007429093,164007429132};cancel=164007428936;mac=164016574083;skips1={164007431895,164016190076};skips2={164016576251,164030775377};mirrors={164007428722:164016575705,164007429093:164016636444,164007429132:164016577430}
    g.need(set(aj)==original|{cancel}|skips1 and set(bj)==set(mirrors.values())|{mac}|skips2 and aj[cancel]['name']=='build (macos-latest)' and aj[cancel]['conclusion']=='cancelled' and aj[cancel]['steps']==[] and q['attempt1_preserved_failure']=='Original macOS job 164007428936 cancelled with zero steps; run attempt 1 concluded failure. No original macOS pass claimed.','original zero-step Mac cancellation is not an original success')
    g.need(all(aj[k]['conclusion']=='skipped' and aj[k]['steps']==[] for k in skips1) and all(bj[k]['conclusion']=='skipped' and bj[k]['steps']==[] for k in skips2),'both release/publish skips zero steps')
    g.need(bj[mac]['name']==aj[cancel]['name'] and bj[mac]['conclusion']=='success' and len(bj[mac]['steps'])==72 and bj[mac]['started_at']>=b['attempt2_run']['run_started_at'] and bj[mac]['started_at']>aj[cancel]['completed_at'] and bj[mac]['completed_at']<=b['attempt2_run']['updated_at'],'only actual new Mac after original cancellation')
    carried=[]
    for x,y in mirrors.items():
        left,right=aj[x],bj[y]
        g.need(left['run_attempt']==1 and right['run_attempt']==2 and left['conclusion']==right['conclusion']=='success' and all(left[k]==right[k] for k in left if k not in ('id','run_attempt')) and left['completed_at']<b['attempt2_run']['run_started_at'],'exact carried-forward mirror, not new independent execution')
        carried.append({'name':left['name'],'original':x,'mirror':y,'same_steps':True,'same_runner':True,'same_labels':True,'same_start_finish':True,'completed_before_attempt2_start':True,'classification':'carried original success; not fresh execution'})
    g.need(q['carried_successes']==carried,'exact immutable carried original success classification')
    raw={x['id']:x for x in q['jobs']}
    g.need(len(q['jobs'])==len(raw)==4 and set(raw)==original|{mac} and all(raw[k]['attempt']==(2 if k==mac else 1) and not raw[k]['raw_error_lines'] and raw[k]['raw_checkout_head'].endswith(' '+external.identity.COMPILE_HEAD) and type(raw[k]['log']['size']) is int and raw[k]['log']['size']>0 and g.shape(raw[k]['log']['sha256']) for k in raw),'exact four independently reviewed actual raw log witnesses only; skip and mirror logs never new runs')
    for k,n in ((164007429132,74),(mac,64)):
        v=raw[k];g.need(v['ctest_exact'] is True and v['order_and_count_equal_prior_current_stock'] is True and len(v['ctest_names'])==len(set(v['ctest_names']))==n and '100% tests passed out of '+str(n) in v['ctest_all_passed_summary'],'exact Linux/Mac raw named test coverage')
    g.need(raw[164007428722]['exact_prior_named_inventory'] is True and len(raw[164007428722]['invocations'])==15 and len(raw[164007428722]['witnesses'])==11 and raw[164007429093]['exact_prior_named_inventory'] is True and len(raw[164007429093]['witnesses'])==10,'exact actual sanitizer and container raw witnesses')
    return {'matched_stock_run':52971221723,'matched_stock_proof_sha256':external.CURRENT_STOCK_SHA,'status':'PASS_STOCK_ONLY_MULTI_ATTEMPT','original_attempt_full_success':False,'original_success_ids':sorted(original),'original_cancelled_mac_id':cancel,'actual_compensating_mac_id':mac,'carried_successes':carried,'artifact_count':0,'current_launch_authority':False}
def expected_stock():
    q=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-B-CURRENT-STOCK-PROOF.json',g.MIB,external.CURRENT_STOCK_SHA))
    return {**expected_candidate_source(),**matched_stock_projection(q,live.pins())}
def verify_compact_proof(raw):
    x=g.unique_json(raw);context=external.require_authenticated_review()
    g.need(raw==g.canon(x)+b'\n' and set(x)=={'kind','provider','expiry_before','expiry_after','renewed','historical','stock','runtime_source_sha256','new_native_executed','real_corpus_used'} and x['kind']=='initial-build-b-current-provider-v1' and x['provider']==live.compact() and x['historical']==expected_history() and x['stock']==expected_stock() and x['runtime_source_sha256']==context['sha256'] and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact distinct current provider and historical evidence')
    b=x['expiry_before']['earliest']['observed_utc_epoch_ns'];a=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',b) and x['expiry_after']==evaluate_all('batch',a) and b<=a,'provider exact current UTC')
    return x
def prepare_host(root,meta,proof_path,on_source,off_source):
    root=Path(root).resolve(strict=True);meta=Path(meta).resolve(strict=True);proof_path=Path(proof_path)
    before=all_live('batch');context=external.require_authenticated_review()
    m={k:{n:g.unique_json(g.read_regular(meta/(k+'-'+n+'.json'),g.MIB)) for n in (('run','jobs','artifacts','commit','attempt2_run','attempt2_jobs') if k=='current_stock' else ('run','jobs','artifacts','commit'))} for k in live.pins()}
    prov=live.verify_meta(m);files,pairfiles,nr=verify_artifacts(root);historical=verify_history_host(root,on_source,off_source)
    result={'kind':'initial-build-b-current-provider-v1','provider':prov,'expiry_before':before,'expiry_after':all_live('batch'),'renewed':nr,'historical':historical,'stock':expected_stock(),'runtime_source_sha256':context['sha256'],'new_native_executed':False,'real_corpus_used':False}
    b=g.canon(result)+b'\n';g.need(verify_compact_proof(b)==result,'exact issued current provider proof');g.write_new(proof_path,b);proof_path.chmod(0o400)
    return g.sha(b)
def verify_arm_provider(root,record,role,binary_path):
    # Arm repeats exact static+current renewed raw and binds all historical raw bytes by full ZIP hash.
    # Historical raw replay was observed on host and exact result compared to independent prior proof.
    x=verify_compact_proof(record);_,p,n=verify_artifacts(root);g.need(n==x['renewed'],'current exact renewed actual gate witness')
    g.need(type(role) is str and role in ('control','candidate'),'fixed admitted external role')
    expected=pair.PINS['binaries'][role];b=g.read_regular(binary_path,pair.MEMBER_CAP,expected['sha256'])
    g.need(len(b)==expected['bytes'] and b==p[role+'/uniprot-version-read'],'exact external-role-bound product binary')
    return True
