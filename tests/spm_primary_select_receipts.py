"""Pure strict binary receiver model; no native workload or timing."""
import hashlib,re
MAX_NS=180_000_000_000
MAX_BYTES=49088
READY=b'B1_WORKLOAD_READY_V1\n'
SCOPE=b'SCOPE SPM-GENUINE-RESIDENT-SELECT-U64-ULEB128-V1 '
CASES=[{'bag_hash': 8006758776657721577, 'name': 'hot-00', 'off': {'actual': 4, 'groups': 0, 'hash': 8006758776657721577, 'peak': 0, 'plan': '4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 3072, 'streamed': 0}, 'on': {'actual': 6, 'groups': 1, 'hash': 8006758776657721577, 'peak': 2049, 'plan': '6,1,-,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 3072, 'streamed': 2049}, 'rows': 3072, 'samples': 256, 'triples': 6144, 'warmups': 16}, {'bag_hash': 14869164884633238699, 'name': 'reverse', 'off': {'actual': 4, 'groups': 0, 'hash': 14869164884633238699, 'peak': 0, 'plan': '4,1,0,0:1:3072;3072,3,0,1024:2049,3072:1;3073,4,0,3073:1,3073:1', 'rows': 3072, 'streamed': 0}, 'on': {'actual': 6, 'groups': 1, 'hash': 14869164884633238699, 'peak': 2049, 'plan': '6,1,-,0:1:3072;3072,3,0,1024:2049,3072:1;3073,4,0,3073:1,3073:1', 'rows': 3072, 'streamed': 2049}, 'rows': 3072, 'samples': 256, 'triples': 6145, 'warmups': 16}, {'bag_hash': 14695981039346656037, 'name': 'double-hot', 'off': {'actual': 4, 'groups': 0, 'hash': 14695981039346656037, 'peak': 0, 'plan': '4,1,0,0:1:1023;3072,3,0,1024:2049,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 0, 'streamed': 0}, 'on': {'actual': 4, 'groups': 0, 'hash': 14695981039346656037, 'peak': 0, 'plan': '4,1,0,0:1:1023;3072,3,0,1024:2049,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 0, 'streamed': 0}, 'rows': 0, 'samples': 1024, 'triples': 6144, 'warmups': 16}, {'bag_hash': 3221228897411568851, 'name': 'balanced', 'off': {'actual': 6, 'groups': 0, 'hash': 3221228897411568851, 'peak': 2, 'plan': '6,1,-,0:1:3072;3072,0,3,3072:1,3072:1;3072,0,3,3072:1,3072:1', 'rows': 3072, 'streamed': 0}, 'on': {'actual': 6, 'groups': 0, 'hash': 3221228897411568851, 'peak': 2, 'plan': '6,1,-,0:1:3072;3072,0,3,3072:1,3072:1;3072,0,3,3072:1,3072:1', 'rows': 3072, 'streamed': 0}, 'rows': 3072, 'samples': 256, 'triples': 6144, 'warmups': 16}, {'bag_hash': 1207013362952359935, 'name': 'tiny-seed', 'off': {'actual': 4, 'groups': 0, 'hash': 1207013362952359935, 'peak': 0, 'plan': '4,1,0,0:1:2056;8,1,0,8:1,8:1;3072,3,0,1024:2049,3072:1', 'rows': 2056, 'streamed': 0}, 'on': {'actual': 4, 'groups': 0, 'hash': 1207013362952359935, 'peak': 0, 'plan': '4,1,0,0:1:2056;8,1,0,8:1,8:1;3072,3,0,1024:2049,3072:1', 'rows': 2056, 'streamed': 0}, 'rows': 2056, 'samples': 256, 'triples': 3080, 'warmups': 16}, {'bag_hash': 8006758776657721577, 'name': 'no-stats', 'off': {'actual': 6, 'groups': 1, 'hash': 8006758776657721577, 'peak': 2049, 'plan': '6,1,-,-;3072,3,0,-,-;3072,3,0,-,-', 'rows': 3072, 'streamed': 2049}, 'on': {'actual': 6, 'groups': 1, 'hash': 8006758776657721577, 'peak': 2049, 'plan': '6,1,-,-;3072,3,0,-,-;3072,3,0,-,-', 'rows': 3072, 'streamed': 2049}, 'rows': 3072, 'samples': 256, 'triples': 6144, 'warmups': 16}, {'bag_hash': 8006758776657721577, 'name': 'distinct-control', 'off': {'actual': 4, 'groups': 0, 'hash': 8006758776657721577, 'peak': 0, 'plan': '4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 3072, 'streamed': 0}, 'on': {'actual': 4, 'groups': 0, 'hash': 8006758776657721577, 'peak': 0, 'plan': '4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1', 'rows': 3072, 'streamed': 0}, 'rows': 3072, 'samples': 256, 'triples': 6144, 'warmups': 16}]
def require(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical_uleb(n):
    require(type(n) is int and 0<n<MAX_NS,'positive duration bound')
    out=bytearray()
    while True:
        b=n&127;n>>=7;out.append(b|(128 if n else 0))
        if not n:return bytes(out)
def decode_exact(raw,n):
    require(0<len(raw)<=n*6,'bounded binary payload');p=0;out=[]
    for _ in range(n):
        start=p;x=0;shift=0
        while True:
            require(p<len(raw) and p-start<6,'truncated or oversized ULEB128')
            b=raw[p];p+=1;x|=(b&127)<<shift;shift+=7
            if not b&128:break
        require(0<x<MAX_NS and raw[start:p]==canonical_uleb(x),'positive canonical duration')
        out.append(x)
    require(p==len(raw),'no extra duration bytes');return out
def line(raw,p):
    n=raw.find(b'\n',p);require(n>=0 and n-p<=4096,'exact bounded ASCII header')
    s=raw[p:n+1];require(s.isascii(),'ASCII header');return s,n+1

def header(i,c):
 return f"CLASS {i} {c['name']} {c['samples']} 16 {c['rows']} {c['triples']} {c['bag_hash']} {int(c['name']!='no-stats')}\n".encode()
def parse(raw,mode,stderr=b''):
 require(mode in ('off','on') and type(raw) is bytes and 0<len(raw)<=MAX_BYTES and stderr==b'','bounded raw exact arm')
 prefix=READY+SCOPE+mode.encode()+b'\n'
 require(raw.startswith(prefix),'exact prework/scope/mode')
 p=len(prefix);classes=[];frames=0
 for i,c in enumerate(CASES):
  n=c['samples'];plan=c[mode]['plan']
  x,p=line(raw,p);require(x==header(i,c),'exact class')
  x,p=line(raw,p);require(x==f"PLAN {i} {plan}\n".encode(),'exact prior canonical plan')
  x,p=line(raw,p);m=re.fullmatch(rb'WALL ([0-6]) ([1-9][0-9]*) ([1-9][0-9]*)\n',x);require(m and int(m[1])==i,'wall frame')
  wall,claimed=int(m[2]),int(m[3]);require(0<claimed<=wall<MAX_NS,'direct wall covers API')
  ns=[]
  for off in range(0,n,256):
   x,p=line(raw,p);m=re.fullmatch(rb'TIMES ([0-6]) (0|[1-9][0-9]*) 256 ([1-9][0-9]*)\n',x)
   require(m and int(m[1])==i and int(m[2])==off,'exact frame order')
   size=int(m[3]);require(256<=size<=1536 and p+size<len(raw) and raw[p+size:p+size+1]==b'\n','exact bounded sample frame')
   ns.extend(decode_exact(raw[p:p+size],256));p+=size+1;frames+=1
  x,p=line(raw,p);require(x==f"POST {i} {plan}\n".encode(),'exact post plan')
  total=sum(ns);require(len(ns)==n and total==claimed<=wall,'exact actual durations sum')
  sn=sorted(ns);quant=lambda q:sn[(n*q+99)//100-1]
  classes.append({'label':c['name'],'samples':n,'total_api_ns':total,'class_wall_ns':wall,'p50_ns':quant(50),'p95_ns':quant(95),'p99_ns':quant(99),'api_qps':n*1e9/total,'class_wall_qps':n*1e9/wall,'sufficient':total>=100_000_000 and wall>=100_000_000,'plan_sha256':sha(plan.encode()),'bag_hash':c['bag_hash'],'rows':c['rows']})
 require(raw[p:]==b'DONE 7 2560\n' and frames==10,'exact terminal and EOF')
 return {'kind':'spm-resident-select-wire-v1','verified':True,'mode':mode,'samples':2560,'frames':frames,'classes':classes,'stdout_sha256':sha(raw)}
def wire(dt,mode):
 out=bytearray(READY+SCOPE+mode.encode()+b'\n')
 for i,c in enumerate(CASES):
  n=c['samples'];plan=c[mode]['plan'];total=n*dt
  out+=header(i,c)+f"PLAN {i} {plan}\nWALL {i} {total+1000} {total}\n".encode()
  data=canonical_uleb(dt)*256
  for off in range(0,n,256):out+=f'TIMES {i} {off} 256 {len(data)}\n'.encode()+data+b'\n'
  out+=f'POST {i} {plan}\n'.encode()
 out+=b'DONE 7 2560\n';return bytes(out)
def model():
 for mode in ('off','on'):
  for dt in (1,400000,1000000):
   raw=wire(dt,mode);got=parse(raw,mode)
   require(all(c['sufficient']==(c['samples']*dt>=100_000_000) for c in got['classes']),'constructed floor')
  raw=wire(400000,mode)
  for bad in (raw[:-1],raw+b'x',raw.replace(b'CLASS 0',b'CLASS 1',1),raw.replace(b'PLAN 0 ',b'PLAN 1 ',1),raw.replace(b'POST 0 ',b'POST 1 ',1),raw.replace(b'TIMES 0 0 ',b'TIMES 0 256 ',1),raw.replace(b'DONE 7 2560',b'DONE 7 2559')):
   try:parse(bad,mode)
   except ValueError:pass
   else:raise AssertionError('accepted invalid raw')
  try:parse(raw,'on' if mode=='off' else 'off')
  except ValueError:pass
  else:raise AssertionError('accepted wrong mode')
 for bad,n in ((b'\0',1),(b'\x81\0',1),(b'\x80'*6,1),(canonical_uleb(1)+b'\1',1)):
  try:decode_exact(bad,n)
  except ValueError:pass
  else:raise AssertionError('accepted noncanonical raw')
 require(6*2560+96*10+4096*8==MAX_BYTES,'fixed complete output bound')
 print('PURE_WIRE_MODEL_PASS 6 valid 20 invalid, no native timing')
if __name__=='__main__':model()
