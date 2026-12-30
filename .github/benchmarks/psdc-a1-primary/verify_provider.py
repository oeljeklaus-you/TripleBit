"""Authenticate exact Linux correctness and compile-only pair provider records, no native."""
import hashlib,json,pathlib,re,sys
HERE=pathlib.Path(__file__).resolve().parent
SOURCE_GREEN='572b68149bac050d75fde93800f948394701c12eb7142c3d2ffd6b6749a2a609'
PAIR_PROOF='9d8cee06b0b24dac220bed39646665b5cd17ebc3f4d3bd1f5f8d206e188c6ed6'
CORRECT_RUN=52677669399;CORRECT_HEAD='5e15046e0be5546d3573b103ca7501d9df6f5122';CORRECT_TREE='d98aa2d7508112c39899de9b666368cfe7cbf0f2'
CORRECT_BRANCH='validation/psdc-a1-shared-buckets-cacheaudit-20261230'
PAIR_RUN=52680353666;PAIR_JOB=163032672043;PAIR_HEAD='5835989207f40e846f0c9dfd3ec82c1e105eee93';PAIR_TREE='d599511bc0cabac4cdfcb7ce53c92c605b4301c7'
PAIR_BRANCH='validation/psdc-a1-matched-pair-compilefix-20261230';ART_ID=18212315783;ZIP_SHA='cb38f84b5c0cd6ebc3a3c3b7821068c03ae615b4ac3d9ecbb3166d4214b8e66c';ZIP_SIZE=2329326
def need(x,m):
    if not x:raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(pairs):
    d={}
    for k,v in pairs:need(k not in d,'duplicate provider JSON key');d[k]=v
    return d
def load(p,pin=None):
    need(p.is_file() and not p.is_symlink(),'regular exact metadata file');b=p.read_bytes();need(0<len(b)<=8*1024*1024 and (pin is None or sha(b)==pin),'bounded exact provider/source JSON')
    return json.loads(b,object_pairs_hook=unique)
def run_shape(x,id_,head,branch):
    need(x['id']==id_ and x['head_sha']==head and x['head_branch']==branch and x['event']=='push' and x['run_attempt']==1,'exact provider first attempt run')
def verify(d):
    d=pathlib.Path(d);need(d.is_dir() and not d.is_symlink(),'exact metadata directory')
    green=load(HERE/'source-green.json',SOURCE_GREEN);proof=load(HERE/'pair-proof.json',PAIR_PROOF)
    need(green['run_id']==CORRECT_RUN and green['head']==CORRECT_HEAD and green['tree']==CORRECT_TREE and green['linux_measurement_only'] is True and green['mac_integration_required'] is True,'exact reviewed Linux source qualification')
    correct=load(d/'correct-run.json');run_shape(correct,CORRECT_RUN,CORRECT_HEAD,CORRECT_BRANCH)
    need(correct['status']=='completed' and correct['conclusion']=='failure','exact historical source run failure preserved; only four Linux gates qualified')
    cj=load(d/'correct-jobs.json');need(cj['total_count']==7 and len(cj['jobs'])==7,'exact correctness matrix inventory')
    jobs={j['id']:j for j in cj['jobs']};need(len(jobs)==7,'distinct job IDs')
    mac_modes={163023846788:'off',163023847095:'on',163023847319:'combo'};macids=set(mac_modes)
    linux_ids={x['job_id'] for x in green['linux']};need(linux_ids=={163023847300,163023847167,163023847133,163023847220} and set(jobs)==linux_ids|macids,'exact four Linux and three portable lane IDs')
    ca=load(d/'correct-artifacts.json');artifacts={x['id']:x for x in ca['artifacts']}
    need(ca['total_count']==4 and len(artifacts)==4,'exact four Linux success artifacts only')
    for item in green['linux']:
        j=jobs[item['job_id']];need(j['name']==item['name'] and j['run_id']==CORRECT_RUN and j['head_sha']==CORRECT_HEAD and j['status']=='completed' and j['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual Linux all applicable gates success')
        expected=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact parent, source scope and private bucket access audit','Build with uniform core ABI and scalar alternate','Exact CTest inventory, run all ordinary tests or pinned sanitizer subset once','Require exact native test success and identity witness','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
        need([s['name'] for s in j['steps']]==expected,'exact Linux source gate steps')
        prior=item['artifact'];a=artifacts[prior['id']]
        need(a['digest']==prior['digest'] and a['size_in_bytes']==prior['size'] and a['expired'] is False and a['workflow_run']['id']==CORRECT_RUN and a['workflow_run']['head_sha']==CORRECT_HEAD,'exact actual Linux artifact identity')
        r=item['result'];need(r['tests_passed']==(10 if r['sanitizer'] else 75) and r['total_payloads']==8 and r['old_rows']==8713 and r['compressed_stream_bytes']==51328,'exact root-observed correctness receipt')
        need((r['shared_payloads'],r['shared_rows'],r['shared_stream_bytes'])==((0,0,0) if r['mode']=='off' else (7,7624,44913)),'exact physical owner/logical stream witness')
    # The obsolete Mac gates are historically failed/canceled; never reclassify them.
    for id_,mode in mac_modes.items():
        j=jobs[id_]
        need(j['name']==f'correctness (mac-release-{mode}, macos-15, {mode}, false)' and j['run_id']==CORRECT_RUN and j['head_sha']==CORRECT_HEAD and j['status']=='completed','historical Mac lane identity')
        need(j['conclusion']==('cancelled' if mode=='off' else 'failure'),'preserve historical Mac terminal outcome')
        if mode=='off':need(not j.get('steps'),'old OFF no steps')
        else:need(j['steps'][2]['name']=='Exact parent, source scope and private bucket access audit' and j['steps'][2]['conclusion']=='failure' and j['steps'][3]['conclusion']=='skipped','old Mac failure before build')
    portable=green['portable'];need(portable['same_source_bytes'] is True and portable['pair_cmake_base_exact'] is True and len(portable['product_test_pins'])==7 and len(portable['test_inventory'])==65,'exact independent portable source/test parity proof')
    mac_proof={}
    # Two actual proved portable successes on Mac26; old ON canceled. Separate exact compensation ON passed.
    PORTABLE=[
       ('mac26',52692521744,'d6dd171a2fc9b93e6a4836fee0c11ac2ff8eae59','6b4723c0802520689632a0d0b3f215cd30231f28','validation/psdc-a1-shared-buckets-mac26-toolchain-20261230','failure',{'off':163072418223,'combo':163072418637},163072418693),
       ('macon',52703948895,'19d7fdc69b4ea38da76827345c7ceabceed1cc52','03dfbc80cf4a01ece3b80181bf81751c04548b39','validation/psdc-a1-shared-buckets-mac26-on-only-20261230','success',{'on':163109767031},None)]
    for prefix,runid,head,tree,branch,conclusion,modes,cancelled in PORTABLE:
        run=load(d/(prefix+'-run.json'));run_shape(run,runid,head,branch)
        need(run['status']=='completed' and run['conclusion']==conclusion,'exact separate Mac run conclusion; no macro waiver')
        commit=load(d/(prefix+'-commit.json'))
        need(commit['sha']==head and commit['tree']['sha']==tree and [p['sha'] for p in commit['parents']]==['0e58d233a9469933db5e0aff179f9ef7f19d9efb'],'exact same-source independent Mac sole parent and tree')
        jdoc=load(d/(prefix+'-jobs.json'));inventory={j['id']:j for j in jdoc['jobs']}
        wanted=set(modes.values())|({cancelled} if cancelled is not None else set())
        need(jdoc['total_count']==len(wanted) and len(jdoc['jobs'])==len(wanted) and set(inventory)==wanted,'exact portable job matrix')
        if cancelled is not None:
            j=inventory[cancelled];need(j['conclusion']=='cancelled' and not j.get('steps') and j['run_id']==runid and j['head_sha']==head,'zero-step historical Mac cancellation')
        adoc=load(d/(prefix+'-artifacts.json'));arts={a['id']:a for a in adoc['artifacts']}
        need(adoc['total_count']==len(modes) and len(arts)==len(modes),'exact successful portable artifacts only')
        for mode,id_ in modes.items():
            j=inventory[id_];known=portable['portable'][mode];need(known['run_id']==runid and known['job_id']==id_ and known['head']==head and known['tree']==tree,'independent raw exact portable witness lineage')
            need(j['name']==f'correctness (mac-release-{mode}, macos-latest, {mode}, false)' and j['run_id']==runid and j['head_sha']==head and j['status']=='completed' and j['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual portable all steps success')
            exact=expected[:3]+['Verify actual prior-qualified Apple toolchain and C++20 capability']+expected[3:]
            need([s['name'] for s in j['steps']]==exact,'exact Apple toolchain/ABI/oracle/test gates')
            a=arts[known['artifact_id']]
            need(a['name']==f'psdc-a1-correctness-mac-release-{mode}-'+head and a['digest']=='sha256:'+known['zip_sha256'] and a['size_in_bytes']==known['zip_bytes'] and a['expired'] is False and a['workflow_run']['id']==runid and a['workflow_run']['head_sha']==head and a['workflow_run']['head_branch']==branch,'exact independent portable ZIP provider match')
            r=known['result'];abi=known['abi']
            need(r['tests_passed']==65 and r['old_rows']==8713 and r['compressed_stream_bytes']==51328 and r['total_payloads']==8 and abi['compile_entries']==58 and abi['mode']==mode and abi['flags']=={'TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA':mode=='combo','TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY':mode=='combo','TRIPLEBIT_PRIVATE_MEMORY_SHARED_BUCKETS':mode!='off'},'independent actual portable exact ABI/receipt')
            need((r['shared_payloads'],r['shared_rows'],r['shared_stream_bytes'])==((0,0,0) if mode=='off' else (7,7624,44913)),'actual portable exact physical sharing witness')
            mac_proof[str(id_)]={'mode':mode,'run_id':runid,'head':head,'tree':tree,'conclusion':'success','artifact_id':a['id'],'digest':a['digest'],'bytes':a['size_in_bytes']}
    need({v['mode'] for v in mac_proof.values()}=={'off','on','combo'} and len(mac_proof)==3,'all three exact actual portable mode passes; no waiver')
    cc=load(d/'correct-commit.json');need(cc['sha']==CORRECT_HEAD and cc['tree']['sha']==CORRECT_TREE and [x['sha'] for x in cc['parents']]==['0e58d233a9469933db5e0aff179f9ef7f19d9efb'],'exact correctness source ancestry')
    pr=load(d/'pair-run.json');run_shape(pr,PAIR_RUN,PAIR_HEAD,PAIR_BRANCH);need(pr['status']=='completed' and pr['conclusion']=='success','actual compile-only pair passed')
    pj=load(d/'pair-jobs.json');need(pj['total_count']==1 and len(pj['jobs'])==1,'exact compile-only sole job')
    j=pj['jobs'][0];need(j['id']==PAIR_JOB and j['run_id']==PAIR_RUN and j['head_sha']==PAIR_HEAD and j['name']=='build-pair' and j['status']=='completed' and j['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual compile-only job completed')
    need([s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact qualified source and fixed static oracle','Compile exact OFF and ON pair without launching either executable','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact no-native compile-only steps')
    pa=load(d/'pair-artifacts.json');need(pa['total_count']==1 and len(pa['artifacts'])==1,'exact compile pair artifact inventory')
    x=pa['artifacts'][0];need(x['id']==ART_ID and x['name']=='psdc-a1-exact-matched-pair-build-'+PAIR_HEAD and x['size_in_bytes']==ZIP_SIZE and x['digest']=='sha256:'+ZIP_SHA and x['expired'] is False and x['workflow_run']['id']==PAIR_RUN and x['workflow_run']['head_sha']==PAIR_HEAD and x['workflow_run']['head_branch']==PAIR_BRANCH,'exact pinned reviewed ZIP')
    pc=load(d/'pair-commit.json');need(pc['sha']==PAIR_HEAD and pc['tree']['sha']==PAIR_TREE and [x['sha'] for x in pc['parents']]==[CORRECT_HEAD],'exact compile-only source tree and sole correctness parent')
    need(proof['source']==PAIR_HEAD and proof['tree']==PAIR_TREE and proof['provider_artifact']==ART_ID and proof['zip_bytes']==ZIP_SIZE and proof['zip_sha256']==ZIP_SHA and proof['native_executions']==0 and proof['mode_helper_diff'] is True and len(proof['actual_diff_core_objects'])==6,'exact independently verified actual pair')
    return {'kind':'psdc-a1-exact-provider-full-source-admission-v1','source_run':CORRECT_RUN,'source_head':CORRECT_HEAD,'source_tree':CORRECT_TREE,'source_conclusion':'historical_failure_linux_success_and_three_exact_portable_passes','linux_jobs':sorted(linux_ids),'portable_jobs':mac_proof,'full_source_qualification':True,'historical_mac_failure_preserved':True,'source_portable_proof_sha256':sha(json.dumps(portable,sort_keys=True,separators=(',',':')).encode()),'pair_run':PAIR_RUN,'pair_job':PAIR_JOB,'pair_head':PAIR_HEAD,'pair_tree':PAIR_TREE,'artifact':ART_ID,'zip_sha256':ZIP_SHA,'source_green_sha256':SOURCE_GREEN,'pair_proof_sha256':PAIR_PROOF,'native_executions':0}
def main():
    need(len(sys.argv)==2,'provider metadata directory only')
    print(json.dumps(verify(pathlib.Path(sys.argv[1])),sort_keys=True))
if __name__=='__main__':main()
