"""Fixed synthetic capability launcher. No generic executable, data or runtime options."""
import sys
sys.path.insert(1,'/bench-code')
import argparse,os,pathlib,stat,time,re
import recovery_guard as g
import negative_guard as h
import negative_observer as oracle
import negative_provider as provider
import corpus_probe as old_probe
import benign_probe as normal
import observe_prework_probe as old_observer
import negative_expiry as expiry
CODE=pathlib.Path('/bench-negative')
W=pathlib.Path('/bench')
BINARY=W/'corpus-benign-input/benign_input'
PROOF=W/'negative-probe-proof'
OUT=W/'negative-probe-run1'
LOCK=W/'negative-probe-exclusive.lock'
ADM=W/'negative-admission'
APPROVAL=PROOF/'approval.json'
ATTEMPT=PROOF/'attempt-once.json'
LAUNCH=PROOF/'launch-expiry.json'
FINISH=PROOF/'finish-expiry.json'
OLD_LAUNCH='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OLD_OBSERVE='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
BRANCH='refs/heads/validation/corpus-input-benign-wrong-final-grant-20261231'
JOB='corpus-input-benign-qualify'
def source_pins(digest):
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'negative_probe.py' and os.statvfs(CODE).f_flag&os.ST_RDONLY and W.resolve(strict=True)==W and not W.is_symlink(),'exact readonly source and canonical workspace')
    raw=g.read_regular(CODE/'reviewed-files.sha256',g.MIB,digest)
    lines=raw.decode('ascii').splitlines();names=[]
    for line in lines:
        m=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.-]+)',line);g.need(m is not None,'strict flat source pins')
        sha,name=m.groups();names.append(name);g.read_regular(CODE/name,g.MIB,sha)
    g.need(names==sorted(set(names)) and set(names)=={x.name for x in CODE.iterdir()}-{'reviewed-files.sha256','reviewed-paths.txt'},'exact complete reviewed source inventory')
    g.need(old_probe.source_pins(provider.V5_SOURCE_SET),'unchanged full reviewed V5 source set')
    return True
def ci_context():
    x=normal.ci_context();g.need(x['job']==JOB and os.environ.get('GITHUB_REF')==BRANCH,'exact isolated first branch and job')
    return x
def provider_proof(digest):
    return old_probe.provider_proof(digest)
def inode():
    return old_probe.inode()
def old_positive(ci,digest):
    x=old_observer.verify_observed_prework_probe(str(W),OLD_LAUNCH,OLD_OBSERVE,ci,digest)
    g.need(expiry.read_immutable(W/'prework-observer-normal-return.json',g.MIB,digest)==g.read_regular(W/'prework-probe-observed.json',g.MIB,digest),'exact persisted same-job original observed normal return')
    g.need(x['kernel_exit_stop_observed'] is True and x['returncode']==0,'actual same-job unmodified harmless G/EOF')
    return x
def prior_v5(digest):
    return provider.verify_prior(W,digest)
def envelope(x,source,prov,old,v5):
    return {'kind':'fixed-synthetic-corpus-negative-approval-v1','authorization_ref':'one-fixed-harmless-sealed-fd198-wrong-final-grant-X-v1','one_attempt':True,'scope':h.NEG_SCOPE,'explicit_root_review':True,'ci':x,'source_set_sha256':source,'provider_sha256':prov,'original_same_job_observed_sha256':old,'prior_v5_provider_sha256':v5,'binary':inode(),'argv':[str(BINARY)],'protocol':h.NEG_PROTOCOL,'limits':normal.LIMITS,'allocator':'single-arena','valid_G_written':False,'negative_handshake_qualified':False,'real_corpus_used':False,**expiry.chain(W)}
class NegativeSpec:
    prework_protocol=h.NEG_PROTOCOL
    def __init__(self,x,approval_sha):
        self.x=x;self.approval_sha=approval_sha;self.scope=h.NEG_SCOPE;self.binary=BINARY;self.binary_sha=provider.base.BIN_SHA;self.binary_size=provider.base.BIN_SIZE;self.argv=[str(BINARY)];self.allocator='single-arena'
        self.artifact_roots=(W/'corpus-benign-input',PROOF,W/'prework-benign-input',W/'prework-probe-proof',W/'prework-probe-run1',W/'negative-prior',ADM)
    def verify_runtime_approval(self):
        x=self.x;y=g.unique_json(expiry.read_immutable(APPROVAL,g.MIB,self.approval_sha))
        ci=ci_context();source_pins(x['source_set_sha256'])
        g.need(y==x==envelope(ci,x['source_set_sha256'],x['provider_sha256'],x['original_same_job_observed_sha256'],x['prior_v5_provider_sha256']),'exact reviewed external fixed negative capability envelope')
        old_positive(ci,x['original_same_job_observed_sha256']);prior_v5(x['prior_v5_provider_sha256'])
        return True
    def verify_ordinary_ci(self):
        return self.verify_runtime_approval() # fixed harmless only, never product
    def verify_provenance(self):
        self.verify_runtime_approval();provider_proof(self.x['provider_sha256'])
        g.need(inode()==self.x['binary'],'same actual pinned fixed helper inode')
        return True
    @staticmethod
    def verify_receipts(stdout,stderr):return oracle.receipts(stdout,stderr)
def verify_child_expiry(x,approval_sha,attempt_raw,launch_raw,finish_expiry):
    a=g.unique_json(attempt_raw);l=g.unique_json(launch_raw)
    g.need(attempt_raw==expiry.canonical(a) and launch_raw==expiry.canonical(l) and a=={'kind':'fixed-negative-attempt-once-v1','approval_sha256':approval_sha,'ci':x['ci'],'expiry_admission':a['expiry_admission']} and l=={'kind':'fixed-negative-launch-expiry-v1','attempt_sha256':g.sha(attempt_raw),'ci':x['ci'],'expiry_launch':l['expiry_launch']},'exact immutable consumed-once and pre-fork child expiry records')
    prior=expiry.bind_chain(x,expiry.chain(W))
    expiry.ordered(prior,[('arm',a['expiry_admission']),('arm',l['expiry_launch']),('finish',finish_expiry)])
    return a,l
def verify_terminal(x,approval_sha,returned,elapsed,finish_expiry):
    t=g.read_regular(OUT/'terminal.json',g.MIB);marker=g.read_regular(OUT/'completion.json',4096)
    capt=[normal_capture(OUT/n) for n in ('native.stdout','native.stderr','gate-status.partial')]
    d=h.validate_completion(returned,t,marker,*capt,elapsed)
    g.need(expiry.read_immutable(OUT/'negative-intent.json',g.MIB,d['negative_intent_sha256'])==expiry.canonical(d['negative_intent']),'actual persisted immutable negative intent')
    g.need(d['positive_exec']['actual_exe']==[x['binary']['dev'],x['binary']['ino']] and d['result']==oracle.receipts(*capt[:2]) and d['scope']==h.NEG_SCOPE,'exact actual approved inode and synthetic receipt')
    a=expiry.read_immutable(ATTEMPT,4096);l=expiry.read_immutable(LAUNCH,4096)
    aa,ll=verify_child_expiry(x,approval_sha,a,l,finish_expiry)
    return {'kind':'fixed-synthetic-corpus-negative-verification-v1','final_event':h.NEG_RESULT,'ci':x['ci'],'approval_sha256':approval_sha,'attempt_sha256':g.sha(a),'launch_sha256':g.sha(l),'expiry_chain_sha256':x['expiry_chain_sha256'],'expiry_child_admission':aa['expiry_admission'],'expiry_child_launch':ll['expiry_launch'],'expiry_child_finish':finish_expiry,'terminal_sha256':g.sha(t),'completion_candidate_sha256':g.sha(marker),'corpus_evidence_sha256':g.sha(g.canon(d['corpus_capability'])),'kernel_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'actual_fd198_read_close_x_eof_available':True,'actual_fixed_wrong_final_grant_refused':True,'valid_G_written':False,'negative_handshake_qualified':False,'real_corpus_used':False,'product_native_executed':False,'performance_claim':False}
def finish_record(x,approval_sha,verification_raw,finish_expiry):
    return {'kind':'fixed-negative-finish-expiry-v1','approval_sha256':approval_sha,'attempt_sha256':g.sha(expiry.read_immutable(ATTEMPT,4096)),'launch_sha256':g.sha(expiry.read_immutable(LAUNCH,4096)),'ci':x['ci'],'verification_sha256':g.sha(verification_raw),'expiry_finish':finish_expiry}

def normal_capture(path):
    import prework_probe
    return prework_probe.read_capture(path,g.OUTPUT_MAX)
def main():
    p=argparse.ArgumentParser();p.add_argument('--approval-sha256',required=True);a=p.parse_args()
    start=time.monotonic();provider.all_live('arm')
    g.need(not ATTEMPT.exists() and not LAUNCH.exists() and not FINISH.exists() and not OUT.exists() and not LOCK.exists() and {n.name for n in PROOF.iterdir()}=={'approval.json'},'fresh consumed-once scope')
    x=g.unique_json(expiry.read_immutable(APPROVAL,g.MIB,a.approval_sha256));spec=NegativeSpec(x,a.approval_sha256)
    g.need(spec.verify_provenance(),'exact same-job old G+EOF, actual prior V5 and fixed artifact before any synthetic child')
    prior=expiry.bind_chain(x,expiry.chain(W));admit=provider.all_live('arm');prior=expiry.ordered(prior,[('arm',admit)])
    attempt=expiry.canonical({'kind':'fixed-negative-attempt-once-v1','approval_sha256':a.approval_sha256,'ci':x['ci'],'expiry_admission':admit});expiry.write_immutable(ATTEMPT,attempt)
    launch=provider.all_live('arm');expiry.ordered(prior,[('arm',launch)])
    expiry.write_immutable(LAUNCH,expiry.canonical({'kind':'fixed-negative-launch-expiry-v1','attempt_sha256':g.sha(attempt),'ci':x['ci'],'expiry_launch':launch}))
    returned=h.run_negative_arm(W,OUT,spec,LOCK)
    g.need(returned.get('final_event')==h.NEG_RESULT,'actual fixed wrong grant refused or HOLD, never retry')
    fin=provider.all_live('finish')
    result=verify_terminal(x,a.approval_sha256,returned,time.monotonic()-start,fin)
    b=expiry.canonical(result);expiry.write_immutable(OUT/'probe-verification.json',b)
    expiry.write_immutable(FINISH,expiry.canonical(finish_record(x,a.approval_sha256,b,fin)))
    expiry.ordered(expiry.epoch('finish',fin),[('finish',provider.all_live('finish'))]);g.need(time.monotonic()-start<g.DEADLINE,'actual bounded negative launcher completion')
    print(b.decode(),end='',flush=True)
if __name__=='__main__':main()
