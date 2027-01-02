"""Exact previously qualified B1 static raw parser functions; no entry point."""
import hashlib,json,os,re,shlex,stat,types
from pathlib import Path,PurePosixPath
base=None
WORK=None
LIBS=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
ctrl=types.SimpleNamespace(sha=sha,pin=pin,canon=canon)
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
def dep_receipt(raw,owner,obj,projected,system_read=None):
    need(type(raw) is bytes and 0<len(raw)<=base.LOG and raw.endswith(b'\n'),'exact bounded dependency bytes')
    text=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,sep,rhs=text.partition(':');need(sep==':' and shlex.split(lhs)==[str(WORK/'build'/obj)],'exact owning dependency target')
    src=WORK/'source';names=shlex.split(rhs)
    need(names and all(p.startswith('/') for p in names),'absolute dependency paths')
    repo={};system={};seen=set()
    for name in names:
        need(name.startswith((str(src)+'/', '/usr/include/', '/usr/lib/')),'exact raw dependency root')
        q=Path(os.path.normpath(name))
        if q.is_relative_to(src):
            p=q.relative_to(src).as_posix();need(p in projected and p not in repo,'unique exact projected repo dependency')
            repo[p]=projected[p];key=str(q)
        else:
            need(str(q).startswith(('/usr/include/','/usr/lib/')),'ordinary lexical system dependency')
            if system_read is None:
                actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
                key=str(actual);digest=base.sha(base.read(actual,empty=True))
            else:
                key,digest=system_read(q)
            need(key.startswith(('/usr/include/','/usr/lib/')) and key not in system and re.fullmatch('[0-9a-f]{64}',digest),'unique exact live system dependency')
            system[key]=digest
        need(key not in seen,'unique resolved dependency');seen.add(key)
    need(owner in repo,'exact mandatory source dependency')
    return {'repo':repo,'system':system,'sha256':ctrl.sha(raw)}
def log_commands(raw,commands):
    need(type(raw) is bytes and 0<len(raw)<=base.LOG and raw.endswith(b'\n'),'exact bounded complete compiler log')
    lines=raw.decode('utf-8','strict').split('\n')
    starts=tuple(p+' ' for p in (base.GXX,base.AR,base.RANLIB))
    observed=[line for line in lines if line.startswith(starts)]
    need(observed==[shlex.join(q) for q in commands] and len(observed)==25,'exact 25 recorded commands once in order')
def checked_elf(path,raw,header,dynamic):
    # Never execute generated code: fixed donor's readelf command allowlist only.
    actual,hd,dyn,needed=base.elf(path,path.parent)
    need(ctrl.canon(actual)==ctrl.canon(ctrl.pin(raw)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic and needed==LIBS,'raw ELF and exact independent fixed readelf metadata')
    return actual
def githex(x):return type(x) is str and re.fullmatch("[0-9a-f]{40}",x) is not None and x!="0"*40
def gitobj(kind,raw):return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def safe_path(p):
    need(type(p) is str and p and "\\" not in p and "\0" not in p and p.isascii() and not p.startswith("/") and all(x not in ("",".","..") for x in p.split("/")) and str(PurePosixPath(p))==p,"ordinary exact tracked path")
    return p.split("/")
def leaf_map(rows):
    need(type(rows) is list and 0<len(rows)<=1600,"exact bounded tracked leaf inventory")
    out={}
    for row in rows:
        need(type(row) is list and len(row)==3,"closed leaf tuple")
        p,mode,blob=row;safe_path(p)
        need(mode=="100644" and githex(blob) and p not in out,"unique exact ordinary mode and blob")
        out[p]=blob
    need([x[0] for x in rows]==sorted(out),"canonical ordered leaf inventory")
    return out
def tree(rows):
    leaves=leaf_map(rows);root={}
    for p,h in leaves.items():
        bits=safe_path(p);node=root
        for k in bits[:-1]:
            v=node.setdefault(k,{})
            need(type(v) is dict,"no leaf/directory alias")
            node=v
        need(bits[-1] not in node,"no duplicate tree entry");node[bits[-1]]=h
    def descend(node):
        raw=b""
        for k,v in sorted(node.items(),key=lambda z:z[0]+("/" if type(z[1]) is dict else "")):
            mode,h=("40000",descend(v)) if type(v) is dict else ("100644",v)
            raw+=mode.encode()+b" "+k.encode()+b"\0"+bytes.fromhex(h)
        return gitobj("tree",raw)
    return descend(root)
