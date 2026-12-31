"""Source-only synthetic model of restricted N-Triples lexical/set and ordinal evidence.
No corpus files, native execution, network, benchmark or product parser."""
import re,struct,collections
from itertools import permutations
XSD=b'^^<http://www.w3.org/2001/XMLSchema#string>'
# This is deliberately a restricted N-Triples subset, not generic RDF support.
# It is valid for the previously independently audited fixed dataset format.
IRI=re.compile(rb'<[^<>"{}|^\x60\\\x00-\x20\x7f]+>')
LITERAL=re.compile(rb'"[^"\\\x00-\x1f\x7f]*"')
SCHEME=re.compile(rb'[A-Za-z][A-Za-z0-9+.-]*:')
def utf8(x):
    return x.decode('utf-8','strict')
def term(x,iri_only=False):
    utf8(x)
    if IRI.fullmatch(x) and SCHEME.match(x[1:-1]):return x
    if not iri_only:
        stem=x[:-len(XSD)] if x.endswith(XSD) else x
        if LITERAL.fullmatch(stem):return stem
    raise ValueError('term outside restricted canonical lexical subset')
def graph(raw):
    if not raw or not raw.endswith(b'\n'):raise ValueError('terminal LF required')
    utf8(raw)
    result=[]
    for line in raw[:-1].split(b'\n'):
        if len(line)>1707 or not line.endswith(b' .'):raise ValueError('strict source line')
        parts=line[:-2].split(b' ',2)
        if len(parts)!=3:raise ValueError('arity')
        result.append(tuple(term(x,i<2) for i,x in enumerate(parts)))
    return len(result),tuple(sorted(set(result)))
def natural(rows,patterns,project,cap=200000):
    # Independent triples and literal variable patterns; no product parser/plan.
    ix=[collections.defaultdict(list) for _ in range(3)]
    for row in rows:
        for i,x in enumerate(row):ix[i][x].append(row)
    cur=[{}]
    for pat in patterns:
        nxt=[]
        for b in cur:
            choices=[ix[i].get(b[x] if isinstance(x,str) else x,[]) for i,x in enumerate(pat) if isinstance(x,bytes) or x in b]
            candidates=min(choices,key=len) if choices else rows
            for row in candidates:
                a=dict(b)
                for x,y in zip(pat,row):
                    if isinstance(x,bytes):
                        if x!=y:break
                    elif x in a:
                        if a[x]!=y:break
                    else:a[x]=y
                else:
                    nxt.append(a)
                    if len(nxt)>cap:raise ValueError('bound exceeded')
        cur=nxt
    return tuple(sorted(tuple(a[x] for x in project) for a in cur))
def match(expected,observed):
    # Assign ordinal per exact lexical occurrence, not hash map identity.
    import bisect
    used=bytearray((len(expected)+7)//8);ids=[]
    for row in observed:
        row=tuple(term(x) for x in row)
        k=bisect.bisect_left(expected,row)
        while k<len(expected) and expected[k]==row and used[k//8]&(1<<(k%8)):k+=1
        if k>=len(expected) or expected[k]!=row:raise ValueError('unexpected or excess occurrence')
        used[k//8]|=1<<(k%8);ids.append(k)
    if len(ids)!=len(expected) or any(not used[k//8]&(1<<(k%8)) for k in range(len(expected))):raise ValueError('missing')
    return ids
# Distinct fixed-class frames; all ordinal lists are exact permutations, not count/hash-only.
def encode(frames):
    out=bytearray(b'TBDBORD1'+struct.pack('<H',len(frames)))
    for i,f in enumerate(frames):
        out.extend(struct.pack('<HI',i,len(f)))
        for v in f:out.extend(struct.pack('<I',v))
    return bytes(out)
def decode(raw,counts):
    if len(raw)>1<<20 or raw[:8]!=b'TBDBORD1' or len(raw)<10 or struct.unpack_from('<H',raw,8)[0]!=len(counts):raise ValueError('header')
    off=10
    for i,n in enumerate(counts):
        if len(raw)-off<6 or struct.unpack_from('<HI',raw,off)!=(i,n):raise ValueError('class shape')
        off+=6;seen=bytearray((n+7)//8)
        if len(raw)-off<n*4:raise ValueError('short frame')
        for _ in range(n):
            v=struct.unpack_from('<I',raw,off)[0];off+=4
            if v>=n or seen[v//8]&(1<<(v%8)):raise ValueError('ordinal range or duplicate')
            seen[v//8]|=1<<(v%8)
        if any(not seen[k//8]&(1<<(k%8)) for k in range(n)):raise ValueError('missing')
    if off!=len(raw):raise ValueError('trailing')
    return True
raw=b'<urn:a> <urn:p> "x" .\n<urn:a> <urn:p> "x"^^<http://www.w3.org/2001/XMLSchema#string> .\n<urn:b> <urn:p> "x" .\n<urn:a> <urn:q> <urn:b> .\n<urn:b> <urn:q> <urn:a> .\n'
physical,rows=graph(raw);assert physical==5 and len(rows)==4
qs=natural(rows,[('s',b'<urn:p>','o')],['o']);assert qs==((b'"x"',),(b'"x"',))
join=natural(rows,[('s',b'<urn:q>','t'),('t',b'<urn:p>','o')],['s','o']);assert len(join)==2
assert natural(rows,[('s',b'<urn:q>','s')],['s'])==()
assert match(qs,[(b'"x"'+XSD,),(b'"x"',)])==[0,1]
for p in permutations(rows):assert decode(encode([match(rows,p),match(qs,qs),[]]),[4,2,0])
reject=0
try:natural(rows,[('s',b'<urn:p>','o')],['o'],cap=1)
except ValueError:reject+=1
else:raise AssertionError('topology intermediate cap')
for bad in (raw[:-1],raw+b'\n',b'<urn:a> <urn:p> _:x .\n',b'<relative> <urn:p> "x" .\n',b'<urn:a> <urn:p> "x"@en .\n',b'<urn:a> <urn:p> "x"^^<urn:bad> .\n',b'<urn:a> <urn:p> "\\u0078" .\n',b'<urn:a> <urn:p> "\xff" .\n',b'<urn:a> <urn:p> "x\t" .\n',b'<urn:a> <urn:p> "x" . extra\n'):
    try:graph(bad)
    except (ValueError,UnicodeError):reject+=1
    else:raise AssertionError(bad)
for bad in (rows[:-1],rows+(rows[0],),rows[:-1]+((b'<urn:c>',b'<urn:q>',b'<urn:a>'),)):
    try:match(rows,bad)
    except ValueError:reject+=1
    else:raise AssertionError(bad)
for bad in (encode([[0,0,1,2],[0,1],[]]),encode([[0,1,2,4],[0,1],[]]),encode([[0,1,2],[0,1],[]]),encode([[0,1,2,3],[0,1],[]])+b'x',encode([[0,1,2,3],[0,1],[]])[:-1],b'BAD'):
    try:decode(bad,[4,2,0])
    except ValueError:reject+=1
    else:raise AssertionError(bad)
# Fixed previous actual metadata counts (not reading raw corpus).
counts=[91174,6990,8,6841,6990,23811,8569,592,11922,0]
wire_bytes=10+6*len(counts)+4*sum(counts)
assert wire_bytes==627658 and wire_bytes<1<<20
fixed=encode([range(n) for n in counts]);assert len(fixed)==wire_bytes and decode(fixed,counts)
print('synthetic graph 5 physical /4 canonical; 24 full order permutations; duplicate bag; 20 rejects;',wire_bytes,'ordinal wire bytes modeled from prior actual counts; no dataset/native')
assert reject==20
