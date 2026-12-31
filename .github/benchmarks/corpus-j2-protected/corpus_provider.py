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
PRIOR_COUNT_STOCK_SHA='8de0e5889cfb895946ffc6705ecb0b62af15351ba1042bf5d19d85f2d40100bc'
RAW_GROUPS=('renewed_build','renewed_kernel','pair','on_actual','off_actual','on_static','off_static')
META_ONLY_GROUPS={'full_source','stable_stock','prior_count_stock','current_stock'}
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
    files=raw_files(root);pairfiles=pair.verify_pair(files['pair.zip'],g.read_regular(CODE/'MANDATORY-COUNT-PAIR-STATIC-PROOF.json',g.MIB,pair.PROOF_SHA),g.read_regular(CODE/'MANDATORY-COUNT-SECOND-STATIC-PROOF.json',g.MIB,pair.identity.SECOND_PROJECTION_SHA))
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
def prior_historical_stock():
    stable=g.unique_json(g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,external.identity.STABLE_HISTORY_PROOF_SHA))
    current=g.unique_json(g.read_regular(CODE/'HISTORICAL-COUNT-CURRENT-STOCK-PROOF.json',g.MIB,PRIOR_COUNT_STOCK_SHA))
    g.need(stable['commit']==external.identity.STABLE and stable['tree']=='69bcd04f145dcfdce314ad38c4e72d7542dc3647' and stable['provider']['run_id']==51893052003 and stable['provider']['all_six_actual_success'] is True and stable['current_launch_authority'] is False and stable['ctest']['160438730657']['count']==57 and stable['ctest']['160438730661']['count']==50 and len(stable['sanitizer']['actual_invocations'])==8 and stable['sanitizer']['engine_pass_marker'] is True and stable['container']['verified_checkpoint_backup_restore_exact_rdf'] is True,'exact historical stable stock raw independent proof')
    g.need(current['kind']=='independent actual inherited stock raw review' and current['status']=='PASS_STOCK_ONLY' and current['run_id']==52959984530 and current['head']=='7ce5406c7a1d53ed7330e9a7d0f78c8ee3d76016' and current['tree']=='b3724ed0831a6457d016bae829b1dbe1767fb3ab' and current['parent']==external.identity.CURRENT and current['workflow_actual_blob']=='400d60f38585b653ba43669643e69bf5716bd361' and current['artifacts']=={'artifacts':[]} and current['prior_historical_hold']=='UNCHANGED','exact actual current inherited stock raw proof scope')
    g.need(current['dedicated_compiler_proof']['run_id']==52959984573 and current['dedicated_compiler_proof']['artifact_id']==18327437819 and current['dedicated_compiler_proof']['sha256']=='5e5f2985bef87987338d773cf750d817fc33fc7eb0f56a24399fff3c2ab8da78','exact separate actual compiler proof identity')
    jobs={j['id']:j for j in current['provider_jobs']};raw={j['id']:j for j in current['jobs']}
    ids={163970203584,163970203861,163970203988,163970204003,163970205460,163980484906};success={163970203584,163970203861,163970203988,163970204003};skip=ids-success
    g.need(len(current['provider_jobs'])==len(current['jobs'])==6 and set(jobs)==set(raw)==ids and all(jobs[k]['conclusion']==raw[k]['conclusion']=='success' and jobs[k]['run_id']==52959984530 and not raw[k]['bad_steps'] for k in success) and all(jobs[k]['conclusion']==raw[k]['conclusion']=='skipped' and jobs[k]['steps'] is None and raw[k]['steps'] is None for k in skip),'exact four current stock jobs and zero-step release/publish skips')
    g.need(len(raw[163970203988]['ctest_names'])==74 and len(raw[163970203584]['ctest_names'])==64 and raw[163970203988]['ctest_exact'] is True and raw[163970203584]['ctest_exact'] is True and len(raw[163970203861]['invocations'])==15 and not raw[163970203861]['errors'] and len(raw[163970204003]['witnesses'])==10,'actual independently reviewed current stock exact named scope')
    return {'stable_run':51893052003,'stable_proof_sha256':external.identity.STABLE_HISTORY_PROOF_SHA,'current_run':52959984530,'current_proof_sha256':PRIOR_COUNT_STOCK_SHA,'scope':'actual independently reviewed product stock only; not native launch authority'}

def expected_stock():
    external.require_final_pins()
    prior=prior_historical_stock()
    current=g.unique_json(g.read_regular(CODE/'MANDATORY-COUNT-CURRENT-STOCK-PROOF.json',g.MIB,external.CURRENT_STOCK_SHA))
    g.need(current['kind']=='expanded-uniprot-active-stock-proof-projection-v1' and current['status']=='ACTUAL_STOCK_RAW_PASS' and current['raw_proof']=={'bytes':43836,'sha256':external.CURRENT_STOCK_RAW_SHA} and current['run']=={'id':53035203157,'attempt':1,'conclusion':'success','event':'push'} and current['prior_stock_not_active'] is True and current['native_authority'] is False and current['performance_claim'] is False,'exact independently audited expanded ordinary stock proof projection')
    src=current['source']
    g.need(src['head']==external.identity.COMPILE_HEAD and src['tree']==external.identity.COMPILE_TREE and src['parent']==external.identity.CURRENT and src['parent_tree']=='109d22dd74be764bb604a05f738b98ec49ecacb1' and src['branch']=='validation/mandatory-count-sink-uniprot-expanded-compile-only-20270101' and src['workflow_actual']=='.github/workflows/ci.yml' and src['inherited_workflows_equal'] is True and current['artifacts']=={'total_count':0,'artifacts':[]},'exact expanded current source and ordinary stock, no release artifact')
    g.need({'path':'.github/workflows/ci.yml','sha':'400d60f38585b653ba43669643e69bf5716bd361'} in src['inherited_workflows'] and len(src['inherited_workflows'])==6 and src['new_workflow']==[{'path':'.github/workflows/mandatory-count-sink-uniprot-expanded-compile-only.yml','sha':'2a14ae6dab8319ccaed8b2cbba3b6b7ba72ad9e9'}],'exact ordinary and separate dedicated compiler workflow')
    provider=live.pins()['current_stock'];projection=json.dumps(provider,sort_keys=True,separators=(',',':')).encode('ascii')
    g.need(g.sha(projection)==current['provider_projection_sha256'] and len(projection)==current['provider_projection_canonical_bytes'] and provider['run']['id']==53035203157 and provider['commit']=={'sha':src['head'],'tree':src['tree'],'parents':[src['parent']]} and provider['artifacts']==[],'exact current live provider projection and proof source')
    expected={164221034426:('container',7),164221034706:('build (macos-latest)',72),164221034741:('build (ubuntu-latest)',75),164221034808:('sanitizer',5)}
    skip={164221036177:'release-artifacts',164231067807:'publish-release'}
    jobs={j['id']:j for j in current['provider_jobs']};raw={j['id']:j for j in current['actual_jobs']};livejobs={j['id']:j for j in provider['jobs']}
    g.need(len(jobs)==6 and len(raw)==4 and len(livejobs)==6 and set(jobs)==set(livejobs)==set(expected)|set(skip) and set(raw)==set(expected),'exact four actual stock jobs and two release skips')
    for k,(name,count) in expected.items():
        j,r,l=jobs[k],raw[k],livejobs[k]
        g.need(j['name']==r['name']==l['name']==name and j['conclusion']==l['conclusion']=='success' and j['step_count']==len(l['steps'])==count and r['raw_checkout_head'] is True and type(r['errors']) is int and r['errors']==0 and external.identity.shape(r['raw_log']['sha256']),'actual exact stock step and source evidence')
    for k,name in skip.items():
        g.need(jobs[k]['name']==livejobs[k]['name']==name and jobs[k]['conclusion']==livejobs[k]['conclusion']=='skipped' and type(jobs[k]['step_count']) is int and jobs[k]['step_count']==0 and livejobs[k]['steps']==[],'exact zero-step release skip')
    for k,count in ((164221034706,64),(164221034741,74)):
        r=raw[k];g.need(type(r['ctest_count']) is int and r['ctest_count']==count and r['ctest_exact'] is r['ctest_ordinals_exact'] is True and external.identity.shape(r['ctest_names_sha256']),'exact ordered named CTest witness')
    r=raw[164221034808];g.need(r['invocations']==15 and r['witnesses']==11 and r['exact_invocation_count'] is r['exact_prior_named_inventory'] is True and external.identity.shape(r['invocations_sha256']) and external.identity.shape(r['witnesses_sha256']),'exact sanitizer15+11 raw witness')
    r=raw[164221034426];g.need(r['witnesses']==10 and r['exact_prior_named_inventory'] is True and external.identity.shape(r['witnesses_sha256']),'exact container10 raw witness')
    return {'prior_historical_stock':prior,'current_run':53035203157,'current_proof_sha256':external.CURRENT_STOCK_SHA,'current_private_raw_proof_sha256':external.CURRENT_STOCK_RAW_SHA,'scope':'actual independently reviewed expanded ordinary stock only; not native launch authority'}

def verify_compact_proof(raw):
    x=g.unique_json(raw);context=external.require_authenticated_review()
    g.need(raw==g.canon(x)+b'\n' and set(x)=={'kind','provider','expiry_before','expiry_after','renewed','historical','stock','runtime_source_sha256','new_native_executed','real_corpus_used'} and x['kind']=='mandatory-count-sink-current-provider-v1' and x['provider']==live.compact() and x['historical']==expected_history() and x['stock']==expected_stock() and x['runtime_source_sha256']==context['sha256'] and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact distinct current provider and historical evidence')
    b=x['expiry_before']['earliest']['observed_utc_epoch_ns'];a=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',b) and x['expiry_after']==evaluate_all('batch',a) and b<=a,'provider exact current UTC')
    return x
def prepare_host(root,meta,proof_path,on_source,off_source):
    root=Path(root).resolve(strict=True);meta=Path(meta).resolve(strict=True);proof_path=Path(proof_path)
    before=all_live('batch');context=external.require_authenticated_review()
    m={k:{n:g.unique_json(g.read_regular(meta/(k+'-'+n+'.json'),g.MIB)) for n in ('run','jobs','artifacts','commit')} for k in live.pins()}
    prov=live.verify_meta(m);files,pairfiles,nr=verify_artifacts(root);historical=verify_history_host(root,on_source,off_source)
    result={'kind':'mandatory-count-sink-current-provider-v1','provider':prov,'expiry_before':before,'expiry_after':all_live('batch'),'renewed':nr,'historical':historical,'stock':expected_stock(),'runtime_source_sha256':context['sha256'],'new_native_executed':False,'real_corpus_used':False}
    b=g.canon(result)+b'\n';g.need(verify_compact_proof(b)==result,'exact issued current provider proof');g.write_new(proof_path,b);proof_path.chmod(0o400)
    return g.sha(b)
def verify_arm_provider(root,record,role,binary_path):
    # Arm repeats exact static+current renewed raw and binds all historical raw bytes by full ZIP hash.
    # Historical raw replay was observed on host and exact result compared to independent prior proof.
    x=verify_compact_proof(record);_,p,n=verify_artifacts(root);g.need(n==x['renewed'],'current exact renewed actual gate witness')
    g.need(type(role) is str and role in ('control','candidate'),'fixed admitted external role')
    expected=pair.PINS['binaries'][role];b=g.read_regular(binary_path,pair.MEMBER_CAP,expected['sha256'])
    g.need(len(b)==expected['bytes'] and b==p[pair.identity.ROLE_FOLDER[role]+'/uniprot-count-expanded'],'exact external-role-bound product binary')
    return True
