"""Conservative, read-only ELF64 generic-algebra/CPPR codegen gate.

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
                # x86_64 TPOFF32 is a local-exec TLS relocation, not a generic
                # 4-byte offset. An ordinary but non-TLS section is invalid.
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
def archive(raw):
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
    need(i==len(raw) and symbols and len(out)==21,'closed archive')
    return out

PRIOR=json.loads("{\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":3206,\"raw_sha256\":\"8871b067e6f7483782aac8070ec83b637d76ae891841aee8cf51b6d8c0017599\",\"normalized_sha256\":\"8871b067e6f7483782aac8070ec83b637d76ae891841aee8cf51b6d8c0017599\",\"relocations_sha256\":\"a92be0c119ca2ab6e99cb9b363874eaefb5c4d35b8e73548ffd09b19be89c34a\",\"relocations_count\":19},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE.cold\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":185,\"raw_sha256\":\"5a896f9299fe33ea8cd28397c22fb19cb991b1b1e9616d96d597f04df1aee2d6\",\"normalized_sha256\":\"5a896f9299fe33ea8cd28397c22fb19cb991b1b1e9616d96d597f04df1aee2d6\",\"relocations_sha256\":\"04a0034319cf96d00a36e0662a749728482c9ccafed1b7f7d1bdacf0542b57aa\",\"relocations_count\":3},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":6391,\"raw_sha256\":\"a0385e6421de277b18c4ea71ab9a3b83bef599a0221d82c3fc521bd06cedc6ae\",\"normalized_sha256\":\"a0385e6421de277b18c4ea71ab9a3b83bef599a0221d82c3fc521bd06cedc6ae\",\"relocations_sha256\":\"f95a49e9d791f561b77f549fe7fe3675a44694a73bc494a1f27811d8bf907b78\",\"relocations_count\":49},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0.cold\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":179,\"raw_sha256\":\"8fa3c01331c9a2072bdaa1b00d8ac93cd6d516367d51cfe0d7874ab1e91166a3\",\"normalized_sha256\":\"8fa3c01331c9a2072bdaa1b00d8ac93cd6d516367d51cfe0d7874ab1e91166a3\",\"relocations_sha256\":\"fbb6b8e1417fba6a4b4a7142e3c8fe882ff18484ab136ff4785651c437b1828f\",\"relocations_count\":11},\"_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":35284,\"raw_sha256\":\"7701dd14f379a433fd14ac76219fa572714e58d4b46b4e81fae662dbc49ca830\",\"normalized_sha256\":\"7701dd14f379a433fd14ac76219fa572714e58d4b46b4e81fae662dbc49ca830\",\"relocations_sha256\":\"22ec1176289ef7f3307f05516e653af5aefe9b0fd3c86e3a85dbf4e39c03f8da\",\"relocations_count\":363},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":4110,\"raw_sha256\":\"c5fa358f7909e75b24a9928005e9a4806510b412e8a460ba1e5f5705d13bb8fe\",\"normalized_sha256\":\"c5fa358f7909e75b24a9928005e9a4806510b412e8a460ba1e5f5705d13bb8fe\",\"relocations_sha256\":\"6634a27822d9f70e695c1ed4af327eba51a3dd6c3521f025af8e359159777274\",\"relocations_count\":29},\"_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb.cold\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":3047,\"raw_sha256\":\"917cf016f4905267333b72b4b0f816371fb58142fb78132e3dd4a31c0064c6f5\",\"normalized_sha256\":\"917cf016f4905267333b72b4b0f816371fb58142fb78132e3dd4a31c0064c6f5\",\"relocations_sha256\":\"14b05fdfe7623f2db923d74cce0b81011ce942a4b95f1d33201dd56f11e3e97e\",\"relocations_count\":120},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":14964,\"raw_sha256\":\"80818b1edeaf3a4b53650e87b5a6bfacf70f8a092fab2cd0597a5dd9bf857236\",\"normalized_sha256\":\"80818b1edeaf3a4b53650e87b5a6bfacf70f8a092fab2cd0597a5dd9bf857236\",\"relocations_sha256\":\"f73807e68990bb477ef8eed2726fc1e8463c49e0704fabab9d77a59c462347c2\",\"relocations_count\":138},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb.cold\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":1442,\"raw_sha256\":\"1b5d1bdcf450f0e072195242eaf1228d0a4327635d4123b30f3ddb67c467aef1\",\"normalized_sha256\":\"1b5d1bdcf450f0e072195242eaf1228d0a4327635d4123b30f3ddb67c467aef1\",\"relocations_sha256\":\"31a481d09b20cb8ec157c7c575f44b165270a7a64c338dec3ec7d83a3cdb5e13\",\"relocations_count\":48},\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb.cold\":{\"symbol\":\"_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":446,\"raw_sha256\":\"b8c83c8c3525718e52877313c2183546854244c07c53ebbb19361f1b48d65369\",\"normalized_sha256\":\"b8c83c8c3525718e52877313c2183546854244c07c53ebbb19361f1b48d65369\",\"relocations_sha256\":\"671d08b4a90c239125cf029749e90d19bd4e5e9a98de19cef7cfa6418624b4e1\",\"relocations_count\":20}}")
GENERIC=["_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator6followENS1_6SourceERKNS_5Query4Step14PathExpressionERKSt3mapISt17basic_string_viewIcSt11char_traitsIcEEjSt4lessISD_ENSt3pmr21polymorphic_allocatorISt4pairIKSD_jEEEEbjRKSt8functionIFbjEE.cold","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4pathENS1_6SourceERKNS_5Query4StepERKNS1_7BindingERKSt8functionIFbSA_EE.constprop.0.cold","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb.cold","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb.cold"]
DISPATCH="_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb"
PRIOR_ARCHIVE='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
PRIOR_ALGEBRA='5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234'
FRAME_SPECS=json.loads("{\"follow\":{\"prefix\":\"554889e54157415641554989f541544989d4534889fb4881ec\",\"reserve\":216},\"path\":{\"prefix\":\"554889e541574989ff415641554989f54889d6415453498d5d084881ec\",\"reserve\":1384},\"walk\":{\"prefix\":\"554889e5415741564989fe415541544589cc534889f34881ec\",\"reserve\":1192},\"group\":{\"prefix\":\"554889e54157415641554154534881ec\",\"reserve\":424}}")
OWNER='_ZN9triplebit6detail12_GLOBAL__N_19Evaluator'
def reduced(v):
    out=dict(v);rel=out.pop('relocations')
    out['relocations_sha256']=hashlib.sha256(json.dumps(rel,separators=(',',':')).encode()).hexdigest()
    out['relocations_count']=len(rel)
    return out
def identity(v):
    return {k:v[k] for k in ('symbol','binding','visibility','section','size','normalized_sha256','relocations_sha256','relocations_count')}
def body(obj,name):
    _,_,_,idx,begin,size=obj.matching(name)
    return obj.data(idx)[begin:begin+size]
def generic_frame(obj,name):
    stem=next(k for k in FRAME_SPECS if name.startswith(OWNER+str(len(k))+k+'E'))
    spec=FRAME_SPECS[stem];prefix=bytes.fromhex(spec['prefix']);raw=body(obj,name)
    need(raw.startswith(prefix) and len(raw)>=len(prefix)+4,'exact generic prologue '+stem)
    reserve=struct.unpack_from('<I',raw,len(prefix))[0]
    return {'reserve_bytes':reserve,'saved_register_bytes':48,'prior_reserve':spec['reserve'],'pass':reserve==spec['reserve']}
def dispatcher_frame(obj):
    raw=body(obj,DISPATCH);prefix=bytes.fromhex('554889e5415741564155415453')
    need(raw.startswith(prefix),'known dispatcher frame prologue')
    at=len(prefix);reserve=0;probes=0
    while raw[at:at+3]==b'\x48\x81\xec':
        n=struct.unpack_from('<I',raw,at+3)[0];need(0<n<=4096,'bounded fixed dispatcher stack sub')
        reserve+=n;at+=7
        if n==4096:
            need(raw[at:at+5]==bytes.fromhex('48830c2400'),'exact stack probe');at+=5;probes+=1
            need(probes<=16,'bounded probe count')
        else:break
    need(reserve>0 and probes>0,'identified frame reserve')
    return {'reserve_bytes':reserve,'saved_register_bytes':48,'probes':probes,'prologue':raw[:at].hex()}
def direct(obj,name):
    prefix=OWNER+str(len(name))+name+'E'
    return [s[0] for s in obj.symbols if s[1]&15==2 and s[5]>0 and s[0].startswith(prefix) and not s[0].endswith('.cold')]
OBJDUMP='/usr/bin/x86_64-linux-gnu-objdump'
OBJDUMP_SHA='96afb8521834982d0e711b5d6e9785252bf82129fb0106b93a6bd54d83fae11f'
def direct_root_edges(obj,caller,helper):
    # External static metadata only. Executable is a hash-pinned binutils
    # tool, never the compiled database or helper. Read raw bytes via memfd.
    import os,subprocess
    from pathlib import Path
    need(hashlib.sha256(Path(OBJDUMP).read_bytes()).hexdigest()==OBJDUMP_SHA,'exact static objdump tool')
    _,_,_,ci,cb,cs=obj.matching(caller)
    _,_,_,hi,hb,hs=obj.matching(helper)
    need(len(obj.b)<=2*1024*1024 and cs<=65536,'bounded static disassembly input')
    fd=os.memfd_create('cppr-static-object',flags=0)
    try:
        need(os.write(fd,obj.b)==len(obj.b),'complete static memfd')
        os.lseek(fd,0,0)
        try:
            p=subprocess.run([OBJDUMP,'-d','--disassemble='+caller,'/proc/self/fd/'+str(fd)],
                             pass_fds=[fd],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                             env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=15,check=False)
        except subprocess.TimeoutExpired as e:raise ValueError('static disassembly timeout') from e
        need(p.returncode==0 and p.stderr==b'' and 0<len(p.stdout)<=4*1024*1024,'bounded exact static disassembly')
    finally:os.close(fd)
    raw=obj.data(ci);view=obj.view(caller);edges=[]
    for line in p.stdout.decode('ascii','strict').splitlines():
        m=re.match(r'^\s*([0-9a-f]+):\s+(e8(?: [0-9a-f]{2}){4})\s+call\s+([0-9a-f]+)\s+<([^>]+)>\s*$',line)
        if not m:continue
        addr=int(m[1],16);machine=bytes.fromhex(m[2])
        need(cb<=addr and addr+5<=cb+cs and raw[addr:addr+5]==machine,'exact static instruction bytes and caller bounds')
        target=addr+5+struct.unpack_from('<i',machine,1)[0]
        # Include every relocation that overlaps any byte of this 5-byte
        # instruction, including the opcode and partial operand overlaps.
        at=addr-cb
        rel=[x for x in view['relocations'] if x[0]<at+5 and x[0]+x[2]>at]
        if rel:
            need(len(rel)==1 and rel[0][0]==at+1 and rel[0][2]==4 and rel[0][1] in (2,4),
                 'exact single call operand relocation or no overlap')
            _,ty,width,to,addend=rel[0]
            if ty==4 and to[0]=='symbol' and to[1]==helper:
                need(addend==-4,'exact PLT32 call addend')
                edges.append({'caller':caller,'offset':addr-cb,'bytes':machine.hex(),'helper':helper,'kind':'exact PLT32 call relocation'})
        elif ci==hi and target==hb and int(m[3],16)==hb and m[4]==helper:
            edges.append({'caller':caller,'offset':addr-cb,'bytes':machine.hex(),'helper':helper,'kind':'exact same-section rel32 direct call'})
    return edges
def compare(off_archive,on_archive):
    try:
        ars=[archive(x) for x in (off_archive,on_archive)]
        obs=[Object(a['algebra.cpp.o']) for a in ars]
        partitions=[];frames=[]
        for name in GENERIC:
            a,b=[reduced(o.view(name)) for o in obs]
            ok=identity(a)==identity(b)==identity(PRIOR[name])
            partitions.append({'symbol':name,'off':a,'on':b,'pass':ok})
            if not name.endswith('.cold'):
                f=[generic_frame(o,name) for o in obs]
                frames.append({'symbol':name,'off':f[0],'on':f[1],'pass':all(x['pass'] for x in f) and f[0]==f[1]})
        dispatcher=[]
        for name in (DISPATCH,DISPATCH+'.cold'):
            raw=[o.view(name) for o in obs];a,b=map(reduced,raw)
            ok=identity(a)==identity(PRIOR[name]) and all(a[k]==b[k] for k in ('symbol','binding','visibility'))
            dispatcher.append({'off':a,'on':b,'pass':ok})
        frame=[dispatcher_frame(o) for o in obs]
        frame_ok=frame[0]['reserve_bytes']==13000 and frame[1]['reserve_bytes']<=frame[0]['reserve_bytes'] and frame[0]['saved_register_bytes']==frame[1]['saved_register_bytes']==48
        # The old compiler inlined scan: no baseline independent generic
        # scan symbol. A new generic scan symbol is a codegen change, not a
        # basis for claiming equality; unchanged direct callers are gated.
        scans=[direct(o,'scan') for o in obs];scan_ok=not scans[0] and not scans[1]
        roots={}
        for k in ('positive_root','positive_root_path','follow_positive_root','can_positive_root'):
            roots[k]=[direct(o,k) for o in obs]
        root=roots['positive_root']
        root_symbol_ok=not any(v[0] for v in roots.values()) and len(root[1])==1 and '.' not in root[1][0]
        edges=[]
        if root_symbol_ok:
            for n in (DISPATCH,DISPATCH+'.cold'):edges+=direct_root_edges(obs[1],n,root[1][0])
        edge=bool(edges)
        # No inference of allocation/latency equivalence from machine-code
        # size. Dispatcher branch is intentional and still measured on controls.
        ok=all(x['pass'] for x in partitions+frames+dispatcher) and frame_ok and scan_ok and root_symbol_ok and edge
        return {'status':'PASS_CPPR_GENERIC_CODEGEN_ONLY' if ok else 'HOLD_CPPR_GENERIC_CODEGEN_DELTA',
                'generic_partitions':partitions,'generic_frames':frames,'dispatcher':dispatcher,
                'dispatcher_frame':frame,'dispatcher_frame_pass':frame_ok,'generic_scan_symbols':scans,
                'generic_scan_absence_pass':scan_ok,'root_symbols':roots,'direct_root_call_pass':edge,'direct_root_edges':edges,
                'root_symbol_pass':root_symbol_ok,'performance_claim':False}
    except (ValueError,UnicodeError,struct.error,KeyError,StopIteration,OSError) as e:
        return {'status':'HOLD_CPPR_GENERIC_CODEGEN_UNRESOLVED','reason':str(e),'performance_claim':False}
