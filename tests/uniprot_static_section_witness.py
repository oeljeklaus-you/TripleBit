"""Read-only exact ELF64 relocatable section oracle model. No compiler/native/timing."""
import hashlib,struct,pathlib,json
SHT_NOBITS=8;SHT_RELA=4;SHT_SYMTAB=2;SHT_STRTAB=3;SHF_EXECINSTR=4
MAX_OBJECT=2_000_000
MAX_SECTIONS=4096
def sha(x):return hashlib.sha256(x).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
def segment(raw,o,n):
    need(type(o) is int and type(n) is int and 0<=o<=len(raw) and 0<=n<=len(raw)-o,'bounded span')
    return raw[o:o+n]
def verify(raw):
    need(type(raw) is bytes and 64<=len(raw)<=MAX_OBJECT,'bounded relocatable object')
    need(raw[:7]==b'\x7fELF\x02\x01\x01','ELF64 LE current')
    etype,mach,ver,entry,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,shstr=struct.unpack_from('<HHIQQQIHHHHHH',raw,16)
    need((etype,mach,ver,entry,phoff,phnum,ehsize,shsize)==(1,62,1,0,0,0,64,64),'ordinary x86-64 ET_REL no native invocation')
    need(1<shnum<=MAX_SECTIONS and 0<shstr<shnum,'no extended or overflowing section inventory')
    segment(raw,shoff,64*shnum)
    sections=[struct.unpack_from('<IIQQQQIIQQ',raw,shoff+64*i) for i in range(shnum)]
    need(sections[0]==(0,)*10,'canonical null section')
    _,typ,fl,addr,o,n,link,info,align,entsize=sections[shstr]
    need(typ==SHT_STRTAB and n>0,'actual section names string table')
    strings=segment(raw,o,n);need(strings[:1]==b'\0' and strings[-1:]==b'\0','bounded string table')
    def name_at(st,i):
        need(0<=i<len(st),'bounded name offset');z=st.find(b'\0',i);need(z>=i and z-i<=4096,'bounded name');return st[i:z].decode('ascii','strict')
    names=[name_at(strings,x[0]) for x in sections]
    out=[];execids=set();relocs=[]
    spans=[]
    for i,s in enumerate(sections):
        _,kind,flags,addr,off,size,link,info,align,ent=s
        need(align==0 or align&(align-1)==0,'power of two section alignment')
        need(0<=link<shnum and not flags&0x800,'bounded section link; no compressed section silently decoded')
        if kind==SHT_NOBITS:
            need(off<=len(raw),'bounded NOBITS offset');digest=None
        else:
            data=segment(raw,off,size);digest=sha(data)
            if size:spans.append((off,off+size,i))
        if flags&SHF_EXECINSTR:
            need(kind!=SHT_NOBITS,'executable section has actual bytes');execids.add(i)
        out.append({'index':i,'name':names[i],'type':kind,'flags':flags,'bytes':size,'sha256':digest,'link':link,'info':info,'alignment':align,'entry_size':ent})
    need(execids and any(out[i]['bytes']>0 for i in execids),'actual nonempty exec bytes')
    # Check all actual file-backed section spans do not overlap each other, ELF header or section header table.
    spans.sort()
    for a,z,i in spans:need(a>=64 and (z<=shoff or a>=shoff+64*shnum),'section not overlapping ELF headers')
    for x,y in zip(spans,spans[1:]):need(x[1]<=y[0],'no overlapping raw section bytes')
    # All symbols independently bound to exact names/section ordinals; reserved ELF shndx allowed except unsupported XINDEX.
    for i,s in enumerate(sections):
        _,kind,flags,addr,off,size,link,info,align,ent=s
        if kind!=SHT_SYMTAB:continue
        need(ent==24 and size%24==0 and 0<link<shnum and sections[link][1]==SHT_STRTAB,'exact symbol table inventory')
        st=sections[link];names_data=segment(raw,st[4],st[5]);need(names_data[:1]==b'\0' and names_data[-1:]==b'\0','bounded symtab names')
        need(info<=size//24,'bounded local-symbol boundary')
        data=segment(raw,off,size)
        for a in range(0,size,24):
            name,bind,other,ndx,value,size_=struct.unpack_from('<IBBHQQ',data,a)
            need(0<=name<len(names_data) and names_data.find(b'\0',name)>=name and (ndx<shnum or ndx in (0xfff1,0xfff2)),'exact symbol name and supported section ordinal')
    for i,s in enumerate(sections):
        _,kind,flags,addr,off,size,link,info,align,ent=s
        if kind!=SHT_RELA:continue
        need(ent==24 and size%24==0 and 0<info<shnum,'exact bounded relocation section')
        sym=sections[link];need(sym[1]==SHT_SYMTAB and sym[9]==24 and sym[5]%24==0,'relocation references actual symtab')
        symbols=sym[5]//24;target=sections[info]
        data=segment(raw,off,size)
        for a in range(0,size,24):
            r_off,r_info,add=struct.unpack_from('<QQq',data,a)
            need(r_off<target[5] and r_info>>32<symbols,'actual bounded relocation target and symbol ordinal')
        relocs.append({'index':i,'target':info,'target_exec':info in execids,'entries':size//24,'sha256':sha(data)})
    return {'object_bytes':len(raw),'object_sha256':sha(raw),'sections':out,'exec_sections':sorted(execids),'relocations':relocs}
