"""Compiler-only conservative BRE legacy-machine classifier; never executes ELF.
No decoder inference. Single complete direct-jump leaf is the only non-RELA
address proof. No equivalence claim for legacy portions in changed inline
callers; all resulting artifacts remain HOLD until independent region proof.
"""
import argparse,collections,hashlib,json,re,struct
from pathlib import Path
OLD_ARCHIVE='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
OLD_EXEC='09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b'
OLD_INVENTORY='c05e7904129a109aade74f520c1d777fa139bbe543fdea180214428d7d84a331'
CORE='hybrid.cpp.o text.cpp.o vector.cpp.o regex.cpp.o digest.cpp.o rdf_value.cpp.o shacl.cpp.o syntax.cpp.o sparql_update.cpp.o algebra.cpp.o execution.cpp.o explore.cpp.o parallel_scan.cpp.o query_workers.cpp.o storage.cpp.o wal_changes.cpp.o wal_dictionary.cpp.o scan.cpp.o snapshot.cpp.o dataset_backup.cpp.o dataset_vacuum.cpp.o'.split()
WIDTH={2:4,4:4,23:4,42:4}  # x86_64 PC32,PLT32,TPOFF32,REX_GOTPCRELX
PROVEN={'EXACT','RELOCATION_EQUIVALENT','ADDRESS_EQUIVALENT'}
def sha(b):return hashlib.sha256(b).hexdigest()
def compact(x):return json.dumps(x,separators=(',',':'),ensure_ascii=True)
def req(x,msg):
    if not x:raise ValueError(msg)
def archive(b):
    req(b[:8]==b'!<arch>\n','archive magic')
    i=8;table=None;out={};symbols=0;names=[]
    while i<len(b):
        req(i+60<=len(b),'archive header bounds')
        h=b[i:i+60];i+=60
        req(h[-2:]==b'\x60\n' and re.fullmatch(rb'[0-9]+ *',h[48:58]),'archive header')
        n=int(h[48:58]);req(n>=0 and i+n<=len(b),'archive data bounds')
        d=b[i:i+n];i+=n
        if n&1:
            req(i<len(b) and b[i:i+1]==b'\n','archive padding');i+=1
        name=h[:16].decode('ascii').strip()
        if name=='/':
            symbols+=1;req(symbols==1,'one GNU symbol index');continue
        if name=='//':
            req(table is None,'one GNU long name table');table=d;continue
        if re.fullmatch(r'/[0-9]+',name):
            req(table is not None,'GNU long name table present')
            a=int(name[1:]);req(a<len(table) and (a==0 or table[a-2:a]==b'/\n'),'exact long-name boundary')
            z=table.find(b'/\n',a);req(z>a,'GNU long name terminator');name=table[a:z].decode('ascii')
        else:
            req(name.endswith('/'),'GNU short name');name=name[:-1]
        req(re.fullmatch(r'[A-Za-z0-9_.-]+',name) and name not in out,'exact unique regular member')
        names.append(name);out[name]=d
    req(i==len(b) and symbols==1 and names==CORE,'complete ordered archive inventory')
    return out
def cstr(b,p):
    req(0<=p<len(b),'string offset')
    z=b.find(b'\0',p);req(z>=p,'string terminator')
    return b[p:z].decode('utf8','strict')
class Elf:
    def __init__(self,b):
        self.raw=b
        req(len(b)>=64,'ELF header bounds')
        (ident,typ,machine,ver,entry,phoff,shoff,flags,ehsize,phentsize,phnum,shentsize,shnum,shstr)=struct.unpack_from('<16sHHIQQQIHHHHHH',b)
        req(ident[:7]==b'\x7fELF\x02\x01\x01' and typ==1 and machine==62 and ver==1 and entry==phoff==phnum==0 and ehsize==64 and shentsize==64 and 0<shnum<0xff00 and 0<shstr<shnum and shoff>=64 and shoff+64*shnum<=len(b),'relocatable x86-64 ELF header')
        self.s=[];regions=[]
        for i in range(shnum):
            name,t,f,addr,off,size,link,info,align,ent=struct.unpack_from('<IIQQQQIIQQ',b,shoff+i*64)
            req(addr==0 and (align==0 or align&(align-1)==0),'ELF section address/alignment')
            req(off<=len(b) and (t==8 or off+size<=len(b)),'ELF section bounds')
            if i and size and t!=8:
                req(off>=64 and (off+size<=shoff or off>=shoff+64*shnum),'section not overlapping ELF tables')
                regions.append((off,off+size))
            self.s.append(dict(ni=name,t=t,f=f,off=off,size=size,link=link,info=info,align=align,ent=ent))
        req(all(x[1]<=y[0] for x,y in zip(sorted(regions),sorted(regions)[1:])),'no overlapping file-backed sections')
        req(self.s[0]['t']==0 and self.s[shstr]['t']==3,'null section and section string table')
        strs=self.data(shstr);req(strs[:1]==strs[-1:]==b'\0','section string table')
        for sec in self.s:sec['name']=cstr(strs,sec.pop('ni'))
        symsecs=[i for i,s in enumerate(self.s) if s['t']==2]
        req(len(symsecs)==1,'one complete static symbol table')
        self.symsec=symsecs[0];s=self.s[self.symsec]
        req(s['ent']==24 and s['size']%24==0 and 0<s['link']<shnum and self.s[s['link']]['t']==3,'ELF symbol table layout')
        symstr=self.data(s['link']);req(symstr[:1]==symstr[-1:]==b'\0','symbol string table')
        self.syms=[]
        for no,info,other,ndx,value,size in struct.iter_unpack('<IBBHQQ',self.data(self.symsec)):
            req(ndx<shnum or ndx in (0xfff1,0xfff2),'unsupported symbol section index')
            if 0<ndx<shnum:req(value<=self.s[ndx]['size'] and size<=self.s[ndx]['size']-value,'symbol extent out of bounds')
            self.syms.append((cstr(symstr,no),ndx,value,size,info,other))
        req(self.syms and self.syms[0]==('',0,0,0,0,0),'null symbol')
        req(0<s['info']<=len(self.syms) and all(x[4]>>4==0 for x in self.syms[:s['info']]) and all(x[4]>>4!=0 for x in self.syms[s['info']:]),'local/global symbol partition')
        self.groups={}
        for i,s in enumerate(self.s):
            if s['t']!=17:continue
            req(s['link']==self.symsec and s['ent']==4 and s['size']>=8 and s['size']%4==0 and 0<s['info']<len(self.syms),'ELF COMDAT layout')
            vals=struct.unpack('<'+'I'*(s['size']//4),self.data(i));signature=self.syms[s['info']]
            req(vals[0] in (0,1) and signature[0] and len(set(vals[1:]))==len(vals)-1,'ELF group signature')
            for j in vals[1:]:
                req(0<j<len(self.s) and j not in self.groups,'ELF group membership')
                self.groups[j]=(vals[0],signature[0],signature[4],signature[5])
        self.rel=collections.defaultdict(list);self.bad=collections.defaultdict(set)
        for i,s in enumerate(self.s):
            if s['t'] not in (4,9):continue
            req(0<s['info']<shnum and s['link']==self.symsec,'ELF relocation link/info')
            dst=s['info']
            if s['t']==9:
                req(s['ent']==16 and s['size']%16==0,'ELF REL layout')
                self.bad[dst].add('UNSUPPORTED_REL_WITHOUT_EXPLICIT_ADDEND');continue
            req(s['ent']==24 and s['size']%24==0,'ELF RELA layout')
            for o,i,a in struct.iter_unpack('<QQq',self.data(i)):
                t=i&0xffffffff;idx=i>>32
                req(idx<len(self.syms) and o<self.s[dst]['size'],'RELA symbol/offset bounds')
                self.rel[dst].append((o,t,idx,a))
                if t not in WIDTH:self.bad[dst].add('UNKNOWN_RELOCATION_WIDTH_'+str(t));continue
                req(o+WIDTH[t]<=self.s[dst]['size'],'RELA field straddles section')
        for j,rs in self.rel.items():
            rs.sort()
            known=[(o,o+WIDTH[t]) for o,t,idx,a in rs if t in WIDTH]
            if not all(x[1]<=y[0] for x,y in zip(known,known[1:])):self.bad[j].add('OVERLAPPING_RELOCATION_FIELDS')
        self.func=[(n,j,v,z,self.s[j]['name'] if 0<j<shnum else '',i,o) for n,j,v,z,i,o in self.syms if (i&15)==2 and j!=0]
        self.names=collections.defaultdict(list);self.ranges=collections.defaultdict(list)
        for n,j,v,z,sn,i,o in self.func:
            req(n and 0<j<shnum and self.s[j]['f']&4,'defined function in executable section')
            self.names[n].append((j,v,z));self.ranges[(j,v,z)].append(n)
        self.alias={k:tuple(sorted(v)) for k,v in self.ranges.items()}
        self.overlap=set()
        bysec=collections.defaultdict(list)
        for k in self.ranges:bysec[k[0]].append(k)
        for sec,ks in bysec.items():
            ks.sort(key=lambda k:(k[1],k[2]))
            for ix,k in enumerate(ks):
                for q in ks[ix+1:]:
                    if q[1]>=k[1]+k[2]:break
                    if k[2] and q[2]:self.overlap.update((k,q))
        self.all_names=collections.defaultdict(list)
        for sym in self.syms:
            if sym[0]:self.all_names[sym[0]].append(sym)
    def data(self,j):
        s=self.s[j]
        req(s['t']!=8,'no raw read of NOBITS')
        return self.raw[s['off']:s['off']+s['size']]
    def role(self,j):
        s=self.s[j]
        return (s['name'],s['t'],s['f'],s['align'],s['ent'],self.groups.get(j))
    def body(self,k):
        j,v,z=k;return self.data(j)[v:v+z]
    def exact_group(self,alias):
        ks=set()
        for n in alias:
            if len(self.names.get(n,()))!=1:return None
            ks.add(self.names[n][0])
        if len(ks)!=1:return None
        k=next(iter(ks))
        return k if self.alias[k]==alias and k not in self.overlap and k[2]>0 else None
    def positions(self,j):
        # Includes nonfunction labels and STT_SECTION; same positions and same
        # info, not raw section ordinal. COMDAT role independently checked.
        return sorted((n,v,z,i,o) for n,s,v,z,i,o in self.syms if s==j)
    def relocations(self,k):
        j,v,z=k
        if self.bad.get(j):return None,sorted(self.bad[j])
        rs=[]
        for o,t,idx,a in self.rel[j]:
            w=WIDTH[t]
            if o<v+z and o+w>v:
                if not(v<=o and o+w<=v+z):return None,['RELOCATION_STRADDLES_BODY']
                rs.append((o-v,t,idx,a))
        return rs,[]
    def canonical(self,t,idx,a):
        n,j,v,z,i,o=self.syms[idx]
        if not n or (i&15)==3:return None,None,'SECTION_OR_ANONYMOUS_TARGET_NO_INSTRUCTION_PROOF'
        if len(self.all_names[n])!=1:return None,None,'AMBIGUOUS_TARGET_NAME'
        base=(n,i,o,a)
        if j==0:
            if i>>4 not in (1,2) or v!=0 or z!=0:return None,None,'UNPROVED_UNDEFINED_TARGET'
            if t==23 and (i&15) not in (0,6):return None,None,'TLS_TARGET_TYPE'
            return ('UNDEF',)+base,None,None
        if j in (0xfff1,0xfff2):return None,None,'SPECIAL_DEFINED_TARGET'
        k=(j,v,z)
        if (i&15)==2:
            aliases=self.alias.get(k)
            if t==23 or a!=-4 or not aliases or self.exact_group(aliases)!=k:return None,None,'UNPROVED_FUNCTION_TARGET_ADDEND_OR_ALIAS'
            return ('FUNC',)+base+(self.role(j),aliases),aliases,None
        # Named data: prove complete symbol extent, same bytes and no relocation
        # in its defining section. Never guess unnamed constant/table bounds.
        if (i&15) not in (1,6) or not z or self.s[j]['f']&4:return None,None,'UNPROVED_DATA_EXTENT'
        if self.bad.get(j) or self.rel[j]:return None,None,'UNPROVED_DATA_RELOCATIONS'
        if t==23:
            if (i&15)!=6 or not 0<=a<z:return None,None,'UNPROVED_TLS_EXTENT'
        elif t in (2,4,42):
            if not -4<=a<z-4:return None,None,'UNPROVED_PC_DATA_EXTENT'
        else:return None,None,'UNKNOWN_RELOCATION_TYPE'
        raw=bytes(z) if self.s[j]['t']==8 and z<=1048576 else (self.data(j)[v:v+z] if self.s[j]['t']!=8 else None)
        if raw is None:return None,None,'NOBITS_EXTENT_TOO_LARGE'
        # Full defining section extent/layout includes data aliases and
        # unnamed labels; same symbol bytes alone cannot establish address
        # identity if a peer alias/table changes. Strictly refuse movement.
        full=(self.s[j]['size'],self.positions(j),self.s[j]['t'])
        fullhash=('NOBITS',self.s[j]['size']) if self.s[j]['t']==8 else ('BYTES',sha(self.data(j)))
        return ('DATA',)+base+(self.role(j),v,z,sha(raw),sha(compact(full).encode()),fullhash),None,None

def evidence_reloc(old,new,rr,ss):
    if len(rr)!=len(ss):return 'MATERIAL','RELOCATION_COUNT',set()
    deps=set();unknown=set()
    for l,r in zip(rr,ss):
        o,t,i,a=l;O,T,I,A=r
        if (o,t,a)!=(O,T,A):return 'MATERIAL','RELOCATION_OFFSET_TYPE_OR_ADDEND',set()
        x,u,e=old.canonical(t,i,a);y,v,f=new.canonical(T,I,A)
        if x is not None and y is not None and x!=y:return 'MATERIAL','RELOCATION_TARGET_MEANING',set()
        # Exact differing named symbol is material even when definitions not
        # fully resolvable; never canonicalize target using same-width encoding.
        ln,rn=old.syms[i][0],new.syms[I][0]
        if ln and rn and ln!=rn:return 'MATERIAL','RELOCATION_TARGET_RAW_NAME',set()
        if e or f:unknown.update(x for x in (e,f) if x)
        if u:deps.add(u)
        if v:deps.add(v)
    if unknown:return 'UNRESOLVED','|'.join(sorted(unknown)),deps
    return 'EXACT','EXACT_RELOCATION_SEMANTICS',deps

def outside(raw,rr):
    mutable=bytearray(raw)
    for o,t,i,a in rr:mutable[o:o+WIDTH[t]]=b'\0'*WIDTH[t]
    return bytes(mutable)

def jump_destination(raw,start):
    # The entire symbol must be a single direct unconditional x86 jump.
    # Explicitly reject any prefix, indirect branch, fallthrough, mixed region,
    # unparsed instruction or extra byte. No ordinary body decoder is claimed.
    if len(raw)==5 and raw[0]==0xe9:return start+5+int.from_bytes(raw[1:],'little',signed=True)
    if len(raw)==2 and raw[0]==0xeb:return start+2+int.from_bytes(raw[1:],'little',signed=True)
    return None

def jump_proof(old,new,k,K,rr,ss):
    if rr or ss:return None
    l,r=old.body(k),new.body(K)
    if not l or l[:1]!=r[:1] or len(l)!=len(r):return None
    a=jump_destination(l,k[1]);b=jump_destination(r,K[1])
    if a is None or b is None:return None
    def target(e,j,v):
        ks=[x for x in e.alias if x[0]==j and x[1]==v]
        if len(ks)!=1:return None
        x=ks[0];aliases=e.alias[x]
        return aliases if e.exact_group(aliases)==x else None
    x=target(old,k[0],a);y=target(new,K[0],b)
    if x is None or y is None:return ('UNRESOLVED','DIRECT_JUMP_TARGET_NOT_UNIQUE',set())
    if x!=y:return ('MATERIAL','DIRECT_JUMP_TARGET_CHANGED',set())
    return ('EXACT' if l==r else 'ADDRESS_EQUIVALENT','SINGLE_DIRECT_JUMP_EXACT_TARGET_NO_FALLTHROUGH',{x})

def section_proof(old,new,j,J):
    # Conservative whole-section witness for unrelocated branch/data address
    # coverage. Identical body bytes alone do not prove a moved caller.
    if old.role(j)!=new.role(J):return 'UNRESOLVED','SECTION_ROLE',set()
    if any(sum(e.role(x)==e.role(y) for x,s in enumerate(e.s) if s.get('f',0)&4)!=1 for e,y in ((old,j),(new,J))):return 'UNRESOLVED','AMBIGUOUS_EXECUTABLE_SECTION_ROLE',set()
    if old.s[j]['size']!=new.s[J]['size'] or old.positions(j)!=new.positions(J):
        return 'UNRESOLVED','SECTION_LAYOUT_OR_SYMBOL_POSITIONS',set()
    if old.bad.get(j) or new.bad.get(J):return 'UNRESOLVED','SECTION_RELOCATION_LAYOUT_UNPROVED',set()
    rr,ss=old.rel[j],new.rel[J]
    status,why,deps=evidence_reloc(old,new,rr,ss)
    if status!='EXACT':return 'UNRESOLVED','SECTION_CLOSURE_'+why,deps
    l,r=old.data(j),new.data(J)
    if outside(l,rr)!=outside(r,ss):return 'UNRESOLVED','SECTION_OTHER_BYTES_OR_UNDECODED_PC_RELATIVE',deps
    # All functions sharing this section are included transitively. Direct
    # unrelocated intra-section target keeps identical relative offsets and
    # bytes, and its relocation destinations are proved by the full section.
    deps.update(old.alias[k] for k in old.alias if k[0]==j)
    return ('EXACT' if l==r else 'RELOCATION_EQUIVALENT'),'COMPLETE_SECTION_CLOSURE',deps

def classify(old,new):
    out={};section_cache={}
    for k,aliases in old.alias.items():
        K=new.exact_group(aliases)
        raw=old.body(k);rraw=new.body(K) if K is not None else None
        rec=dict(names=aliases,old_section=old.role(k[0]),old_value=k[1],old_size=k[2],old_raw_sha256=sha(raw),new_section=new.role(K[0]) if K else None,new_value=K[1] if K else None,new_size=K[2] if K else None,new_raw_sha256=sha(rraw) if rraw is not None else None,raw_equal=rraw==raw)
        status,why,deps='UNRESOLVED','UNMATCHED_NAME_ALIAS_OR_OVERLAP',set()
        if old.exact_group(aliases)==k and K is not None:
            old_meta=sorted((n,i,o) for n,j,v,z,i,o in old.syms if (j,v,z)==k and (i&15)==2)
            new_meta=sorted((n,i,o) for n,j,v,z,i,o in new.syms if (j,v,z)==K and (i&15)==2)
            if old_meta!=new_meta:status,why='MATERIAL','SYMBOL_BINDING_VISIBILITY'
            elif old.role(k[0])!=new.role(K[0]):status,why='UNRESOLVED','FUNCTION_SECTION_ROLE'
            elif k[2]!=K[2]:status,why='MATERIAL','BODY_SIZE_CHANGED'
            else:
                rr,e=old.relocations(k);ss,f=new.relocations(K)
                if e or f:status,why='UNRESOLVED','|'.join(sorted(set(e+f)))
                else:
                    rec['old_reloc_count']=len(rr);rec['new_reloc_count']=len(ss)
                    # Exact raw representation hashes include original symbol index
                    # and original signed addend, reconstructible from retained ELF.
                    rec['old_reloc_sha256']=sha(compact(rr).encode());rec['new_reloc_sha256']=sha(compact(ss).encode())
                    status,why,deps=evidence_reloc(old,new,rr,ss)
                    if status=='EXACT':
                        jump=jump_proof(old,new,k,K,rr,ss)
                        if jump is not None:status,why,deps=jump
                        elif outside(raw,rr)!=outside(rraw,ss):status,why='UNRESOLVED','NON_RELOCATION_BYTES_CHANGED_NO_DECODER'
                        else:
                            ck=(k[0],K[0])
                            if ck not in section_cache:section_cache[ck]=section_proof(old,new,*ck)
                            status,why,extra=section_cache[ck];deps|=extra
                            if status in PROVEN:status='EXACT' if raw==rraw else 'RELOCATION_EQUIVALENT'
        rec.update(status=status,reason=why,dependencies=sorted(deps))
        out[aliases]=rec
    # Fixed point: all local symbol/whole-section targets must themselves be
    # certified. Cycles of witnessed bodies are legal; any bad edge propagates.
    changed=True
    while changed:
        changed=False
        for aliases,r in out.items():
            if r['status'] in PROVEN:
                bad=[d for d in r['dependencies'] if d not in out or out[d]['status'] not in PROVEN]
                if bad:r.update(status='UNRESOLVED',reason='TRANSITIVE_TARGET_OR_SECTION_HOLD',unproved_dependencies=bad);changed=True
    return list(out.values())

def summarize(old,new):
    bodies=classify(old,new)
    count=collections.Counter(x['status'] for x in bodies)
    name_count=collections.Counter()
    for row in bodies:name_count[row['status']]+=len(row['names'])
    oldnames=set(old.names);newnames=set(new.names)
    req(sum(name_count.values())==len(old.func),'all original function entries covered')
    execsec=lambda e:[{'index':j,'role':e.role(j),'bytes':s['size'],'sha256':sha(e.data(j)),'relocations':len(e.rel[j]),'relocation_types':dict(sorted(collections.Counter(t for o,t,i,a in e.rel[j]).items())),'unassigned_relocations':sum(not any(k[0]==j and k[1]<=o and t in WIDTH and o+WIDTH[t]<=k[1]+k[2] for k in e.alias) for o,t,i,a in e.rel[j]),'layout_issues':sorted(e.bad[j])} for j,s in enumerate(e.s) if s['f']&4]
    return {'old_inventory':old.func,'new_inventory':new.func,'old_sections':execsec(old),'new_sections':execsec(new),'old_function_entries':len(old.func),'new_function_entries':len(new.func),'old_alias_ranges':sum(len(x)>1 for x in old.alias.values()),'new_alias_ranges':sum(len(x)>1 for x in new.alias.values()),'old_missing_names':sorted(oldnames-newnames),'new_extra_names':sorted(newnames-oldnames),'body_counts':dict(count),'name_counts':dict(name_count),'all_old_bodies':bodies,
      # Source-established legacy start is inlined; executable region/CFG map
      # not supplied. No waiver of root execute_query or common inline paths.
      'inline_caller_coverage':{'status':'UNRESOLVED','reason':'NO_COMPLETE_LEGACY_REGION_CFG_MAPPING_FOR_CHANGED_DISPATCHER_OR_INLINED_START_RUN_CALLERS','required':['execute_query','JoinState::start','JoinState::run','execute_index_join','join_parallel','Store::select','Store::select_parallel','Dataset::select','Store::ask_parallel']},
      'overall':'HOLD_LEGACY_INLINE_CLOSURE','performance_qualified':False,'native_execution':False}

class ModelElf:
    """Independent tiny model for mutation tests; actual parsing is Elf above."""
    def __init__(self,raw,funcs,rel=(),bad=(),targets=None):
        self.raw=raw;self.func=[(n,1,v,z,'.text',2,0) for n,v,z in funcs];self.alias=collections.defaultdict(list);self.names=collections.defaultdict(list)
        for n,v,z in funcs:self.alias[(1,v,z)].append(n);self.names[n].append((1,v,z))
        self.alias={k:tuple(sorted(v)) for k,v in self.alias.items()};self.overlap=set()
        self.rel=collections.defaultdict(list,{1:list(rel)});self.bad=collections.defaultdict(set,{1:set(bad)})
        self.s=[dict(f=0),dict(size=len(raw),f=6)];self.syms=[(n,1,v,z,2,0) for n,v,z in funcs]+[(n,0,0,0,16,0) for n in ('a','b')]
        self.targets=targets or {}
    def role(self,j):return ('.text',1,6,1,0,None)
    def data(self,j):return self.raw
    body=Elf.body;exact_group=Elf.exact_group;positions=Elf.positions;relocations=Elf.relocations
    def canonical(self,t,idx,a):
        n=self.syms[idx][0]
        return self.targets.get(idx,(('UNDEF',n,16,0,a),None,None))

def selftest():
    def status(a,b,name='f'):
        return next(x['status'] for x in classify(a,b) if name in x['names'])
    f=[('f',0,8)]
    m=lambda raw=b'\x90'*8,fs=f,rs=(),bad=(),targets=None:ModelElf(raw,fs,rs,bad,targets)
    a=m();assert status(a,m())=='EXACT'
    assert status(a,m(b'\x90'*7+b'\xc3'))=='UNRESOLVED'  # undecoded instruction/immediate
    assert status(a,m(b'\x90'*9,[('f',0,9)]))=='MATERIAL'
    assert status(a,m(fs=[('g',0,8)]))=='UNRESOLVED'
    assert status(m(fs=[('f',0,8),('f.cold',0,8)]),m())=='UNRESOLVED'
    assert status(m(rs=[(1,2,1,-4)]),m(rs=[(1,2,2,-4)]))=='MATERIAL' # raw equal, target changed
    assert status(m(rs=[(1,2,1,-4)]),m(rs=[(1,2,1,-3)]))=='MATERIAL'
    assert status(m(rs=[(1,2,1,-4)]),m(rs=[(1,4,1,-4)]))=='MATERIAL'
    assert status(m(rs=[(1,2,1,-4)]),m(b'\x90'+b'\x00'*4+b'\x90'*3,rs=[(1,2,1,-4)]))=='RELOCATION_EQUIVALENT'
    assert status(m(fs=[('f',1,4)],rs=[(0,2,1,-4)]),m(fs=[('f',1,4)],rs=[(0,2,1,-4)]))=='UNRESOLVED'
    assert status(a,m(bad=['UNKNOWN_RELOCATION_WIDTH_255']))=='UNRESOLVED'
    assert status(a,m(bad=['OVERLAPPING_RELOCATION_FIELDS']))=='UNRESOLVED'
    assert status(m(rs=[(1,2,1,-4)]),m(rs=[(1,2,1,-4)],targets={1:(None,None,'UNNAMED_LITERAL')}))=='UNRESOLVED'
    # Changed full literal data semantics, even unchanged instruction bytes.
    assert status(m(rs=[(1,2,1,-4)],targets={1:(('DATA','a','literal1'),None,None)}),m(rs=[(1,2,1,-4)],targets={1:(('DATA','a','literal2'),None,None)}))=='MATERIAL'
    # Stack/register/immediate/control byte changes cannot be waived.
    for x,y in [(b'\x48\x83\xec\x10',b'\x48\x83\xec\x18'),(b'\x48\x89\xc1\x90',b'\x48\x89\xc2\x90'),(b'\x74\x02\x90\xc3',b'\x75\x02\x90\xc3')]:
        assert status(m(x,[('f',0,4)]),m(y,[('f',0,4)]))=='UNRESOLVED'
    # Single direct jump target mapping positive and negative. Target bodies
    # are separately proved in full section: use identical single self-jumps.
    # Section layout changes mean target proof is itself a single jump.
    raw=b'\xe9\x05\x00\x00\x00'+b'\x90'*5+b'\xeb\xfe'
    aa=m(raw,[('f',0,5),('t',10,2)])
    mov=b'\xe9\x07\x00\x00\x00'+b'\x90'*7+b'\xeb\xfe'
    bb=m(mov,[('f',0,5),('t',12,2)])
    assert status(aa,bb)=='ADDRESS_EQUIVALENT'
    cc=m(mov,[('f',0,5),('u',12,2)])
    assert status(aa,cc)=='MATERIAL'
    assert status(aa,m(raw,[('f',0,5),('t',10,2)],bad=['OVERLAPPING_RELOCATION_FIELDS']))=='UNRESOLVED'
    # Explicit lost named cold body, changed target body, and added common
    # conditional (even same-size) cannot be certified.
    assert status(m(fs=[('f',0,4),('f.cold',4,4)]),m(fs=[('f',0,4)]),'f.cold')=='UNRESOLVED'
    assert status(aa,m(raw[:-2]+b'\x90\xc3',[('f',0,5),('t',10,2)]))=='UNRESOLVED'
    assert status(m(b'\x90\x90\x90\xc3',[('f',0,4)]),m(b'\x74\x01\x90\xc3',[('f',0,4)]))=='UNRESOLVED'
    # Unknown inlined caller coverage remains HOLD even if all named bytes pass.
    assert summarize(a,m())['overall']=='HOLD_LEGACY_INLINE_CLOSURE'
    return {'cases':24,'native_execution':False,'address_scope':'single complete direct jump, no fallthrough, unique destination alias closure','inline_gate':'HOLD'}

def actual(oldraw,offraw,onraw):
    req(sha(oldraw)==OLD_ARCHIVE and oldraw==offraw,'historical actual archive pin and OLD/OFF equality')
    a,b,c=map(archive,(oldraw,offraw,onraw))
    req(all(a[k]==b[k] for k in CORE) and [k for k in CORE if b[k]!=c[k]]==['execution.cpp.o'],'all core raw bytes exact outside execution')
    o,n=Elf(a['execution.cpp.o']),Elf(c['execution.cpp.o'])
    req(sha(o.raw)==OLD_EXEC and len(o.raw)==313192 and len(o.func)==214 and sum(len(x)>1 for x in o.alias.values())==28 and len(o.alias)==186 and len(o.overlap)==0 and sha(compact(o.func).encode())==OLD_INVENTORY,'historical actual old complete function inventory pin')
    answer=summarize(o,n)
    answer.update(old_execution_sha256=sha(o.raw),new_execution_sha256=sha(n.raw),old_execution_bytes=len(o.raw),new_execution_bytes=len(n.raw),old_inventory_sha256=sha(compact(o.func).encode()),new_inventory_sha256=sha(compact(n.func).encode()),pure=selftest())
    return answer
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path);p.add_argument('--selftest',action='store_true');a=p.parse_args()
    if a.selftest:
        req(a.out is None,'pure only');print(compact(selftest()));return
    req(a.out is not None,'output required')
    root=a.out
    r=actual(*((root/k/'libtriplebit_core.a').read_bytes() for k in ('old','off','on')))
    data=(compact(r)+'\n').encode();req(len(data)<=2*1024**2,'classifier evidence bounded, original total cap separate')
    (root/'legacy-codegen-classification.json').write_bytes(data)
    print('BRE_ISOLATION_STATIC_RAW_ONLY',r['overall'],r['name_counts'])
if __name__=='__main__':main()
