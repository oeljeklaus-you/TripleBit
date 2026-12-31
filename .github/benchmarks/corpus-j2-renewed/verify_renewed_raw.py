"""Pure exact renewed actual historical qualification verifier; current live authority metadata separate."""
import hashlib,io,json,zipfile,stat,pathlib,types,os
import recovery_guard as g,prework_probe as p,observe_prework_probe as o,kernel_exit_observer as oracle,verify_expiry_chain as chain
RAW_SHA='cfc65dedf5312598771662a2cbbfb29c00400d43b0ec4e2652fdd9ad4bbb5ca2'
PROOF_SHA='c1b7700b309e66917d47e8f71280b5e16797edaac1d358db6881c2d635787ef8'
BUILD_SHA='5ae3e003d24c7019a8fc982a2fb4326c9133125eeceb9c5983732a4673519087'
LAUNCHER='7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20'
OBSERVER='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def verify(raw,build_raw,prior_proof):
    need(type(raw) is bytes and len(raw)==13037 and sha(raw)==RAW_SHA and type(build_raw) is bytes and len(build_raw)==3871 and sha(build_raw)==BUILD_SHA and type(prior_proof) is bytes and sha(prior_proof)==PROOF_SHA,'exact known renewed raw artifacts and independent proof')
    proof=g.unique_json(prior_proof)
    need(proof['actual_benign_only'] is proof['actual_raw_independent'] is True and proof['product_native_executed'] is proof['performance_claim'] is False and (proof['run'],proof['job'],proof['artifact'],proof['head'])==(52884868222,163722347689,18297405093,'48a0a4b17a737180743514a4b3224399eee0ab61'),'exact actual renewed harmless scope')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();need(len(infos)==len(set(z.namelist()))==20 and set(z.namelist())==set(proof['members']) and z.testzip() is None,'exact renewed raw inventory/CRC')
        files={}
        for i in infos:
            q=pathlib.PurePosixPath(i.filename);need(not q.is_absolute() and '..' not in q.parts and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<=i.file_size<=g.MIB,'bounded safe actual receipt')
            b=z.read(i);need(proof['members'][i.filename]=={'size':len(b),'sha256':sha(b)},'exact actual member proof');files[i.filename]=b
    base='prework-benign-bounded/';out=base+'prework-probe-run1/';app=base+'prework-probe-proof/';mp='prework-benign-provider/'
    terminal,marker,stdout,stderr,status=[files[out+n] for n in ('terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial')]
    approval=files[app+'approval.json'];attempt=files[app+'attempt-once.json'];vr=files[out+'probe-verification.json'];observed=files[base+'prework-probe-observed.json']
    need(observed==files[base+'prework-observer-normal-return.json'] and sha(observed)=='debe6fc7430bd8d28f6fd15333852dc80db00a057c12e9ee4bc94a88b455f9de','exact actual independent observed normal return bytes')
    obs=g.unique_json(observed);disk=g.unique_json(terminal);ci={'head_sha':proof['head'],'job':'kernel-exit-stop-benign','run_attempt':'1','run_id':str(proof['run'])}
    x=p.approval_schema(approval,sha(approval),LAUNCHER)
    need(x==proof['approval'] and x['ci']==ci and x['build_artifact']['artifact_id']==18296255932,'exact renewed current authority qualification')
    with zipfile.ZipFile(io.BytesIO(build_raw)) as z:
        need(len(z.infolist())==3 and set(z.namelist())=={'benign_prework','build-proof.json','SHA256SUMS'} and z.testzip() is None,'exact renewed compile ZIP')
        b={n:z.read(n) for n in z.namelist()}
    need(sha(b['build-proof.json'])==x['build_proof_sha256'] and p.validate_build(b['build-proof.json'],x) and sha(b['benign_prework'])==x['binary']['sha256'] and len(b['benign_prework'])==x['binary']['size'] and b['SHA256SUMS']==''.join(f'{sha(b[n])}  {n}\n' for n in ('benign_prework','build-proof.json')).encode(),'same original binary and exact renewed compiler receipt')
    need(attempt==g.canon({'kind':'benign-prework-attempt-once-v1','approval_sha256':sha(approval),'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':LAUNCHER})+b'\n' and obs['returncode']==0 and obs['ci']==ci and obs['kernel_exit_stop_observed'] is True,'exact actual renewed normal0 attempt')
    v=p.validate_completion({**disk,'final_event':'PASS'},terminal,marker,stdout,stderr,status,x,obs['elapsed_s'])
    need(oracle.verify(disk,stdout,stderr,status) is True,'exact actual renewed owned kernel stop')
    v.update({'approval_sha256':sha(approval),'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':LAUNCHER,'attempt_sha256':sha(attempt),'ci':ci})
    need(vr==g.canon(v)+b'\n' and observed==g.canon(o.observation(v,vr,LAUNCHER,OBSERVER,ci,obs['elapsed_s']))+b'\n' and obs==proof['observed'] and disk==proof['terminal'],'exact actual raw observer and prior delivered proof')
    class V:
        def __init__(self,path):self.path=path
        def __truediv__(self,n):return V(self.path+'/'+n)
        def read_bytes(self):return files[self.path]
        def lstat(self):return types.SimpleNamespace(st_mode=0o100600,st_nlink=1,st_uid=os.getuid(),st_size=len(self.read_bytes()))
    times=chain.verify(V(mp[:-1]),V(base[:-1]))
    need(files[mp+'utc-chain.json']==(json.dumps(times,sort_keys=True)+'\n').encode() and times==proof['utc_chain'] and times['provider_sha256']==sha(files[mp+'verification.json']) and times['observed_sha256']==sha(observed),'exact independently reverified prior actual 8 UTC records')
    return {'actual_renewed_benign_only':True,'run':proof['run'],'job':proof['job'],'artifact':proof['artifact'],'head':proof['head'],'zip_sha256':RAW_SHA,'proof_sha256':PROOF_SHA,'compiler_zip_sha256':BUILD_SHA,'observed_sha256':sha(observed),'actual_native_product_executed':False}
