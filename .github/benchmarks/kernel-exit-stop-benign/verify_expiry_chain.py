"""Strict actual UTC chronological records for standalone renewal gate; no native action."""
import argparse,json,pathlib,stat,os,hashlib
import live_expiry as e
def need(x,m):
    if not x:raise ValueError(m)
ORDER=[('host-before-fetch','batch',False),('host-before-zip','batch',False),('host-after-provider','batch',False),('host-before-container','batch',False),('container-preapproval','arm',True),('container-preprobe','arm',True),('container-postprobe','finish',True),('host-final','finish',False)]
def verify(meta,bench):
    rows={};last=0
    for name,stage,inside in ORDER:
        p=(bench if inside else meta)/(name+'.json');st=p.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and 0<st.st_size<=4096,'exact regular UTC witness')
        raw=p.read_bytes();x=json.loads(raw)
        need(raw==(json.dumps(x,sort_keys=True)+'\n').encode() and x==e.evaluate(stage,x['observed_utc_epoch_ns']) and x['observed_utc_epoch_ns']>=last,'exact canonical chronological UTC witness')
        last=x['observed_utc_epoch_ns'];rows[name]=x
    need(last<e.EXPIRES_NS,'original actual UTC cutoff')
    def read(p,cap):
        st=p.lstat();need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid() and 0<st.st_size<=cap,'exact regular proof binding')
        return p.read_bytes()
    provider=read(meta/'verification.json',1048576)
    observed=read(bench/'prework-probe-observed.json',1048576)
    normal_return=read(bench/'prework-observer-normal-return.json',1048576)
    pv=json.loads(provider);ob=json.loads(observed)
    need(pv['artifact_id']==e.ARTIFACT and pv['native_executed'] is False and pv['product_native_executed'] is False and observed==normal_return and ob['returncode']==0 and ob['kernel_exit_stop_observed'] is True,'exact normal observer and renewed provider proof')
    scope=read(bench/'prework-probe-run1'/'default-scope.json',1048576);need(ob['default_scope_sha256']==hashlib.sha256(scope).hexdigest(),'exact actual default scope witness binding')
    return {'kind':'renewed-benign-utc-chain-v1','default_scope_sha256':hashlib.sha256(scope).hexdigest(),'records':rows,'actual_cutoff_pass':True,'provider_sha256':hashlib.sha256(provider).hexdigest(),'observed_sha256':hashlib.sha256(observed).hexdigest()}
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    print(json.dumps(verify(pathlib.Path(a.metadata),pathlib.Path(a.workspace)),sort_keys=True),flush=True)
if __name__=='__main__':main()
