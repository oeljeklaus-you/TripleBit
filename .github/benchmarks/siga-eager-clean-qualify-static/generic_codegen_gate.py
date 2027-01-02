"""Conservative, read-only ELF64 isolated SIGA generic-stage/storage codegen gate.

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
    def __init__(self,raw,source='snapshot.cpp'):
        need(source in ('snapshot.cpp','storage.cpp'),'exact source role')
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
        # The new ON object is not byte-pinned to historical OFF. Validate
        # every symbol, including unrelated STT_FILE/section records.
        need(self.sections[0]==(0,)*10 and self.sections[shstr][1]==3 and
             self.sections[symtab[6]][1]==3 and len(self.symbols)>=2 and
             1<symtab[7]<=len(self.symbols),'exact ordinary ELF symbol tables')
        need(self.symbols[0]==('',0,0,0,0,0),'exact null symbol')
        need(self.symbols[1]==(source,4,0,0xfff1,0,0),'exact source file symbol')
        for i,(name,info,other,section,value,size) in enumerate(self.symbols):
            binding,kind=info>>4,info&15
            need(binding in (0,1,2,10) and kind in (0,1,2,3,4,6) and 0<=other<=3,
                 'recognized symbol binding/type/visibility')
            need((i<symtab[7])==(binding==0),'exact local symbol partition')
            if i in (0,1):continue
            need(kind!=4,'only exact STT_FILE index one')
            if section==0:
                need(binding in (1,2) and kind in (0,1,2,6) and name and value==size==0,
                     'ordinary undefined external symbol')
                continue
            need(0<section<min(shnum,0xff00),'ordinary defined symbol index')
            sec=self.sections[section]
            need(value<=sec[5] and size<=sec[5]-value,'bounded defined symbol extent')
            need(binding!=10 or kind in (1,6),'GNU unique object or TLS')
            if kind==3:
                need(binding==0 and not name and value==size==other==0,'exact local section symbol')
            elif kind==2:
                need(name and size>0 and sec[1]==1 and sec[2]&2 and sec[2]&4 and not sec[2]&0x400,
                     'defined allocated executable function')
            elif kind==1:
                need(name and size>0 and sec[1] in (1,8) and sec[2]&2 and not sec[2]&4 and not sec[2]&0x400,
                     'defined allocated non-TLS object')
            elif kind==6:
                need(name and size>0 and sec[1] in (1,8) and sec[2]&2 and sec[2]&0x400 and not sec[2]&4,
                     'defined allocated TLS symbol')
            else:need(bool(name),'named ordinary notype symbol')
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

PRIOR=json.loads("{\"_ZNSt17_Function_handlerIFvRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERKN9triplebit5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcS3_ESaISF_EEEEEZNS8_12experimental13MemorySession5stageERKNS8_5StoreERSiSt10stop_tokenEUlS7_SB_RKT_E_E10_M_managerERSt9_Any_dataRKS11_St18_Manager_operation\":{\"symbol\":\"_ZNSt17_Function_handlerIFvRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERKN9triplebit5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcS3_ESaISF_EEEEEZNS8_12experimental13MemorySession5stageERKNS8_5StoreERSiSt10stop_tokenEUlS7_SB_RKT_E_E10_M_managerERSt9_Any_dataRKS11_St18_Manager_operation\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":45,\"raw_sha256\":\"b7ab64f313670944ded8328159a6db1ca6c66ca7ff92aeea7a68a24ddbb92579\",\"normalized_sha256\":\"b7ab64f313670944ded8328159a6db1ca6c66ca7ff92aeea7a68a24ddbb92579\",\"relocations_sha256\":\"4486cea1765581ea2d68f6cf9c5bc40f4f761b43ed15e3aa9562cdda6cdc24db\",\"relocations_count\":1},\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E10_M_managerERSt9_Any_dataRKSK_St18_Manager_operation\":{\"symbol\":\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E10_M_managerERSt9_Any_dataRKSK_St18_Manager_operation\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":61,\"raw_sha256\":\"14c3bbc5fcb781eb12fdf26cb1bee1fddf992fe770b4b422e878068ef4b1c5e9\",\"normalized_sha256\":\"14c3bbc5fcb781eb12fdf26cb1bee1fddf992fe770b4b422e878068ef4b1c5e9\",\"relocations_sha256\":\"034d92ed7bf0564e7a9690b81a94ae32b0ae0712d54cbd37f70f1841092a6cb6\",\"relocations_count\":1},\"_ZNSt17_Function_handlerIFvRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERKN9triplebit5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcS3_ESaISF_EEEEEZNS8_12experimental13MemorySession5stageERKNS8_5StoreERSiSt10stop_tokenEUlS7_SB_RKT_E_E9_M_invokeERKSt9_Any_dataS7_SB_SN_\":{\"symbol\":\"_ZNSt17_Function_handlerIFvRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERKN9triplebit5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcS3_ESaISF_EEEEEZNS8_12experimental13MemorySession5stageERKNS8_5StoreERSiSt10stop_tokenEUlS7_SB_RKT_E_E9_M_invokeERKSt9_Any_dataS7_SB_SN_\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":80,\"raw_sha256\":\"85a83a4c06fb3ce49453053f97a6dd7fa2e76b9763adf95609eeeab8af29bad3\",\"normalized_sha256\":\"85a83a4c06fb3ce49453053f97a6dd7fa2e76b9763adf95609eeeab8af29bad3\",\"relocations_sha256\":\"2f830fd32acb7a3cee8e3ae16b3a4349c5e4013625c08e2f6b65aabd0a90aa3c\",\"relocations_count\":8},\"_ZZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_tokenENKUlvE_clEv.isra.0\":{\"symbol\":\"_ZZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_tokenENKUlvE_clEv.isra.0\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":25,\"raw_sha256\":\"51d0abab1a92f8cf6996d491b58e76eeefbf411e3b635cc8ec420938b68585a6\",\"normalized_sha256\":\"51d0abab1a92f8cf6996d491b58e76eeefbf411e3b635cc8ec420938b68585a6\",\"relocations_sha256\":\"ca3e7bf01629a9aa3bb2660a6355cb49af9a0520713260c1e6661b0aab2bc6e4\",\"relocations_count\":1},\"_ZZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_tokenENKUlvE_clEv.isra.0.cold\":{\"symbol\":\"_ZZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_tokenENKUlvE_clEv.isra.0.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":76,\"raw_sha256\":\"812fb01ca7ddb3f8a7d3b47a5eab8fe08de203047669305e066dcd739f2b2d3a\",\"normalized_sha256\":\"812fb01ca7ddb3f8a7d3b47a5eab8fe08de203047669305e066dcd739f2b2d3a\",\"relocations_sha256\":\"5dfbacacb1fc7b1501245ee5865b4273e60863805deb74935a4bd79e64788010\",\"relocations_count\":8},\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E9_M_invokeERKSt9_Any_dataS7_S8_OSB_\":{\"symbol\":\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E9_M_invokeERKSt9_Any_dataS7_S8_OSB_\",\"binding\":0,\"visibility\":0,\"section\":\".text\",\"size\":171,\"raw_sha256\":\"91bd94b4eed6189af64faf3cd6fbf5870ef9fa0ef329d858c24ac8d1d74a0657\",\"normalized_sha256\":\"91bd94b4eed6189af64faf3cd6fbf5870ef9fa0ef329d858c24ac8d1d74a0657\",\"relocations_sha256\":\"ea909c6ae826a135b8d0cafce8e4ded86e8b864ede7d97c4a2eb868e41da1551\",\"relocations_count\":4},\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E9_M_invokeERKSt9_Any_dataS7_S8_OSB_.cold\":{\"symbol\":\"_ZNSt17_Function_handlerIFmRKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEERSiN9triplebit5Store4EditEEZNS9_12experimental13MemorySession5stageERKSA_S8_St10stop_tokenEUlS7_S8_SB_E_E9_M_invokeERKSt9_Any_dataS7_S8_OSB_.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":167,\"raw_sha256\":\"0101f0a671f5fde6d85a836cd9ebbd7011c42b4b2fdeb8c382843cd20c56ff70\",\"normalized_sha256\":\"0101f0a671f5fde6d85a836cd9ebbd7011c42b4b2fdeb8c382843cd20c56ff70\",\"relocations_sha256\":\"0afff8860015ab5dfed97f4aa3685fb722afbf813788c5a8f6050cb778ad26c5\",\"relocations_count\":12},\"_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token.cold\":{\"symbol\":\"_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":560,\"raw_sha256\":\"de2361cc0180f9b2d68d47652339c2047e6af3fd3ecc58747648c56643d7edb3\",\"normalized_sha256\":\"de2361cc0180f9b2d68d47652339c2047e6af3fd3ecc58747648c56643d7edb3\",\"relocations_sha256\":\"08ada5442452cb2db82b118b7426ede39f407d4a475bf1933851efae73583c4e\",\"relocations_count\":41},\"_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token\":{\"symbol\":\"_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token\",\"binding\":1,\"visibility\":0,\"section\":\".text\",\"size\":2730,\"raw_sha256\":\"24f2fdfa0729952c5d5037a091d28d28ea0cadfae973d09faae375af62300fd4\",\"normalized_sha256\":\"24f2fdfa0729952c5d5037a091d28d28ea0cadfae973d09faae375af62300fd4\",\"relocations_sha256\":\"db3e397e674b1329214c94624db95f918848d31ad3f9ad481cabd69ea8f67c56\",\"relocations_count\":55}}")
STAGE='_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token'
ARCHIVE_OFF='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
OBJECT_OFF='08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83'
GENERIC=[n for n in PRIOR if n not in (STAGE,STAGE+'.cold')]
def reduced(v):
    out=dict(v);rel=out.pop('relocations')
    out['relocations_sha256']=hashlib.sha256(json.dumps(rel,separators=(',',':')).encode()).hexdigest()
    out['relocations_count']=len(rel)
    return out
def identity(v):
    return {k:v[k] for k in ('symbol','binding','visibility','section','size','normalized_sha256','relocations_sha256','relocations_count')}
def prologue(obj):
    # Fixed public stage frame only, not complete dynamic stack high-water.
    # Decode a narrow, audited register-only raw prologue. The same pinned
    # objdump tool is reserved for the separately checked direct edges.
    import os,subprocess
    from pathlib import Path
    need(hashlib.sha256(Path(OBJDUMP).read_bytes()).hexdigest()==OBJDUMP_SHA,'exact static objdump tool')
    _,_,_,idx,begin,size=obj.matching(STAGE)
    need(len(obj.b)<=2*1024*1024 and size<=65536,'bounded static disassembly input')
    fd=os.memfd_create('tbc-static-object',flags=0)
    try:
        need(os.write(fd,obj.b)==len(obj.b),'complete static memfd')
        p=subprocess.run([OBJDUMP,'-d','--disassemble='+STAGE,'/proc/self/fd/'+str(fd)],pass_fds=[fd],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=15,check=False)
        need(p.returncode==0 and p.stderr==b'' and 0<len(p.stdout)<=4*1024*1024,'bounded static disassembly')
    except subprocess.TimeoutExpired as e:raise ValueError('static disassembly timeout') from e
    finally:os.close(fd)
    section=obj.data(idx)
    # Fixed x86-64 machine encodings, not textual mnemonics alone.
    raw=section[begin:begin+size]
    need(raw.startswith(bytes.fromhex('f30f1efa554889e5')),'exact CET+frame-pointer stage prefix')
    at=8;push=[];moves=0
    expected={'53':'rbx','4154':'r12','4155':'r13','4156':'r14','4157':'r15'}
    while at<96:
        found=next((k for k in expected if raw[at:].startswith(bytes.fromhex(k))),None)
        if found:
            push.append(expected[found]);at+=len(found)//2;continue
        # MOV r64,r64 only (REX.W + 89/8b + ModRM mode 11), not memory.
        # Decode destination including REX.B/R. A write to RSP/RBP changes the
        # proved frame; a write to an unsaved callee register voids its save.
        if 0x48<=raw[at]<=0x4f and raw[at+1] in (0x89,0x8b) and raw[at+2]&0xc0==0xc0:
            rex,op,modrm=raw[at:at+3]
            dest=((modrm&7)+8*(rex&1)) if op==0x89 else (((modrm>>3)&7)+8*((rex>>2)&1))
            need(dest not in (4,5),'register-only MOV cannot write RSP/RBP in fixed frame')
            callee={3:'rbx',12:'r12',13:'r13',14:'r14',15:'r15'}
            need(dest not in callee or callee[dest] in push,'callee register saved before MOV')
            moves+=1;at+=3;continue
        if raw[at:at+3]==b'\x48\x81\xec':
            reserve=struct.unpack_from('<I',raw,at+3)[0];at+=7;break
        if raw[at:at+3]==b'\x48\x83\xec':
            reserve=raw[at+3];need(reserve<128,'positive fixed imm8 frame');at+=4;break
        raise ValueError('unrecognized stage prologue instruction')
    else:raise ValueError('unclosed stage frame')
    need(set(push)==set(expected.values()) and len(push)==5 and 0<reserve<=4096 and moves<=8,'exact saved registers and bounded public frame')
    # Require no relocation overlap in fixed prologue.
    need(all(x[0]>=at for x in obj.view(STAGE)['relocations']),'no relocation in frame prologue')
    return {'reserve_bytes':reserve,'saved_register_bytes':48,'prologue_hex':raw[:at].hex()}
def allocation_relocations(obj,name):
    out=[]
    for at,ty,width,target,addend in obj.view(name)['relocations']:
        if target[0]=='symbol' and (target[1].startswith(('_Zn','_Zd')) or target[1] in ('malloc','calloc','realloc','free','aligned_alloc','posix_memalign')):
            need(ty==4 and width==4 and addend==-4 and target[-1][0]=='undefined','exact direct allocation/deallocation relocation')
            out.append({'offset':at,'symbol':target[1],'type':ty,'width':width,'addend':addend})
    return out
CXXFILT='/usr/bin/x86_64-linux-gnu-c++filt'
CXXFILT_SHA='7d54ea6797a5e8c69255f711b79577efd9934c3502c6edee4bc25b7dc7d97bd2'
HELPER_RETURN='std::optional<triplebit::experimental::MemorySession::Staged>'
HELPER_SCOPE='triplebit::experimental::MemorySession::stage(triplebit::Store const&, std::basic_istream<char, std::char_traits<char> >&, std::stop_token)::'
HELPER_VECTOR='std::vector<triplebit::detail::UpdateOperation, std::allocator<triplebit::detail::UpdateOperation> >'
def demangle_exact(name):
    # Bounded pinned demangler, never accept unparsed string identity.
    import subprocess
    from pathlib import Path
    need(type(name) is str and 0<len(name)<=4096 and name.isascii() and name.startswith('_Z'),
         'bounded exact mangled symbol')
    need(hashlib.sha256(Path(CXXFILT).read_bytes()).hexdigest()==CXXFILT_SHA,'exact static demangler tool')
    try:
        r=subprocess.run([CXXFILT,'-n',name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=5,check=False)
    except subprocess.TimeoutExpired as e:raise ValueError('static demangler timeout') from e
    need(r.returncode==0 and r.stderr==b'' and 0<len(r.stdout)<=8192 and r.stdout.endswith(b'\n') and r.stdout.count(b'\n')==1,
         'bounded exact demangled helper line')
    return r.stdout[:-1].decode('ascii','strict')
def helper_identity(name):
    need(name.startswith('_ZZ'+STAGE[2:]),'exact stage nested helper candidate')
    display=demangle_exact(name)
    signatures=[HELPER_RETURN+' '+HELPER_SCOPE+
                '{lambda(triplebit::Store const&, auto:1 const&, std::stop_token const&)#'+str(i)+'}::operator()<'+
                HELPER_VECTOR+' >(triplebit::Store const&, '+HELPER_VECTOR+' const&, std::stop_token const&) const'
                for i in (1,2)]
    suffix=r'(?: \[clone \.(?:isra|constprop)\.[0-9]+\]){0,2}(?: \[clone \.cold\])?'
    need(any(re.fullmatch(re.escape(sig)+suffix,display) is not None for sig in signatures),'exact parsed-operation helper full signature')
    need(display.endswith(' [clone .cold]')==name.endswith('.cold'),'exact helper hot/cold partition suffix')
    return display
def helper_candidates(obj):
    result=[]
    for s in obj.symbols:
        name=s[0]
        if not (s[1]&15==2 and s[5]>0 and name.startswith('_ZZ'+STAGE[2:]) and 'UpdateOperation' in name and '_clI' in name):
            continue
        helper_identity(name)
        need(s[1]>>4==0 and s[2]==0,'private exact helper binding and visibility')
        if not name.endswith('.cold'):result.append(name)
    return result
GRAPH="_ZN9triplebit6detail5Graph13apply_changesERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEE"
IMPL="_ZN9triplebit6detail5Graph18apply_changes_implERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEEPNS1_9SigaDeltaE"
PROJECT="_ZN9triplebit6detail5Graph25project_endpoint_postingsERKS1_RKNS1_9SigaDeltaESt10stop_token"
STORAGE_OFF='025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3'
GRAPH_PRIOR=json.loads("{\"_ZN9triplebit6detail5Graph13apply_changesERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEE\":{\"symbol\":\"_ZN9triplebit6detail5Graph13apply_changesERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEE\",\"binding\":1,\"visibility\":0,\"section\":\".text\",\"size\":6738,\"raw_sha256\":\"ff76d9dad5a05b061391d00582638e906d11c9f9974afbb49e18eee84bb1174d\",\"normalized_sha256\":\"ff76d9dad5a05b061391d00582638e906d11c9f9974afbb49e18eee84bb1174d\",\"relocations_sha256\":\"b372dd1815d0219f9d1bad2b22ab580bf8837fa9a44385f1725c1788a8b6e7fe\",\"relocations_count\":84},\"_ZN9triplebit6detail5Graph13apply_changesERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEE.cold\":{\"symbol\":\"_ZN9triplebit6detail5Graph13apply_changesERSiNS_5Store4EditEPSoRKSt8functionIFNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt17basic_string_viewIcSA_EEE.cold\",\"binding\":0,\"visibility\":0,\"section\":\".text.unlikely\",\"size\":157,\"raw_sha256\":\"a71467d393a90c48e6134c5803c9fdbfa4c13ca7c9f09954329682e337561c71\",\"normalized_sha256\":\"a71467d393a90c48e6134c5803c9fdbfa4c13ca7c9f09954329682e337561c71\",\"relocations_sha256\":\"dfcedf47abbbd83007a81b22fc95d543dfb0d759f28fca3edaf92722b8bc77a5\",\"relocations_count\":12}}")
GRAPH_PREFIX=bytes.fromhex('f30f1efa415741564155415455534889fb4881ecb8010000')
def graph_prologue(obj):
    _,_,_,idx,begin,size=obj.matching(GRAPH)
    raw=obj.data(idx)[begin:begin+size]
    need(raw.startswith(GRAPH_PREFIX),'exact old generic apply_changes reserve440 saved48 prologue')
    return {'reserve_bytes':440,'saved_register_bytes':48,'prologue_hex':GRAPH_PREFIX.hex()}

def exact_storage_methods(off,on):
    # C++ source-private class methods have externally linkable ELF names,
    # not local ELF binding. Both exact typed hot definitions must be unique.
    out=[]
    for name in (IMPL,PROJECT):
        need(not any(s[0]==name or s[0].startswith(name+'.') for s in off.symbols),
             'no private SIGA method in OFF')
        v=on.matching(name)
        need(v[1]>>4==1 and v[2]==0,'exact typed storage method global/default visibility')
        out.append({'name':name,'binding':v[1]>>4,'visibility':v[2],'size':v[5]})
    return out

def private_callback_identity(owner,helper):
    parent=helper_identity(helper).split(' [clone',1)[0]
    need(parent.startswith(HELPER_RETURN+' '),'exact outer helper return/scope')
    parent=parent[len(HELPER_RETURN)+1:]
    args='std::__cxx11::basic_string<char, std::char_traits<char>, std::allocator<char> > const&, std::basic_istream<char, std::char_traits<char> >&, triplebit::Store::Edit'
    prefixes=['std::_Function_handler<unsigned long ('+args+'), '+enclosing+
              '::{lambda('+args+')#'+str(i)+'}>::_M_invoke(std::_Any_data const&, '+args+'&&)'
              for enclosing in (parent,HELPER_RETURN+' '+parent) for i in (1,2)]
    display=demangle_exact(owner)
    suffix=r'(?: \[clone \.(?:isra|constprop)\.[0-9]+\]){0,2}(?: \[clone \.cold\])?'
    need(any(re.fullmatch(re.escape(x)+suffix,display) is not None for x in prefixes),
         'exact complete private typed DATA callback signature')
    need(display.endswith(' [clone .cold]')==owner.endswith('.cold'),'exact private callback partition')
    return display

def actual_direct_call_boundaries(obj,owner):
    # Exact pinned static disassembler and complete owning function extent.
    # A raw E8 byte inside another instruction is not a direct call edge.
    import os,subprocess
    from pathlib import Path
    need(hashlib.sha256(Path(OBJDUMP).read_bytes()).hexdigest()==OBJDUMP_SHA,
         'exact cross-TU static objdump tool')
    _,_,_,idx,begin,size=obj.matching(owner)
    need(len(obj.b)<=2*1024*1024 and size<=65536,'bounded cross-TU static disassembly input')
    fd=os.memfd_create('siga-private-static-object',flags=0)
    try:
        need(os.write(fd,obj.b)==len(obj.b),'complete static object memfd')
        os.lseek(fd,0,0)
        try:
            p=subprocess.run([OBJDUMP,'-d','--disassemble='+owner,'/proc/self/fd/'+str(fd)],
                            pass_fds=[fd],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=15,check=False)
        except subprocess.TimeoutExpired as e:raise ValueError('cross-TU static disassembly timeout') from e
        need(p.returncode==0 and p.stderr==b'' and 0<len(p.stdout)<=4*1024*1024,'bounded actual cross-TU disassembly')
    finally:os.close(fd)
    raw=obj.data(idx);calls={}
    for line in p.stdout.decode('ascii','strict').splitlines():
        match=re.match(r'^\s*([0-9a-f]+):\s+(e8(?: [0-9a-f]{2}){4})\s+call\s+([0-9a-f]+)\s+<([^>]+)>\s*$',line)
        if not match:continue
        at=int(match[1],16);machine=bytes.fromhex(match[2]);target=at+5+struct.unpack_from('<i',machine,1)[0]
        need(begin<=at and at+5<=begin+size and raw[at:at+5]==machine and at not in calls and int(match[3],16)==target,
             'exact direct instruction boundary bytes/owner/relative target')
        calls[at]=machine
    return calls

def external_call_edges(obj,target,helper):
    # Exact undefined typed storage target; find each actual relocation, then
    # owner extent and full five-byte direct call validation. No transitive
    # proof from a name substring alone; callback owner must be an actual
    # emitted stage-local function handler outside the original generic set.
    matches=[(i,s) for i,s in enumerate(obj.symbols) if s[0]==target]
    need(len(matches)==1,'unique exact external storage relocation target')
    si,sym=matches[0]
    need(sym[3]==0 and sym[1]>>4==1 and sym[1]&15 in (0,2) and sym[2]==0,
         'ordinary exact undefined typed storage function')
    result=[]
    for i,sec in enumerate(obj.sections):
        if sec[1] not in (4,9):continue
        need(sec[1]==4 and sec[6]==obj.symidx and sec[-1]==24,'exact ELF RELA for target search')
        rel=obj.data(i)
        need(len(rel)%24==0,'complete RELA for target search')
        for pos in range(0,len(rel),24):
            offset,packed,addend=u('<QQq',rel,pos)
            if packed>>32!=si:continue
            ty=packed&0xffffffff;idx=sec[7]
            need(ty==4 and addend==-4 and 0<idx<len(obj.sections) and obj.sections[idx][2]&4,
                 'exact target PLT32 relocation in executable section')
            owners=[v for v in obj.symbols if v[1]&15==2 and v[3]==idx and v[4]<=offset-1 and offset+4<=v[4]+v[5]]
            need(len(owners)==1,'one complete exact owning function extent')
            owner=owners[0][0];view=obj.view(owner);at=offset-owners[0][4]
            needle=[x for x in view['relocations'] if x[0]<at+4 and x[0]+x[2]>at-1]
            need(len(needle)==1 and needle[0][0]==at and needle[0][1:3]==(4,4) and
                 needle[0][3][0]=='symbol' and needle[0][3][1]==target and needle[0][4]==-4,
                 'only exact complete operand relocation in call bytes')
            raw=obj.data(idx)
            need(raw[offset-1]==0xe8,'actual direct call opcode')
            boundaries=actual_direct_call_boundaries(obj,owner)
            need(boundaries.get(offset-1)==raw[offset-1:offset+4],
                 'actual pinned disassembler direct call instruction boundary')
            if target==PROJECT:
                need(owner in (helper,helper+'.cold'),'projection actual call belongs to exact helper')
            else:
                need(owner not in (STAGE,STAGE+'.cold',*GENERIC),
                     'no original generic path calls private typed apply')
                if owner not in (helper,helper+'.cold'):
                    private_callback_identity(owner,helper)
            result.append({'target':target,'owner':owner,'offset':at-1,'section':obj.unique_section(idx)})
    need(bool(result),'actual direct typed private storage call required')
    return result

def compare(off_archive,on_archive):
    try:
        ar=[archive(x) for x in (off_archive,on_archive)]
        snap=[Object(a['snapshot.cpp.o']) for a in ar];sto=[Object(a['storage.cpp.o'],'storage.cpp') for a in ar]
        off_exact=hashlib.sha256(off_archive).hexdigest()==ARCHIVE_OFF and hashlib.sha256(snap[0].b).hexdigest()==OBJECT_OFF and hashlib.sha256(sto[0].b).hexdigest()==STORAGE_OFF
        generic=[]
        for name in GENERIC:
            a,b=[reduced(o.view(name)) for o in snap]
            generic.append({'symbol':name,'off':a,'on':b,'pass':identity(a)==identity(b)==identity(PRIOR[name])})
        public=[];allocation=[]
        wanted={STAGE:['_Znwm','_Znwm','_ZdlPvm'],STAGE+'.cold':['_ZdlPvm']}
        for name in (STAGE,STAGE+'.cold'):
            a,b=[reduced(o.view(name)) for o in snap]
            public.append({'symbol':name,'off':a,'on':b,'pass':identity(a)==identity(PRIOR[name]) and all(a[k]==b[k] for k in ('symbol','binding','visibility','section'))})
            aa,bb=[allocation_relocations(o,name) for o in snap]
            allocation.append({'symbol':name,'off':aa,'on':bb,'pass':sorted(x['symbol'] for x in aa)==sorted(x['symbol'] for x in bb)==sorted(wanted[name])})
        frames=[prologue(o) for o in snap]
        frame_ok=frames[0]['reserve_bytes']==216 and frames[1]['reserve_bytes']<=280 and all(x['saved_register_bytes']==48 for x in frames)
        graph=[]; graph_alloc=[];graph_frames=[]
        for name in (GRAPH,GRAPH+'.cold'):
            try:
                a,b=[reduced(o.view(name)) for o in sto]
                graph.append({'symbol':name,'off':a,'on':b,'pass':identity(a)==identity(b)==identity(GRAPH_PRIOR[name])})
                aa,bb=[allocation_relocations(o,name) for o in sto]
                graph_alloc.append({'symbol':name,'off':aa,'on':bb,'pass':aa==bb})
            except ValueError as e:graph.append({'symbol':name,'pass':False,'reason':str(e)})
        for o in sto:
            try:graph_frames.append(graph_prologue(o))
            except ValueError as e:graph_frames.append({'hold':str(e)})
        graph_frame_ok=all(x.get('reserve_bytes')==440 and x.get('saved_register_bytes')==48 for x in graph_frames)
        helpers=[helper_candidates(o) for o in snap]
        symbol_ok=not helpers[0] and len(helpers[1])==1
        edges=[];storage_edges=[];methods=[]
        if symbol_ok:
            for name in (STAGE,STAGE+'.cold'):edges+=direct_root_edges(snap[1],name,helpers[1][0])
            methods=exact_storage_methods(sto[0],sto[1])
            for target in (IMPL,PROJECT):storage_edges+=external_call_edges(snap[1],target,helpers[1][0])
        ok=off_exact and all(v['pass'] for v in generic+public+allocation+graph+graph_alloc) and len(graph_alloc)==2 and frame_ok and graph_frame_ok and symbol_ok and bool(edges) and len(methods)==2 and bool(storage_edges)
        return {'status':'PASS_SIGA_ISOLATED_GENERIC_CODEGEN_ONLY' if ok else 'HOLD_SIGA_GENERIC_CODEGEN_DELTA',
                'exact_prior_off_archive_and_objects':off_exact,'generic_stage_callbacks':generic,'public_stage':public,
                'public_stage_direct_allocation_relocations':allocation,'public_stage_fixed_frame':frames,'stage_frame_pass':frame_ok,
                'generic_apply_changes':graph,'generic_apply_direct_allocation_relocations':graph_alloc,'generic_apply_fixed_frame':graph_frames,'graph_frame_pass':graph_frame_ok,
                'helper_symbols':helpers,'helper_symbol_pass':symbol_ok,'direct_helper_edges':edges,'typed_storage_methods':methods,'private_storage_edges':storage_edges,
                'performance_claim':False}
    except (ValueError,UnicodeError,struct.error,KeyError,StopIteration,OSError,TypeError,IndexError) as e:
        return {'status':'HOLD_SIGA_GENERIC_CODEGEN_UNRESOLVED','reason':str(e),'performance_claim':False}
