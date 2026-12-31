"""Inert source-only typed oracle. No file/network/engine entry point."""
import collections
import datetime
import fcntl
import gzip
import io
import hashlib
import http.client
import json
import os
import re
import resource
import signal
import ssl
import stat
import sys
import time
import urllib.parse
import zlib

REPO_ID=636267741
RELEASE_ID=172628019
ASSET_ID=189165660
HOST="github.com"
SOURCE="/RiverBench/dataset-digital-agenda-indicators/releases/download/v1.0.3/flat_10K.nt.gz"
CDN="release-assets.githubusercontent.com"
CDN_PATH=re.compile(r"/github-production-release-asset/636267741/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
SIZE=435531
MD5="888d8e17eb951d7153479dd03224279c"
SHA1="62a677f3c18cee1b54ad9add4ddf46512552fca1"
RAW_CAP=32*1024*1024
OUTPUT_CAP=1024*1024
AS_SOFT=256*1024*1024
AS_HARD=1024*1024*1024
AGG_RSS=1024*1024*1024
SCRATCH=1280*1024*1024
LINE_CAP=65536
CHUNK=65536
STATEMENTS=82424
LITERAL_COUNTS=(12473,69951,2975,9498)
BRANCH="refs/heads/validation/riverbench-digital-agenda-10k-byte-qualification-v4-20261231"
JOB="riverbench-byte-qualification"
XSDSTRING="http://www.w3.org/2001/XMLSchema#string"
SCHEME=re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
IRI_BAD=set('<>"{}|^' + chr(96) + '\\')
SIMPLE_ESC={"t":"\t","b":"\b","n":"\n","r":"\r","f":"\f",'"':'"',"'":"'","\\":"\\"}
CONTROL_SIGNALS={signal.SIGALRM,signal.SIGTERM}
FILENAME=re.compile(r'(?i:attachment;[ \t]*filename=)(?:flat_10K\.nt\.gz|"flat_10K\.nt\.gz")')
QKEYS={"sp","sv","sr","spr","se","rscd","rsct","skoid","sktid","skt","ske","sks","skv","sig","jwt","response-content-disposition","response-content-type"}

class Hold(Exception): pass
def need(cond,code):
    if not cond: raise Hold(code)
def canon(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
def scalar(n):
    need(0<=n<=0x10ffff and not 0xd800<=n<=0xdfff,"UNICODE_SCALAR")
    return chr(n)

def iri_ok(s):
    need(bool(SCHEME.match(s)) and SCHEME.match(s).end()<len(s) and re.search(r'%(?![0-9a-fA-F]{2})',s) is None and not any(ord(c)<=32 or c in IRI_BAD or ord(c)==127 or 0xd800<=ord(c)<=0xdfff for c in s),"IRI_VALUE")
    return s

def scan_token(s,i,iri):
    delim=">" if iri else '"'
    need(i<len(s) and s[i]==("<" if iri else '"'),"TOKEN_START")
    i+=1
    out=[]
    while i<len(s):
        c=s[i]
        i+=1
        if c==delim:
            return ("".join(out),i)
        if c=="\\":
            need(i<len(s),"ESCAPE_TRUNCATED")
            k=s[i]
            i+=1
            if k in ("u","U"):
                w=4 if k=="u" else 8
                v=s[i:i+w]
                need(len(v)==w and re.fullmatch(r"[0-9a-fA-F]+",v),"ESCAPE_HEX")
                out.append(scalar(int(v,16)))
                i+=w
            else:
                need(not iri and k in SIMPLE_ESC,"ESCAPE_KIND")
                out.append(SIMPLE_ESC[k])
        else:
            need(not (ord(c)<=32 or c in IRI_BAD or ord(c)==127) if iri else c not in "\r\n" and ord(c)>=32,"UNESCAPED_TOKEN_CHAR")
            out.append(c)
    raise Hold("TOKEN_UNTERMINATED")

def scan_line(s):
    i=0
    def ws(required):
        nonlocal i
        start=i
        while i<len(s) and s[i] in " \t":
            i+=1
        need(not required or i>start,"TOKEN_SEPARATOR")
    def ir():
        nonlocal i
        a,i=scan_token(s,i,True)
        return iri_ok(a)
    ws(False)
    if i==len(s) or s[i]=="#":
        return None
    subj=ir()
    ws(True)
    pred=ir()
    ws(True)
    need(i<len(s),"OBJECT_MISSING")
    if s[i]=="<":
        obj=("I",ir(),"")
    else:
        v,i=scan_token(s,i,False)
        datatype=XSDSTRING
        if s[i:i+2]=="^^":
            i+=2
            datatype=ir()
        obj=("L",v,datatype)
    ws(False)
    need(i<len(s) and s[i]==".","TRIPLE_DOT")
    i+=1
    ws(False)
    need(i==len(s) or s[i]=="#","TRIPLE_TRAILING")
    return (subj,pred,*obj)

# Independent regex lexer and replacement-based decoder; no scanner token logic.
UCHAR=r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})"
IRE=r"<(?:[^\x00-\x20\x7f<>\"{}|^\x60\\]|"+UCHAR+r")*>"
LIT=r'"(?:[^\x00-\x1f"\\]|'+UCHAR+r"|\\[tbnrf\"'\\])*"+'"'
REG=re.compile(r"^[ \t]*(?P<s>"+IRE+r")[ \t]+(?P<p>"+IRE+r")[ \t]+(?:(?P<oi>"+IRE+r")|(?P<ol>"+LIT+r")(?:(?:\^\^)(?P<dt>"+IRE+r"))?)[ \t]*\.[ \t]*(?:#.*)?$")
ESC=re.compile(r"\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[tbnrf\"'\\])")
def re_unescape(s):
    trans=dict(zip("tbnrf\"'\\",("\t","\b","\n","\r","\f",'"',"'","\\")))
    def sub(m):
        v=m.group(1)
        if len(v)>1:
            n=int(v[1:],16)
            need(n<=0x10ffff and not 0xd800<=n<=0xdfff,"REGEX_SCALAR")
            return chr(n)
        return trans[v]
    return ESC.sub(sub,s)

def regex_line(s):
    if not s.strip(" \t") or s.lstrip(" \t").startswith("#"):
        return None
    m=REG.fullmatch(s)
    need(m is not None,"REGEX_GRAMMAR")
    def ri(x):
        v=re_unescape(x[1:-1])
        need(re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:.+",v) and re.search(r'%(?![0-9a-fA-F]{2})',v) is None and not re.search(r"[\x00-\x20\x7f<>\"{}|^\x60\\\ud800-\udfff]",v),"REGEX_IRI")
        return v
    a,b=ri(m["s"]),ri(m["p"])
    if m["oi"] is not None:
        return (a,b,"I",ri(m["oi"]),"")
    return (a,b,"L",re_unescape(m["ol"][1:-1]),ri(m["dt"]) if m["dt"] is not None else XSDSTRING)


# Input must already be independently sealed and authorized, provided as bytes by a reviewed controller.
RAW_BYTES=20343535
RAW_SHA="c59cdd427a869ad4708ed069214b75d6285ad39db976994626a1fab1f154aad7"
GRAPH_SHA="b118486b0e7ead0132b70a2359787c435af6f51b8d80b9ab47dcf2845a8ad177"
ORDER_SHA="5a62421d22142e6c6c23d029cffc6adf96740f05c000ec26e52fcf678ba2d7b9"
COMPRESSED_SHA="bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f"
N=82424
TYPE="http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
OBS="http://purl.org/linked-data/cube#Observation"
DS="http://purl.org/linked-data/cube#dataSet"
DATASET="http://semantic.digital-agenda-data.eu/dataset/digital-agenda-scoreboard-key-indicators"
AREA="http://semantic.digital-agenda-data.eu/def/property/ref-area"
TIME="http://semantic.digital-agenda-data.eu/def/property/time-period"
NOTE="http://semantic.digital-agenda-data.eu/def/property/note"
ANCHOR="http://semantic.digital-agenda-data.eu/data/digital-agenda-scoreboard-key-indicators/2011/at/bb_fttpcov//2011"
def I(v): return ("I",v,"")
def ir(v): return "<"+v+">"
QUERIES=(
    ("s","p","o","SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"),
    ("s","SELECT ?s WHERE { ?s "+ir(TYPE)+" "+ir(OBS)+" . }"),
    ("s","area","time","SELECT ?s ?area ?time WHERE { ?s "+ir(TYPE)+" "+ir(OBS)+" . ?s "+ir(DS)+" "+ir(DATASET)+" . ?s "+ir(AREA)+" ?area . ?s "+ir(TIME)+" ?time . }"),
    ("p","v","SELECT ?p ?v WHERE { "+ir(ANCHOR)+" ?p ?v . }"),
    ("t","area","SELECT ?t ?area WHERE { "+ir(ANCHOR)+" "+ir(AREA)+" ?area . ?t "+ir(AREA)+" ?area . }"),
    ("s","v","SELECT ?s ?v WHERE { ?s "+ir(NOTE)+" ?v . }"),
)
# A pure fixture can exercise bag calculus without pretending to be actual input.
def derive(graph,cap=OUTPUT_CAP-4096):
    need(type(cap) is int and 10<=cap<=OUTPUT_CAP-4096,"WIRE_CAP")
    remaining=cap-8-2-6*38
    bysubject=collections.defaultdict(lambda:collections.defaultdict(list))
    areas=collections.defaultdict(list)
    bags=[[] for _ in QUERIES]
    def add(i,row):
        nonlocal remaining
        need(remaining>=4,"WIRE_CAP")
        remaining-=4
        bags[i].append(row)
    for s,p,k,v,d in graph:
        t=(k,v,d)
        bysubject[s][p].append(t)
        add(0,(I(s),I(p),t))
        if p==TYPE and t==I(OBS): add(1,(I(s),))
        if s==ANCHOR: add(3,(I(p),t))
        if p==AREA: areas[t].append(s)
        if p==NOTE: add(5,(I(s),t))
    for s,props in bysubject.items():
        if I(OBS) in props.get(TYPE,()) and I(DATASET) in props.get(DS,()):
            for area in props.get(AREA,()):
                for when in props.get(TIME,()): add(2,(I(s),area,when))
    for area in bysubject.get(ANCHOR,{}).get(AREA,()):
        for s in areas[area]: add(4,(I(s),area))
    for b in bags: b.sort()
    return bags
def bag_digest(bag):
    h=hashlib.sha256()
    for row in bag: h.update(canon(row))
    return h.hexdigest()
def qualify_raw(raw):
    need(type(raw) is bytes and len(raw)==RAW_BYTES and hashlib.sha256(raw).hexdigest()==RAW_SHA and raw.endswith(b"\n"),"RAW_PIN")
    graph=set();ordered=hashlib.sha256();counts=collections.Counter()
    # bytes.split on only LF, no splitlines CR/Unicode reinterpretation.
    lines=raw.split(b"\n");need(len(lines)==N+1 and lines[-1]==b"","LINE_COUNT")
    for b in lines[:-1]:
        need(0<len(b)<=311 and b"\r" not in b and b"\0" not in b,"LINE_BOUND")
        s=b.decode("utf-8","strict")
        a=scan_line(s);v=regex_line(s)
        need(a is not None and a==v and a not in graph,"LEXICAL_OR_DUPLICATE")
        graph.add(a);ordered.update(canon(a))
        counts[a[4] if a[2]=="L" else "IRI"]+=1
    graph=sorted(graph);h=hashlib.sha256()
    for a in graph: h.update(canon(a))
    need(len(graph)==N and ordered.hexdigest()==ORDER_SHA and h.hexdigest()==GRAPH_SHA,"GRAPH_PIN")
    need(len({a[0] for a in graph})==10000 and len({a[1] for a in graph})==10 and len({a[2:] for a in graph})==8749,"DISTINCT_COUNT")
    expected={"IRI":69951,**{"http://www.w3.org/2001/XMLSchema#"+k:v for k,v in {"byte":146,"decimal":8492,"double":21,"float":13,"int":824,"short":2,"string":2975}.items()}}
    need(counts==expected,"TYPE_COUNTS")
    bags=derive(graph)
    need(len(bags[0])==N and all(bags[i] for i in (1,2,3,4)),"PROSPECTIVE_TARGET_ABSENT")
    return {"kind":"riverbench-typed-reference-v1","raw_sha256":RAW_SHA,"canonical_graph_sha256":GRAPH_SHA,"classes":[{"id":i,"query":q[-1],"projection":list(q[:-1]),"count":len(b),"bag_sha256":bag_digest(b)} for i,(q,b) in enumerate(zip(QUERIES,bags))],"ordinal_wire_bytes":10+6*38+4*sum(map(len,bags))}
# No standalone main, transport invocation, file write or native execution.

def _verify_wire(raw,reference):
    # Only complete provider-observed bytes, after existing guard strips original
    # R/D/C/G control frames via exact receiver; never search for a magic substring.
    need(type(raw) is bytes and type(reference) is dict and reference.get("kind")=="riverbench-typed-reference-v1","RECEIVER_TYPE")
    need(reference.get("raw_sha256")==RAW_SHA and reference.get("canonical_graph_sha256")==GRAPH_SHA,"RECEIVER_IDENTITY")
    countframe=b'TB_RIVERBENCH_COUNT_V1 "82424"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
    done=b"TB_RIVERBENCH_TYPED_CORRECTNESS_PASS_V1 count=82424\n"
    expected=reference.get("classes")
    need(type(expected) is list and len(expected)==6 and len(raw)<=OUTPUT_CAP-4096+len(countframe)+len(done),"RECEIVER_CAP")
    need(raw[:10]==b"TBRVORD1\x06\x00","RECEIVER_MAGIC")
    pos=10
    for i,(q,v) in enumerate(zip(QUERIES,expected)):
        need(type(v) is dict and set(v)=={"id","query","projection","count","bag_sha256"} and v["id"]==i and v["query"]==q[-1] and v["projection"]==list(q[:-1]),"RECEIVER_CLASS")
        n=v["count"]
        need(type(n) is int and 0<=n<=(OUTPUT_CAP-4096)//4 and type(v["bag_sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}",v["bag_sha256"]),"RECEIVER_REFERENCE")
        need(pos+38+4*n<=len(raw),"RECEIVER_TRUNCATED")
        need(int.from_bytes(raw[pos:pos+2],"little")==i and int.from_bytes(raw[pos+2:pos+6],"little")==n and raw[pos+6:pos+38].hex()==v["bag_sha256"],"RECEIVER_CLASS_FRAME")
        pos+=38;seen=bytearray((n+7)//8)
        for _ in range(n):
            ordinal=int.from_bytes(raw[pos:pos+4],"little");pos+=4
            need(ordinal<n and not seen[ordinal//8]&(1<<(ordinal%8)),"RECEIVER_ORDINAL")
            seen[ordinal//8]|=1<<(ordinal%8)
        # Exactly n distinct in-range ordinals equals full permutation.
    need(type(reference.get("ordinal_wire_bytes")) is int and pos==reference["ordinal_wire_bytes"] and pos<=OUTPUT_CAP-4096,"RECEIVER_WIRE_LENGTH")
    need(raw[pos:]==countframe+done,"RECEIVER_EOF")
    return True

def verify_wire(raw,reference):
    # Actual gate is deliberately stricter than the pure synthetic frame model.
    need(type(reference) is dict and set(reference)=={"kind","raw_sha256","canonical_graph_sha256","classes","ordinal_wire_bytes"},"ACTUAL_REFERENCE_FIELDS")
    cases=reference.get("classes")
    need(type(cases) is list and len(cases)==6 and all(type(v) is dict for v in cases),"ACTUAL_REFERENCE_CLASSES")
    need(cases[0].get("count")==N and all(type(cases[i].get("count")) is int and cases[i]["count"]>0 for i in (1,2,3,4)),"ACTUAL_REFERENCE_COUNTS")
    return _verify_wire(raw,reference)
