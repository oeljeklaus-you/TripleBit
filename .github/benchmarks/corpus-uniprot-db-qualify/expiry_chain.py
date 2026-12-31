"""Canonical fixed-stage UTC evidence, adapted from reviewed WRI V3.
No capability operation or child execution. Each new record exclusive 0400.
"""
import argparse,pathlib,stat,os
import recovery_guard as g
import corpus_provider as provider
PRE=(
 ('expiry-host-before-fetch.json','batch'),
 ('expiry-host-before-zips.json','batch'),
 ('expiry-host-before-original-zip.json','batch'),
 ('expiry-host-before-kernel-zip.json','batch'),
 ('expiry-host-before-old36-zip.json','batch'),
 ('expiry-host-before-v5-zip.json','batch'),
 ('expiry-host-before-negative-zip.json','batch'),
 ('expiry-host-before-tiny_static-zip.json','batch'),
 ('expiry-host-before-tiny_actual-zip.json','batch'),
 ('expiry-host-before-old_real-zip.json','batch'),
 ('expiry-host-before-build-zip.json','batch'),
 ('expiry-host-before-real-actual-zip.json','batch'),
 ('expiry-host-before-db-static-zip.json','batch'),
 ('expiry-host-after-provider.json','batch'),
 ('expiry-host-before-transport.json','batch'),
 ('expiry-host-after-transport.json','batch'),
 ('expiry-host-before-container.json','batch'),
 ('expiry-before-approval.json','batch'),
 ('expiry-before-original-probe.json','batch'),
 ('expiry-after-original-probe.json','batch'),
 ('corpus-admission/expiry-before-transport-check.json','batch'),
 ('corpus-admission/expiry-after-transport-check.json','arm'),
 ('corpus-admission/expiry-before-positive.json','arm'),
)
FINAL=('expiry-final-shell.json','finish')
EXPECTED=dict((*PRE,FINAL))
def index(name):
    matches=[i for i,(n,_) in enumerate(PRE) if n==name];g.need(len(matches)==1,'unique fixed stage index');return matches[0]
def canonical(x):return g.canon(x)+b'\n'
def epoch(stage,x):
    g.need(type(x) is dict and set(x)=={'earliest','later_artifacts'} and type(x['earliest']) is dict,'strict actual expiry record')
    now=x['earliest']['observed_utc_epoch_ns']
    g.need(x==provider.evaluate_all(stage,now),'fixed expected stage and actual recomputed all-artifact UTC headroom')
    return now
def pure_chain(resolve):
    chain=[];hashes={};last=0
    for name,stage in PRE:
        b=resolve(name);x=g.unique_json(b)
        g.need(b==canonical(x),'exact canonical persisted expiry file')
        now=epoch(stage,x);g.need(now>=last,'fixed monotonic host/original/refusal/prelaunch UTC order');last=now
        chain.append(x);hashes[name]=g.sha(b)
    return {'expiry_chain':chain,'expiry_chain_sha256':g.sha(g.canon(chain)),'expiry_file_sha256':hashes}
def read_immutable(path,limit=g.MIB,digest=None,allow_empty=False):
    s=path.lstat();g.need(stat.S_ISREG(s.st_mode) and not path.is_symlink() and stat.S_IMODE(s.st_mode)==0o400,'actual readonly regular evidence file')
    if s.st_size==0 and allow_empty:
        fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            a=os.fstat(fd);b=os.read(fd,1);z=os.fstat(fd)
            fields=('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')
            g.need(b==b'' and all(getattr(s,k)==getattr(a,k)==getattr(z,k) for k in fields) and (digest is None or digest==g.sha(b'')),'exact immutable empty raw stream')
            return b''
        finally:os.close(fd)
    return g.read_regular(path,limit,digest)
def write_immutable(path,b,allow_empty=False):
    g.need(bool(b) or allow_empty,'canonical record nonempty; empty raw stream explicitly allowed')
    g.write_new(path,b);path.chmod(0o400);g.need(read_immutable(path,len(b)+1,allow_empty=allow_empty)==b,'exact exclusive readonly evidence readback')
def record(w,name):
    g.need(name in EXPECTED,'fixed qualification expiry filename')
    x=provider.all_live(EXPECTED[name]);write_immutable(w/name,canonical(x));return x
def chain(w):return pure_chain(lambda n:read_immutable(w/n))
def bind_chain(approval,computed):
    g.need(all(approval[k]==computed[k] for k in computed),'exact approval binds ordered persisted host/original/refusal/prelaunch UTC hashes')
    return epoch('arm',computed['expiry_chain'][-1])
def ordered(previous,records):
    for stage,x in records:
        now=epoch(stage,x);g.need(now>=previous,'actual nondecreasing fixed-stage UTC order');previous=now
    return previous
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--name',choices=tuple(EXPECTED),required=True);a=p.parse_args()
    w=pathlib.Path(a.workspace);g.need(w==w.resolve(strict=True) and w.is_dir() and not w.is_symlink(),'canonical fixed scratch workspace')
    record(w,a.name)
if __name__=='__main__':main()
