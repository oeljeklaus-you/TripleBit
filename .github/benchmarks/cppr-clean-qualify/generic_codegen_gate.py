"""CPPR V4 strict full-object/ABI seam gate. Metadata only, no native execution."""
import hashlib,struct,re
OLD="_ZN9triplebit6detail15execute_algebraERKNS0_5GraphERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISC_EEEEPNS_9QueryPlanEPNS_12QueryProfileESt10stop_tokenSt4spanIKNS0_14NamedGraphViewELm18446744073709551615EEmmb"
NEW=OLD.replace("15execute_algebra","33execute_algebra_positive_dispatch")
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
                rows=all_reloc(self)[s[7]]
                local=at-start
                actual=[(o,b,asm) for o,b,asm in instructions(self,n) if o+1==local and len(b)==5 and b==b'\xe8\0\0\0\0' and asm.startswith("call")]
                need(len(actual)==1,"exact five-byte direct ABI call instruction boundary")
                overlap=[r for r in rows if r[0]<at+4 and r[0]+WIDTHS[r[1]]>at-1]
                need(overlap==[(at,ty,si,addend)],"sole nonoverlapping full operand relocation")
                found[n]=(j,p,at,ty,addend)
        need(set(found)==set(OWNERS),"both and only original seam relocations")
        return idx,found
WIDTHS={1:8,2:4,4:4,9:4,10:4,11:4,23:4,24:8,41:4,42:4}
def all_reloc(e):
    out={}
    for i,s in enumerate(e.sec):
        if s[1] not in (4,9):continue
        need(s[1]==4 and s[6]==e.symidx and s[9]==24 and s[5]%24==0 and 0<s[7]<len(e.sec),"exact supported RELA format")
        target=e.sec[s[7]];need(target[1]!=8,"ordinary raw relocation target section")
        rows=out.setdefault(s[7],[])
        for p in range(0,s[5],24):
            at,packed,add=unpack("<QQq",e.data(i),p);si,ty=packed>>32,packed&0xffffffff
            need(si<len(e.symbols) and ty in WIDTHS and 0<=at<=target[5] and WIDTHS[ty]<=target[5]-at,"known full-width bounded relocation")
            if ty==23:
                n,inf,oth,sect,val,extent=e.symbols[si]
                need(inf&15==6 and 0<sect<min(len(e.sec),0xff00),"defined TLS relocation")
                ts=e.sec[sect];need(ts[1] in (1,8) and ts[2]&0x400 and ts[2]&2 and not ts[2]&4 and extent>0 and val<=ts[5] and extent<=ts[5]-val,"exact allocated TLS extent")
            rows.append((at,ty,si,add))
    for rows in out.values():
        rows.sort()
        last=0
        for at,ty,si,add in rows:
            need(at>=last,"complete non-overlapping relocation operands")
            last=at+WIDTHS[ty]
    return out
OBJDUMP='/usr/bin/x86_64-linux-gnu-objdump'
OBJDUMP_SHA='96afb8521834982d0e711b5d6e9785252bf82129fb0106b93a6bd54d83fae11f'
def instructions(obj,name):
    import os,subprocess
    from pathlib import Path
    need(sha(Path(OBJDUMP).read_bytes())==OBJDUMP_SHA,'exact pinned static objdump')
    _,_,_,idx,begin,size=obj.find(name)[0][1];raw=obj.data(idx)
    need(len(obj.raw)<=2*1024*1024 and size<=65536,'bounded static disassembly')
    fd=os.memfd_create('zwaj-static-object',flags=0)
    try:
        need(os.write(fd,obj.raw)==len(obj.raw),'complete static input')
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
def exact_dispatch_symbols(obj,enabled):
    names=[s[0] for s in obj.symbols if s[0].startswith(NEW)]
    if not enabled:
        need(not names,"disabled typed dispatch absent")
        return
    obj.defined_function(NEW)
    need(len(names)==len(set(names)) and set(names) in ({NEW},{NEW,NEW+".cold"}),"exact typed global seam and optional local cold")
    if NEW+".cold" in names:
        x=obj.find(NEW+".cold")
        need(len(x)==1 and x[0][1][1:3]==(2,0) and x[0][1][5]>0,"exact optional local cold symbol")
def compare_full(off_algebra,on_algebra,off_execution,on_execution,off_dispatch,on_dispatch,off_binary,on_binary):
    need(off_algebra==on_algebra,"whole generic algebra object raw byte identity")
    a=Elf(off_algebra);a.defined_function(OLD);a.tls();need(not a.find(NEW),"generic algebra no dispatch symbol")
    seam=compare_execution(off_execution,on_execution)
    d0,d1=Elf(off_dispatch),Elf(on_dispatch)
    need(not d0.find(NEW) and not d0.find(OLD) and not d0.find(TLS),"OFF dispatch empty seam")
    need(not any(s[1]&15 in (1,2,6) and s[3] not in (0,0xfff1) and s[5]>0 for s in d0.symbols),"OFF dispatch no compiled functions or data/TLS")
    exact_dispatch_symbols(d0,False);exact_dispatch_symbols(d1,True);d1.tls()
    old=d1.find(OLD);need(len(old)==1 and old[0][1][1:]==(16,0,0,0,0),"ON dispatch original generic fallback external reference")
    l0,l1=Elf(off_binary,3),Elf(on_binary,3)
    l0.defined_function(OLD);need(not l0.find(NEW),"OFF linked dispatch absent")
    l1.defined_function(OLD);exact_dispatch_symbols(l0,False);exact_dispatch_symbols(l1,True)
    l0.tls();l1.tls()
    return {"status":"PASS_FULL_GENERIC_OBJECT_AND_EXACT_ABI_SEAM_ONLY","algebra_sha256":sha(off_algebra),"algebra_bytes":len(off_algebra),"execution":seam,"dispatch_sizes":[len(off_dispatch),len(on_dispatch)],"linked_single_TLS_defined_each":True,"performance_claim":False}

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

BASELINE_ARCHIVE={"bytes":5379290,"sha256":"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde"}
BASELINE_ENTRY={"bytes":125640,"sha256":"a76d3c1c10c923900f3826059ac9d99814dc9ba129384da68b5444b03b57a5b8"}
BASELINE_ELF={"bytes":2829392,"sha256":"8bb7cfcb28bfa32185d415803b814e80aecd06c9676e7c9856f6d39304567724"}
BASELINE_OBJECTS={"algebra.cpp.o":{"bytes":779552,"sha256":"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234"},"execution.cpp.o":{"bytes":313192,"sha256":"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b"},"explore.cpp.o":{"bytes":168136,"sha256":"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a"},"parallel_scan.cpp.o":{"bytes":52888,"sha256":"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411"},"query_workers.cpp.o":{"bytes":81208,"sha256":"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24"},"digest.cpp.o":{"bytes":8136,"sha256":"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5"},"rdf_value.cpp.o":{"bytes":135768,"sha256":"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389"},"regex.cpp.o":{"bytes":23224,"sha256":"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49"},"shacl.cpp.o":{"bytes":404328,"sha256":"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340"},"hybrid.cpp.o":{"bytes":157928,"sha256":"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f"},"text.cpp.o":{"bytes":183360,"sha256":"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54"},"vector.cpp.o":{"bytes":181280,"sha256":"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b"},"sparql_update.cpp.o":{"bytes":78976,"sha256":"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1"},"syntax.cpp.o":{"bytes":405680,"sha256":"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab"},"dataset_backup.cpp.o":{"bytes":52792,"sha256":"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19"},"dataset_vacuum.cpp.o":{"bytes":77568,"sha256":"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61"},"scan.cpp.o":{"bytes":23704,"sha256":"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6"},"snapshot.cpp.o":{"bytes":1796264,"sha256":"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83"},"storage.cpp.o":{"bytes":152048,"sha256":"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3"},"wal_changes.cpp.o":{"bytes":61896,"sha256":"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878"},"wal_dictionary.cpp.o":{"bytes":51256,"sha256":"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b"}}
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def compare_archives(baseline_archive,off_archive,on_archive,baseline_entry,off_entry,baseline_elf,off_elf,on_elf):
    need(pin(baseline_archive)==BASELINE_ARCHIVE and pin(baseline_entry)==BASELINE_ENTRY and pin(baseline_elf)==BASELINE_ELF,"exact prior genuine c488 constant macro-absent baseline")
    old=archive(baseline_archive,21);a=archive(off_archive,22);b=archive(on_archive,22)
    need({k:pin(v) for k,v in old.items()}==BASELINE_OBJECTS,"exact original21 baseline raw members")
    extra="positive_path_dispatch.cpp.o"
    need(list(a)==list(b) and [k for k in a if k!=extra]==list(old) and set(a)==set(old)|{extra},"exact same ordered core plus private dispatcher")
    need(all(old[k]==a[k] for k in old) and baseline_entry==off_entry and baseline_elf==off_elf,"OFF genuine baseline; otherwise HOLD requires genuine c488 third baseline within original cap")
    need(all(a[k]==b[k] for k in old if k!="execution.cpp.o"),"exact all20 other old core bytes")
    result=compare_full(a["algebra.cpp.o"],b["algebra.cpp.o"],a["execution.cpp.o"],b["execution.cpp.o"],a[extra],b[extra],off_elf,on_elf)
    return {**result,"whole_old21_off":True,"old_off_entry_and_linked_elf":True,"unchanged_other20_core":True}
