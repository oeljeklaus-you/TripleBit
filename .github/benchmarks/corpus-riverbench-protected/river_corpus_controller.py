"""Independent actual normal-return controller; no fixture or benchmark."""
import argparse,os,pathlib,subprocess,sys,time
import recovery_guard as g
import river_corpus_probe as p
import corpus_provider as provider
import river_reference_binding as transport
import expiry_chain as expiry

def verify_provider_order(proof,chain):
    records=chain['expiry_chain']
    # Provider verification is performed strictly between last host ZIP download
    # checkpoint and host-after-provider checkpoint.
    previous=expiry.epoch('batch',records[expiry.index('expiry-host-before-off-static-zip.json')])
    last=expiry.ordered(previous,[('batch',proof['expiry_before']),('batch',proof['expiry_after']),('batch',records[expiry.index('expiry-host-after-provider.json')])])
    return last
def main():
    q=argparse.ArgumentParser();q.add_argument('--source-set-sha256',required=True);q.add_argument('--provider-sha256',required=True);q.add_argument('--original-observed-sha256',required=True);a=q.parse_args()
    start=time.monotonic();ci=p.ci_context();p.source_pins(a.source_set_sha256)
    g.need(not p.ADM.exists() and not p.PROOF.exists() and not p.OUT.exists() and not p.LOCK.exists(),'fresh fixed standalone synthetic qualification')
    p.ADM.mkdir(mode=0o700)
    def save(name,obj):
        b=expiry.canonical(obj);expiry.write_immutable(p.ADM/name,b);return g.sha(b)
    expiry.record(p.W,'corpus-admission/expiry-before-transport-check.json')
    prov=p.provider_proof(a.provider_sha256);p.old_positive(ci,a.original_observed_sha256)
    raw_transport=expiry.read_immutable(p.W/'real-transport'/'transport-receipt.json');nsha=g.sha(raw_transport);g.need(transport.validate_host_transport(g.unique_json(raw_transport),ci),'exact host metadata only before materialization')
    expiry.record(p.W,'corpus-admission/expiry-after-transport-check.json')
    expiry.record(p.W,'corpus-admission/expiry-before-positive.json')
    x=p.envelope(ci,a.source_set_sha256,a.provider_sha256,a.original_observed_sha256,nsha)
    prior=expiry.bind_chain(x,expiry.chain(p.W));verify_provider_order(prov,x)
    p.PROOF.mkdir(mode=0o700);raw=expiry.canonical(x);expiry.write_immutable(p.APPROVAL,raw);ap=g.sha(raw)
    outer_launch=provider.all_live('arm');expiry.ordered(prior,[('arm',outer_launch)])
    outer_launch_sha=save('outer-launch-expiry.json',{'kind':'fixed-corpus-outer-launch-v2','approval_sha256':ap,'ci':ci,'expiry_launch':outer_launch})
    t=time.monotonic()
    child=subprocess.run([sys.executable,'-B','/bench-db/river_corpus_probe.py','--approval-sha256',ap],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False)
    elapsed=time.monotonic()-t
    # Preserve original observed child outputs before positive gate; capture bounded.
    g.need(len(child.stdout)<=g.MIB and len(child.stderr)<=g.MIB,'bounded actual child launcher streams')
    expiry.write_immutable(p.ADM/'launcher.stdout',child.stdout,allow_empty=True);expiry.write_immutable(p.ADM/'launcher.stderr',child.stderr,allow_empty=True)
    outer_finish=provider.all_live('finish')
    ret={'kind':'fixed-corpus-outer-return-v2','approval_sha256':ap,'outer_launch_sha256':outer_launch_sha,'ci':ci,'returncode':child.returncode,'elapsed_s':elapsed,'stdout_sha256':g.sha(child.stdout),'stderr_sha256':g.sha(child.stderr),'expiry_return':outer_finish}
    return_sha=save('launcher-return.json',ret)
    g.need(child.returncode==0 and 0<elapsed<g.DEADLINE and child.stderr==b'','actual bounded independent new positive launcher normal return')
    spec=p.CorpusSpec(x,ap);g.need(spec.verify_provenance(),'independent same-job input and refusal proof recheck')
    finish_raw=expiry.read_immutable(p.FINISH,4096);finish_rec=g.unique_json(finish_raw);fin=finish_rec['expiry_finish']
    d=g.unique_json(g.read_regular(p.OUT/'terminal.json',g.MIB));result=p.verify_terminal(x,ap,{**d,'final_event':'PASS'},elapsed,fin)
    expected=expiry.canonical(result);g.need(child.stdout==expected==expiry.read_immutable(p.OUT/'probe-verification.json',g.MIB),'actual stdout exactly matches independent raw terminal verification')
    g.need(finish_raw==expiry.canonical(p.finish_record(x,ap,expected,fin)),'exact child finish binds attempt, launch, emitted verification')
    final_expiry=provider.all_live('finish')
    expiry.ordered(prior,[('arm',outer_launch),('arm',result['expiry_child_admission']),('arm',result['expiry_child_launch']),('finish',fin),('finish',outer_finish),('finish',final_expiry)])
    validate_sha=save('validated-expiry.json',{'kind':'fixed-corpus-validated-v2','approval_sha256':ap,'outer_return_sha256':return_sha,'child_finish_sha256':g.sha(finish_raw),'ci':ci,'expiry_validated':final_expiry})
    workspace_size=g.logical_size((p.W,),g.root_inventory((p.W,)))
    g.need(workspace_size+d['corpus_capability']['charged_bytes']<=g.SCRATCH_MAX and workspace_size+d['scratch_peak']<=g.SCRATCH_MAX,'whole workspace plus guarded peak conservative cap')
    final={'kind':'fixed-riverbench-typed-arm-observed-v1','ci':ci,'positive':result,'arm_coordinate':x['arm_coordinate'],'actual_returncode':child.returncode,'launcher_elapsed_s':elapsed,'original_same_job_observed_sha256':a.original_observed_sha256,'provider_sha256':a.provider_sha256,'transport_receipt_sha256':nsha,'typed_reference_sha256':x['typed_reference_sha256'],'prior_actual_prefork_refusals':3,'negative_handshake_qualified':False,'product_native_executed':True,'fixed_real_corpus_db_scope':True,'real_corpus_database_qualified':True,'performance_claim':False,'whole_workspace_bytes':workspace_size,'approval_sha256':ap,'outer_launch_sha256':outer_launch_sha,'outer_return_sha256':return_sha,'child_finish_sha256':g.sha(finish_raw),'validated_sha256':validate_sha,'expiry_outer_launch':outer_launch,'expiry_outer_return':outer_finish,'expiry_finish':final_expiry,**{k:x[k] for k in ('expiry_chain','expiry_chain_sha256','expiry_file_sha256')}}
    b=expiry.canonical(final);expiry.write_immutable(p.ADM/'observed.json',b)
    expiry.ordered(expiry.epoch('finish',final_expiry),[('finish',provider.all_live('finish'))]);g.need(time.monotonic()-start<2*g.DEADLINE,'bounded full new synthetic qualification, actual normal return')
    print(b.decode(),end='',flush=True)
if __name__=='__main__':main()
