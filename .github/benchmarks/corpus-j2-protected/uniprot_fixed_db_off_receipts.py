"""Exact bounded ordinal receiver. Pure model only; does not launch or read data."""
import hashlib,struct
READY=b'TB_DB_CORPUS_READY_V1\n'
DIGEST=b'TB_DB_CORPUS_DIGEST_COMPLETE_V1\n'
CLOSED=b'TB_DB_CORPUS_CLOSED_V1\n'
COUNT=b'TB_DB_COUNT_V1 "91174"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
DONE=b'TB_DB_OFF_CORRECTNESS_PASS_V1 count=91174\n'
HEADER=b'TBDBORD1'
COUNTS=(91174,6990,8,6841,6990,23811,8569,592,11922,0)
RANGES=(0,22793,45587,68380,91174)
WIRE_BYTES=10+6*len(COUNTS)+4*sum(COUNTS)
STDOUT_BYTES=len(READY+DIGEST+CLOSED)+WIRE_BYTES+len(COUNT+DONE)
assert WIRE_BYTES==627658 and STDOUT_BYTES < 1<<20
def need(b,m):
    if not b:raise ValueError(m)
def verify(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and len(stdout)==STDOUT_BYTES,'exact raw output shape and original cap')
    lead=READY+DIGEST+CLOSED;tail=COUNT+DONE
    need(stdout.startswith(lead) and stdout.endswith(tail),'exact protocol and count markers')
    wire=memoryview(stdout)[len(lead):-len(tail)]
    need(len(wire)==WIRE_BYTES and wire[:8]==HEADER and struct.unpack_from('<H',wire,8)==(len(COUNTS),),'canonical binary framing')
    off=10;records=[]
    for cls,n in enumerate(COUNTS):
        need(len(wire)-off>=6 and struct.unpack_from('<HI',wire,off)==(cls,n),'exact class order/count')
        off+=6;start=off;need(4*n<=len(wire)-off,'bounded exact class span')
        seen=bytearray((n+7)//8);part=[0]*4
        for _ in range(n):
            v=struct.unpack_from('<I',wire,off)[0];off+=4
            need(v<n and not seen[v//8]&(1<<(v%8)),'range and no duplicated occurrence ordinal')
            seen[v//8]|=1<<(v%8)
            if cls==0:
                k=next(i for i in range(4) if RANGES[i]<=v<RANGES[i+1]);part[k]+=1
        need(all(seen[i//8]&(1<<(i%8)) for i in range(n)),'no missing occurrence ordinal')
        if cls==0:need(part==[RANGES[i+1]-RANGES[i] for i in range(4)],'full four fixed lexical ordinal ranges')
        records.append({'id':cls,'count':n,'ordinal_bytes':4*n,'ordinal_sha256':hashlib.sha256(wire[start:off]).hexdigest(),'partition_counts':part if cls==0 else None})
    need(off==len(wire),'no trailing or partial data')
    return {'kind':'fixed-uniprot-db-off-ordinal-correctness-v1','counts':list(COUNTS),'classes':records,'full_lexical_graph_rows':91174,'count_lexical':'"91174"^^<http://www.w3.org/2001/XMLSchema#integer>','ordinal_total':sum(COUNTS),'wire_bytes':WIRE_BYTES,'stdout_bytes':STDOUT_BYTES,'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'fixed_restricted_reference_only':True,'external_full_lexical_payload':False,'timing':False}
def model(order=False):
    out=bytearray(READY+DIGEST+CLOSED+HEADER+struct.pack('<H',len(COUNTS)))
    for cls,n in enumerate(COUNTS):
        out.extend(struct.pack('<HI',cls,n))
        for i in range(n):out.extend(struct.pack('<I',n-1-i if order else i))
    out.extend(COUNT+DONE);return bytes(out)
def selftest():
    raw=model();assert verify(raw,b'')['ordinal_total']==156897
    assert verify(model(True),b'')['counts']==list(COUNTS)
    start=len(READY+DIGEST+CLOSED)+10
    def mutate(i,b):
        return raw[:i]+b+raw[i+len(b):]
    bad=[raw.replace(DONE,b'TB_DB_CORRECTNESS_PASS_V1 count=91174\n'),raw[:-1],raw+b'\n',mutate(0,b'X'),mutate(len(READY),b'X'),mutate(len(READY+DIGEST),b'X'),
         mutate(start,struct.pack('<H',1)),mutate(start+2,struct.pack('<I',91173)),
         mutate(start+2,struct.pack('<I',2**32-1)),mutate(start+6,struct.pack('<I',91174)),
         mutate(start+10,struct.pack('<I',0)),mutate(start+6+4*22793,struct.pack('<I',22792)),
         mutate(start+6+4*91174,struct.pack('<H',0)),mutate(len(raw)-len(DONE)-len(COUNT),b'X'),
         mutate(len(raw)-len(DONE),b'X'),b'X'*(1<<20)]
    for x in bad:
        try:verify(x,b'')
        except ValueError:pass
        else:raise AssertionError('bad frame accepted')
    try:verify(raw,b'error')
    except ValueError:pass
    else:raise AssertionError('stderr accepted')
    print('synthetic complete ordinal receiver 2 passes/17 rejects; no lexical payload, no native')
if __name__=='__main__':selftest()
