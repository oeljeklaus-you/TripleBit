"""TLBC V5 strict clean static codegen gate, actual ELF/ET_REL metadata only.
Never execute generated product code. Exact old baseline, full generic
algebra object, matched old generic execution partitions, bounded direct
root wrapper call and frame. No inference of latency or allocator effects.
"""
import hashlib,struct,json,re
TLS="_ZN9triplebit6detail14QueryFunctions7active_E"
ROOT="_ZN9triplebit6detail20try_tlbc_root_selectERKNS0_5GraphERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISC_EEEESt10stop_token"
OLD_OBJECTS=json.loads("{\"algebra.cpp.o\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"execution.cpp.o\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"explore.cpp.o\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"parallel_scan.cpp.o\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"query_workers.cpp.o\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"digest.cpp.o\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"rdf_value.cpp.o\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"regex.cpp.o\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"shacl.cpp.o\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"hybrid.cpp.o\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"text.cpp.o\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"vector.cpp.o\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"sparql_update.cpp.o\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"syntax.cpp.o\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"dataset_backup.cpp.o\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"dataset_vacuum.cpp.o\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"scan.cpp.o\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"snapshot.cpp.o\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"storage.cpp.o\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"wal_changes.cpp.o\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"wal_dictionary.cpp.o\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}}")
OLD_ENTRY=json.loads("{\"bytes\":173384,\"sha256\":\"a6de6d0f3136a0113d1d037a5ddcd3a99678134d98b72a537d88097645c2d17f\"}")
OLD_ELF=json.loads("{\"bytes\":2853560,\"sha256\":\"89658f64174a9e1cf90417b535710cd5b601eed944027a415e7403fde3ed77cc\"}")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def unpack(fmt,b,at):
    need(type(at) is int and 0<=at<=len(b)-struct.calcsize(fmt),"bounded ELF")
    return struct.unpack_from(fmt,b,at)
def cstr(b,n):
    need(0<=n<len(b),"string offset");end=b.find(b"\0",n);need(end>=n,"terminated string")
    return b[n:end].decode("ascii","strict")
def sha(b):return hashlib.sha256(b).hexdigest()
class Elf:
    def __init__(self,b,kind=1):
        need(type(b) is bytes and 64<=len(b)<=16*1024*1024 and b[:7]==b"\x7fELF\x02\x01\x01","bounded ELF64 little endian")
        self.raw=b
        self.e=unpack("<HHIQQQIHHHHHH",b,16)
        et,m,ver,entry,phoff,shoff,fl,eh,phent,phnum,shent,shnum,shstr=self.e
        need((et,m,ver,eh,shent)==(kind,62,1,64,64) and 0<shstr<shnum<0xff00,"fixed machine and ELF kind")
        if kind==1:need(entry==phoff==phnum==phent==0,"no program headers in ET_REL")
        else:need(phent==56 and phnum>0 and phoff>=64 and phoff+phnum*phent<=len(b),"bounded linked program headers")
        self.sec=[unpack("<IIQQQQIIQQ",b,shoff+64*i) for i in range(shnum)]
        for s in self.sec:
            if s[1]!=8:need(0<=s[4]<=len(b) and s[5]<=len(b)-s[4],"bounded section extent")
        self.names=[cstr(self.data(shstr),s[0]) for s in self.sec]
        syms=[i for i,s in enumerate(self.sec) if s[1]==2]
        need(len(syms)==1,"exact one static symbol table")
        self.symidx=syms[0];ss=self.sec[self.symidx];self.stridx=ss[6]
        need(ss[-1]==24 and ss[5]%24==0 and 0<self.stridx<len(self.sec) and self.sec[self.stridx][1]==3,"exact symtab format")
        self.strings=self.data(self.stridx)
        self.symbols=[];self.name_offsets=[]
        for p in range(0,ss[5],24):
            n,inf,oth,idx,val,sz=unpack("<IBBHQQ",self.data(self.symidx),p)
            self.name_offsets.append(n);self.symbols.append((cstr(self.strings,n),inf,oth,idx,val,sz))
        need(1<=ss[7]<=len(self.symbols),"bounded symtab local partition")
        need(all((symbol[1]>>4==0)==(index<ss[7]) for index,symbol in enumerate(self.symbols)),"exact STB_LOCAL partition")
        need(self.symbols[0]==("",0,0,0,0,0),"null symbol exact")
        need(self.sec[0]==(0,)*10,"null section exact")
        tls_segments=[]
        if kind==3:
            for i in range(phnum):
                p=unpack("<IIQQQQQQ",b,phoff+56*i)
                if p[0]==7:tls_segments.append(p)
            need(len(tls_segments)<=1,"unambiguous TLS segment")
        for j,(n,inf,oth,idx,val,sz) in enumerate(self.symbols):
            if j==0:continue
            ty,bind=inf&15,inf>>4
            need(ty in (0,1,2,3,4,6) and bind in (0,1,2,10) and oth<=3,"supported symbol type/binding/visibility")
            if idx==0:
                need(ty in (0,1,2,6) and bind in (1,2) and bool(n) and val==sz==0,"well-formed undefined symbol")
            elif idx==0xfff1:
                # In this exact GCC roster ABS is only an STT_FILE marker.
                # Reject unrecognized absolute constants instead of assigning meaning.
                need(ty==4 and bind==0 and oth==val==sz==0,"well-formed absolute file symbol")
            elif idx==0xfff2:
                need(kind==1 and ty==1 and bind in (1,2) and bool(n) and val>0 and val&(val-1)==0 and sz>0,"well-formed common object")
            else:
                need(0<idx<min(len(self.sec),0xff00) and ty!=4,"ordinary defined section index; no XINDEX/reserved symbols")
                section=self.sec[idx]
                need(section[1]!=0,"defined symbol non-null section")
                if ty==3:
                    need(kind==1 and bind==0 and not n and oth==val==sz==0,"well-formed section symbol")
                    continue
                if ty==2:need(section[1]==1 and section[2]&4,"function executable section")
                if ty==6:
                    need(section[2]&0x400 and section[2]&2 and not section[2]&4 and section[1] in (1,8),"TLS section type/flag")
                    if kind==3:
                        need(len(tls_segments)==1,"defined TLS within one segment")
                        p=tls_segments[0];start=section[3]-p[3]
                        need(0<=start<=p[6] and section[5]<=p[6]-start and start<=val<=start+section[5] and sz<=start+section[5]-val,"bounded linked TLS symbol")
                        continue
                start=0 if kind==1 else section[3]
                need(start<=val<=start+section[5] and sz<=start+section[5]-val,"bounded defined symbol extent")
    def data(self,i):
        need(0<=i<len(self.sec),"section index")
        s=self.sec[i];need(s[1]!=8,"NOBITS has no raw bytes");return self.raw[s[4]:s[4]+s[5]]
    def find(self,n):return [(i,s) for i,s in enumerate(self.symbols) if s[0]==n]
    def defined_function(self,n):
        x=self.find(n);need(len(x)==1,"exact one function "+n)
        i,s=x[0];need(s[1]&15==2 and s[1]>>4==1 and s[2]==0 and 0<s[3]<len(self.sec) and self.sec[s[3]][2]&4 and s[5]>0,"defined global function "+n)
        need(self.sec[s[3]][1]==1,"function PROGBITS")
        return i,s
    def tls(self):
        x=self.find(TLS);need(len(x)==1,"exact one static TLS identity")
        _,s=x[0];need(s[1]&15==6 and s[1]>>4 in (1,10) and s[2]==0 and 0<s[3]<len(self.sec) and self.sec[s[3]][2]&0x400 and self.sec[s[3]][2]&2 and not self.sec[s[3]][2]&4 and s[5]==8,"defined eight-byte TLS identity")
        return s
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
        Elf(raw) # full symbol/section/TLS structural validation first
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
TLBC_GENERIC=["_ZN9triplebit6detail12_GLOBAL__N_110expressionERKNS_5Query10ExpressionERKNS1_7BindingEPNSt3pmr15memory_resourceERKNS1_17ExpressionContextE","_ZN9triplebit6detail12_GLOBAL__N_112algebra_rowsENS1_6SourceERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISB_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmPNS0_6BudgetEmb","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator11basic_groupENS1_6SourceESt4spanIKNS_5Query4StepELm18446744073709551615EERKNS1_7BindingERKSt8functionIFbSB_EEPKNS5_5GroupE.constprop.0","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator4walkENS1_6SourceERKNS_5Query5GroupEmRKNS1_7BindingERKSt8functionIFbSA_EEbmb","_ZN9triplebit6detail12_GLOBAL__N_19Evaluator5groupENS1_6SourceERKNS_5Query5GroupERKNS1_7BindingERKSt8functionIFbSA_EEbb"]
TLBC_PUBLIC="_ZN9triplebit6detail15execute_algebraERKNS0_5GraphERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISC_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmmb"

OBJDUMP='/usr/bin/x86_64-linux-gnu-objdump'
OBJDUMP_SHA='96afb8521834982d0e711b5d6e9785252bf82129fb0106b93a6bd54d83fae11f'
def pin(b):
    return {'bytes':len(b),'sha256':sha(b)}
def body(obj,name):
    _,_,_,idx,start,size=obj.matching(name)
    return obj.data(idx)[start:start+size]
def instructions(obj,name):
    import os,subprocess
    from pathlib import Path
    need(sha(Path(OBJDUMP).read_bytes())==OBJDUMP_SHA,'exact pinned static objdump')
    _,_,_,idx,begin,size=obj.matching(name);raw=obj.data(idx)
    need(len(obj.b)<=2*1024*1024 and size<=65536,'bounded static disassembly')
    fd=os.memfd_create('tlbc-static-object',flags=0)
    try:
        need(os.write(fd,obj.b)==len(obj.b),'complete static input')
        os.lseek(fd,0,0)
        try:
            p=subprocess.run([OBJDUMP,'-d','--insn-width=16','--disassemble='+name,'/proc/self/fd/'+str(fd)],
                pass_fds=[fd],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=15,check=False)
        except subprocess.TimeoutExpired as e:raise ValueError('static disassembly timeout') from e
        need(p.returncode==0 and p.stderr==b'' and 0<len(p.stdout)<=4*1024*1024,'bounded static disassembly output')
    finally:os.close(fd)
    result=[];cursor=begin
    for line in p.stdout.decode('ascii','strict').splitlines():
        m=re.fullmatch(r'\s*([0-9a-f]+):\s+((?:[0-9a-f]{2} )+[0-9a-f]{2}|[0-9a-f]{2})\s+([^\s].*)',line)
        if not m:continue
        at=int(m[1],16);code=bytes.fromhex(m[2]);asm=m[3].strip()
        need(at==cursor and at+len(code)<=begin+size and raw[at:at+len(code)]==code and bool(asm),'complete exact instruction bytes')
        result.append((at-begin,code,asm));cursor+=len(code)
    need(cursor==begin+size and result,'complete exact function disassembly')
    return result
def reject_unknown_stack(stmt):
    op=stmt.split(None,1)[0]
    need(not re.match(r'^(?:enter|leave|push|pop|iret)',op),'no unknown implicit stack mutation')
    need(not (op.startswith(('xchg','cmpxchg','xadd')) and re.search(r'%(?:rsp|esp|sp|spl)(?![A-Za-z0-9_])',stmt)),'no exchange involving stack pointer')
    need(not (op.startswith('ret') and len(stmt.split())!=1),'no unexpected immediate return stack adjustment')
    need(not re.search(r'(?:,%(?:rsp|esp|sp|spl)\s*$|^(?:sub|add|and|lea|mov|xchg|pop|inc|dec|neg|not|push|enter|leave)\S*\s+%(?:rsp|esp|sp|spl)\s*$)',stmt),'no dynamic/unknown stack mutation')
def helper_envelope(seqs):
    # Conservative sum of all constant allocations across partitions and
    # alternate branches; not a CFG/runtime or transitive stack estimate.
    total=0
    for seq in seqs:
        for _,_,asm in seq:
            stmt=asm.split('#',1)[0].strip()
            if re.fullmatch(r'pushq?\s+.*',stmt):
                need(stmt.split(None,1)[1] not in ('%rsp','%esp'),'no ambiguous helper stack push')
                total+=8;continue
            sub=re.fullmatch(r'subq?\s+\$(0x[0-9a-f]+|[0-9]+),%rsp',stmt)
            if sub:
                n=int(sub[1],0);need(0<n<=4096,'bounded helper constant reservation')
                total+=n;continue
            if re.fullmatch(r'(?:addq?\s+\$(?:0x[0-9a-f]+|[0-9]+),%rsp|lea\s+-0x[0-9a-f]+\(%rbp\),%rsp|mov\s+%rbp,%rsp|leaveq?|popq?\s+%(?:rbp|rbx|r12|r13|r14|r15|rax|rcx|rdx|rsi|rdi|r8|r9|r10|r11))',stmt):continue
            reject_unknown_stack(stmt)
    need(total<=4096,'bounded new root direct local stack envelope')
    return total
def stack_witness(hot,cold):
    # Bound the fixed public wrapper and all additional explicit pushes/subs
    # conservatively by summing across its partitions/branches, not claiming
    # a dynamic runtime high-water mark or whole transitive call stack.
    fixed=0;saved=[];extra=0;canary=False;frame_base=False
    for part,seq in (('hot',hot),('cold',cold)):
        for _,_,asm in seq:
            stmt=asm.split('#',1)[0].strip()
            initial=part=='hot' and not canary
            if initial and '%fs:0x28' in stmt:canary=True;initial=False
            if initial and re.fullmatch(r'mov\s+%rsp,%rbp',stmt):
                need(not frame_base,'one frame base');frame_base=True;continue
            if re.fullmatch(r'pushq?\s+.*',stmt):
                arg=stmt.split(None,1)[1]
                need(arg not in ('%rsp','%esp'),'no stack-pointer push ambiguity')
                if initial:
                    need(arg in ('%rbp','%rbx','%r12','%r13','%r14','%r15') and arg not in saved,'unique callee-saved register')
                    saved.append(arg)
                else:extra+=8
                continue
            sub=re.fullmatch(r'subq?\s+\$(0x[0-9a-f]+|[0-9]+),%rsp',stmt)
            if sub:
                n=int(sub[1],0);need(0<n<=4096,'bounded constant stack reservation')
                if initial:fixed+=n
                else:extra+=n
                continue
            if re.fullmatch(r'(?:addq?\s+\$(?:0x[0-9a-f]+|[0-9]+),%rsp|lea\s+-0x[0-9a-f]+\(%rbp\),%rsp|mov\s+%rbp,%rsp|leaveq?|popq?\s+%(?:rbp|rbx|r12|r13|r14|r15|rax))',stmt):
                need(not initial,'no premature frame restore');continue
            # No unrecognized instruction capable of writing stack pointer.
            # Stack as address/base/source is allowed, not stack-pointer destination.
            reject_unknown_stack(stmt)
    need(canary and frame_base and saved and saved[0]=='%rbp' and fixed>0,'recognized wrapper stack canary and fixed frame')
    total=fixed+8*len(saved)+extra
    return {'fixed_reserve_bytes':fixed,'saved_registers':saved,'saved_bytes_including_rbp':8*len(saved),'conservative_extra_constant_bytes':extra,'conservative_local_envelope_bytes':total}
def allocation_refs(obj,names):
    from collections import Counter
    direct=Counter();exception=Counter()
    for name in names:
        for at,ty,w,target,addend in obj.view(name)['relocations']:
            if target[0]!='symbol':continue
            s=target[1]
            if s.startswith('__cxa_allocate_exception'):exception[s]+=1
            elif (s.startswith(('_Znwm','_Znam','_Znwj','_Znaj','malloc','calloc','realloc','aligned_alloc','posix_memalign','__libc_malloc','__libc_calloc','__libc_realloc')) or
                  (('memory_resource' in s or 'allocator' in s) and 'allocate' in s and 'deallocate' not in s)):
                direct[s]+=1
    return {'direct':dict(direct),'exception_only':dict(exception)}
def root_names(elf):
    # Reject clones/suffixes/duplicates rather than accepting a prefix match.
    return [s[0] for s in elf.symbols if s[0].startswith(ROOT)]
def root_edge(obj,elf,hot,cold):
    x=elf.find(ROOT)
    need(len(x)==1 and x[0][1][1:]==(16,0,0,0,0) and root_names(elf)==[ROOT],'exact single undefined global root symbol')
    index=x[0][0];edges=[]
    for j,s in enumerate(elf.sec):
        if s[1] not in (4,9):continue
        need(s[1]==4 and s[6]==elf.symidx and s[9]==24 and s[5]%24==0 and 0<s[7]<len(elf.sec),'exact bounded RELA sections')
        for pos in range(0,s[5],24):
            offset,packed,addend=unpack('<QQq',elf.data(j),pos)
            si,ty=packed>>32,packed&0xffffffff
            need(si<len(elf.symbols),'bounded symbol relocation')
            if si!=index:continue
            owners=[t for t in elf.symbols if t[1]&15==2 and t[3]==s[7] and t[4]<=offset and offset+4<=t[4]+t[5]]
            need(len(owners)==1 and owners[0][0] in (WRAPPER,WRAPPER+'.cold') and (ty,addend)==(4,-4),'one wrapper PLT32 root edge only')
            name,_,_,_,begin,_=owners[0];at=offset-begin
            seq=hot if name==WRAPPER else cold
            matching=[(o,b,a) for o,b,a in seq if o+1==at and len(b)==5 and b[0]==0xe8 and a.startswith('call')]
            need(len(matching)==1,'exact direct call instruction boundary')
            view=obj.view(name)
            rel=[r for r in view['relocations'] if r[0]<at+4 and r[0]+r[2]>at-1]
            need(len(rel)==1 and rel[0][0:3]==(at,4,4) and rel[0][3][0]=='symbol' and rel[0][3][1]==ROOT and rel[0][4]==-4,'no opcode/partial overlap; exact root relocation')
            edges.append({'owner':name,'operand_offset':at,'machine_hex':matching[0][1].hex(),'type':ty,'addend':addend})
    need(len(edges)==1,'exactly one root wrapper call edge')
    return edges[0]
def compare_full(off_archive,on_archive,off_entry,on_entry,off_binary,on_binary):
    # Gate declares old OFF mismatch separately; must obtain genuine current
    # c488 same-helper baseline before any timing (never use historical ratio).
    try:
        a,b=[archive(raw,22) for raw in (off_archive,on_archive)]
        expected=set(OLD_OBJECTS)|{'tlbc_terminal.cpp.o'}
        need(set(a)==set(b)==expected and list(a)==list(b),'exact closed matched 22 archive objects')
        bad=[k for k,v in OLD_OBJECTS.items() if pin(a[k])!=v]
        baseline={'old_core_mismatches':bad,'off_entry_equal':pin(off_entry)==OLD_ENTRY,'off_elf_equal':pin(off_binary)==OLD_ELF}
        if bad or not baseline['off_entry_equal'] or not baseline['off_elf_equal']:
            return {'status':'HOLD_OFF_REQUIRES_GENUINE_C488_BASELINE','baseline':baseline,'performance_claim':False}
        need(all(a[k]==b[k] for k in OLD_OBJECTS if k!='execution.cpp.o'),'whole generic algebra and all 19 other old core objects identical')
        xa,xb=[Object(x['execution.cpp.o']) for x in (a,b)]
        sa,sb=[Object(x['scan.cpp.o']) for x in (a,b)]
        aa,ab=[Object(x['algebra.cpp.o']) for x in (a,b)]
        algebra=[]
        for name in [n for primary in TLBC_GENERIC+[TLBC_PUBLIC] for n in (primary,primary+'.cold')]:
            av,bv=[reduced(o.view(name)) for o in (aa,ab)]
            need(identity(av)==identity(bv),'exact old algebra partition '+name)
            algebra.append(av)
        generic=[]
        for label,name,objects in (('hot',HOT,(xa,xb)),('cold',COLD,(xa,xb)),('cursor',CURSOR,(sa,sb))):
            vv=[reduced(o.view(name)) for o in objects]
            need(all(identity(v)==identity(PRIOR[label]) for v in vv),'exact previous generic '+label)
            generic.append({'label':label,'views':vv})
        frames=[frame(o,HOT) for o in (xa,xb)]
        need(all(x['reserve_bytes']==5896 and x['saved_register_bytes']==48 for x in frames) and frames[0]==frames[1],'exact generic frame')
        wrappers=[]
        for label,name in (('wrapper',WRAPPER),('wrapper_cold',WRAPPER+'.cold')):
            av,bv=[reduced(o.view(name)) for o in (xa,xb)]
            need(identity(av)==identity(PRIOR[label]) and all(av[k]==bv[k] for k in ('symbol','binding','visibility')),'exact old wrapper baseline and retained public ABI')
            wrappers.append({'label':label,'off':av,'on':bv})
        dis=[(instructions(o,WRAPPER),instructions(o,WRAPPER+'.cold')) for o in (xa,xb)]
        wframes=[stack_witness(*x) for x in dis]
        # Exact old wrapper local envelope 136B (64 fixed + 40 saved incl
        # rbp + 32 constant outgoing pushes). Prespecified new wrapper cap
        # old+32B for this intended additional call only; generic frame exact.
        need(wframes[0]['fixed_reserve_bytes']==64 and wframes[0]['saved_bytes_including_rbp']==40 and wframes[0]['conservative_extra_constant_bytes']==32 and wframes[0]['conservative_local_envelope_bytes']==136,'exact prior wrapper frame')
        need(wframes[1]['fixed_reserve_bytes']<=96 and wframes[1]['conservative_local_envelope_bytes']<=168,'bounded additional wrapper frame and outgoing constant stack')
        alloc=[allocation_refs(o,(WRAPPER,WRAPPER+'.cold')) for o in (xa,xb)]
        need(all(n<=alloc[0]['direct'].get(k,0) for k,n in alloc[1]['direct'].items()),'no new direct ordinary allocator reference in wrapper')
        exa,exb=[Elf(x['execution.cpp.o']) for x in (a,b)]
        need(not root_names(exa),'OFF execution contains no new root reference')
        edge=root_edge(xb,exb,*dis[1])
        da,db=[Elf(x['tlbc_terminal.cpp.o']) for x in (a,b)]
        oa,ob=[Object(x['tlbc_terminal.cpp.o']) for x in (a,b)]
        da.defined_function(ROOT);db.defined_function(ROOT)
        need(root_names(da)==[ROOT] and all(n in (ROOT,ROOT+'.cold') for n in root_names(db)) and len(set(root_names(db)))==len(root_names(db)),'direct root definition no compiler clones')
        stub=body(oa,ROOT)
        need(stub in (bytes.fromhex('f30f1efa31c0c3'),bytes.fromhex('31c0c3')) and not oa.view(ROOT)['relocations'],'OFF exact unreferenced constant false stub')
        need(not da.find(TLS) and not da.find(TLBC_PUBLIC),'OFF stub no generic/context references')
        need(not any(s[1]&15==2 and s[3]!=0 and s[5]>0 and s[0]!=ROOT for s in da.symbols),'OFF only one stub function')
        root_stack=helper_envelope([instructions(ob,n) for n in root_names(db)])
        db.tls();need(not db.find(TLBC_PUBLIC),'ON narrow helper does not directly dispatch generic algebra')
        l0,l1=Elf(off_binary,3),Elf(on_binary,3);l0.tls();l1.tls()
        need(not root_names(l0),'OFF linked program excludes root stub')
        l1.defined_function(ROOT);need(all(n in (ROOT,ROOT+'.cold') for n in root_names(l1)) and len(set(root_names(l1)))==len(root_names(l1)),'ON linked direct root definition')
        return {'status':'PASS_TLBC_V5_GENERIC_CODEGEN_ONLY','baseline':baseline,'algebra':algebra,'generic':generic,'generic_frames':frames,
                'wrapper':wrappers,'wrapper_frames':wframes,'direct_allocator_refs':alloc,'root_call_edge':edge,
                'terminal_object_sizes':[len(a['tlbc_terminal.cpp.o']),len(b['tlbc_terminal.cpp.o'])],
                'root_direct_local_stack_envelope_bytes':root_stack,'linked_single_TLS_defined_each':True,'performance_claim':False}
    except (ValueError,UnicodeError,struct.error,KeyError,StopIteration,OSError,TypeError,IndexError,OverflowError) as e:
        return {'status':'HOLD_TLBC_V5_GENERIC_CODEGEN_UNRESOLVED','reason':str(e),'performance_claim':False}
