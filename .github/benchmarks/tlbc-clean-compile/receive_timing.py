"""Exact focused TLBC V5 receiver; never executes generated code."""
import hashlib,json,struct
from pathlib import Path
import legacy23_receiver as old23
import legacy14_receiver as old14
ROSTER=old14.ROSTER
CAP=65536
def need(ok,msg):
    if not ok:raise ValueError(msg)
def fields(s):
    a=s.encode('utf-8');return str(len(a))+':'+a.hex()
def matrix_line(i,values):
    return 'MATRIX '+str(i)+' '+' '.join(map(str,values))
def case_line(c,mode):
    return 'CASE '+c['id']+' '+' '.join(map(str,c['on' if mode else 'off']))+' '+fields(c['error'])+''.join(' |'+str(len(r))+''.join(':'+fields(x) for x in r) for r in c['rows'])
def expected_trace(spec,mode):
    return ('\n'.join([matrix_line(i,r['on' if mode else 'off']) for i,r in enumerate(spec['matrix'])]+[case_line(c,mode) for c in spec['extras']])+'\n').encode('ascii')
def closed_spec():
    # Raw source bytes are separately pinned by the exact controller and workflow.
    p=Path(__file__).resolve().parent
    w=old23.load_workload((p/'WORKLOAD-DESIGN.json').read_bytes())
    s=json.loads((p/'ROUTE-EXPECTED.json').read_bytes())
    need(type(s) is dict and set(s)=={'matrix','extras'} and len(s['matrix'])==14 and len(s['extras'])==72,'exact focused roster')
    for r,e in zip(s['matrix'],ROSTER):
        need(r['id']==e['id'] and set(r)=={'id','off','on'},'exact previous matrix route identity')
    need(len({r['id'] for r in s['extras']})==72,'unique extra route identities')
    for row in s['matrix']+s['extras']:
        for k in ('off','on'):
            need(type(row[k]) is list and len(row[k])==9 and all(type(n) is int and n>=0 for n in row[k]),'bounded typed witness counters')
    return w,s
def parse(raw,mode,w,s):
    need(type(raw) is bytes and 40<len(raw)<=CAP and mode in (0,1) and type(mode) is int,'exact bounded focused raw')
    need(raw[:8]==b'TLBCF502','exact focused magic')
    role,n23,n14,nx=struct.unpack_from('<4Q',raw,8)
    need(role==mode and 0<n23<=8192 and n14==38896 and 0<nx<=8192 and 40+n23+n14+nx==len(raw),'exact closed focused lengths')
    a=raw[40:40+n23];b=raw[40+n23:40+n23+n14];c=raw[40+n23+n14:]
    old23.accept(a,'ON' if mode else 'OFF',w['cases'])
    p=old14.qualify(b,mode)
    encoded=b''.join(struct.pack('<I',v) for seq in p['sequence'] for v in seq)
    need(len(encoded)==38048 and hashlib.sha256(encoded).hexdigest()=='2c87789086f6ee4bb57565727468f9005d6ab8397fe5b706b9142a4599f062be','complete prior actual ordered lexical sequence')
    need(c==expected_trace(s,mode),'exact actual observed route counters, ordered full extra lexical rows and errors')
    return a,b,c,p
def qualify(raw,mode):
    w,s=closed_spec()
    a,b,c,p=parse(raw,mode,w,s)
    return {'mode':mode,'prior23':23,'matrix14':14,'extras':72,'prior_order_sha256':hashlib.sha256(b''.join(struct.pack('<I',v) for seq in p['sequence'] for v in seq)).hexdigest(),'sha256':hashlib.sha256(raw).hexdigest()}
def compare_qual(off,on):
    w,s=closed_spec()
    a,b,c,_=parse(off,0,w,s);x,y,z,_=parse(on,1,w,s)
    old23.pair(a,x,w)
    old14.compare_qual(b,y)
    return {'prior_cases':46,'matrix_cases':28,'extra_cases':144,'total_cases':218,'prior_callback_rows':184,'matrix_pre_core_post_rows':57072,'matrix_extra_profile_rows':16,'extra_callback_rows':110,'role_sha256':[hashlib.sha256(q).hexdigest() for q in (off,on)],'performance_claim':False}
