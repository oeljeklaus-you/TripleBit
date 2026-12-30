"""Pure new B1 prework pair source/build/ZIP proof; actual real pins still pending."""
import json,hashlib,io,pathlib,stat,zipfile
import recovery_guard as g
import b1_prework_source as s
NAME='triplebit_w0_concurrent_benchmark'
CORE_MEMBERS='hybrid.cpp.o text.cpp.o vector.cpp.o regex.cpp.o digest.cpp.o rdf_value.cpp.o shacl.cpp.o syntax.cpp.o sparql_update.cpp.o algebra.cpp.o execution.cpp.o explore.cpp.o parallel_scan.cpp.o query_workers.cpp.o storage.cpp.o wal_changes.cpp.o wal_dictionary.cpp.o scan.cpp.o snapshot.cpp.o dataset_backup.cpp.o dataset_vacuum.cpp.o'.split()
DEPS=['include/triplebit.hpp','src/storage/memory_generation.hpp','src/storage/memory_graph_set.hpp','src/storage/memory_session.hpp','tests/w0_benchmark/writer.cpp']

CORE_TUS='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
FIX="4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb"
FINAL=['0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7', 'f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc', '22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea', 'af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4']
need=g.need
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
def validate_build_data(p,pins):
    need(type(p) is dict and set(p)=={'benchmark_executed','binaries','pair_evidence_sha256','proofs','source','tree'} and p['benchmark_executed'] is False and p['source']==s.SOURCE and p['tree']==s.SOURCE_TREE and p['pair_evidence_sha256']==pins['pair'],'exact actual compiler-only new B1 provider log proof')
    A=pins['artifacts'];need(set(p['proofs'])==set(p['binaries'])==set(A)=={'off','on'},'exact two new modes')
    for mode,a in A.items():
        q=p['proofs'][mode];need(set(q)=={'core_sha256','core_size','core_members','core_object_sha256','helper_object_sha256','repo_dependencies'} and q['core_sha256']==a['core'] and q['core_size']==a['core_size'] and q['core_members']==CORE_MEMBERS and q['helper_object_sha256']==pins['helper'] and q['repo_dependencies']==DEPS,'actual independently pinned core archive and helper object')
        need(set(q['core_object_sha256'])==set(CORE_TUS) and all(g.shape(v) for v in q['core_object_sha256'].values()) and q['core_object_sha256']['src/storage/snapshot.cpp']==a['snapshot_object'],'actual exact source-mode core proof')
        need(p['binaries'][mode]=={'sha256':a['binary'],'size':a['binary_size']},'actual exact executable build')
    off=p['proofs']['off']['core_object_sha256'];on=p['proofs']['on']['core_object_sha256']
    need({n for n in off if off[n]!=on[n]}=={'src/storage/snapshot.cpp'},'actual identical other 20 core objects and helper')
    return p
def validate_manifest(m,mode,inputs,build,pins):
    a=pins['artifacts'][mode];need(m['mode']==mode and m['pair_evidence_sha256']==pins['pair'] and m['files']=={NAME:{'sha256':a['binary'],'size':a['binary_size']}},'exact mode and new actual binary')
    e={k:v for k,v in m.items() if k not in ('mode','files','pair_evidence_sha256')};need(g.sha(g.canon(e))==pins['pair'],'exact pair proof from actual CI log')
    req={'kind':'w0-b1-block-pair-short512-prework-build-only-v1','source':s.SOURCE,'tree':s.SOURCE_TREE,'parent':s.PRIOR,'parent_tree':s.PRIOR_TREE,'source_base':s.BASE,'source_base_tree':s.BASE_TREE,'frozen_product_tree':s.FROZEN_TREE,'product_tree':s.PRODUCT,'paired_source_tree':s.PAIR_SRC,'input_manifest_sha256':s.PROOF_SHA['inputs.json'],'compiler':pins['compiler'],'flags':['-O3','-DNDEBUG','-std=c++20'],'common_macro':'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','macro_only_difference':'-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1','compile_tus':28,'fixture_sha256':FIX,'short_final_rdf_sha256':FINAL,'writer_pin':inputs['files'][s.PREFIX+'w0_writer.cpp'],'graph_set_header_pin':inputs['files'][s.PREFIX+'memory_graph_set.hpp'],'graph_lanes':4,'rows_per_lane':8192,'warm_updates':64,'timed_updates':512,'timed_updates_per_lane':128,'retained_full_fixture':True,'prework_barrier':s.PREWORK,'original_writer_sha256':s.OLD_WRITER_SHA,'required_rlimit_as_soft_bytes':g.AS_SOFT,'required_rlimit_as_hard_bytes':g.AS_HARD,'native_workload_executed':False,'benchmark_executed':False,'test_overlay_used':False}
    need(set(e)==set(req)|{'normalized_compile_sha256','normalized_link_sha256','proofs','binaries'} and all(e.get(k)==v for k,v in req.items()) and all(g.shape(e[k]) for k in ('normalized_compile_sha256','normalized_link_sha256')),'exact new matched build compiler, prework protocol, original body and caps')
    need(e['proofs']==build['proofs'] and e['binaries']==build['binaries'],'actual core/binary/compiler-only log proof')
    return e
def check_pair(directory,inputs,build,pins):
    directory=pathlib.Path(directory);need(directory.is_dir() and not directory.is_symlink() and {x.name for x in directory.iterdir()}=={'off','on'},'exact new B1 pair root')
    ev=[];member_pins={}
    for mode,a in pins['artifacts'].items():
        d=directory/mode;need(d.is_dir() and not d.is_symlink() and {x.name for x in d.iterdir()}=={'artifact.zip','manifest.json','SHA256SUMS',NAME},'exact B1 mode inventory')
        zraw=g.read_regular(d/'artifact.zip',32*g.MIB,a['zip']);need(len(zraw)==a['size'],'actual provider ZIP exact size')
        files={NAME:g.read_regular(d/NAME,16*g.MIB,a['binary']),'manifest.json':g.read_regular(d/'manifest.json',g.MIB,a['manifest']),'SHA256SUMS':g.read_regular(d/'SHA256SUMS',4096,a['checksums'])}
        need(len(files[NAME])==a['binary_size'] and files[NAME][:6]==b'\x7fELF\x02\x01' and files[NAME][18:20]==b'>\0','exact bounded provider ELF bytes')
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            need(len(z.infolist())==3 and set(z.namelist())==set(files),'exact flat member inventory')
            for i in z.infolist():need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and i.file_size==len(files[i.filename]) and z.read(i)==files[i.filename],'safe exact ZIP member')
        need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in (NAME,'manifest.json')).encode(),'canonical exact checksums')
        ev.append(validate_manifest(g.unique_json(files['manifest.json']),mode,inputs,build,pins))
        member_pins[mode]={n:{'sha256':g.sha(b),'size':len(b)} for n,b in files.items()}
    need(len(ev)==2 and ev[0]==ev[1],'same canonical new pair evidence')
    return {'pair_evidence':ev[0],'member_pins':member_pins}
