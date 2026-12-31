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
META_ONLY_GROUPS={'full_source','stable_stock','current_stock','candidate_source_stock','candidate_focused'}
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
    files=raw_files(root);pairfiles=pair.verify_pair(files['pair.zip'],g.read_regular(CODE/'INITIAL-BUILD-A-PAIR-STATIC-PROOF.json',g.MIB,pair.PROOF_SHA))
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
    current=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-A-SOURCE-STOCK-PROOF.json',g.MIB,external.CANDIDATE_SOURCE_STOCK_SHA))
    focused=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-A-FOCUSED-PROOF.json',g.MIB,external.CANDIDATE_FOCUSED_SHA))
    g.need(stable['commit']==external.identity.STABLE and stable['tree']==external.identity.STABLE_HISTORY_TREE and stable['provider']['run_id']==51893052003 and stable['provider']['all_six_actual_success'] is True and stable['current_launch_authority'] is False and stable['ctest']['160438730657']['count']==57 and stable['ctest']['160438730661']['count']==50 and len(stable['sanitizer']['actual_invocations'])==8 and stable['sanitizer']['engine_pass_marker'] is True and stable['container']['verified_checkpoint_backup_restore_exact_rdf'] is True,'exact historical stable stock raw independent proof')
    g.need(current['kind']=='independent actual inherited ordinary stock raw review' and current['status']=='PASS_STOCK_ONLY' and current['run_id']==52967073232 and current['head']==external.identity.PRODUCT_COMMIT and current['tree']==external.identity.PRODUCT_TREE and current['workflow_actual_blob']=='400d60f38585b653ba43669643e69bf5716bd361' and current['workflow_parent_actual_blob']==current['workflow_actual_blob'] and current['provider_run']=={'event':'push','attempt':1,'conclusion':'success'} and current['artifacts']=={'artifacts':[]},'exact independently reviewed A V4 product-source stock')
    jobs={j['id']:j for j in current['provider_jobs']};raw={j['id']:j for j in current['jobs']}
    success={163993681990,163993682309,163993682323,163993682517};skip={163993684937,164005891570}
    g.need(len(current['provider_jobs'])==6 and len(current['jobs'])==4 and set(jobs)==success|skip and set(raw)==success and all(jobs[k]['conclusion']=='success' and jobs[k]['run_id']==52967073232 and jobs[k]['head_sha']==external.identity.PRODUCT_COMMIT and raw[k]['raw_error_lines']==[] and raw[k]['raw_checkout_head'].endswith(' '+external.identity.PRODUCT_COMMIT) for k in success) and all(jobs[k]['conclusion']=='skipped' and jobs[k]['run_id']==52967073232 and jobs[k]['head_sha']==external.identity.PRODUCT_COMMIT and jobs[k]['step_count']==0 and jobs[k]['step_status']=={} for k in skip),'exact four V4 ordinary raw jobs and zero-step release skips')
    g.need(len(raw[163993681990]['ctest_names'])==74 and len(raw[163993682323]['ctest_names'])==64 and raw[163993681990]['ctest_exact'] is True and raw[163993682323]['ctest_exact'] is True and raw[163993681990]['order_and_count_equal_prior_current_stock'] is True and raw[163993682323]['order_and_count_equal_prior_current_stock'] is True and len(raw[163993682517]['invocations'])==15 and len(raw[163993682517]['witnesses'])==11 and raw[163993682517]['exact_prior_named_inventory'] is True and len(raw[163993682309]['witnesses'])==10 and raw[163993682309]['exact_prior_named_inventory'] is True,'actual V4 raw exact named stock scope')
    q=focused['run'];a=focused['artifact'];w=focused['raw'];j=focused['job']
    g.need(focused['status']=='INDEPENDENT_ACTUAL_FOCUSED_CORRECTNESS_RAW_PASS' and q['id']==52967073298 and q['head']==external.identity.PRODUCT_COMMIT and focused['commit']['sha']==external.identity.PRODUCT_COMMIT and focused['commit']['tree']==external.identity.PRODUCT_TREE and q['attempt']==1 and q['conclusion']=='success' and j['id']==163993684104 and all(s['conclusion']=='success' for s in j['steps']) and a['id']==18330583792 and a['size']==8304 and a['digest']=='sha256:c0554a2fd3a8d12a2c69a0c0161e1d88b06dcf1a294a6a4233a55eb4db991867' and w['archive']=={'bytes':8304,'sha256':'c0554a2fd3a8d12a2c69a0c0161e1d88b06dcf1a294a6a4233a55eb4db991867'},'exact A V4 focused actual source and artifact')
    g.need(w['identity']['all_21_core_each'] is True and w['identity']['both_verified_before_either_native'] is True and w['identity']['same_job'] is True and w['cleanup']=={'native_group_started':True,'process_group_absence_verified':True,'static_absent':True,'static_rebuild_complete':True,'work_absent':True} and w['summary']=={'benchmark':False,'cleanup_verified':True,'off_on_exact':True,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'} and set(w['roles'])=={'off','on'},'exact A synthetic-only actual identity and cleanup; not performance')
    for role in ('off','on'):
        r=w['roles'][role];g.need(r['valid']==14 and r['invalid']==6 and r['exit']==0 and r['stderr_bytes']==0 and r['stdout']=={'bytes':414,'sha256':'a39a1bbf11bcb34de02ed1560213d1ef44447e989425c0e1367369124e4c86f7'} and r['binary']==w['identity'][role] and r['process_group']['absence_verified'] is True and r['process_group']['leader_reaped'] is True and r['process_group']['status']=='CLEAN','exact A 14 valid/6 malformed synthetic receipts')
    return {'stable_run':51893052003,'stable_proof_sha256':external.identity.STABLE_HISTORY_PROOF_SHA,'candidate_source_stock_run':52967073232,'candidate_source_stock_proof_sha256':external.CANDIDATE_SOURCE_STOCK_SHA,'candidate_focused_run':52967073298,'candidate_focused_job':163993684104,'candidate_focused_artifact':18330583792,'candidate_focused_proof_sha256':external.CANDIDATE_FOCUSED_SHA,'scope':'actual independently reviewed product-source stock and focused synthetic correctness only; not native launch authority'}
def expected_stock():
    source=expected_candidate_source()
    current=g.unique_json(g.read_regular(CODE/'INITIAL-BUILD-A-CURRENT-STOCK-PROOF.json',g.MIB,external.CURRENT_STOCK_SHA))
    g.need(current['kind']=='independent actual inherited ordinary stock raw review' and current['status']=='PASS_STOCK_ONLY' and current['run_id']==52971791954 and current['head']==external.identity.COMPILE_HEAD and current['tree']==external.identity.COMPILE_TREE and current['workflow_actual_blob']=='400d60f38585b653ba43669643e69bf5716bd361' and current['workflow_parent_actual_blob']==current['workflow_actual_blob'] and current['provider_run']=={'event':'push','attempt':1,'conclusion':'success'} and current['artifacts']=={'total_count':0,'artifacts':[]} and current['parent']==external.identity.PRODUCT_COMMIT,'exact independently reviewed A matched child stock')
    jobs={j['id']:j for j in current['provider_jobs']};raw={j['id']:j for j in current['jobs']}
    success={164009333629,164009333547,164009333510,164009332931};skip={164009335147,164021489507}
    g.need(len(current['provider_jobs'])==6 and len(current['jobs'])==4 and set(jobs)==success|skip and set(raw)==success and all(jobs[k]['conclusion']=='success' and jobs[k]['run_id']==52971791954 and jobs[k]['head_sha']==external.identity.COMPILE_HEAD and raw[k]['raw_error_lines']==[] and raw[k]['raw_checkout_head'].endswith(' '+external.identity.COMPILE_HEAD) for k in success) and all(jobs[k]['conclusion']=='skipped' and jobs[k]['run_id']==52971791954 and jobs[k]['head_sha']==external.identity.COMPILE_HEAD and jobs[k]['step_count']==0 and jobs[k]['step_status']=={} for k in skip),'exact four matched ordinary raw jobs and zero-step release skips')
    g.need(len(raw[164009333629]['ctest_names'])==74 and len(raw[164009333510]['ctest_names'])==64 and raw[164009333629]['ctest_exact'] is True and raw[164009333510]['ctest_exact'] is True and raw[164009333629]['order_and_count_equal_prior_current_stock'] is True and raw[164009333510]['order_and_count_equal_prior_current_stock'] is True and len(raw[164009332931]['invocations'])==15 and len(raw[164009332931]['witnesses'])==11 and raw[164009332931]['exact_prior_named_inventory'] is True and len(raw[164009333547]['witnesses'])==10 and raw[164009333547]['exact_prior_named_inventory'] is True,'actual matched raw exact named stock scope')
    return {**source,'current_run':52971791954,'current_proof_sha256':external.CURRENT_STOCK_SHA,'scope':'actual independently reviewed matched child stock and product-source stock/focused synthetic correctness only; not native launch authority'}
def verify_compact_proof(raw):
    x=g.unique_json(raw);context=external.require_authenticated_review()
    g.need(raw==g.canon(x)+b'\n' and set(x)=={'kind','provider','expiry_before','expiry_after','renewed','historical','stock','runtime_source_sha256','new_native_executed','real_corpus_used'} and x['kind']=='initial-build-a-current-provider-v1' and x['provider']==live.compact() and x['historical']==expected_history() and x['stock']==expected_stock() and x['runtime_source_sha256']==context['sha256'] and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact distinct current provider and historical evidence')
    b=x['expiry_before']['earliest']['observed_utc_epoch_ns'];a=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',b) and x['expiry_after']==evaluate_all('batch',a) and b<=a,'provider exact current UTC')
    return x
def prepare_host(root,meta,proof_path,on_source,off_source):
    root=Path(root).resolve(strict=True);meta=Path(meta).resolve(strict=True);proof_path=Path(proof_path)
    before=all_live('batch');context=external.require_authenticated_review()
    m={k:{n:g.unique_json(g.read_regular(meta/(k+'-'+n+'.json'),g.MIB)) for n in ('run','jobs','artifacts','commit')} for k in live.pins()}
    prov=live.verify_meta(m);files,pairfiles,nr=verify_artifacts(root);historical=verify_history_host(root,on_source,off_source)
    result={'kind':'initial-build-a-current-provider-v1','provider':prov,'expiry_before':before,'expiry_after':all_live('batch'),'renewed':nr,'historical':historical,'stock':expected_stock(),'runtime_source_sha256':context['sha256'],'new_native_executed':False,'real_corpus_used':False}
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
