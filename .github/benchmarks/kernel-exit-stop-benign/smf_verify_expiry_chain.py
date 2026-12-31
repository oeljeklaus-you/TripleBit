"""Strict actual UTC chronological records for standalone renewal gate; no native action."""
import argparse,json,pathlib,stat,os,hashlib
import smf_live_expiry as e
import recovery_guard as g
import smf_prepare_benign_input as provider
import smf_fd_scope as smf
def need(x,m):
    if not x:raise ValueError(m)
ORDER=[('host-before-fetch','batch',False),('host-before-zip','batch',False),('host-after-provider','batch',False),('host-before-container','batch',False),('container-preapproval','arm',True),('container-preprobe','arm',True),('container-postprobe','finish',True),('host-final','finish',False)]
def verify(meta,bench):
    rows={};last=0
    for name,stage,inside in ORDER:
        p=(bench if inside else meta)/(name+'.json');st=p.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o400 and 0<st.st_size<=4096,'exact regular UTC witness')
        raw=g.read_regular(p,4096);x=g.unique_json(raw)
        need(raw==(json.dumps(x,sort_keys=True)+'\n').encode() and x==e.evaluate(stage,x['observed_utc_epoch_ns']) and x['observed_utc_epoch_ns']>=last,'exact canonical chronological UTC witness')
        last=x['observed_utc_epoch_ns'];rows[name]=x
    need(last<e.EXPIRES_NS,'original actual UTC cutoff')
    def read(p,cap):
        st=p.lstat();need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o400 and 0<st.st_size<=cap,'exact regular proof binding')
        return g.read_regular(p,cap)
    provider_raw=read(meta/'verification.json',1048576)
    observed=read(bench/'prework-probe-observed.json',1048576)
    normal_return=read(bench/'prework-observer-normal-return.json',1048576)
    pv=g.unique_json(provider_raw);ob=g.unique_json(observed)
    need(provider_raw==(json.dumps(provider.verification(),sort_keys=True)+'\n').encode() and pv==g.unique_json(json.dumps(provider.verification(),sort_keys=True).encode()) and pv['artifact_id']==e.ARTIFACT and pv['native_executed'] is False and pv['product_native_executed'] is False and observed==normal_return and observed==g.canon(ob)+b'\n' and ob['kind']=='smf-benign-kernel-exit-observed-v1' and ob['returncode']==0 and ob['kernel_exit_stop_observed'] is True,'exact normal observer and renewed provider proof')
    scope=read(bench/'prework-probe-run1'/'default-scope.json',1048576);need(ob['default_scope_sha256']==hashlib.sha256(scope).hexdigest(),'exact actual default scope witness binding')
    identity=read(bench/'host-runner-identity.json',256);uid=g.unique_json(identity)
    need(uid=={'uid':os.getuid(),'gid':os.getgid()} and uid['uid']>0 and uid['gid']>0 and identity==(json.dumps(uid,sort_keys=True)+'\n').encode() and ob['runner_identity_sha256']==g.sha(identity),'exact actual nonroot same host/container identity binding')
    terminal=read(bench/'prework-probe-run1'/'terminal.json',1048576);disk=g.unique_json(terminal)
    need(terminal==g.canon(disk)+b'\n' and ob['terminal_sha256']==g.sha(terminal) and disk['stable_maps']['owner_uid']==uid['uid'] and ob['stable_maps_revision']==smf.REVISION and ob['stable_maps_evidence_sha256']==g.sha(g.canon(disk['stable_maps'])),'exact actual stable maps terminal binding')
    return {'kind':'stable-maps-benign-utc-chain-v1','stable_maps_evidence_sha256':ob['stable_maps_evidence_sha256'],'runner_identity_sha256':g.sha(identity),'default_scope_sha256':hashlib.sha256(scope).hexdigest(),'records':rows,'actual_cutoff_pass':True,'provider_sha256':hashlib.sha256(provider_raw).hexdigest(),'observed_sha256':hashlib.sha256(observed).hexdigest()}
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    print(json.dumps(verify(pathlib.Path(a.metadata),pathlib.Path(a.workspace)),sort_keys=True),flush=True)
if __name__=='__main__':main()
