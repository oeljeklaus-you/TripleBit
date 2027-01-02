"""Conservative, read-only ELF64 generic execution codegen gate.

Pass explicit independently identified *exact* hot and cold mangled symbol
names. No generated executable is invoked. This only proves same normalized
function bytes and relocation semantics under the declared matching compiler;
it does not prove end-to-end latency or equivalence of transitive callees.
An unresolved relocation, changed symbol identity/size/code, or missing cold
partition is HOLD, never ignored.
"""
import hashlib,struct
def need(ok,msg):
    if not ok:raise ValueError(msg)
def u(fmt,b,at):
    need(0<=at<=len(b)-struct.calcsize(fmt),'bounded ELF record')
    return struct.unpack_from(fmt,b,at)
def cstr(b,n):
    need(0<=n<len(b),'string index')
    end=b.find(b'\0',n);need(end>=n,'terminated string')
    return b[n:end].decode('ascii','strict')
class Object:
    def __init__(self,raw):
        need(type(raw) is bytes and 64<=len(raw)<=16*1024*1024,'bounded raw archive member')
        need(raw[:7]==b'\x7fELF\x02\x01\x01','ELF64 little endian')
        self.b=raw
        et,m,version,entry,phoff,shoff,flags,eh,phent,phnum,shent,shnum,shstr=u('<HHIQQQIHHHHHH',raw,16)
        need((et,m,version,eh,shent)==(1,62,1,64,64) and entry==phoff==phnum==0 and 0<shstr<shnum<0xff00,'fixed x86_64 ET_REL sections')
        self.sections=[u('<IIQQQQIIQQ',raw,shoff+64*i) for i in range(shnum)]
        for s in self.sections:
            if s[1]!=8:need(0<=s[4]<=len(raw) and s[5]<=len(raw)-s[4],'bounded raw section')
        self.names=[cstr(self.data(shstr),s[0]) for s in self.sections]
        syms=[i for i,s in enumerate(self.sections) if s[1]==2]
        need(len(syms)==1,'exact one static symtab')
        self.symidx=syms[0];symtab=self.sections[self.symidx];data=self.data(self.symidx)
        need(symtab[-1]==24 and len(data)%24==0 and 0<symtab[6]<shnum,'fixed symtab entry')
        strings=self.data(symtab[6]);self.symbols=[]
        for pos in range(0,len(data),24):
            name,info,other,section,value,size=u('<IBBHQQ',data,pos)
            self.symbols.append((cstr(strings,name),info,other,section,value,size))
    def data(self,i):
        need(0<=i<len(self.sections),'section index')
        s=self.sections[i];need(s[1]!=8,'no NOBITS bytes')
        return self.b[s[4]:s[4]+s[5]]
    def unique_section(self,idx):
        need(0<idx<min(len(self.names),0xff00),'ordinary named section index')
        n=self.names[idx];need(bool(n) and self.names.count(n)==1,'unique identified section name')
        return n
    def matching(self,name):
        matches=[s for s in self.symbols if s[0]==name]
        need(len(matches)==1 and matches[0][1]&15==2 and matches[0][5]>0,'one exact nonempty unambiguous function symbol')
        return matches[0]
    def view(self,name):
        symbol=self.matching(name)
        _,info,other,idx,begin,size=symbol
        need(0<idx<len(self.sections) and self.sections[idx][2]&4 and self.sections[idx][1]==1,'executable PROGBITS')
        section_name=self.unique_section(idx)
        section=self.data(idx);need(begin+size<=len(section),'bounded symbol extent')
        code=bytearray(section[begin:begin+size]);raw_code=bytes(code);rel=[]
        widths={1:8,2:4,4:4,9:4,10:4,11:4,23:4,24:8,41:4,42:4}
        for i,s in enumerate(self.sections):
            if s[1] not in (4,9) or s[7]!=idx:continue
            need(s[1]==4 and s[6]==self.symidx and s[-1]==24,'only exact RELA symtab relocations')
            data=self.data(i);need(len(data)%24==0,'complete RELA records')
            for p in range(0,len(data),24):
                offset,packed,addend=u('<QQq',data,p)
                ty=packed&0xffffffff;si=packed>>32
                if offset<begin:
                    need(offset+(widths.get(ty,16))<=begin,'no crossing earlier relocation')
                    continue
                if offset>=begin+size:continue
                need(ty in widths and si<len(self.symbols),'known relocation width and symbol')
                at=offset-begin;w=widths[ty];need(at+w<=size,'relocation inside exact function')
                n,inf,oth,sect,val,extent=self.symbols[si]
                # x86_64 TPOFF32 is local-exec TLS, not a generic offset.
                if ty==23:
                    need(inf&15==6 and 0<sect<len(self.sections),'defined STT_TLS')
                    ts=self.sections[sect]
                    need(ts[1] in (1,8) and ts[2]&0x400 and ts[2]&2 and not ts[2]&4 and
                         extent>0 and val<=ts[5] and extent<=ts[5]-val,'defined allocated SHF_TLS extent')
                if inf&15==3:
                    # Section offsets are preserved, not hand-waved as layout
                    # noise: ambiguity may cause a conservative HOLD.
                    target=('section',self.unique_section(sect),val,extent,inf>>4,oth&3)
                else:
                    # Never collapse distinct local definitions with the same
                    # name. Preserve definition section/value/extent even if
                    # some true layout-only changes conservatively HOLD.
                    need(bool(n) and sum(x[0]==n for x in self.symbols)==1,'unique identified relocation symbol')
                    if sect==0:
                        definition=('undefined',val,extent)
                    else:
                        # Special indices (ABS/COMMON/extended) have no
                        # ordinary uniquely named section here; fail closed.
                        definition=('defined',self.unique_section(sect),val,extent)
                    target=('symbol',n,inf>>4,inf&15,oth&3,definition)
                rel.append((at,ty,w,target,addend))
        rel.sort(key=lambda x:x[0])
        last=0
        for at,ty,w,target,addend in rel:
            need(at>=last,'nonoverlapping relocations')
            code[at:at+w]=b'\0'*w;last=at+w
        return {'symbol':name,'binding':info>>4,'visibility':other&3,'section':section_name,'size':size,
                'raw_sha256':hashlib.sha256(raw_code).hexdigest(),'normalized_sha256':hashlib.sha256(code).hexdigest(),'relocations':rel}

import json,re
def archive(raw,count):
    need(type(raw) is bytes and 8<len(raw)<=16*1024*1024 and raw[:8]==b'!<arch>\n','exact ar')
    i=8;strings=None;symbols=False;out={}
    while i<len(raw):
        need(i+60<=len(raw),'bounded ar header')
        h=raw[i:i+60];need(h[58:60]==b'`\n' and h[48:58].strip().isdigit(),'canonical ar header')
        n=int(h[48:58]);end=i+60+n;need(n>0 and end+n%2<=len(raw) and (not n%2 or raw[end:end+1]==b'\n'),'bounded ar member')
        key=h[:16].decode('ascii').strip();b=raw[i+60:end];i=end+n%2
        if key=='/':need(not symbols and not out and strings is None,'one symbol table first');symbols=True;continue
        if key=='//':need(symbols and strings is None and not out,'one long-name table');strings=b;continue
        if key.startswith('/'):
            need(strings is not None and key[1:].isdigit(),'valid long-name reference');a=int(key[1:]);z=strings.find(b'/\n',a);need(0<=a<z and (a==0 or strings[a-2:a]==b'/\n'),'bounded long-name start');key=strings[a:z].decode('ascii')
        else:
            need(key.endswith('/'),'short ar name');key=key[:-1]
        need(key not in out and re.fullmatch('[A-Za-z0-9_]+\\.cpp\\.o',key) is not None,'unique ordinary archive object')
        out[key]=b
    need(i==len(raw) and symbols and len(out)==count,'closed archive')
    return out

HOT="_ZN9triplebit12_GLOBAL__N_113execute_queryERKNS_6detail5GraphERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISD_EEEEmPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt8optionalINS_5Store13JoinAlgorithmEEb.isra.0"
COLD=HOT+'.cold'
WRAPPER="_ZNK9triplebit5Store15select_parallelERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token"
CURSOR="_ZN9triplebit6detail5Graph6Cursor4nextERSt5arrayIjLm3EE"
PRIOR=json.loads("{\"hot\":{\"symbol\":\"_ZN9triplebit12_GLOBAL__N_113execute_queryERKNS_6detail5GraphERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISD_EEEEmPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt8optionalINS_5Store13JoinAlgorithmEEb.isra.0\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":18180,\"raw_sha256\":\"25fa9680dfa22d6485a7aa34275ea0d775d5fe391eda94b284c22660ff1cc6ba\",\"normalized_sha256\":\"25fa9680dfa22d6485a7aa34275ea0d775d5fe391eda94b284c22660ff1cc6ba\",\"relocations_sha256\":\"a1728587c48e405a3020134913e5ed0fb43b94de338affee40c3d2790f381b85\",\"relocations_count\":210},\"cold\":{\"symbol\":\"_ZN9triplebit12_GLOBAL__N_113execute_queryERKNS_6detail5GraphERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISD_EEEEmPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt8optionalINS_5Store13JoinAlgorithmEEb.isra.0.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":2319,\"raw_sha256\":\"547ce3c6377a78d4c2d798cdaa25e06e208faa43e35a69810e45b7db4f64388f\",\"normalized_sha256\":\"547ce3c6377a78d4c2d798cdaa25e06e208faa43e35a69810e45b7db4f64388f\",\"relocations_sha256\":\"957cd5883cbc6fec264bca41a28ac7d0ffdaae0b31da890560f824d2b8b77098\",\"relocations_count\":132},\"cursor\":{\"symbol\":\"_ZN9triplebit6detail5Graph6Cursor4nextERSt5arrayIjLm3EE\",\"binding\":1,\"visibility\":0,\"section\":\".text\",\"size\":1195,\"raw_sha256\":\"57b2cbb7c5004dc71b0f053c7b814d1152838a5deb3d13e6a8e57945a524fc46\",\"normalized_sha256\":\"57b2cbb7c5004dc71b0f053c7b814d1152838a5deb3d13e6a8e57945a524fc46\",\"relocations_sha256\":\"e2b591ede92461b691cd3aa0aec71264ebfd63d178acaa352b6183badf99b9e6\",\"relocations_count\":7},\"wrapper\":{\"symbol\":\"_ZNK9triplebit5Store15select_parallelERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token\",\"binding\":1,\"visibility\":0,\"section\":\".text\",\"size\":548,\"raw_sha256\":\"4873d546c0742ba9dd0e4138598fbf3dcb1cf536eb3ec8d96e31648dd3e10a3e\",\"normalized_sha256\":\"4873d546c0742ba9dd0e4138598fbf3dcb1cf536eb3ec8d96e31648dd3e10a3e\",\"relocations_sha256\":\"bc8ea7facfd90334f92e39ed0bfedf5452f92cd86a15b54aa292e2f682e4f046\",\"relocations_count\":10},\"wrapper_cold\":{\"symbol\":\"_ZNK9triplebit5Store15select_parallelERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":307,\"raw_sha256\":\"9dcf6f12844996195bfe9f0b15d4775dc795007d15b5ad806f2c88187fd65558\",\"normalized_sha256\":\"9dcf6f12844996195bfe9f0b15d4775dc795007d15b5ad806f2c88187fd65558\",\"relocations_sha256\":\"5cc513c19a6861ac5c2ec7e50a99c2cb4e19046764ea259c4e84460322e435c8\",\"relocations_count\":22}}")
PRIOR_ARCHIVE='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
PRIOR_EXECUTION_OBJECT='09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b'
def reduced(v):
    out=dict(v);rel=out.pop('relocations')
    out['relocations_sha256']=hashlib.sha256(json.dumps(rel,separators=(',',':')).encode()).hexdigest()
    out['relocations_count']=len(rel)
    return out
def identity(v):
    return {k:v[k] for k in ('symbol','binding','visibility','section','size','normalized_sha256','relocations_sha256','relocations_count')}
def frame(obj,name):
    _,_,_,idx,start,size=obj.matching(name)
    code=obj.data(idx)[start:start+size]
    # Exact prior x86_64 GCC stack-clash prologue includes six saved registers,
    # one 4096-byte probe and a second sub rsp immediate. Refuse unexplained
    # variants rather than guessing stack size. Cold partition inherits frame.
    need(len(code)>=32 and code[:16]==bytes.fromhex('554889e54157415641554154534881ec') and
         code[20:28]==bytes.fromhex('48830c24004881ec'),'exact clear generic prologue')
    first,second=struct.unpack_from('<I',code,16)[0],struct.unpack_from('<I',code,28)[0]
    need(first==4096,'known stack-clash block')
    return {'reserve_bytes':first+second,'saved_register_bytes':48,'prologue':code[:32].hex()}
NEW_ROOT_PREFIX="_ZN9triplebit6detail19try_rmw_root_select"
WINDOW_PREFIX="_ZN9triplebit6detail5Graph6Cursor16try_merge_window"
INITIAL_PREFIX="_ZNK9triplebit6detail5Graph19initial_merge_block"
def direct_symbol(obj,prefix):
    names=[x[0] for x in obj.symbols if x[1]&15==2 and x[5]>0 and x[0].startswith(prefix)]
    primary=[n for n in names if not n.endswith('.cold')]
    need(len(primary)==1 and '.' not in primary[0] and len(set(names))==len(names) and all(n in (primary[0],primary[0]+'.cold') for n in names),'direct helper with optional exact .cold, no compiler clones')
    obj.matching(primary[0]);return primary[0]
def direct_edges(obj,targets):
    found=[]
    for i,s in enumerate(obj.sections):
        if s[1] not in (4,9):continue
        need(s[1]==4 and s[6]==obj.symidx and s[9]==24 and 0<s[7]<len(obj.sections),'exact RELA')
        rel=obj.data(i);need(len(rel)%24==0,'exact complete RELA')
        for p in range(0,len(rel),24):
            at,packed,addend=u('<QQq',rel,p);si,ty=packed>>32,packed&0xffffffff
            need(si<len(obj.symbols),'bounded relocation')
            target=obj.symbols[si][0]
            if target not in targets:continue
            owners=[x for x in obj.symbols if x[1]&15==2 and x[3]==s[7] and x[4]<=at and at+4<=x[4]+x[5]]
            need(len(owners)==1 and ty==4 and addend==-4 and at>=1 and obj.data(s[7])[at-1]==0xe8,'typed PLT32 direct E8 candidate; independent actual instruction boundary still mandatory')
            o=owners[0]
            found.append({'target':target,'owner':o[0],'section':obj.names[s[7]],'offset':at-o[4]-1})
    return found
def compare(baseline_archive,off_archive,on_archive):
    try:
        bare,off,on=(archive(x,n) for x,n in zip((baseline_archive,off_archive,on_archive),(21,23,23)))
        new={'rmwg_root.cpp.o','rmwg_window.cpp.o'}
        need(set(off)==set(on)==set(bare)|new,'exact old core members and two new TUs')
        # Genuine c488 baseline always built; new OFF stubs cannot be mistaken
        # for archive-wide equality. Every old member must byte-match OFF.
        named=[{'name':p,'base_sha':hashlib.sha256(bare[p]).hexdigest(),'off_same':bare[p]==off[p],
            'on_same':bare[p]==on[p]} for p in bare]
        old_off=all(x['off_same'] for x in named)
        old_on=all(x['on_same'] for x in named if x['name']!='execution.cpp.o')
        need(all(not any(s[1]&15==2 and s[3]!=0 and s[5]>0 for s in Object(off[p]).symbols) for p in new),'OFF separate TUs truly no functions')
        objs=[Object(x['execution.cpp.o']) for x in (bare,off,on)]
        scans=[Object(x['scan.cpp.o']) for x in (bare,off,on)]
        partitions=[]
        for label,name,objects in (('hot',HOT,objs),('cold',COLD,objs),('cursor',CURSOR,scans)):
            vv=[reduced(o.view(name)) for o in objects]
            eq=all(identity(v)==identity(vv[0])==identity(PRIOR[label]) for v in vv)
            partitions.append({'label':label,'baseline':vv[0],'off':vv[1],'on':vv[2],'prior':PRIOR[label],'pass':eq})
        frames=[frame(o,HOT) for o in objs];frame_ok=all(x==frames[0] and x['reserve_bytes']==5896 and x['saved_register_bytes']==48 for x in frames)
        wrapper=[]
        for label,name in (('wrapper',WRAPPER),('wrapper_cold',WRAPPER+'.cold')):
            a,b,c=[reduced(o.view(name)) for o in objs]
            ok=identity(a)==identity(b)==identity(PRIOR[label]) and all(a[k]==c[k] for k in ('symbol','binding','visibility'))
            wrapper.append({'label':label,'baseline':a,'off':b,'on':c,'pass':ok})
        root=Object(on['rmwg_root.cpp.o']);window=Object(on['rmwg_window.cpp.o'])
        rn=direct_symbol(root,NEW_ROOT_PREFIX);wn=direct_symbol(window,WINDOW_PREFIX);bn=direct_symbol(window,INITIAL_PREFIX)
        edge1=direct_edges(objs[2],{rn});edge2=direct_edges(root,{wn,bn})
        need(len(edge1)==1 and edge1[0]['owner']==WRAPPER and {e['target'] for e in edge2}=={wn,bn},'exact wrapper-to-root and root-to-two-window typed edges')
        # Keep complete generic codegate separate from independent disassembly
        # of actual E8 boundaries; raw opcode check alone is never promotion.
        ok=old_off and old_on and frame_ok and all(x['pass'] for x in partitions+wrapper)
        return {'status':'STATIC_RMWG_GENERIC_EXACT_PENDING_INDEPENDENT_DIRECT_BOUNDARIES' if ok else 'HOLD_RMWG_GENERIC_CODEGEN_DELTA',
            'old_named':named,'all_old_off_exact':old_off,'all_old_on_except_wrapper_object_exact':old_on,
            'partitions':partitions,'frame':frames,'frame_pass':frame_ok,'wrapper':wrapper,'new_helpers':[rn,wn,bn],
            'direct_edges':edge1+edge2,'independent_actual_instruction_boundaries_required':True,'performance_claim':False}
    except (ValueError,UnicodeError,struct.error,KeyError) as e:
        return {'status':'HOLD_RMWG_GENERIC_CODEGEN_UNRESOLVED','reason':str(e),'performance_claim':False}
