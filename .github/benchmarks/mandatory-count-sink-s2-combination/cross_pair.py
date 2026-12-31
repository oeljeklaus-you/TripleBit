"""Pure pair and cross-pair correctness receipt validation only; no I/O or authority."""
import hashlib,json,re
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BRANCHES={0:'validation/mandatory-count-sink-s2-off-combination-20270101',1:'validation/mandatory-count-sink-s2-on-combination-20270101'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def info(raw):return {'bytes':len(raw),'sha256':sha(raw)}
def paired(receiver,s2,off,on):
    need(type(s2) is int and s2 in (0,1),'exact fixed S2 pair')
    a=receiver.parse(off,s2,0);b=receiver.parse(on,s2,1)
    scenes=receiver.spec()['scenes']
    for i,(x,y) in enumerate(zip(a,b)):
        g,k=divmod(i,5)
        if k<3 and scenes[g%11]['eligible']:
            need(x[0]==y[0] and x[3:13]==y[3:13],'exact eligible target logical and physical work')
        else:need(x==y,'exact unchanged fallback and factor receipts')
    return {'s2':s2,'count_receipts':220,'stage_receipts':20,'full_graph_bag_checks_in_helper':64,
            'stdout':{'off':info(off),'on':info(on)},'benchmark':False,'native_authority':False}
def strict_obj(raw):
    def pairs(seq):
        out={}
        for k,v in seq:
            need(k not in out,'duplicate JSON key');out[k]=v
        return out
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,'bounded raw JSON')
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs)
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
STATIC={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{x.rsplit('/',1)[1]+'.o.d' for x in CORE}
NATIVE={'inherited-limits.json','actual-process-limits.txt','observed-cgroup.txt','process-group-cleanup.json','exit-status.txt','binary-after.sha256','stdout','stderr','resource.txt','receipt.json'}
def inventory(files):
    want={'source.json','identity.json','summary.json','cleanup.json','SHA256SUMS'}
    for role in ('off','on'):
        want|={'compiler/'+role+'/'+p for p in STATIC}|{role+'/'+p for p in NATIVE}
    need(set(files)==want,'closed exact pair raw paths')
    large=small=0
    for p,v in files.items():
        big=p.startswith('compiler/') or p=='identity.json'
        cap=(2_000_000 if p.endswith(('.log','.txt','.d','.json')) else 16*1024*1024) if big else 65536
        need((0 if p.endswith('/stderr') else 1)<=len(v)<=cap,'bounded exact pair member')
        if big:large+=len(v)
        else:small+=len(v)
    need(large<=32*1024*1024 and small<=1024*1024,'original static and focused aggregate caps')
def exact_pair(receiver,s2,files,expected_head,expected_tree,expected_source_pins):
    need(type(s2) is int and s2 in (0,1),'exact pair')
    need(type(files) is dict and 0<len(files)<=100 and all(type(v) is bytes for v in files.values()),'bounded raw inventory')
    inventory(files)
    checksum=files['SHA256SUMS']
    need(checksum==''.join(sha(v)+'  '+p+'\n' for p,v in sorted(files.items()) if p!='SHA256SUMS').encode('ascii'),'exact closed raw checksums')
    s=strict_obj(files['source.json']);summary=strict_obj(files['summary.json'])
    need(s['head']==expected_head and s['tree']==expected_tree and s['parent']==BASE and s['source_pins']==expected_source_pins,'exact same source head/tree and reviewed pins')
    need(s['s2']==s2 and s['benchmark'] is False and s['event']=={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':expected_head,'ref':'refs/heads/'+BRANCHES[s2]},'exact pair-bound first-created event')
    provider=s['provider']
    need(set(provider)=={'repository','run_id','run_attempt','job'} and provider['repository']=='oeljeklaus-you/TripleBit' and type(provider['run_id']) is int and provider['run_id']>0 and provider['run_attempt']==1 and provider['job']=='focused','exact pair source provider projection; independent live verification still required')
    paired_result=paired(receiver,s2,files['off/stdout'],files['on/stdout'])
    need(summary=={'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired_result,'benchmark':False,'cleanup_verified':True},'exact pair result')
    need(strict_obj(files['cleanup.json'])=={'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True},'exact cleanup receipt')
    identity=strict_obj(files['identity.json'])
    need(identity['s2']==s2 and identity['both_verified_before_either_native'] is True and identity['changed_core']==['src/query/algebra.cpp'],'exact pair static identity')
    pids=[]
    for name,mode in (('off',0),('on',1)):
        group=strict_obj(files[name+'/process-group-cleanup.json']);pids.append(group['pid'])
        need(type(group['pid']) is int and group['pid']>0 and group['status']=='CLEAN' and group['leader_reaped'] is True and group['absence_verified'] is True and group['body_completed'] is True and group['initial_survivors']==0 and group['term_sent'] is False and group['kill_sent'] is False,'exact clean group/reap')
        rec=strict_obj(files[name+'/receipt.json']);b=files['compiler/'+name+'/focus']
        role=strict_obj(files['compiler/'+name+'/role.json'])
        need(role['s2']==s2 and role['mode']==mode and role['phase']=='s2-combination-correctness' and role['binary']==info(b) and identity['roles'][name]['role_json']==info(files['compiler/'+name+'/role.json']),'exact role static receipt binding')
        limits=strict_obj(files[name+'/inherited-limits.json'])
        need(limits['as']['requested']==[268435456,1073741824] and limits['fsize']['requested']==[65536,65536] and re.search(rb'^Max address space +268435456 +1073741824 +bytes',files[name+'/actual-process-limits.txt'],re.M) and re.search(rb'^Max file size +65536 +65536 +bytes',files[name+'/actual-process-limits.txt'],re.M),'exact original physical cap receipt')
        need(rec['role']==name and rec['s2']==s2 and rec['binary']==info(b)==identity['roles'][name]['binary'] and files[name+'/binary-after.sha256']==(sha(b)+'\n').encode(),'exact raw executable identity')
        need(rec['verification']==[list(x) for x in receiver.parse(files[name+'/stdout'],s2,mode)] and rec['stdout']==info(files[name+'/stdout']) and files[name+'/stderr']==b'' and files[name+'/exit-status.txt']==b'0\n' and rec['exit']==0 and rec['no_file_write'] is True and rec['argv_count']==0 and rec['resource_only'] is True and rec['benchmark'] is False and rec['status']=='PASS_FOCUSED_CORRECTNESS_ONLY' and len(files[name+'/stdout'])+len(files[name+'/stderr'])<=65536,'exact role EOF stdout and semantic gate')
    need(len(set(pids))==2,'distinct recorded same-job child identities')
    return provider['run_id'],{(s2,0):files['off/stdout'],(s2,1):files['on/stdout']}
def cross_pair(receiver,pair0,pair1,expected_head,expected_tree,expected_source_pins):
    need(all(type(x) is str and re.fullmatch('[0-9a-f]{40}',x) for x in (expected_head,expected_tree)),'exact reviewed source identity')
    a,x=exact_pair(receiver,0,pair0,expected_head,expected_tree,expected_source_pins)
    b,y=exact_pair(receiver,1,pair1,expected_head,expected_tree,expected_source_pins)
    need(a!=b,'distinct provider runs and fixed pair branches')
    result=receiver.verify({**x,**y})
    need(result['count_receipts']==440 and result['stages']==40 and result['native_authority'] is False and result['benchmark'] is False,'exact four-role logical closure')
    return {'status':'PURE_CROSS_PAIR_RECEIPT_CHECK_ONLY','result':result,'provider_runs':[a,b],
            'requires_independent_provider_and_full_static_physical_raw_audits':True,'performance_claim':False,'native_authority':False}
if __name__=='__main__':raise SystemExit(78)
