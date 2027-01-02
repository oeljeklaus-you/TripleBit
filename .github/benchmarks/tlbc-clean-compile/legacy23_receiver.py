"""Prospective clean untimed identity receiver; never invoked by static workflow."""
import re
CAP=65536
def req(ok,why):
    if not ok:raise ValueError(why)
def n(s):
    req(re.fullmatch(r'0|[1-9][0-9]{0,19}',s) is not None,'exact integer')
    x=int(s);req(x<=2**64-1,'bounded integer');return x
def lex(length,hexbytes):
    req(re.fullmatch(r'[0-9a-f]*',hexbytes) is not None and len(hexbytes)==2*n(length),'exact lexical field')
    return bytes.fromhex(hexbytes).decode('utf-8','strict')
def accept(raw,role,roster):
    req(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'raw bounded LF')
    lines=raw[:-1].decode('ascii').split('\n')
    req(role in ('OFF','ON') and len(lines)==27 and lines[0]=='TLBC_CLEAN_V1 '+role+' 23' and lines[-1]=='DONE 23 92','exact header/footer')
    req(lines[18]=='ANALYZED 111 3 1 4' and lines[21]=='SCRATCH_ABSENT 1','actual public analyzed and cleanup transcript')
    case_lines=lines[1:18]+lines[19:21]+lines[22:26]
    req(len(case_lines)==len(roster)==23,'exact roster')
    observed=[]
    for line,c in zip(case_lines,roster):
        fields=line.split(' |');head=fields[0].split(' ')
        req(len(head)==6 and head[0]=='CASE','exact case header')
        req(tuple(map(n,head[1:5]))==(c['id'],c['mode'],c['graph_rows'],c['callback_count']),'typed case identity')
        err=head[5].split(':');req(len(err)==2 and lex(*err)==c['error'],'actual exact termination')
        rows=[]
        for f in fields[1:]:
            cells=f.split(':');width=n(cells[0]);req(len(cells)==1+2*width,'row width')
            rows.append([lex(a,b) for a,b in zip(cells[1::2],cells[2::2])])
        req(rows==c['rows'] and len(rows)==c['callback_count'],'prior actual exact lexical order/multiplicity')
        observed.append(rows)
    req(sum(map(len,observed))==92,'closed callback count')
    return observed
def pair(off,on,workload):
    req(workload['kind']=='TLBC_CLEAN_MATCHED_COMPILER_ONLY_PROSPECTIVE_UNTIMED_IDENTITY','exact pinned workload required')
    req(accept(off,'OFF',workload['cases'])==accept(on,'ON',workload['cases']),'exact clean paired lexical identity')
    # Actual qualification requires separate source/physical/provider/guard
    # receipt, clean binary, AS/FSIZE/RSS, scratch and checked cleanup.

# Exact actual prior ordered lexical roster; no modeled substitution.
import hashlib,json
WORKLOAD_BYTES=12044
WORKLOAD_SHA="8b55062445ad36692f482af6a0fd947efb5dc731edfc3c9ccf2655a659602246"
def load_workload(raw):
    req(type(raw) is bytes and len(raw)==WORKLOAD_BYTES and hashlib.sha256(raw).hexdigest()==WORKLOAD_SHA,'exact pinned prior actual workload')
    w=json.loads(raw)
    req(w['kind']=='TLBC_CLEAN_MATCHED_COMPILER_ONLY_PROSPECTIVE_UNTIMED_IDENTITY' and len(w['cases'])==23 and sum(c['callback_count'] for c in w['cases'])==92,'exact roster')
    req(all(type(c['id']) is int and c['id']==i and type(c['mode']) is int and type(c['graph_rows']) is int and type(c['callback_count']) is int and type(c['error']) is str and type(c['rows']) is list and len(c['rows'])==c['callback_count'] and all(type(row) is list and all(type(t) is str for t in row) for row in c['rows']) for i,c in enumerate(w['cases'],1)),'strict typed roster')
    return w
def expected(role,w):
    req(role in ('OFF','ON'),'exact role')
    def field(v):
        v=v.encode('utf-8');return str(len(v))+':'+v.hex()
    lines=['TLBC_CLEAN_V1 '+role+' 23']
    for c in w['cases']:
        if c['id']==18:lines.append('ANALYZED 111 3 1 4')
        if c['id']==20:lines.append('SCRATCH_ABSENT 1')
        lines.append('CASE '+' '.join(str(c[k]) for k in ('id','mode','graph_rows','callback_count'))+' '+field(c['error'])+''.join(' |'+str(len(row))+''.join(':'+field(x) for x in row) for row in c['rows']))
    return ('\n'.join(lines+['DONE 23 92'])+'\n').encode('ascii')
