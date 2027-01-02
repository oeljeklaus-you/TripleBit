"""Prospective cross-block exact receiver models; no compiler or product execution."""
import copy,json
from receipt_oracle import expected_receipts
from receive import ORDER,parse,compare
E=expected_receipts()
def csv(x):return ','.join(map(str,x))
def matrix(x):return ';'.join(csv(r) for r in x)
def packet(role):
    lines=['RMWG_START '+role]
    for id in ORDER:
        e=E[role][id]
        lines.append('\t'.join(['RMWG_CASE',id,e.get('status','ok'),str(e['count']),e['fingerprint'],str(e['plan']),csv(e['route']),csv(e['counters']),matrix(e['roles']),matrix(e['witnesses']),csv(e['root_meta']),csv(e['root_bucket_counts']),matrix(e['root_inputs']),matrix(e['root_headers'])]))
    return ('\n'.join(lines+['RMWG_TERMINAL 77'])+'\n').encode('ascii')
def mutate(raw,id,field,value):
    lines=raw.decode('ascii').split('\n');i=ORDER.index(id)+1
    f=lines[i].split('\t');f[field]=value;lines[i]='\t'.join(f)
    return '\n'.join(lines).encode('ascii')
negative=0
def reject(role,raw):
    global negative
    try:parse(role,raw,E[role])
    except (ValueError,UnicodeError):negative+=1
    else:raise AssertionError('invalid receipt accepted')
off,on=packet('off'),packet('on')
a,b=parse('off',off,E['off']),parse('on',on,E['on'])
assert compare(a,b)
for role,raw in (('off',off),('on',on)):
    for bad in (raw+b'x',raw[:-1],raw+b'\n',b'x'*65537,raw.replace(b'RMWG_TERMINAL 77',b'RMWG_TERMINAL 76')):
        reject(role,bad)
    for sep in (b'\r',b'\r\n',b'\v',b'\f',b'\x1c',b'\x1d',b'\x1e',b'\x00',b'\x7f',b'\x80'):
        reject(role,raw.replace(b'\n',sep,1))
    for id in ORDER:
        e=E[role][id]
        for field,value in ((1,'bad'),(2,'bad'),(3,'4097'),(4,'0'),(5,'7'),(6,'0'),(7,'1'),(8,'3,0'),(9,'0,0,1,2,63')):
            reject(role,mutate(raw,id,field,value))
        # Valid-shaped route/counter contradictions, including exact decline.
        for j in (2,6,13,14,15,16):
            route=e['route'][:]
            route[j]=2 if j==13 else (1-route[j] if j in (6,15) else route[j]+1)
            reject(role,mutate(raw,id,6,csv(route)))
        for j in (0,1,6,7,15,16):
            metrics=e['counters'][:];metrics[j]+=1
            reject(role,mutate(raw,id,7,csv(metrics)))
        for j in (0,1,2,3,4):
            meta=e['root_meta'][:];meta[j]=str(int(meta[j])+1)
            reject(role,mutate(raw,id,10,csv(meta)))
        for j in range(3):
            bucket=e['root_bucket_counts'][:];bucket[j]+=1
            reject(role,mutate(raw,id,11,csv(bucket)))
        if e['root_inputs']:
            for j in (0,1,2,3,4,5,6,7):
                vals=copy.deepcopy(e['root_inputs']);vals[0][j]+=1
                reject(role,mutate(raw,id,12,matrix(vals)))
        if e['root_headers']:
            for j in (0,1,2,3,4,5,6,7):
                vals=copy.deepcopy(e['root_headers']);vals[0][j]+=1
                reject(role,mutate(raw,id,13,matrix(vals)))
        if e['roles']:
            roles=copy.deepcopy(e['roles']);roles[0][1]+=1
            reject(role,mutate(raw,id,8,matrix(roles)))
        if e['witnesses']:
            witness=copy.deepcopy(e['witnesses']);witness[0][3]+=1
            reject(role,mutate(raw,id,9,matrix(witness)))
for id in ORDER:
    if E['on'][id]['route'][15]==0 and id not in ('inject_Header','inject_Prefix','inject_FinalNext'):
        bad=copy.deepcopy(b);bad[id]['counters'][15]+=1
        try:compare(a,bad)
        except ValueError:negative+=1
        else:raise AssertionError('cross-role ordinary counter contradiction accepted')
assert len(a)==len(b)==77
print(json.dumps({'cases':154,'off_bytes':len(off),'on_bytes':len(on),'negative':negative,'pure_only':True}))
