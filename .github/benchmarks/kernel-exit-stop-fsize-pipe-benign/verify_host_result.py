"""Host-side pure raw independent replay after the exact container returns.
Never executes benign or product program; rechecks actual existing custody receipts."""
import os,pathlib,json,stat,sys
import provider as p
import live_expiry as expiry
import qualification as q
import recovery_guard as g
import fsize_receipt as fsize
def need(ok,msg):p.need(ok,msg)
def read(path,cap=1048576):return p.read(path,cap)
def obj(path,cap=1048576):
    raw=read(path,cap);v=p.strict(raw);need(raw==p.canon(v)+b'\n','canonical fixed raw record '+path.name);return raw,v
def verify_chain(records):
    expected=['batch','batch','batch','batch','arm','finish','finish']
    need(type(records) is list and len(records)==7,'exact host/container expiry chain')
    previous=None
    for stage,r in zip(expected,records):
        t=r['observed_utc_epoch_ns'];need(p.canon(r)==p.canon(expiry.evaluate(stage,t)) and (previous is None or t>=previous),'same pinned artifact and ordered actual UTC')
        previous=t
    return True
def main():
    need(sys.argv==[sys.argv[0],'--verify'],'exact static only host replay')
    pins=os.environ.get('FSIZE_SOURCE_PINS_SHA');source=p.source_scope(pins)
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);w=temp/'fsize-bounded';meta=temp/'fsize-provider'
    proof=w/'fsize-probe-proof';out=w/'fsize-probe-run1';input=w/'fsize-benign-input'
    need(proof.resolve(strict=True)==proof and out.resolve(strict=True)==out and input.resolve(strict=True)==input and {x.name for x in proof.iterdir()}=={'approval.json','attempt-once.json'} and {x.name for x in out.iterdir()}=={'terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial'} and {x.name for x in input.iterdir()}==set(p.MEMBERS)|{'artifact.zip','provider.json','ci.json'},'exact actual single successful receipt directories')
    provider_raw,provider_obj=obj(input/'provider.json');need(provider_raw==p.canon(p.expected_provider())+b'\n' and read(meta/'verification.json')==provider_raw,'same exact authenticated actual new provider projection')
    ci_raw,ci=obj(input/'ci.json');need(ci_raw==p.canon(source)+b'\n','same actual current first-created source context')
    raw_zip=read(input/'artifact.zip',32768);files=p.artifact(raw_zip)
    for n,b in files.items():need(read(input/n)==b,'same extracted actual new artifact bytes')
    a_raw,a=obj(proof/'approval.json')
    b=a.get('binary');need(type(b) is dict and set(b)=={'path','sha256','size','dev','ino','elf_interp'} and b['path']=='/bench/fsize-benign-input/benign_prework' and b['sha256']==p.MEMBERS['benign_prework']['sha256'] and b['size']==p.MEMBERS['benign_prework']['bytes'] and type(b['dev']) is type(b['ino']) is int and b['dev']>=0 and b['ino']>0 and b['elf_interp']=='/lib64/ld-linux-x86-64.so.2','exact approved new fixed binary, actual container inode to bind terminal')
    code=pathlib.Path(__file__).resolve(strict=True).parent;src=p.source_pins(code,pins,False)
    expected={'kind':'fsize-pipe-benign-root-approval-v1','one_attempt':True,'authorization_ref':q.AUTH,'scope':fsize.SCOPE,'explicit_first_ref_review':True,'ci':ci,'provider_sha256':p.sha(provider_raw),'ci_sha256':p.sha(ci_raw),'source_pins_sha256':pins,'guard_sha256':src['trace_prework_guard.py']['sha256'],'base_guard_sha256':src['recovery_guard.py']['sha256'],'launcher_sha256':src['qualification.py']['sha256'],'receipt_sha256':src['fsize_receipt.py']['sha256'],'build_proof_sha256':p.MEMBERS['build-proof.json']['sha256'],'binary':b,'build_artifact':p.expected_provider(),'argv':[b['path']],'allocator':q.ALLOC,'limits':q.LIMITS,'protocol':q.h.PREWORK_PROTOCOL,'ordinary_ci_exemption':'new-standalone-harmless-build-only-not-product','performance_claim':False}
    need(a_raw==p.canon(expected)+b'\n','exact independent approval schema/identity')
    attempt_raw,attempt=obj(proof/'attempt-once.json',4096)
    need(attempt_raw==p.canon({'kind':'fsize-pipe-benign-attempt-once-v1','approval_sha256':p.sha(a_raw),'provider_sha256':a['provider_sha256'],'source_pins_sha256':pins,'ci_sha256':a['ci_sha256'],'expiry_before':expiry.evaluate('arm',attempt['expiry_before']['observed_utc_epoch_ns'])})+b'\n','exact one actual consumed attempt')
    launcher_raw,launcher=obj(w/'fsize-launcher-normal-return.json');observed_raw,observed=obj(w/'fsize-observed.json')
    need(read(w/'fsize-observer-normal-return.json')==observed_raw,'actual outer normal stdout exactly observed proof')
    terminal=read(out/'terminal.json');marker=read(out/'completion.json',4096)
    caps=[q.read_capture(out/n,g.OUTPUT_MAX) for n in ('native.stdout','native.stderr','gate-status.partial')]
    result=q.replay(launcher,terminal,marker,*caps,a,observed['launcher_elapsed_s'])
    result.update({'approval_sha256':p.sha(a_raw),'attempt_sha256':p.sha(attempt_raw),'launcher_stdout_sha256':p.sha(launcher_raw),'launcher_elapsed_s':observed['launcher_elapsed_s'],'expiry_after':expiry.evaluate('finish',observed['expiry_after']['observed_utc_epoch_ns'])})
    need(observed_raw==p.canon(result)+b'\n','exact independently reconstructed actual observation')
    host=[p.strict(read(meta/n)) for n in ('host-before-fetch.json','host-before-zip.json','host-after-provider.json','host-before-container.json')]
    last=p.strict(read(meta/'host-final.json'))
    need(verify_chain([*host,attempt['expiry_before'],observed['expiry_after'],last]),'exact complete UTC lifetime proof')
    print((p.canon({'kind':'fsize-pipe-benign-host-independent-replay-v1','verified':True,'observed_sha256':p.sha(observed_raw),'launcher_sha256':p.sha(launcher_raw),'stdout_sha256':p.sha(caps[0]),'stdout_bytes':len(caps[0]),'provider_sha256':p.sha(provider_raw),'source_pins_sha256':pins,'utc_chain':[*host,attempt['expiry_before'],observed['expiry_after'],last],'performance_claim':False,'product_native_executed':False})+b'\n').decode(),end='',flush=True)
if __name__=='__main__':main()
