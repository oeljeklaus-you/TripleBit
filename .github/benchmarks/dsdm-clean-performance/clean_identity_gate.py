"""HARD source-only prospective clean OFF identity / ON isolated change gate.
Input supplied in-memory actual or pure-model raw leaves; no compiler/ref/native authority.
"""
import hashlib,json,re,struct
from pathlib import PurePosixPath
CAP=16*1024*1024;TOTAL=32*1024*1024;LOG=2_000_000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded JSON')
    def pairs(v):
        o={}
        for k,x in v:
            need(k not in o,'duplicate JSON field');o[k]=x
        return o
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(t):
        v=float(t);need(v==v and v not in (float('inf'),float('-inf')),'finite JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def archive(raw):
    need(type(raw) is bytes and 8<len(raw)<=CAP and raw[:8]==b'!<arch>\n','exact ar magic')
    i=8;strings=None;symbols=False;out={}
    while i<len(raw):
        need(i+60<=len(raw),'bounded ar header')
        h=raw[i:i+60];need(h[58:60]==b'`\n' and h[48:58].strip().isdigit(),'canonical ar header')
        n=int(h[48:58]);end=i+60+n;need(n>0 and end+n%2<=len(raw) and (not n%2 or raw[end:end+1]==b'\n'),'bounded ar member')
        key=h[:16].decode('ascii').strip();b=raw[i+60:end];i=end+n%2
        if key=='/':
            need(not symbols and not out and strings is None,'one first symbol table');symbols=True;continue
        if key=='//':
            need(symbols and strings is None and not out,'one long-name table');strings=b;continue
        if key.startswith('/'):
            need(strings is not None and key[1:].isdigit(),'valid long filename reference')
            a=int(key[1:]);z=strings.find(b'/\n',a)
            need(0<=a<z and (a==0 or strings[a-2:a]==b'/\n'),'bounded exact long name start');key=strings[a:z].decode('ascii')
        else:
            need(key.endswith('/'),'short ar name');key=key[:-1]
        need(key not in out and re.fullmatch('[A-Za-z0-9_]+\\.cpp\\.o',key) is not None,'unique ordinary archive object')
        out[key]=b
    need(i==len(raw) and symbols and len(out)==21,'closed archive');return out
def verify_role(files,mode,prior,expected_source):
    need(type(mode) is int and mode in (0,1),'exact clean role')
    r=strict(files['role.json'])
    need(set(r)=={'archive','binary','clean_source','entry','mode','needed','objects','phase','recipes','source_after','source_before'} and r['phase']=='compiler-only','exact role schema')
    need(type(r['mode']) is int and r['mode']==mode and r['clean_source']==r['source_before']==r['source_after']==expected_source,'exact same future reviewed source pre/post')
    need(r['recipes']==prior['recipes'] and pin(files['compiler.log'])==prior['compiler_log'],'exact original clean compiler argv and diagnostics')
    raw=archive(files['libtriplebit_core.a'])
    need(set(r['objects'])==set(prior['objects']) and list(raw)==[PurePosixPath(x).name+'.o' for x in [q[q.index('-c')+1].split('/source/',1)[1] for q in r['recipes'][:21]]],'exact ordered archive role')
    need(r['archive']==pin(files['libtriplebit_core.a']),'exact archive pin')
    changes=[]
    for name,old in prior['objects'].items():
        v=r['objects'][name];p={k:v[k] for k in ('bytes','sha256')};dep=v['dependencies']
        need(v['file']==old['file'] and p==pin(raw[v['file']]) and pin(files[v['file']+'.d'])==old['depfile'] and dep['sha256']==old['depfile']['sha256'],'exact raw object and old dependency file')
        need(sha(canon(dep))==old['new_dependencies_sha256'],'exact unchanged dependencies except source snapshot blob')
        if p!=old['object']:changes.append(name)
    need(changes==([] if mode==0 else ['src/storage/snapshot.cpp']),'OFF all21 identical; ON only snapshot change from old ON')
    entry=r['entry']
    need({k:entry[k] for k in ('bytes','sha256')}==prior['entry']==pin(files['performance.o']) and pin(files['performance.o.d'])==prior['entry_depfile'] and sha(canon(entry['dependencies']))==prior['entry_dep_receipt_sha256'],'same raw prior performance helper; no trace hook')
    need(r['binary']==pin(files['performance']) and r['needed']==prior['needed'],'exact linked ELF receipt')
    b=files['performance'];need(b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,62),'ordinary x86-64 PIE')
    phoff=struct.unpack_from('<Q',b,32)[0];phsize,phnum=struct.unpack_from('<HH',b,54)
    need(phsize==56 and phoff+phnum*56<=len(b),'bounded ELF program headers')
    interp=[];st=[]
    for j in range(phnum):
        t,flags,offset,_,_,size,_,_=struct.unpack_from('<IIQQQQQQ',b,phoff+j*56)
        if t==3:interp.append(b[offset:offset+size])
        if t==0x6474e551:st.append(flags)
    need(interp==[b'/lib64/ld-linux-x86-64.so.2\0'] and st==[6],'exact interpreter and nonexec stack')
    dyn=files['elf-dynamic.txt'].decode('ascii')
    need(re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dyn)==r['needed'] and not re.search(r'\((?:RPATH|RUNPATH)\)',dyn),'exact dynamic witness')
    if mode==0:need(r['archive']==prior['archive'] and r['binary']==prior['binary'],'exact OFF prior archive and helper ELF')
    else:need(r['archive']!=prior['archive'] and r['binary']!=prior['binary'],'ON archive and helper ELF reflect new snapshot')
    return {'mode':mode,'changed_from_prior_clean_role':changes,'archive':r['archive'],'elf':r['binary'],'core_objects':21,'helper':prior['entry'],'native_authority':False}
def verify_packet(files,pins,expected_source,expected_source_receipt):
    need(type(files) is dict and all(type(k) is str and type(v) is bytes for k,v in files.items()),'immutable raw mapping')
    p=pins['roles'];names={'source.json','summary.json','SHA256SUMS'}
    for r in ('off','on'):
        names|={r+'/'+n for n in ['compiler.log','role.json','libtriplebit_core.a','performance','performance.o','performance.o.d','elf-headers.txt','elf-dynamic.txt']+[v['file']+'.d' for v in p[r]['objects'].values()]}
    need(set(files)==names and len(files)==61 and sum(map(len,files.values()))<=TOTAL,'closed 61 exact prior static schema')
    need(all(0<len(v)<=(LOG if k.endswith(('.json','.log','.txt','.d')) or k=='SHA256SUMS' else CAP) for k,v in files.items()),'member caps')
    need(files['SHA256SUMS']==''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode(),'exact raw checksum closure')
    need(canon(strict(files['source.json']))==canon(expected_source_receipt),'exact separately reviewed future source event receipt')
    a=verify_role({k[4:]:v for k,v in files.items() if k.startswith('off/')},0,p['off'],expected_source)
    b=verify_role({k[3:]:v for k,v in files.items() if k.startswith('on/')},1,p['on'],expected_source)
    need(a['archive']!=b['archive'] and a['elf']!=b['elf'] and a['helper']==b['helper'],'exact matched role isolation')
    summary=strict(files['summary.json'])
    ro={k:strict(files[k+'/role.json']) for k in ('off','on')}
    order=[q[q.index('-c')+1].split('/source/',1)[1] for q in p['off']['recipes'][:21]]
    changed=[k for k in order if {f:ro['off']['objects'][k][f] for f in ('bytes','sha256')}!={f:ro['on']['objects'][k][f] for f in ('bytes','sha256')}]
    need(changed==['src/storage/storage.cpp','src/storage/snapshot.cpp'],'exact original relative OFF/ON core scope')
    want={'changed_core':changed,'same_core':[k for k in order if k not in changed],'same_helper':True,'status':'PASS_MATCHED_COMPILER_ONLY','native':False,'timing':False,'data':False,'runtime_authority':False,
          'roles':{k:{'archive':v['archive'],'binary':v['binary'],'helper':p[k]['entry'],'raw_role':pin(files[k+'/role.json'])} for k,v in ro.items()}}
    need(canon(summary)==canon(want),'exact static summary bindings')
    return {'status':'PURE_OR_FUTURE_RAW_CLEAN_IDENTITY_ONLY','off':a,'on':b,'native_authority':False}
if __name__=='__main__':raise SystemExit(78)
