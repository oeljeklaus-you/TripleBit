"""B1 exact existing-ID four-independent-graph short512 artifact and receipt adapter."""
from __future__ import annotations
import hashlib, io, json, math, pathlib, re, stat, zipfile
import recovery_guard as g
import ci_admission
NAME='triplebit_w0_concurrent_benchmark'
COMPILER={'path_basename':'g++','sha256':'fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b','version':'g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0'}
CORE_MEMBERS='hybrid.cpp.o text.cpp.o vector.cpp.o regex.cpp.o digest.cpp.o rdf_value.cpp.o shacl.cpp.o syntax.cpp.o sparql_update.cpp.o algebra.cpp.o execution.cpp.o explore.cpp.o parallel_scan.cpp.o query_workers.cpp.o storage.cpp.o wal_changes.cpp.o wal_dictionary.cpp.o scan.cpp.o snapshot.cpp.o dataset_backup.cpp.o dataset_vacuum.cpp.o'.split()
DEPS=['include/triplebit.hpp','src/storage/memory_generation.hpp','src/storage/memory_graph_set.hpp','src/storage/memory_session.hpp','tests/w0_benchmark/writer.cpp']

S='15e5c979dc1fb4e18b0238903ed5572051a0ef30'; T='d10336bf97218502930784edc752587bbcebcce3'
B='1c937500c0a47107cddea98dbf7bafb86a2f3a6b'; BT='05b8a6bf2f61db42254b8cb7415eeef635c61b64'
PRODUCT='19f48e0e4adb76181facd60469aa3453671a1698'; FROZEN_TREE='363e798a916b328c53b4e8d3e8c2282c876233ca'
PAIR_SRC='ccfe910565615b42278cd63b774f4b2fb6e55785'; TEST_SRC='241440866dc390ec67a4f4d3e877fbceb375a827'; OVERLAY='c070eb1daf765554322fc637b871f626400d8e65'
GUARD_SHA=ci_admission.GUARD_SHA
PAIR='a9d212ca2a49f81607a3724039a8d1f4412d8fab38aca887ab4199eda46f1e97'; FIX='4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb'
FINAL=['0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7','f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc','22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea','af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4']
PREFIX='tests/private_b1_block_pair/'; WORKFLOW='.github/workflows/b1-block-pair-validation.yml'; CHANGED={'src/storage/graph.hpp','src/storage/storage.cpp','src/storage/snapshot.cpp'}
FROZEN='-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1';MACRO='-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'
BRANCH='validation/b1-block-pair-fusion-20261229'; ORDINARY=52519524750; DEDICATED=52519524788
PROOF_SHA={
 'lineage.json':'cb378e8b6dd75cc7baa17d3699bfc379af8bc33c34962a425cad839a3e98b30d',
 'provider.json':'c960b5f616825db5d2de42ac67eefc7727d4ab2eb26b82f9df989b06706e073b',
 'build-proof.json':'54fb800c392804e9390de1ce3b1ff178458491e2fd2eef8efb3a2b930e1acca7',
 'admission.json':'a92d013a0032301528a3ae8c9312ca9973b7ff5962d72ead1946f1429d9baddf',
 'base-CMakeLists.txt':'aa0f262f684d3a4b1c7a7507f5f9868930d160101839397d640b4e3970e1fb21',
 'workflow.yml':'1be2d3dbaa6969de0c3057a1909e14b6499765edc989dbdb3f80176fc974d1c9',
 'inputs.json':'62dd3be5bfd6e08b9ec9e53806a1daad815d98cad2cebaa26f40e37fb668f57f',
 'qualify.py':'03584e49e5dd19b994e0a79d622ef380f075aa7b4458caadb594546540029308',
 'w0_writer.cpp':'ebef87b17e50e4d8e63e677bd4ce867844bbfd516ba8c176dd2b5bf701874cec',
 'generate_fixture.py':'ecf686f2f4399b571dbe3427af19f3d116d7993c403f67cd1d5d10a0ac0dd1d1',
 'memory_graph_set.hpp':'00e8d8c2c75c3ad5e2f3cfb4ae6447084f99609bd892e8849c86904a480bffed'}
A={'off':{'id':18149145543,'size':1245903,'zip':'d82e651a7a3127030c86cd4767803afb3011ceff751e0c213022465974ac6f58','binary':'2996dd3899cdf720dd846b53c334652d3ebd0999f3cd94529173a94806215655','binary_size':3032192,'core':'140ecb7272ba5b1ac37846cdb6c9d1f1c48b63c63bd2d17bed7aaa9147ed7941','core_size':5551684,'manifest':'18fe0667903e5060e15f956f3990196f3c63338b5f8ace138d9201750b98f480','checksums':'1271b74528cd1a470678335e1b827c52acf83318beaca543dfebea31c15ddb54','created':'2026-12-29T13:26:44Z','expires':'2026-12-30T13:26:44Z'},
   'on':{'id':18146824194,'size':1257835,'zip':'37717a9fbc7e3de15bc493a818226f043f291a74abd2c2af98fa0b3bf5e544f3','binary':'f071f60a3461082960d4a06b95482251659c002d089d84d10bad4bbe045b6008','binary_size':3054584,'core':'ecfb56ae8fc60bd2d4b5456bfad7140c6b7e0987cbf25ae25b0cd05abdb7a09b','core_size':5579436,'manifest':'a5a17bc0019d68ddb650f591189f8ba0b1332428a0345073bf34d28f45d1150e','checksums':'65aab2a94b916da1008a8da82329564bcf9827bd2e6aec93a7b9f7bf6d24d6a3','created':'2026-12-29T13:26:45Z','expires':'2026-12-30T13:26:45Z'}}
HELPER='2b84b851cedbce0ca60e05624c33ddb9fb5c07bac859bcdba088310e4be628b7'
SNAP_OBJECTS={'off':'4ecb2e987ee086d48bc7a3bb4b38fd5c61f5042968fa4ed89276ce221002c96b','on':'4b6cda0cdf9ccbac00de688616a9dc789cbed08cd622f5d3734b4a3c1d5bd06d'}
CORE_TUS='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
SPECIAL_JOBS={'correctness':162512805743,'product-on (ubuntu-latest)':162512711076,'sanitizer':162512712861,'product-on (macos-latest)':162512709020,'pair-build-only':162520871489}
ORDINARY_SUCCESS={'build (ubuntu-latest)':162485123995,'build (macos-latest)':162485123971,'sanitizer':162485123993,'container':162485123615}
ORDINARY_SKIPPED={'release-artifacts':162485127778,'publish-release':162500472178}
SCOPE='B1 existing-ID independent four-graph W0 short512 N4; common frozen dictionary ON, block pair fusion OFF/ON; no same-graph or durable throughput claim'
RUNTIME_SCOPE='B1 one sequential ABBA under unchanged caps'
PROBE_SCOPE='one harmless positive gate-only /usr/bin/sleep 3; no DB/network/writes; no product performance or CI claim'
need=g.need

def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def rows(e):return [[n,mode,h] for n,(mode,h) in e.items()]
def assure_guard():
    need(g.sha(g.read_regular(pathlib.Path(g.__file__),g.MIB,GUARD_SHA))==GUARD_SHA,'exact reviewed replacement guard')
    return True

def validate_source(source):
    source=pathlib.Path(source)
    need(source.is_dir() and not source.is_symlink() and {p.name for p in source.iterdir()}==set(PROOF_SHA),'exact B1 source inventory')
    l=g.unique_json(g.read_regular(source/'lineage.json',g.MIB,PROOF_SHA['lineage.json']))
    need(set(l)=={'kind','commits'} and l['kind']=='b1-actual-source-lineage-v1' and len(l['commits'])==2,'exact B1 authenticated lineage')
    entries=[]
    for c,(commit,tree,parents,n) in zip(l['commits'],[(B,BT,['e3ef5a175ad26ccf7055786702ad9e749aca8d8c'],1489),(S,T,[B],1498)]):
        need(set(c)=={'commit','tree','parents','leaves'} and (c['commit'],c['tree'],c['parents'],len(c['leaves']))==(commit,tree,parents,n),'exact source commit identity')
        h,e=g.tree_hash(c['leaves']);need(h==tree,'actual reconstructed source tree');entries.append(e)
    base,head=entries
    m=g.unique_json(g.read_regular(source/'inputs.json',g.MIB,PROOF_SHA['inputs.json']))
    need((m['parent'],m['base_tree'],m['frozen_product_tree'],m['product_tree'],m['test_overlay_tree'],m['test_source_tree'],m['pair_source_tree'],m['branch'],m['macro_common'],m['macro_only_difference'])==(B,BT,FROZEN_TREE,PRODUCT,OVERLAY,TEST_SRC,PAIR_SRC,BRANCH,FROZEN,MACRO),'exact validation input identity')
    need(m['validation_leaves']==1498 and set(m['product_files'])==CHANGED and len(m['changes'])==12 and set(m['files'])==set(m['changes'])-{WORKFLOW,PREFIX+'inputs.json'},'exact changed-path scope')
    need({k for k in set(base)|set(head) if base.get(k)!=head.get(k)}==set(m['changes']),'actual approved 12-path delta')
    for n,v in m['files'].items():need(head[n]==(v['mode'],v['blob']),'actual changed blob '+n)
    for n,v in m['base_files'].items():need(base[n]==(v['mode'],v['blob']),'actual base blob '+n)
    for n in ('w0_writer.cpp','generate_fixture.py','memory_graph_set.hpp','qualify.py','inputs.json'):
        b=g.read_regular(source/n,g.MIB,PROOF_SHA[n]);need(head[PREFIX+n]==('100644',blob(b)),'actual physical source bytes '+n)
    w=g.read_regular(source/'workflow.yml',g.MIB,PROOF_SHA['workflow.yml']);need(head[WORKFLOW]==('100644',blob(w)),'exact branch-only workflow blob')
    product={**base,**{n:head[n] for n in CHANGED}};need(g.tree_hash(rows(product))[0]==PRODUCT,'exact product tree')
    frozen={**product,'src/storage/snapshot.cpp':('100644','92df5793a3311e74819485cc889c22a998ca4395')};need(g.tree_hash(rows(frozen))[0]==FROZEN_TREE,'exact original frozen product tree')
    cmake=g.read_regular(source/'base-CMakeLists.txt',g.MIB,PROOF_SHA['base-CMakeLists.txt']);need(base['CMakeLists.txt']==('100644',blob(cmake)),'actual base CMake source')
    pair={**product,'CMakeLists.txt':('100644',blob(cmake+m['pair_fragment'].encode())),'src/storage/memory_graph_set.hpp':head[PREFIX+'memory_graph_set.hpp'],'tests/w0_benchmark/writer.cpp':head[PREFIX+'w0_writer.cpp']};need(g.tree_hash(rows(pair))[0]==PAIR_SRC,'actual exact benchmark helper source tree')
    return m

def validate_provider_data(p):
    need(set(p)=={'kind','ordinary','dedicated','zero_step_cancel'} and p['kind']=='b1-actual-provider-proof-v1','exact provider record shape')
    def workflow(record,id,attempt,expected,skipped):
        r=record['run'];j=record['jobs']
        need(r['id']==id and r['run_attempt']==attempt and r['event']=='push' and r['head_sha']==S and r['head_branch']==BRANCH and r['status']=='completed' and r['conclusion']=='success','exact all-green run identity')
        need(j['total_count']==len(j['jobs'])==len(expected)+len(skipped),'all provider jobs present')
        t={x['name']:x for x in j['jobs']};need(len(t)==len(j['jobs']) and set(t)==set(expected)|set(skipped),'exact unfiltered job names')
        for name,job in t.items():
            good=name in expected;need(job['id']==(expected if good else skipped)[name] and job['run_id']==id and job['run_attempt']==attempt and job['head_sha']==S and job['status']=='completed' and job['conclusion']==('success' if good else 'skipped') and (bool(job['steps']) if good else not job['steps']),'exact job result/step scope '+name)
        return t
    o=workflow(p['ordinary'],ORDINARY,1,ORDINARY_SUCCESS,ORDINARY_SKIPPED)
    d=workflow(p['dedicated'],DEDICATED,2,SPECIAL_JOBS,{})
    old=p['zero_step_cancel'];r=old['run'];j=old['job']
    need(r['id']==DEDICATED and r['run_attempt']==1 and r['head_sha']==S and r['event']=='push' and r['status']=='completed' and r['conclusion']=='failure','actual original special attempt')
    need(j['id']==162485123907 and j['run_id']==DEDICATED and j['run_attempt']==1 and j['head_sha']==S and j['name']=='product-on (macos-latest)' and j['status']=='completed' and j['conclusion']=='cancelled' and j['steps']==[] and j['runner_id']==0 and j['runner_name']=='','actual targeted queue-only failure')
    need(d['product-on (macos-latest)']['runner_id']>0,'actual targeted Mac runner')
    def step(job,name):
        a=[x for x in d[job]['steps'] if x['name']==name]
        need(len(a)==1 and a[0]['status']=='completed' and a[0]['conclusion']=='success','actual exact qualification step '+name)
        return a[0]
    step('correctness','Verify exact source and control model');step('correctness','Test OFF and ON with private friend overlay and cross-mode durable roundtrip')
    for k in ('product-on (ubuntu-latest)','product-on (macos-latest)'):step(k,'Qualify exact frozen ON plus B1 ON without friend overlay')
    step('sanitizer','Test exact B1 ON friend fixture with ASan UBSan LSan');step('pair-build-only','Build and prove exact OFF ON short512 pair only (no execution)')
    artifacts=p['dedicated']['artifacts'];need(artifacts['total_count']==len(artifacts['artifacts'])==2,'exact provider paired artifact inventory')
    byid={x['id']:x for x in artifacts['artifacts']};need(set(byid)=={a['id'] for a in A.values()},'exact artifact IDs')
    for mode,a in A.items():
        x=byid[a['id']];upload=step('pair-build-only',f'Upload {mode.upper()} build-only binary and proof')
        need(x['name']==f'b1-block-pair-short512-{mode}-{S}' and x['size_in_bytes']==a['size'] and x['digest']=='sha256:'+a['zip'] and x['expired'] is False and x['created_at']==x['updated_at']==a['created']==upload['started_at'] and x['expires_at']==a['expires'],'actual provider ZIP pin and upload chronology')
        need(x['workflow_run']=={'id':DEDICATED,'repository_id':1478038091,'head_repository_id':1478038091,'head_branch':BRANCH,'head_sha':S},'exact artifact source/run association')
    return True

def validate_provider(source):
    p=g.unique_json(g.read_regular(pathlib.Path(source)/'provider.json',g.MIB,PROOF_SHA['provider.json']));return validate_provider_data(p)

def validate_build_data(p):
    need(set(p)=={'benchmark_executed','binaries','pair_evidence_sha256','proofs','source','tree'} and p['benchmark_executed'] is False and p['source']==S and p['tree']==T and p['pair_evidence_sha256']==PAIR,'exact provider build log proof')
    need(set(p['proofs'])==set(p['binaries'])==set(A),'exact pair mode proof')
    for mode,a in A.items():
        q=p['proofs'][mode]
        need(set(q)=={'core_sha256','core_size','core_members','core_object_sha256','helper_object_sha256','repo_dependencies'} and q['core_sha256']==a['core'] and q['core_size']==a['core_size'] and q['core_members']==CORE_MEMBERS and q['helper_object_sha256']==HELPER and q['repo_dependencies']==DEPS,'actual exact core/archive/helper proof')
        need(set(q['core_object_sha256'])==set(CORE_TUS) and all(g.shape(v) for v in q['core_object_sha256'].values()) and q['core_object_sha256']['src/storage/snapshot.cpp']==SNAP_OBJECTS[mode],'actual exact object proof')
        need(p['binaries'][mode]=={'sha256':a['binary'],'size':a['binary_size']},'actual exact executable build proof')
    off=p['proofs']['off']['core_object_sha256'];on=p['proofs']['on']['core_object_sha256']
    need({n for n in off if off[n]!=on[n]}=={'src/storage/snapshot.cpp'},'actual only B1 product translation unit changed, other 20/helper identical')
    return p

def validate_build(source):
    return validate_build_data(g.unique_json(g.read_regular(pathlib.Path(source)/'build-proof.json',g.MIB,PROOF_SHA['build-proof.json'])))

def validate_admission(source):
    p=g.unique_json(g.read_regular(pathlib.Path(source)/'admission.json',g.MIB,PROOF_SHA['admission.json']))
    lines=[f'ADMISSION lane={i} warm_hits={w} timed_hits={t} final_rows=8192 revision=160' for w,t in ((0,0),(16,128)) for i in range(4)]
    need(p=={'kind':'b1-actual-untimed-admission-v1','run':DEDICATED,'original_job':162485123482,'retained_job':162512805743,'source':S,'lines':lines},'actual untimed OFF fallback / ON admission exact 64 warm and 512 short hits; NOT a timing result')
    return True

def oracle():
    """Independent full seed/warm/retained fixture and measured-prefix RDF oracle."""
    digest=g.sha
    plan={'scope':'fixed four independent volatile default graphs; no cross-graph query; not same graph or durable throughput','w0_commit':'1d730b1a5c44a2802ef7362557faf750bbd68248','w0_tree':'b903385a6c3f1c22bbc34d9df0be09ff6a9e6e65','base_commit':'c659ad79740804313959d580304361ee31010796','layout':{'lanes':4,'rows_per_lane':8192,'rows_total':32768,'seed_chunk':512,'seed_requests_per_lane':16},'per_lane_limits':{'readers':2,'generations':2,'graph_triples':8192,'committed_input_bytes':1048576},'aggregate_limits':{'readers':8,'generations':8,'graph_triples':32768,'committed_input_bytes':4194304},'warm_updates_per_lane':16,'timed_updates_per_lane':256,'timed_updates_total':1024,'workers':{'1':[[0,1,2,3]],'2':[[0,2],[1,3]],'4':[[0],[1],[2],[3]]},'lane_schedule':'each worker cycles its fixed lane list in ascending mapped order, one active request maximum per lane; lane-local event sequence 0..271 identical in all arms','status':'fixture generation only; no native build, execution, timing, CI or branch change','fixture':{}}
    measured=[]
    for l in range(4):
        def tr(i,o=None):return (f'<urn:w0:l{l}:s{i:05d}>',f'<urn:w0:l{l}:p00>',f'<urn:w0:l{l}:o{(i if o is None else o):05d}>')
        bag=lambda x:digest('\n'.join('\t'.join(z) for z in sorted(x)).encode())
        live={tr(i) for i in range(8192)};initial=bag(live)
        seeds=[('INSERT DATA { '+' '.join(' '.join(tr(i))+' .' for i in range(k,k+512))+' }').encode() for k in range(0,8192,512)]
        edits=[];seen=set();warmsha=None;short=None
        for j in range(272):
            t=2*((31*j)%4096);old=tr(t);new=tr(t,t+1);need(t not in seen and old in live and new not in live and tr(t+1) in live,'unique existing-ID exact edit');seen.add(t)
            q=('DELETE DATA { '+' '.join(old)+' . }; INSERT DATA { '+' '.join(new)+' . }').encode();live.remove(old);live.add(new)
            edits.append({'index':j,'target':t,'prior_revision':16+j,'new_revision':17+j,'inserted':1,'deleted':1,'request_bytes':len(q),'request_sha256':digest(q)})
            if j==15:warmsha=bag(live)
            if j==143:short=bag(live)
        size=sum(map(len,seeds))+sum(e['request_bytes'] for e in edits);need(size==498160 and len(live)==8192,'exact retained request bytes/row count')
        plan['fixture'][str(l)]={'seed_bytes':list(map(len,seeds)),'seed_request_sha256':[digest(x) for x in seeds],'initial_rdf_sha256':initial,'warm_rdf_sha256':warmsha,'final_rdf_sha256':bag(live),'initial_revision':16,'warm_revision':32,'final_revision':288,'all_changed_input_bytes':size,'edits':edits};measured.append(short)
    raw=(json.dumps(plan,sort_keys=True,indent=2)+'\n').encode();need(digest(raw)==FIX and measured==FINAL,'exact historical fixture and independent measured final bags');return measured

def number(s,maxv=2**63-1):
    need(re.fullmatch(r'0|[1-9][0-9]*',s) is not None and len(s)<=19,'canonical unsigned value');v=int(s);need(v<=maxv,'bounded value');return v

def verify_receipts(stdout,stderr):
    # Actual pinned writer emits ACCOUNT, four LANE + 128 EVENT blocks and
    # final PASS. No inferred path counts or test hooks in timed artifacts.
    need(not stderr and 0<len(stdout)<=g.OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,'canonical complete stdout/empty stderr')
    lines=stdout.decode('ascii').splitlines();need(len(lines)==518 and lines[0]=='ACCOUNT 4 512 512 512 512 4','exact native account/actual four-way overlap')
    k=1;epochs=[];latencies=[];lane_sums=[]
    for l in range(4):
        t=lines[k].split(' ');need(len(t)==8 and t[0]=='LANE' and number(t[1])==l and number(t[6])==160 and t[7]==FINAL[l],'exact final lane and RDF')
        epoch=tuple(number(x,2**32-1) for x in t[2:6]);need(any(epoch) and epoch not in epochs,'distinct nonzero graph epochs');epochs.append(epoch);k+=1;local=[]
        for j in range(128):
            t=lines[k].split(' ');need(len(t)==5 and t[0]=='EVENT' and number(t[1])==l and number(t[2])==j and number(t[3])==33+j,'exact ordered commit receipt')
            v=number(t[4]);need(v>0,'positive native API ns');local.append(v);latencies.append(v);k+=1
        lane_sums.append(sum(local))
    t=lines[k].split(' ');need(len(t)==2 and t[0]=='PASS' and k==517,'exact terminal record');wall=number(t[1]);need(0<wall<int(g.DEADLINE*1e9) and max(lane_sums)<=wall and sum(lane_sums)>wall,'positive consistent native wall and actual overlap')
    ordered=sorted(latencies);stats={f'p{p}_ns':ordered[math.ceil(p/100*len(ordered))-1] for p in (50,95,99)}
    return {'verified':True,'workers':4,'validated':512,'triple_edits':1024,'lane_versions':[160]*4,'lane_epochs':epochs,'exact_final_bags':FINAL,'wall_ns':wall,'api_ns':stats,'commits_per_second':512e9/wall,'stdout_sha256':g.sha(stdout)}

def typed_failure(stdout,stderr):
    # Only canonical ACCOUNT + ERROR failure records; never partial PASS.
    try:
        need(not stderr and 0<len(stdout)<=4096 and stdout.endswith(b'\n'),'bounded failure records')
        lines=stdout.decode('ascii').splitlines();need(2<=len(lines)<=6,'failure record count');a=lines[0].split(' ');need(len(a)==7 and a[0]=='ACCOUNT','failure account');n,offered,issued,returned,valid,peak=map(number,a[1:]);need(n==4 and offered==512 and 0<=valid<=returned<=issued<=offered and 0<=peak<=4,'failure counts')
        errors={}
        for row in lines[1:]:
            x=row.split(' ');need(len(x)==3 and x[0]=='ERROR' and 0<=number(x[1])<=4 and x[2] in ('BUSY','STALE','OOM','EXCEPTION','UNKNOWN','SETUP') and x[1] not in errors,'typed failure line');errors[x[1]]=x[2]
        return {'native_partial_account':{'offered':offered,'issued':issued,'returned':returned,'valid':valid,'peak':peak},'errors':errors,'exact_work':False}
    except (ValueError,UnicodeError,g.Hold):return None

def validate_manifest(m,mode,inputs,build):
    a=A[mode];need(m['mode']==mode and m['pair_evidence_sha256']==PAIR and m['files']=={NAME:{'sha256':a['binary'],'size':a['binary_size']}},'exact paired mode identity')
    e={k:v for k,v in m.items() if k not in ('mode','files','pair_evidence_sha256')};need(g.sha(g.canon(e))==PAIR,'actual canonical pair evidence from authenticated build log')
    req={'kind':'w0-b1-block-pair-short512-build-only-v1','source':S,'tree':T,'parent':B,'parent_tree':BT,'source_base':B,'source_base_tree':BT,'frozen_product_tree':FROZEN_TREE,'product_tree':PRODUCT,'paired_source_tree':PAIR_SRC,'input_manifest_sha256':PROOF_SHA['inputs.json'],'compiler':COMPILER,'flags':['-O3','-DNDEBUG','-std=c++20'],'common_macro':FROZEN,'macro_only_difference':MACRO,'compile_tus':28,'fixture_sha256':FIX,'short_final_rdf_sha256':FINAL,'writer_pin':inputs['files'][PREFIX+'w0_writer.cpp'],'graph_set_header_pin':inputs['files'][PREFIX+'memory_graph_set.hpp'],'graph_lanes':4,'rows_per_lane':8192,'warm_updates':64,'timed_updates':512,'timed_updates_per_lane':128,'retained_full_fixture':True,'required_rlimit_as_soft_bytes':g.AS_SOFT,'required_rlimit_as_hard_bytes':g.AS_HARD,'native_workload_executed':False,'benchmark_executed':False,'test_overlay_used':False}
    need(set(e)==set(req)|{'normalized_compile_sha256','normalized_link_sha256','proofs','binaries'} and all(e.get(k)==v for k,v in req.items()) and all(g.shape(e[k]) for k in ('normalized_compile_sha256','normalized_link_sha256')),'exact matched frozen ON product/workload/compiler/cap proof')
    need(e['proofs']==build['proofs'] and e['binaries']==build['binaries'],'actual per-object/core/binary proof identical to provider job log')
    return e

def check_pair(directory,inputs,build):
    directory=pathlib.Path(directory);need(directory.is_dir() and not directory.is_symlink() and {x.name for x in directory.iterdir()}=={'off','on'},'exact B1 pair root')
    ev=[];member_pins={}
    for mode,a in A.items():
        d=directory/mode;need(d.is_dir() and not d.is_symlink() and {x.name for x in d.iterdir()}=={'artifact.zip','manifest.json','SHA256SUMS',NAME},'exact B1 mode inventory')
        zraw=g.read_regular(d/'artifact.zip',32*g.MIB,a['zip']);need(len(zraw)==a['size'],'provider ZIP exact size')
        files={NAME:g.read_regular(d/NAME,16*g.MIB,a['binary']),'manifest.json':g.read_regular(d/'manifest.json',g.MIB,a['manifest']),'SHA256SUMS':g.read_regular(d/'SHA256SUMS',4096,a['checksums'])}
        need(g.sha(files[NAME])==a['binary'] and len(files[NAME])==a['binary_size'] and files[NAME][:6]==b'\x7fELF\x02\x01' and files[NAME][18:20]==b'>\0','exact provider W0 ELF bytes')
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            need(len(z.infolist())==3 and set(z.namelist())==set(files),'exact three ZIP members')
            for i in z.infolist():need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and i.file_size==len(files[i.filename]) and z.read(i)==files[i.filename],'bounded exact ZIP bytes')
        need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in (NAME,'manifest.json')).encode(),'canonical checksums')
        ev.append(validate_manifest(g.unique_json(files['manifest.json']),mode,inputs,build))
        member_pins[mode]={n:{'sha256':g.sha(b),'size':len(b)} for n,b in files.items()}
    need(ev[0]==ev[1],'same exact canonical pair evidence')
    return {'pair_evidence':ev[0],'member_pins':member_pins}

PROVIDER_SHA=PROOF_SHA['provider.json']
class Adapter:
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha):
        need(mode in A,'explicit B1 mode');assure_guard()
        self.mode=mode;self.workspace=pathlib.Path(workspace).resolve(strict=True);self.directory=self.workspace/'b1-artifacts';self.source=self.workspace/'b1-source';self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha
        self.binary=self.directory/mode/NAME;self.binary_sha=A[mode]['binary'];self.binary_size=A[mode]['binary_size'];self.argv=[str(self.binary),'4'];self.allocator='single-arena';self.artifact_roots=(self.directory,self.source);self.scope=SCOPE
    def verify_ordinary_ci(self):return validate_provider(self.source)
    def verify_runtime_approval(self):
        assure_guard();return ci_admission.validate_runtime_approval(self.workspace,'b1',self.plan_sha,self.approval_sha,self.observed_sha,PAIR,PROVIDER_SHA,RUNTIME_SCOPE)
    def verify_provenance(self):
        assure_guard();validate_provider(self.source);inputs=validate_source(self.source);bp=validate_build(self.source);validate_admission(self.source);oracle();check_pair(self.directory,inputs,bp);return True
    verify_receipts=staticmethod(verify_receipts)
    diagnose_failure=staticmethod(typed_failure)
