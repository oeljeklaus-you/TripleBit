"""P1 exact existing-ID four-independent-graph short512 artifact and receipt adapter."""
import json, pathlib, re, math, io, zipfile, stat, hashlib
import recovery_guard as g
import ci_admission
NAME='triplebit_w0_concurrent_benchmark'
COMPILER={'path_basename':'g++','sha256':'fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b','version':'g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0'}
CORE_MEMBERS='hybrid.cpp.o text.cpp.o vector.cpp.o regex.cpp.o digest.cpp.o rdf_value.cpp.o shacl.cpp.o syntax.cpp.o sparql_update.cpp.o algebra.cpp.o execution.cpp.o explore.cpp.o parallel_scan.cpp.o query_workers.cpp.o storage.cpp.o wal_changes.cpp.o wal_dictionary.cpp.o scan.cpp.o snapshot.cpp.o dataset_backup.cpp.o dataset_vacuum.cpp.o'.split()
DEPS=['include/triplebit.hpp','src/storage/memory_generation.hpp','src/storage/memory_graph_set.hpp','src/storage/memory_session.hpp','tests/w0_benchmark/writer.cpp']
S='e1eb44d4a9df05af3882a1a103f7188e8d06052c'; T='4cff88055c936702ed93ebdf155639670d725c69'
P='9dfe055ae2db635b867db5486682832396f606ec'; PT='b315a61cf83bc04d881820327badf9de9b4651e7'; B='1c937500c0a47107cddea98dbf7bafb86a2f3a6b'; BT='05b8a6bf2f61db42254b8cb7415eeef635c61b64'
PRODUCT='294852388a3d7b063db60b0154f009f1c5f95a7c'; OFFTREE='363e798a916b328c53b4e8d3e8c2282c876233ca'; PAIRSRC='75deba64a5c2d5b649d9f943fe4b277a00a97622'
PAIR='a65063a7a8d2690210c9af6c2d4ff00da59c98a42a03b243ac3ce5e9b2743ac3'; LINEAGE_SHA='d9b91cda5b7a9e85ac07a93ee96a25d034a0c7160b70007e06992fad9c068260'
FIX='4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb'; INPUT='588184ab093223368335631760971f51e9d28d1d91b8afdbf13a4c30894d2c4f'
FINAL=['0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7','f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc','22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea','af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4']
PREFIX='tests/private_p1_endpoint/'; WORKFLOW='.github/workflows/p1-endpoint-validation.yml'; CHANGED={'src/storage/graph.hpp','src/storage/snapshot.cpp','src/storage/storage.cpp'}; CORRECTION={WORKFLOW,PREFIX+'qualify.py',PREFIX+'inputs.json'}
MACRO='-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'; FROZEN='-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'
WRITER_SHA='ebef87b17e50e4d8e63e677bd4ce867844bbfd516ba8c176dd2b5bf701874cec'; GEN_SHA='ecf686f2f4399b571dbe3427af19f3d116d7993c403f67cd1d5d10a0ac0dd1d1'; HEADER_SHA='00e8d8c2c75c3ad5e2f3cfb4ae6447084f99609bd892e8849c86904a480bffed'; QUAL_SHA='10c96ebf27fa114f0d2f228de973808881996dca20b561668ce115061b8061b2'; CMAKE_SHA='aa0f262f684d3a4b1c7a7507f5f9868930d160101839397d640b4e3970e1fb21'
A={'off':{'id':18145868579,'size':2940639,'zip':'f6ac6aa4696bfd366960a9204836048cd4717b9b5848e476fde86f6ce31b5332','binary':'2996dd3899cdf720dd846b53c334652d3ebd0999f3cd94529173a94806215655','binary_size':3032192,'core':'140ecb7272ba5b1ac37846cdb6c9d1f1c48b63c63bd2d17bed7aaa9147ed7941'},'on':{'id':18145997215,'size':2949217,'zip':'116d0830974d2de3e2f5880093bbce95d6d2bb2630a6f5b2ee5b8b6ff962b1fd','binary':'243f27a6ea2951cd8a105ec6144d1f5f8caf786ed6da73e0b0fcccf9a20e5007','binary_size':3043792,'core':'731bc7cbbd791b986b577eb9d23adc9b97ab65978932aa74bc9c6e3faebc15ad'}}
HELPER='2b84b851cedbce0ca60e05624c33ddb9fb5c07bac859bcdba088310e4be628b7'
SPECIAL_JOBS={'correctness':162487102639,'product-on (ubuntu-latest)':162487102867,'sanitizer':162487103090,'product-on (macos-latest)':162487103127,'pair-build-only':162501890211}
ORDINARY_JOBS={'build (ubuntu-latest)':162487103192,'build (macos-latest)':162487103697,'sanitizer':162487103718,'container':162487103930}; ORDINARY_RELEASE=162487106004
need=g.need

def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def rows(e):return [[n,mode,h] for n,(mode,h) in e.items()]

def validate_source(source):
    """Exact authenticated remote leaf inventory rehashed; source bytes for fixture/qualifier and pair CMake proof."""
    l=g.unique_json(g.read_regular(source/'lineage.json',g.MIB,LINEAGE_SHA));need(set(l)=={'kind','commits'} and l['kind']=='p1-actual-source-lineage-v1' and len(l['commits'])==3,'exact P1 lineage')
    all_entries=[]
    for c,(commit,tree,parents,n) in zip(l['commits'],[(B,BT,['e3ef5a175ad26ccf7055786702ad9e749aca8d8c'],1489),(P,PT,[B],1498),(S,T,[P],1498)]):
        need(set(c)=={'commit','tree','parents','leaves'} and (c['commit'],c['tree'],c['parents'],len(c['leaves']))==(commit,tree,parents,n),'exact commit/parent/leaves')
        h,e=g.tree_hash(c['leaves']);need(h==tree,'recomputed actual source tree');all_entries.append(e)
    base,parent,head=all_entries;m=g.unique_json(g.read_regular(source/'inputs.json',g.MIB,INPUT));need((m['parent'],m['base_tree'],m['validation_parent'],m['validation_parent_tree'],m['product_tree'],m['off_tree'])==(B,BT,P,PT,PRODUCT,OFFTREE),'exact qualification input')
    changes=lambda x,y:{k for k in set(x)|set(y) if x.get(k)!=y.get(k)}
    need(changes(parent,head)==CORRECTION and changes(base,head)==set(m['changes']),'exact correction and approved changes')
    need(set(m['product_files'])==CHANGED and set(m['files'])==set(m['changes'])-{WORKFLOW,PREFIX+'inputs.json'},'exact changed path manifest scope')
    for n,v in m['files'].items():need(head[n]==(v['mode'],v['blob']),'actual changed blob '+n)
    for n,v in m['base_files'].items():need(base[n]==(v['mode'],v['blob']),'actual base blob '+n)
    for n,h in [('w0_writer.cpp',WRITER_SHA),('generate_fixture.py',GEN_SHA),('memory_graph_set.hpp',HEADER_SHA),('qualify.py',QUAL_SHA),('inputs.json',INPUT)]:
        b=g.read_regular(source/n,g.MIB,h);need(head[PREFIX+n]==('100644',blob(b)),'physical exact fixture/qualifier source '+n)
    product={**base,**{n:head[n] for n in CHANGED}};need(g.tree_hash(rows(product))[0]==PRODUCT,'exact product-only source tree')
    frozen={**base,**{n:(v['mode'],v['blob']) for n,v in m['frozen_files'].items()}};need(g.tree_hash(rows(frozen))[0]==OFFTREE,'exact CI-attested frozen OFF tree')
    cmake=g.read_regular(source/'base-CMakeLists.txt',g.MIB,CMAKE_SHA);need(base['CMakeLists.txt']==('100644',blob(cmake)),'actual base CMake')
    pair={**product,'CMakeLists.txt':('100644',blob(cmake+m['pair_fragment'].encode())),'src/storage/memory_graph_set.hpp':head[PREFIX+'memory_graph_set.hpp'],'tests/w0_benchmark/writer.cpp':head[PREFIX+'w0_writer.cpp']};need(g.tree_hash(rows(pair))[0]==PAIRSRC,'reconstructed benchmark product+helper tree')
    return m

def oracle():
    """Independent exact seed/warm/full request and measured final RDF. Not native."""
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
    need(not stderr and 0<len(stdout)<=g.OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,'canonical complete stdout/empty stderr')
    lines=stdout.decode('ascii').splitlines();need(len(lines)==518 and lines[0]=='ACCOUNT 4 512 512 512 512 4','exact native account/4-way overlap')
    start=1;epochs=[];latencies=[];lane_sums=[]
    for l in range(4):
        t=lines[start].split(' ');need(len(t)==8 and t[0]=='LANE' and number(t[1])==l and number(t[6])==160 and t[7]==FINAL[l],'exact final lane and RDF')
        epoch=tuple(number(x,2**32-1) for x in t[2:6]);need(any(epoch) and epoch not in epochs,'distinct nonzero graph epochs');epochs.append(epoch);start+=1;local=[]
        for j in range(128):
            t=lines[start].split(' ');need(len(t)==5 and t[0]=='EVENT' and number(t[1])==l and number(t[2])==j and number(t[3])==33+j,'exact ordered commit receipt')
            v=number(t[4]);need(v>0,'positive native API ns');local.append(v);latencies.append(v);start+=1
        lane_sums.append(sum(local))
    t=lines[start].split(' ');need(len(t)==2 and t[0]=='PASS' and start==517,'exact terminal record');wall=number(t[1]);need(0<wall<int(g.DEADLINE*1e9) and max(lane_sums)<=wall and sum(lane_sums)>wall,'positive consistent native wall and actual overlap')
    ordered=sorted(latencies);stats={f'p{p}_ns':ordered[math.ceil(p/100*len(ordered))-1] for p in (50,95,99)}
    return {'verified':True,'workers':4,'validated':512,'triple_edits':1024,'lane_versions':[160]*4,'lane_epochs':epochs,'exact_final_bags':FINAL,'wall_ns':wall,'api_ns':stats,'commits_per_second':512e9/wall,'stdout_sha256':g.sha(stdout)}

def typed_failure(stdout,stderr):
    # partial is never pass; typed native ACCOUNT/ERROR only fully canonical.
    try:
        need(not stderr and 0<len(stdout)<=4096 and stdout.endswith(b'\n'),'bounded failure records')
        lines=stdout.decode('ascii').splitlines();need(2<=len(lines)<=6,'failure record count');a=lines[0].split(' ');need(len(a)==7 and a[0]=='ACCOUNT','failure account');n,offered,issued,returned,valid,peak=map(number,a[1:]);need(n==4 and offered==512 and 0<=valid<=returned<=issued<=offered and 0<=peak<=4,'failure counts')
        errors={}
        for row in lines[1:]:
            x=row.split(' ');need(len(x)==3 and x[0]=='ERROR' and 0<=number(x[1])<=4 and x[2] in ('BUSY','STALE','OOM','EXCEPTION','UNKNOWN','SETUP') and x[1] not in errors,'typed failure line');errors[x[1]]=x[2]
        return {'native_partial_account':{'offered':offered,'issued':issued,'returned':returned,'valid':valid,'peak':peak},'errors':errors,'exact_work':False}
    except (ValueError,UnicodeError,g.Hold):return None

def check_pair(directory,inputs):
    need(directory.is_dir() and not directory.is_symlink() and {x.name for x in directory.iterdir()}=={'off','on'},'exact P1 pair root');evidence=[]
    for mode in ('off','on'):
        a=A[mode];d=directory/mode;need(d.is_dir() and not d.is_symlink() and {x.name for x in d.iterdir()}=={'artifact.zip','manifest.json','SHA256SUMS',NAME,'triplebit'},'exact P1 mode inventory')
        zraw=g.read_regular(d/'artifact.zip',32*g.MIB,a['zip']);need(len(zraw)==a['size'],'provider ZIP exact size')
        files={n:g.read_regular(d/n,16*g.MIB if n in (NAME,'triplebit') else g.MIB) for n in (NAME,'triplebit','manifest.json','SHA256SUMS')};need(g.sha(files[NAME])==a['binary'] and len(files[NAME])==a['binary_size'],'actual provider W0 binary');need(files[NAME][:6]==b'\x7fELF\x02\x01' and files[NAME][18:20]==b'>\0','exact W0 x86-64 ELF')
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            need(len(z.infolist())==4 and set(z.namelist())==set(files),'exact four ZIP members')
            for i in z.infolist():need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and i.file_size==len(files[i.filename]) and z.read(i)==files[i.filename],'bounded exact ZIP bytes')
        need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in (NAME,'triplebit','manifest.json')).encode(),'canonical checksums')
        m=g.unique_json(files['manifest.json']);need(m['mode']==mode and m['pair_evidence_sha256']==PAIR,'actual paired mode proof');e={k:v for k,v in m.items() if k not in ('mode','files','pair_evidence_sha256')};need(g.sha(g.canon(e))==PAIR,'exact provider canonical evidence')
        req={'kind':'p1-endpoint-w0-short512-cli-build-only-v1','source':S,'tree':T,'parent':P,'parent_tree':PT,'source_base':B,'source_base_tree':BT,'frozen_off_tree':OFFTREE,'product_tree':PRODUCT,'paired_source_tree':PAIRSRC,'input_manifest_sha256':INPUT,'flags':['-O3','-DNDEBUG','-std=c++20'],'macro_only_difference':MACRO,'common_frozen_macro':FROZEN,'compile_tus':28,'fixture_sha256':FIX,'short_final_rdf_sha256':FINAL,'writer_pin':inputs['files'][PREFIX+'w0_writer.cpp'],'graph_set_header_pin':inputs['files'][PREFIX+'memory_graph_set.hpp'],'graph_lanes':4,'rows_per_lane':8192,'warm_updates':64,'timed_updates':512,'timed_updates_per_lane':128,'retained_full_fixture':True,'required_rlimit_as_soft_bytes':g.AS_SOFT,'required_rlimit_as_hard_bytes':g.AS_HARD,'native_workload_executed':False,'benchmark_executed':False,'test_overlay_used':False}
        need(all(e.get(k)==v for k,v in req.items()) and e['compiler']==COMPILER and all(g.shape(e[k]) for k in ('normalized_compile_sha256','normalized_link_sha256','cli_normalized_link_sha256')),'exact product/fixture/compiler/cap proof')
        for k,v in A.items():need(e['proofs'][k]=={'core_members':CORE_MEMBERS,'core_sha256':v['core'],'helper_object_sha256':HELPER,'repo_dependencies':DEPS} and e['binaries'][k]=={'sha256':v['binary'],'size':v['binary_size']},'actual core/helper/build pin')
        cli=e['cli_binaries'][mode];need(set(cli)=={'sha256','size','object_sha256'} and g.shape(cli['object_sha256']) and cli['sha256']==g.sha(files['triplebit']) and cli['size']==len(files['triplebit']),'exact paired CLI member')
        need(m['files']=={NAME:e['binaries'][mode],'triplebit':{'sha256':cli['sha256'],'size':cli['size']}},'exact all binary manifest members');evidence.append(e)
    need(evidence[0]==evidence[1],'same exact pair evidence');return evidence[0]

PROVIDER_SHA='f804717775f5ee1e839ee2065e9fd2d95b8ccb2d1a834a200abdbf30d1618b14'
BRANCH='validation/p1-endpoint-20261229'
ORDINARY_SKIPPED={'release-artifacts':ORDINARY_RELEASE,'publish-release':162521094327}
SCOPE='P1 existing-ID independent four-graph short512; frozen common ON, endpoint delta OFF/ON; no same-graph/durable claim'
RUNTIME_SCOPE='P1 one sequential ABBA under unchanged caps'
def validate_provider(source):
    p=g.unique_json(g.read_regular(source/'provider.json',g.MIB,PROVIDER_SHA))
    need(set(p)=={'kind','ordinary','dedicated'} and p['kind']=='p1-actual-public-ci-and-artifact-proof-v1','exact public provider proof')
    def validate(x,run_id,required,skipped,has_artifacts):
        need(set(x)==({'run','jobs','artifacts'} if has_artifacts else {'run','jobs'}),'exact provider scope')
        need(x['run']=={'id':run_id,'head_sha':S,'head_branch':BRANCH,'run_attempt':1,'event':'push','status':'completed','conclusion':'success'},'actual exact run success')
        jobs=x['jobs'];need(len(jobs)==len(required)+len(skipped),'all jobs accounted');by_name={j['name']:j for j in jobs};need(set(by_name)==set(required)|set(skipped),'exact unfiltered job names')
        for name,j in by_name.items():
            ok=name in required;need(j=={'id':(required if ok else skipped)[name],'name':name,'head_sha':S,'run_id':run_id,'run_attempt':1,'status':'completed','conclusion':'success' if ok else 'skipped'},'exact actual job identity and result')
    validate(p['ordinary'],52520107947,ORDINARY_JOBS,ORDINARY_SKIPPED,False)
    validate(p['dedicated'],52520107950,SPECIAL_JOBS,{},True)
    arts=p['dedicated']['artifacts'];need(len(arts)==2 and {a['id'] for a in arts}=={a['id'] for a in A.values()},'exact paired artifact IDs')
    for mode,a in A.items():
        x=next(k for k in arts if k['id']==a['id'])
        need(x['name']==f'p1-endpoint-short512-cli-{mode}-{S}' and x['size_in_bytes']==a['size'] and x['digest']=='sha256:'+a['zip'] and x['expired'] is False and x['workflow_run']=={'id':52520107950,'repository_id':1478038091,'head_repository_id':1478038091,'head_branch':BRANCH,'head_sha':S},'actual artifact association')
    return True

class Adapter:
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha):
        need(mode in A,'explicit P1 mode');self.mode=mode;self.workspace=pathlib.Path(workspace).resolve(strict=True);self.directory=self.workspace/'p1-artifacts';self.source=self.workspace/'p1-source';self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha
        self.binary=self.directory/mode/NAME;self.binary_sha=A[mode]['binary'];self.binary_size=A[mode]['binary_size'];self.argv=[str(self.binary),'4'];self.allocator='single-arena';self.artifact_roots=(self.directory,self.source);self.scope=SCOPE
    def verify_provenance(self):
        inp=validate_source(self.source);oracle();check_pair(self.directory,inp);return True
    def verify_ordinary_ci(self):return validate_provider(self.source)
    def verify_runtime_approval(self):
        return ci_admission.validate_runtime_approval(self.workspace,'p1',self.plan_sha,self.approval_sha,self.observed_sha,PAIR,PROVIDER_SHA,RUNTIME_SCOPE)
    verify_receipts=staticmethod(verify_receipts)
    diagnose_failure=staticmethod(typed_failure)
