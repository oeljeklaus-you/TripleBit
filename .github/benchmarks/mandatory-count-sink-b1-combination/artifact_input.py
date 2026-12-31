"""Pure exact static ZIP receiver: no acquisition, extraction, compiler or execution."""
import hashlib,io,json,re,stat,zipfile
from pathlib import PurePosixPath

CAP=16*1024*1024
STATIC_TOTAL=32*1024*1024
LOG=2_000_000
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
ROLE={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{PurePosixPath(x).name+'.o.d' for x in CORE}
MEMBERS={'source.json','identity.json','cleanup.json','summary.json','SHA256SUMS'}|{r+'/'+n for r in ('off','on') for n in ROLE}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded raw JSON')
    def pairs(items):
        out={}
        for k,v in items:
            need(k not in out,'duplicate raw JSON key');out[k]=v
        return out
    def bad(_):raise ValueError('nonfinite raw JSON')
    def finite_float(token):
        v=float(token);need(v==v and v not in (float('inf'),float('-inf')),'finite raw JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite_float)
def pair(prior,b1):
    need(type(b1) is int and b1 in (0,1),'exact B1 scope')
    need(type(prior) is dict and set(prior['pairs'])=={'off','on'},'closed prior pair selector')
    p=prior['pairs']['on' if b1 else 'off']
    need(type(p['b1']) is int and p['b1']==b1 and type(p['raw_members']) is int and p['raw_members']==63 and set(p['members'])==MEMBERS,'exact prior static member scope')
    return p
def member_names():
    return set(MEMBERS)
def receive(raw,prior,b1):
    p=pair(prior,b1);pr=p['provider']
    need(type(raw) is bytes and 0<len(raw)<=CAP and pin(raw)=={'bytes':pr['zip_bytes'],'sha256':pr['zip_sha256']},'exact selected provider ZIP only')
    out={}
    with zipfile.ZipFile(io.BytesIO(raw),'r') as z:
        ii=z.infolist()
        need(len(ii)==len(set(q.filename for q in ii))==63 and set(q.filename for q in ii)==MEMBERS,'closed unique prior ZIP inventory')
        need(sum(q.file_size for q in ii)==p['raw_bytes']<=STATIC_TOTAL,'exact bounded aggregate raw bytes before read')
        for q in ii:
            cap=LOG if q.filename.endswith(('.log','.txt','.d','.json')) or q.filename=='SHA256SUMS' else CAP
            expected=p['members'][q.filename]
            need(not q.is_dir() and q.create_system==3 and stat.S_ISREG(q.external_attr>>16) and stat.S_IMODE(q.external_attr>>16)==0o644 and q.flag_bits==8 and q.compress_type==zipfile.ZIP_DEFLATED and 0<q.file_size<=cap and q.file_size==expected['bytes'],'exact ordinary closed member metadata')
            with z.open(q,'r') as stream:b=stream.read(q.file_size+1)
            need(pin(b)==expected,'exact raw bounded member CRC/bytes and digest')
            out[q.filename]=b
        need(z.testzip() is None,'exact prior complete ZIP CRC')
    need(out['SHA256SUMS']==''.join(sha(b)+'  '+k+'\n' for k,b in sorted(out.items()) if k!='SHA256SUMS').encode('ascii'),'exact closed static checksums')
    need(canon(strict(out['source.json']))==canon(p['source']) and canon(strict(out['identity.json']))==canon(p['identity']),'exact provider and independent static receipts')
    need(canon(strict(out['cleanup.json']))==canon({'work_absent':True,'native_started':False,'fixture_executed':False}),'exact compiler-only cleanup')
    need(canon(strict(out['summary.json']))==canon({'status':'PASS_MATCHED_COMPILER_ONLY','source':pin(out['source.json']),'identity':pin(out['identity.json']),'native':False,'timing':False}),'exact static summary')
    pins={}
    for r,mode in (('off',0),('on',1)):
        rec=strict(out[r+'/role.json']);expected=p['identity']['roles'][r]
        need(type(rec['b1']) is type(rec['s2']) is type(rec['mode']) is int and (rec['b1'],rec['s2'],rec['mode'])==(b1,1,mode) and rec['phase']=='b1-combination-compile-only','exact role compile scope')
        need(pin(out[r+'/role.json'])==expected['role_json'] and pin(out[r+'/focus'])==expected['elf']==rec['binary'] and pin(out[r+'/focus.o'])==expected['helper'] and pin(out[r+'/libtriplebit_core.a'])==expected['archive']==rec['archive'],'exact prior raw binary and archive pin')
        pins[r]=expected['elf']
    binding={'provider':pr,'raw_members':63,'raw_bytes':p['raw_bytes'],'zip':pin(raw),'source':pin(out['source.json']),'identity':pin(out['identity.json']),'checksums':pin(out['SHA256SUMS']),'roles':pins,'static_only':True,'both_verified_before_either_native':True}
    return binding,{r:out[r+'/focus'] for r in ('off','on')}
def binding_from_prior(prior,b1):
    p=pair(prior,b1);pr=p['provider'];m=p['members']
    return {'provider':pr,'raw_members':63,'raw_bytes':p['raw_bytes'],'zip':{'bytes':pr['zip_bytes'],'sha256':pr['zip_sha256']},'source':m['source.json'],'identity':m['identity.json'],'checksums':m['SHA256SUMS'],'roles':{r:p['identity']['roles'][r]['elf'] for r in ('off','on')},'static_only':True,'both_verified_before_either_native':True}
if __name__=='__main__':raise SystemExit(78)
