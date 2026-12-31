"""Fixed synthetic capability launcher. No generic executable, data or runtime options."""
import argparse,os,pathlib,stat,time,re
import recovery_guard as g
import river_corpus_guard as h
import river_corpus_observer as oracle
import corpus_provider as provider
import benign_probe as normal
import river_reference_binding as transport
import expiry_chain as expiry
import arm_authority as arm
import river_timed_static_identity as static_identity
import historical_external_review as external
CODE=pathlib.Path('/bench-db')
W=pathlib.Path('/bench')
BINARY=W/'fixed-db-input/riverbench-typed-read'
PROOF=W/'corpus-probe-proof'
OUT=W/'corpus-probe-run1'
LOCK=W/'corpus-probe-exclusive.lock'
ADM=W/'corpus-admission'
APPROVAL=PROOF/'approval.json'
ATTEMPT=PROOF/'attempt-once.json'
LAUNCH=PROOF/'launch-expiry.json'
FINISH=PROOF/'finish-expiry.json'
OLD_LAUNCH='7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20'
OLD_OBSERVE='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
BRANCH='refs/heads/validation/corpus-riverbench-typed-historical-timed-protected-20270101'
JOB='corpus-riverbench-protected-correctness'
def source_pins(digest):
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'river_corpus_probe.py' and os.statvfs(CODE).f_flag&os.ST_RDONLY and W.resolve(strict=True)==W and not W.is_symlink(),'exact readonly source and canonical workspace')
    raw=g.read_regular(CODE/'reviewed-files.sha256',g.MIB,digest)
    lines=raw.decode('ascii').splitlines();names=[]
    for line in lines:
        m=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.-]+)',line);g.need(m is not None,'strict flat source pins')
        sha,name=m.groups();names.append(name);g.read_regular(CODE/name,g.MIB,sha)
    g.need(names==sorted(set(names)) and set(names)=={x.name for x in CODE.iterdir()}-{'reviewed-files.sha256','reviewed-paths.txt'},'exact complete reviewed source inventory')
    return True
def ci_context():
    x=normal.ci_context();g.need(x['job']==JOB and os.environ.get('GITHUB_REF')==BRANCH,'exact isolated first branch and job')
    return x
def provider_proof(digest):
    external.require_authenticated_review()
    raw=expiry.read_immutable(W/'corpus-provider.json',g.MIB,digest);x=provider.verify_compact_proof(raw)
    source=g.sha(g.read_regular(CODE/'reviewed-files.sha256',g.MIB))
    tr=expiry.read_immutable(W/'real-transport'/'transport-receipt.json',g.MIB)
    c=arm.read(W,ci_context(),source,digest,g.sha(tr))
    provider.verify_arm_provider(W/'provider-raw',raw,c['role'],BINARY)
    g.need({n.name for n in (W/'fixed-db-input').iterdir()}=={'riverbench-typed-read'},'one exact fixed external-role product ELF only')
    # Renewed same-arm harmless input uses exactly new artifact raw, not expired historical original.
    z=g.read_regular(W/'prework-benign-input/artifact.zip',g.MIB)
    g.need(g.sha(z)=='5ae3e003d24c7019a8fc982a2fb4326c9133125eeceb9c5983732a4673519087' and z==g.read_regular(W/'provider-raw/renewed_build.zip',g.MIB),'exact renewed current harmless build ZIP')
    return x
def inode(role):
    g.need(type(role) is str and role in ('riverbench-old','riverbench-current'),'fixed admitted external role')
    pin=static_identity.pins(g.read_regular(CODE/'RIVER-TIMED-STATIC-PINS.json',g.MIB,static_identity.PIN_SHA))['roles'][role.removeprefix('riverbench-')]['binary']
    fd=os.open(BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        digest,s=g.hash_fd(fd,16*g.MIB);interp=g.elf_interp(fd).rstrip(b'\0').decode('ascii')
        g.need((digest,s.st_size)==(pin['sha256'],pin['bytes']) and stat.S_ISREG(s.st_mode) and s.st_mode&0o111 and not s.st_mode&(stat.S_ISUID|stat.S_ISGID) and interp=='/lib64/ld-linux-x86-64.so.2' and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','exact reviewed external-role ELF/inode/loader/libc')
        return {'path':str(BINARY),'sha256':digest,'size':s.st_size,'dev':s.st_dev,'ino':s.st_ino,'elf_interp':interp}
    finally:os.close(fd)
def old_positive(ci,digest):
    script='import json,observe_prework_probe as o; print(json.dumps(o.verify_observed_prework_probe('+repr(str(W))+','+repr(OLD_LAUNCH)+','+repr(OLD_OBSERVE)+','+repr(ci)+','+repr(digest)+')))'
    x=provider.renewed_python(script)
    g.need(expiry.read_immutable(W/'prework-observer-normal-return.json',g.MIB,digest)==g.read_regular(W/'prework-probe-observed.json',g.MIB,digest),'exact persisted same-job original observed normal return')
    g.need(x['kernel_exit_stop_observed'] is True and x['returncode']==0,'actual same-job unmodified harmless G/EOF')
    return x
def transport_record(ci,digest):
    raw=expiry.read_immutable(W/'real-transport'/'transport-receipt.json',g.MIB,digest)
    r=g.unique_json(raw);g.need(raw==expiry.canonical(r) and transport.validate_host_transport(r,ci)==r,'exact immutable host opaque transport receipt')
    provider.verify_owner_receipt(expiry.read_immutable(W/'real-transport'/'opaque-owner.json',g.MIB),r,ci)
    c=expiry.chain(W)['expiry_chain']
    expiry.ordered(expiry.epoch('batch',c[expiry.index('expiry-host-before-transport.json')]),[('batch',r['expiry_before']),('batch',r['expiry_after']),('batch',c[expiry.index('expiry-host-after-transport.json')])])
    return r
def envelope(x,source,prov,old,neg):
    coord=arm.read(W,x,source,prov,neg)
    return {'kind':'fixed-riverbench-typed-capability-approval-v1','authorization_ref':'one-fixed-riverbench-historical-timed-arm-v1','one_attempt':True,'scope':h.SCOPE,'explicit_root_review':True,'ci':x,'source_set_sha256':source,'provider_sha256':prov,'original_same_job_observed_sha256':old,'transport_receipt_sha256':neg,'typed_reference_sha256':transport_record(x,neg)['reference_sha256'],'binary':inode(coord['role']),'arm_coordinate':coord,'argv':[str(BINARY)],'protocol':h.PREWORK_PROTOCOL,'limits':normal.LIMITS,'allocator':'single-arena','negative_handshake_qualified':False,'fixed_real_corpus_db_scope':True,'real_corpus_database_qualified':False,**expiry.chain(W)}
class CorpusSpec:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,x,approval_sha):
        self.x=x;self.approval_sha=approval_sha;self.scope=h.SCOPE;self.binary=BINARY;self.role=x['arm_coordinate']['role'];g.need(type(x['arm_coordinate']['wire_mode']) is int and x['arm_coordinate']['wire_mode']==0 and self.role in ('riverbench-old','riverbench-current'),'fixed ordinary wire0');self.mode=0;self.binary_sha=x['binary']['sha256'];self.binary_size=x['binary']['size'];self.argv=[str(BINARY)];self.allocator='single-arena'
        self.artifact_roots=(W/'fixed-db-input',W/'provider-raw',W/'real-transport',PROOF,W/'prework-benign-input',W/'prework-probe-proof',W/'prework-probe-run1',ADM)
    def transport_record(self):return transport_record(self.x['ci'],self.x['transport_receipt_sha256'])
    def typed_reference(self):
        r=self.transport_record();g.need(r['reference_sha256']==self.x['typed_reference_sha256'],'exact immutable host typed reference bound by approval')
        return transport.validate_reference(r['reference'])
    def verify_runtime_approval(self):
        x=self.x;y=g.unique_json(expiry.read_immutable(APPROVAL,g.MIB,self.approval_sha))
        ci=ci_context();source_pins(x['source_set_sha256'])
        g.need(y==x==envelope(ci,x['source_set_sha256'],x['provider_sha256'],x['original_same_job_observed_sha256'],x['transport_receipt_sha256']),'exact reviewed external single capability envelope')
        old_positive(ci,x['original_same_job_observed_sha256']);transport_record(ci,x['transport_receipt_sha256'])
        return True
    def verify_ordinary_ci(self):
        return self.verify_runtime_approval() and bool(provider_proof(self.x['provider_sha256'])) # exact prior product source plus current harmless; not exemption
    def verify_provenance(self):
        self.verify_runtime_approval();provider_proof(self.x['provider_sha256'])
        g.need(inode(self.role)==self.x['binary'],'same actual pinned fixed helper inode')
        return True
    def verify_receipts(self,stdout,stderr):return oracle.receipts(stdout,stderr,self.mode,self.typed_reference())
def verify_child_expiry(x,approval_sha,attempt_raw,launch_raw,finish_expiry):
    a=g.unique_json(attempt_raw);l=g.unique_json(launch_raw)
    g.need(attempt_raw==expiry.canonical(a) and launch_raw==expiry.canonical(l) and a=={'kind':'fixed-corpus-attempt-once-v2','approval_sha256':approval_sha,'ci':x['ci'],'expiry_admission':a['expiry_admission']} and l=={'kind':'fixed-corpus-launch-expiry-v2','attempt_sha256':g.sha(attempt_raw),'ci':x['ci'],'expiry_launch':l['expiry_launch']},'exact immutable consumed-once and pre-fork child expiry records')
    prior=expiry.bind_chain(x,expiry.chain(W))
    expiry.ordered(prior,[('arm',a['expiry_admission']),('arm',l['expiry_launch']),('finish',finish_expiry)])
    return a,l
def verify_terminal(x,approval_sha,returned,elapsed,finish_expiry):
    t=g.read_regular(OUT/'terminal.json',g.MIB);marker=g.read_regular(OUT/'completion.json',4096)
    capt=[normal_capture(OUT/n) for n in ('native.stdout','native.stderr','gate-status.partial')]
    bound=transport_record(x['ci'],x['transport_receipt_sha256'])['reference'];g.need(g.sha(transport.canonical(bound))==x['typed_reference_sha256'],'exact bound reference through terminal')
    d=h.validate_completion(returned,t,marker,*capt,elapsed,0,bound)
    g.need(d['positive_exec']['actual_exe']==[x['binary']['dev'],x['binary']['ino']] and d['result']==oracle.receipts(*capt[:2],0,bound) and d['scope']==h.SCOPE and d['corpus_capability']['materialization']['host_receipt_sha256']==x['transport_receipt_sha256'],'exact actual approved inode and synthetic receipt')
    a=expiry.read_immutable(ATTEMPT,4096);l=expiry.read_immutable(LAUNCH,4096)
    aa,ll=verify_child_expiry(x,approval_sha,a,l,finish_expiry)
    return {'kind':'fixed-riverbench-typed-positive-verification-v1','final_event':'RIVERBENCH_TYPED_HISTORICAL_TIMED_ARM_PASS','ci':x['ci'],'approval_sha256':approval_sha,'attempt_sha256':g.sha(a),'launch_sha256':g.sha(l),'expiry_chain_sha256':x['expiry_chain_sha256'],'expiry_child_admission':aa['expiry_admission'],'expiry_child_launch':ll['expiry_launch'],'expiry_child_finish':finish_expiry,'terminal_sha256':g.sha(t),'completion_candidate_sha256':g.sha(marker),'corpus_evidence_sha256':g.sha(g.canon(d['corpus_capability'])),'kernel_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'actual_fd198_read_d_c_close_g_eof':True,'negative_handshake_qualified':False,'fixed_real_corpus_db_scope':True,'real_corpus_database_qualified':True,'product_native_executed':True,'performance_claim':False,'arm_coordinate_sha256':g.sha(g.canon(x['arm_coordinate'])),'typed_reference_sha256':x['typed_reference_sha256'],'typed_correctness_receipt_sha256':g.sha(g.canon(d['result']))}
def finish_record(x,approval_sha,verification_raw,finish_expiry):
    return {'kind':'fixed-corpus-finish-expiry-v2','approval_sha256':approval_sha,'attempt_sha256':g.sha(expiry.read_immutable(ATTEMPT,4096)),'launch_sha256':g.sha(expiry.read_immutable(LAUNCH,4096)),'ci':x['ci'],'verification_sha256':g.sha(verification_raw),'expiry_finish':finish_expiry}

def normal_capture(path):
    import prework_probe
    return prework_probe.read_capture(path,g.OUTPUT_MAX)
def main():
    external.require_authenticated_review()
    p=argparse.ArgumentParser();p.add_argument('--approval-sha256',required=True);a=p.parse_args()
    start=time.monotonic();provider.all_live('arm')
    g.need(not ATTEMPT.exists() and not LAUNCH.exists() and not FINISH.exists() and not OUT.exists() and not LOCK.exists() and {n.name for n in PROOF.iterdir()}=={'approval.json'},'fresh consumed-once scope')
    x=g.unique_json(expiry.read_immutable(APPROVAL,g.MIB,a.approval_sha256));spec=CorpusSpec(x,a.approval_sha256)
    g.need(spec.verify_provenance(),'exact same-job old G+EOF, refusal and fixed artifact before any synthetic child')
    prior=expiry.bind_chain(x,expiry.chain(W));admit=provider.all_live('arm');prior=expiry.ordered(prior,[('arm',admit)])
    attempt=expiry.canonical({'kind':'fixed-corpus-attempt-once-v2','approval_sha256':a.approval_sha256,'ci':x['ci'],'expiry_admission':admit});expiry.write_immutable(ATTEMPT,attempt)
    launch=provider.all_live('arm');expiry.ordered(prior,[('arm',launch)])
    expiry.write_immutable(LAUNCH,expiry.canonical({'kind':'fixed-corpus-launch-expiry-v2','attempt_sha256':g.sha(attempt),'ci':x['ci'],'expiry_launch':launch}))
    returned=h.run_prework_arm(W,OUT,spec,LOCK)
    g.need(returned.get('final_event')=='PASS','actual new harmless positive or HOLD, never retry')
    fin=provider.all_live('finish')
    result=verify_terminal(x,a.approval_sha256,returned,time.monotonic()-start,fin)
    b=expiry.canonical(result);expiry.write_immutable(OUT/'probe-verification.json',b)
    expiry.write_immutable(FINISH,expiry.canonical(finish_record(x,a.approval_sha256,b,fin)))
    expiry.ordered(expiry.epoch('finish',fin),[('finish',provider.all_live('finish'))]);g.need(time.monotonic()-start<g.DEADLINE,'actual bounded positive launcher completion')
    print(b.decode(),end='',flush=True)
if __name__=='__main__':main()
