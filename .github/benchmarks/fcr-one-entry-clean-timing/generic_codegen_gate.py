"""Conservative external static FCR cycle-domain generic symbol identity. No compiled product execution."""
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
        # The new ON object is not byte-pinned to historical OFF. Validate
        # every symbol, including unrelated STT_FILE/section records.
        need(self.sections[0]==(0,)*10 and self.sections[shstr][1]==3 and
             self.sections[symtab[6]][1]==3 and len(self.symbols)>=2 and
             1<symtab[7]<=len(self.symbols),'exact ordinary ELF symbol tables')
        need(self.symbols[0]==('',0,0,0,0,0),'exact null symbol')
        need(self.symbols[1]==('execution.cpp',4,0,0xfff1,0,0),'exact source file symbol')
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

BASELINE_ARCHIVE={"bytes":5379290,"sha256":"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde"}
BASELINE_EXECUTION={"bytes":313192,"sha256":"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b"}
ROOT_SELECT="_ZNK9triplebit5Store6selectERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEE"
PRIVATE=(
    "_ZN9triplebit12_GLOBAL__N_124root_fcr_cycle_candidateERKNS_6detail5GraphERKNS_5QueryE",
    "_ZN9triplebit12_GLOBAL__N_131execute_query_cycle_certificateERKNS_6detail5GraphERKNS_5QueryERKSt8functionIFbRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaISD_EEEESt10stop_token",
    "_ZN9triplebit12_GLOBAL__N_123prune_fcr_cycle_domainsERKNS_6detail5GraphERKSt6vectorISt5arrayINS1_11JoinOperandELm3EESaIS8_EEmRKS5_ImSaImEERSt13unordered_mapImSt13unordered_setIjSt4hashIjESt8equal_toIjESaIjEESJ_ImESL_ImESaISt4pairIKmSO_EEESt10stop_token",
)
def pin(b):return {"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
def generic_roster(obj):
    return sorted(s[0] for s in obj.symbols if s[1]&15==2 and
        ("13execute_query" in s[0] or s[0].startswith(("_ZNK9triplebit5Store15select_parallel","_ZN9triplebit6detail13execute_basic","_ZNK9triplebit5Store6select"))))
def identity(v):
    return {k:w for k,w in v.items() if k!="raw_sha256"}
def compare(baseline_archive,off_archive,on_archive):
    """External only after independent verified clean compiler artifact. Conservative exact-layout HOLD."""
    need(pin(baseline_archive)==BASELINE_ARCHIVE,"exact independently qualified original OFF archive")
    base=archive(baseline_archive);off=archive(off_archive);on=archive(on_archive)
    need(list(base)==list(off)==list(on),"exact common ordered core roster")
    need(pin(base["execution.cpp.o"])==BASELINE_EXECUTION,"exact original raw execution object")
    need(all(base[k]==off[k]==on[k] for k in base if k!="execution.cpp.o"),
         "exact unchanged twenty other core members")
    objs=[Object(a["execution.cpp.o"]) for a in (base,off,on)]
    ref,disable,enable=objs
    names=generic_roster(ref);need(len(names)==24 and ROOT_SELECT in names,"exact original pinned generic function roster")
    need(generic_roster(disable)==names,"exact OFF generic function roster")
    # Root SELECT itself intentionally changes in ON, including potential
    # cold partition; do not mistake its dispatch change for generic body.
    generic=[n for n in names if n!=ROOT_SELECT]
    need([n for n in generic_roster(enable) if n!=ROOT_SELECT and n!=ROOT_SELECT+".cold"]==generic,
         "exact ON generic function roster outside root dispatcher")
    checks={}
    for n in names:
        a=ref.view(n);b=disable.view(n)
        row={"size":a["size"],"off_equal":identity(a)==identity(b)}
        if n!=ROOT_SELECT:
            c=enable.view(n);row["on_equal"]=identity(a)==identity(c)
        checks[n]=row
    need(all(not any(s[0]==n for s in o.symbols) for o in (ref,disable) for n in PRIVATE),
         "no private certificate function in original or OFF")
    for n in PRIVATE:
        s=enable.matching(n);need(s[1]>>4==0 and s[2]==0,"exact ON local private function")
    edges={n:direct_root_edges(enable,ROOT_SELECT,n) for n in PRIVATE[:2]}
    need(all(len(v)==1 for v in edges.values()),"one exact root admission and certificate CALL")
    prune_edge=direct_root_edges(enable,PRIVATE[1],PRIVATE[2])
    need(len(prune_edge)==1,"one exact certificate prune CALL")
    passed=all(v["off_equal"] and v.get("on_equal",True) for v in checks.values())
    return {"status":"PASS_SELECTED_GENERIC_CODEGEN_ONLY" if passed else "HOLD_GENERIC_CODEGEN_DIFFERENCE",
            "checks":checks,"root_private_edges":edges,"prune_edge":prune_edge,
            "memory_or_performance_claim":False}
