"""Pure small capture proof, no actual data/query/timing."""
from collections import Counter
from itertools import permutations
SUFFIX='^^<http://www.w3.org/2001/XMLSchema#string>'
def norm(x):
    if x.startswith('<') and x.endswith('>'):return x
    if x.endswith(SUFFIX):x=x[:-len(SUFFIX)]
    if not x.startswith('"') or not x.endswith('"') or '\\' in x:raise ValueError('restricted term')
    return x
def verify(expected,got):
    # Reference assumes exactly three fields, byte cap accounts optional xsd:string suffix.
    cap=sum(len(x.encode())+(0 if x.startswith('<') else len(SUFFIX)) for row in expected for x in row)
    flat=bytearray();offset=[0]
    for row in got:
        if len(row)!=3 or len(offset)+3>len(expected)*3+1:raise ValueError('shape')
        for x in row:
            raw=x.encode();new=len(flat)+len(raw)
            if not raw or new>cap:raise ValueError('capacity')
            flat.extend(raw);offset.append(new)
    if len(offset)!=len(expected)*3+1:raise ValueError('missing')
    vals=[]
    for i in range(0,len(offset)-1,3):
        vals.append(tuple(norm(bytes(flat[offset[j]:offset[j+1]]).decode()) for j in range(i,i+3)))
    if Counter(vals)!=Counter(expected):raise ValueError('not exact bag')
expected=[('<urn:a>','"é"','<urn:b>'),('<urn:a>','"é"','<urn:b>'),('<urn:c>','"long"','<urn:d>')]
n=0
for v in permutations(expected):
    for suff in ('',SUFFIX):
        verify(expected,[(a,b+suff,c) for a,b,c in v]);n+=1
bad=[expected[:-1],expected+[expected[0]],expected[:2]+[expected[0]],[(a,'""',c) for a,b,c in expected],[(a,'""'+SUFFIX,c) for a,b,c in expected],[(a,'x',c) for a,b,c in expected],[(a,b,c,'<urn:x>') for a,b,c in expected],[(a,b,'') for a,b,c in expected],[(a,'"'+('a'*1024)+'"',c) for a,b,c in expected]]
for v in bad:
    try:verify(expected,v)
    except ValueError:pass
    else:raise AssertionError('invalid accepted')
print('pure owned capture and exact duplicate bag',n,'passes',len(bad),'rejects; no actual data/native')
