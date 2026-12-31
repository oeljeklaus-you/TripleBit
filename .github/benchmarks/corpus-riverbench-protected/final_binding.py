"""Strict actual final shell UTC and immutable result/approval/child binding."""
import recovery_guard as g
import expiry_chain as expiry
import corpus_provider as provider
import river_corpus_probe as p
import river_corpus_controller as controller
import river_offline_verify as offline

def main():
    w=p.W;raw=expiry.read_immutable(w/'corpus-controller-normal-return.json');r=g.unique_json(raw)
    g.need(offline.exact_outer_shape(r,p.ci_context()) and raw==expiry.read_immutable(p.ADM/'observed.json') and raw==expiry.canonical(r),'actual controller stdout equals immutable final observation')
    a=expiry.read_immutable(p.APPROVAL);x=g.unique_json(a);ap=g.sha(a)
    g.need(r['approval_sha256']==ap and r['ci']==x['ci']==p.ci_context() and r['arm_coordinate']==x['arm_coordinate'],'same fixed actual approval/CI')
    chain=expiry.chain(w);prior=expiry.bind_chain(x,chain);g.need(all(r[k]==x[k] for k in chain),'result and approval bind exact persisted UTC chain')
    prov=p.provider_proof(x['provider_sha256']);controller.verify_provider_order(prov,x);p.transport_record(x['ci'],x['transport_receipt_sha256'])
    result=r['positive'];fraw=expiry.read_immutable(p.FINISH,4096);f=g.unique_json(fraw);vraw=expiry.read_immutable(p.OUT/'probe-verification.json')
    g.need(result==g.unique_json(vraw) and fraw==expiry.canonical(p.finish_record(x,ap,vraw,f['expiry_finish'])) and p.verify_child_expiry(x,ap,expiry.read_immutable(p.ATTEMPT,4096),expiry.read_immutable(p.LAUNCH,4096),f['expiry_finish']),'actual child immutable attempt/launch/finish verification binding')
    launch=expiry.read_immutable(p.ADM/'outer-launch-expiry.json');ret=expiry.read_immutable(p.ADM/'launcher-return.json');val=expiry.read_immutable(p.ADM/'validated-expiry.json')
    l,t,z=map(g.unique_json,(launch,ret,val))
    g.need(launch==expiry.canonical({'kind':'fixed-corpus-outer-launch-v2','approval_sha256':ap,'ci':x['ci'],'expiry_launch':r['expiry_outer_launch']}) and ret==expiry.canonical({'kind':'fixed-corpus-outer-return-v2','approval_sha256':ap,'outer_launch_sha256':g.sha(launch),'ci':x['ci'],'returncode':0,'elapsed_s':r['launcher_elapsed_s'],'stdout_sha256':g.sha(vraw),'stderr_sha256':g.sha(b''),'expiry_return':r['expiry_outer_return']}) and val==expiry.canonical({'kind':'fixed-corpus-validated-v2','approval_sha256':ap,'outer_return_sha256':g.sha(ret),'child_finish_sha256':g.sha(fraw),'ci':x['ci'],'expiry_validated':r['expiry_finish']}),'actual outer launch/return/validated record bindings')
    g.need(r['outer_launch_sha256']==g.sha(launch) and r['outer_return_sha256']==g.sha(ret) and r['validated_sha256']==g.sha(val) and r['child_finish_sha256']==g.sha(fraw) and expiry.read_immutable(p.ADM/'launcher.stdout')==vraw and expiry.read_immutable(p.ADM/'launcher.stderr',allow_empty=True)==b'','observed child normal output and hashes')
    disk=g.unique_json(g.read_regular(p.OUT/'terminal.json',g.MIB));g.need(p.verify_terminal(x,ap,{**disk,'final_event':'PASS'},t['elapsed_s'],f['expiry_finish'])==result,'final independent D/C terminal recheck')
    final_raw=expiry.read_immutable(w/'expiry-final-shell.json');final=g.unique_json(final_raw)
    g.need(final_raw==expiry.canonical(final),'canonical final shell UTC')
    expiry.ordered(prior,[('arm',l['expiry_launch']),('arm',result['expiry_child_admission']),('arm',result['expiry_child_launch']),('finish',f['expiry_finish']),('finish',t['expiry_return']),('finish',z['expiry_validated']),('finish',final),('finish',provider.all_live('finish'))])
    print(g.sha(raw))
if __name__=='__main__':main()
