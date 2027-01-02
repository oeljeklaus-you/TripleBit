"""MCS V4 strict full-object/ABI seam gate. Metadata only, no native execution."""
import hashlib,struct
OLD="_ZN9triplebit6detail15execute_algebraERKNS0_5GraphERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISC_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmmb"
NEW=OLD.replace("15execute_algebra","24execute_algebra_dispatch")
TLS="_ZN9triplebit6detail14QueryFunctions7active_E"
OWNERS={
 "_ZNK9triplebit7Dataset3runERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenmb":(6553,10915),
 "_ZN9triplebit12_GLOBAL__N_113execute_queryERKNS_6detail5GraphERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISD_EEEEmPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt8optionalINS_5Store13JoinAlgorithmEEb.isra.0":(356,18180)}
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
                    need(section[2]&0x400 and section[1] in (1,8),"TLS section type/flag")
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
        _,s=x[0];need(s[1]&15==6 and s[1]>>4 in (1,10) and s[2]==0 and 0<s[3]<len(self.sec) and self.sec[s[3]][2]&0x400 and s[5]==8,"defined eight-byte TLS identity")
        return s
    def seam(self,target,forbidden):
        x=self.find(target);need(len(x)==1 and x[0][1][1:]==(16,0,0,0,0) and not self.find(forbidden),"sole exact global undefined seam target")
        idx=x[0][0];found={}
        for j,s in enumerate(self.sec):
            if s[1] not in (4,9):continue
            need(s[1]==4 and s[6]==self.symidx and s[9]==24 and s[5]%24==0 and 0<s[7]<len(self.sec),"exact RELA format")
            for p in range(0,s[5],24):
                at,packed,addend=unpack("<QQq",self.data(j),p)
                si,ty=packed>>32,packed&0xffffffff
                need(si<len(self.symbols),"bounded relocation target")
                if si!=idx:continue
                owners=[t for t in self.symbols if t[1]&15==2 and t[3]==s[7] and t[4]<=at and at+4<=t[4]+t[5]]
                need(len(owners)==1,"unique owner of exact seam relocation")
                n,_,_,_,start,size=owners[0]
                need(n in OWNERS and n not in found and (at-start,size)==OWNERS[n] and (ty,addend)==(4,-4),"exact two pinned PLT32 call edges")
                found[n]=(j,p,at,ty,addend)
        need(set(found)==set(OWNERS),"both and only original seam relocations")
        return idx,found
def compare_execution(off,on):
    a,b=Elf(off),Elf(on)
    ia,ea=a.seam(OLD,NEW);ib,eb=b.seam(NEW,OLD)
    need(ia==ib and ea==eb,"same symbol index and exact relocation locations")
    # Compare fixed ELF fields except section-table file offset (string length
    # changes it). Padding/file offsets are layout, never allocated bytes.
    need(a.raw[:16]==b.raw[:16] and a.e[:5]+a.e[6:]==b.e[:5]+b.e[6:],"exact ELF header except section-table file offset")
    need(a.names==b.names and a.symidx==b.symidx and a.stridx==b.stridx,"same ordered section identities")
    ss0,ss1=a.strings,b.strings
    old,new=OLD.encode()+b"\0",NEW.encode()+b"\0"
    need(ss0.count(old)==1 and ss1.count(new)==1 and ss1.replace(new,old)==ss0,"exact string table only seam identifier")
    # Preserve every semantic symbol record and ordering, only one name.
    sy=list(b.symbols);s=sy[ib];sy[ib]=(OLD,)+s[1:]
    need(a.symbols==sy,"exact entire symbol table aside from declared name")
    # For each section, compare all metadata except file offset, and compare
    # every section body byte-for-byte except semantically checked symtab and
    # strtab. RELA raw identical, including addends and all symbol indexes.
    for i,(x,y) in enumerate(zip(a.sec,b.sec)):
        if i==a.stridx:need(x[:4]+x[6:]==y[:4]+y[6:] and y[5]-x[5]==len(new)-len(old),"only seam string table length")
        else:need(x[:4]+x[5:]==y[:4]+y[5:],"exact section header "+a.names[i])
        if i in (a.symidx,a.stridx) or x[1]==8:continue
        need(a.data(i)==b.data(i),"exact section bytes "+a.names[i])
    return {"sections":len(a.sec),"symbols":len(a.symbols),"seams":ea,"off_sha256":sha(off),"on_sha256":sha(on)}
def compare_full(off_algebra,on_algebra,off_execution,on_execution,off_dispatch,on_dispatch,off_binary,on_binary):
    need(off_algebra==on_algebra,"whole generic algebra object raw byte identity")
    a=Elf(off_algebra);a.defined_function(OLD);a.tls();need(not a.find(NEW),"generic algebra no dispatch symbol")
    seam=compare_execution(off_execution,on_execution)
    d0,d1=Elf(off_dispatch),Elf(on_dispatch)
    need(not d0.find(NEW) and not d0.find(OLD) and not d0.find(TLS),"OFF dispatch empty seam")
    need(not any(s[1]&15==2 and s[3]!=0 and s[5]>0 for s in d0.symbols),"OFF dispatch no compiled functions")
    d1.defined_function(NEW);d1.tls()
    old=d1.find(OLD);need(len(old)==1 and old[0][1][1:]==(16,0,0,0,0),"ON dispatch original generic fallback external reference")
    l0,l1=Elf(off_binary,3),Elf(on_binary,3)
    l0.defined_function(OLD);need(not l0.find(NEW),"OFF linked dispatch absent")
    l1.defined_function(OLD);l1.defined_function(NEW)
    l0.tls();l1.tls()
    return {"status":"PASS_FULL_GENERIC_OBJECT_AND_EXACT_ABI_SEAM_ONLY","algebra_sha256":sha(off_algebra),"algebra_bytes":len(off_algebra),"execution":seam,"dispatch_sizes":[len(off_dispatch),len(on_dispatch)],"linked_single_TLS_defined_each":True,"performance_claim":False}
