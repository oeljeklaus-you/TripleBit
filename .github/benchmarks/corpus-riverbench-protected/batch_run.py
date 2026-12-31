"""Fixed J2 four-arm source controller. No generic workload, mode, input or network destination.
Invoked only on the exact first reviewed public CI job after source/provider gate."""
from pathlib import Path
import argparse,subprocess,sys,os,time,re,shutil,json,stat,math
import recovery_guard as g,corpus_provider as provider,expiry_chain as expiry,host_transport as transport
import river_current_static_identity as identity,arm_authority as arm,river_offline_verify as offline
import historical_external_review as external
CODE=Path(__file__).resolve(strict=True).parent
# Exact public repository path layout. Runtime mount only in separate unprivileged container.
RENEWED=CODE.parent/'corpus-j2-renewed'
ORDER=('riverbench-current',)
CAP_NS=720_000_000_000
def need(x,m):g.need(x,m)
def canon(x):return expiry.canonical(x)
def write(path,x):expiry.write_immutable(path,canon(x))
def copy_immutable(src,dst,limit=g.MIB,digest=None):
    b=g.read_regular(src,limit,digest);expiry.write_immutable(dst,b);return g.sha(b)
def image_id():
    s=os.environ['CORPUS_IMAGE_ID'];need(re.fullmatch(r'sha256:[0-9a-f]{64}',s),'exact pinned isolated image ID')
    return s
def docker_cleanup(cidfile,label):
    def owned():
        r=subprocess.run(['docker','ps','-aq','--no-trunc','--filter','label=triplebit.j2.arm='+label],capture_output=True,timeout=15,check=True)
        need(not r.stderr,'exact owned label query')
        ids=r.stdout.decode('ascii').splitlines()
        need(len(ids)<=1 and all(re.fullmatch(r'[0-9a-f]{64}',x) for x in ids),'at most one exact owned container')
        return ids
    ids=owned()
    cid=cidfile.read_text().strip() if cidfile.exists() else None
    need(cid is None or re.fullmatch(r'[0-9a-f]{64}',cid),'exclusive container cid')
    need(not ids or cid is not None and ids==[cid],'only exact owned cid may be removed')
    if ids:
        x=subprocess.run(['docker','container','inspect',cid],capture_output=True,timeout=15,check=True)
        y=json.loads(x.stdout);need(not x.stderr and len(y)==1 and y[0]['Id']==cid and y[0]['Config']['Labels']['triplebit.j2.arm']==label,'actual exact owned container identity')
        subprocess.run(['docker','container','rm','-f',cid],capture_output=True,timeout=20,check=True)
    need(owned()==[],'no remaining exact owned labeled container')
    return {'cid':cid,'owned_before':ids,'owned_after':[]}
def publish_bounded_arm(root,evidence,common_transport):
    evidence.mkdir(mode=0o700)
    files={}
    for n in sorted(offline.required_receipts()):
        src=(common_transport/n.split('/',1)[1]) if n in ('real-transport/transport-receipt.json','real-transport/opaque-owner.json') else root/n
        if not src.exists():continue # HOLD only; success verifier separately exact inventory.
        a=src.lstat();need(stat.S_ISREG(a.st_mode) and not src.is_symlink() and 0<=a.st_size<=g.MIB,'bounded known raw receipt only')
        b=src.read_bytes();need(len(b)==a.st_size,'complete bounded receipt')
        dst=evidence/n;dst.parent.mkdir(parents=True,exist_ok=True);expiry.write_immutable(dst,b,allow_empty=True);files[n]=b
    return files
def prepare_arm(root,common,source,provider_sha,trsha,ci,intent_sha,metadata,raw,evidence):
    context=external.require_authenticated_review()
    root.mkdir(mode=0o700)
    (root/'provider-raw').mkdir(mode=0o700);(root/'real-transport').mkdir(mode=0o700);(root/'fixed-db-input').mkdir(mode=0o700)
    for name,stage in expiry.PRE[:12]:copy_immutable(common/name,root/name)
    copy_immutable(common/'corpus-provider.json',root/'corpus-provider.json',g.MIB,provider_sha)
    copy_immutable(common/'corpus-provider-sha.txt',root/'corpus-provider-sha.txt')
    copy_immutable(evidence/'batch-intent.json',root/'batch-intent.json',g.MIB,intent_sha)
    need(copy_immutable(external.path(),root/external.NAME,g.MIB,context['sha256'])==context['sha256'],'exact immutable shared actual runtime source context')
    r=subprocess.run([sys.executable,'-B',str(RENEWED/'prepare_benign_input.py'),'--metadata',str(metadata/'renewed_build'),'--zip',str(raw/'renewed_build.zip'),'--workspace',str(root)],capture_output=True,timeout=120,check=True)
    need(r.stderr==b'' and g.sha(r.stdout)=='0cb18303d5a7a1eb27995a68885c6b67f4efa9e9a36fdb4a6eedf5b8271c2b15','actual renewed static input preparation only')
    expiry.write_immutable(root/'renewed-input-provider.json',r.stdout)
    p=identity.PINS
    q=identity.select_current_static(g.read_regular(raw/'pair.zip',32*g.MIB,p['zip']['sha256']),g.read_regular(CODE/'RIVER-CURRENT-RCC-RAW-PROOF.json',g.MIB,p['proofs'][0]),g.read_regular(CODE/'RIVER-CURRENT-ORDINARY-RAW-PROOF.json',g.MIB,p['proofs'][1]))
    need(q['role']==ORDER[0] and type(q['wire_mode']) is int and q['wire_mode']==0 and q['identity_only'] is True and q['guard_admission'] is False,'static exact current identity only, independent guard mandatory')
    binary=root/'fixed-db-input/riverbench-typed-read'
    g.write_new(binary,q['binary']);binary.chmod(0o500);need(g.read_regular(binary,16*g.MIB,q['binary_sha256'])==q['binary'],'exact selected external-role binary')
    shared=common/transport.DIR
    tr=expiry.read_immutable(shared/transport.RECEIPT,g.MIB,trsha);r=transport.validate(g.unique_json(tr),ci,expiry.read_immutable(shared/transport.OWNER,g.MIB))
    c=arm.coordinate(ci,source,provider_sha,trsha,r['reference_sha256'],context['sha256'],intent_sha)
    need(arm.verify(c,ci,source,provider_sha,trsha,r['reference_sha256'],context['sha256'],intent_sha)==c,'exact fixed host arm coordinate')
    write(root/arm.COORD,c);return c
def main():
    context=external.require_authenticated_review()
    need(len(sys.argv)==1,'fixed River source controller no arguments')
    ci=transport.ci_context();need(CODE.name=='corpus-riverbench-protected' and RENEWED.name=='corpus-j2-renewed','exact reviewed source roots')
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);work=temp/'j2-protected-batch';raw=temp/'j2-provider-raw';metadata=temp/'j2-provider-meta';evidence=temp/'j2-raw-evidence'
    need(work.is_dir() and raw.is_dir() and metadata.is_dir() and not evidence.exists(),'fresh fixed provider/batch workspace')
    evidence.mkdir(mode=0o700)
    source=g.sha(g.read_regular(CODE/'reviewed-files.sha256',g.MIB))
    need(source==context['runtime']['source_set_sha256'] and ci==context['record']['ci'],'exact actual first-ref source context before batch')
    provider_record=expiry.read_immutable(work/'corpus-provider.json');provider_sha=g.sha(provider_record);prov=provider.verify_compact_proof(provider_record)
    need(expiry.read_immutable(work/'corpus-provider-sha.txt')==(provider_sha+'\n').encode(),'exact current verified provider digest')
    files,_,current=provider.verify_artifacts(raw);need(current==prov['renewed'],'exact current raw new harmless qualification recheck')
    del files
    for n in ('corpus-provider.json','corpus-provider-sha.txt'):copy_immutable(work/n,evidence/n)
    need(copy_immutable(external.path(),evidence/external.NAME,g.MIB,context['sha256'])==context['sha256'],'exact actual root runtime source receipt')
    start=time.monotonic_ns();end_deadline=start+CAP_NS
    intent=None;result_proof=None;container_absent=True
    try:
        expiry.record(work,'expiry-host-before-transport.json')
        # Original single fixed host transport process external 120s, no retry.
        subprocess.run([sys.executable,'-B',str(CODE/'host_transport.py'),'--workspace',str(work)],timeout=120,check=True)
        expiry.record(work,'expiry-host-after-transport.json')
        shared=work/transport.DIR;tr=expiry.read_immutable(shared/transport.RECEIPT);trsha=g.sha(tr)
        own=expiry.read_immutable(shared/transport.OWNER)
        receipt=transport.validate(g.unique_json(tr),ci,own)
        provider.verify_owner_receipt(own,receipt,ci)
        need(copy_immutable(shared/transport.RECEIPT,evidence/'transport-receipt.json')==trsha and copy_immutable(shared/transport.OWNER,evidence/'opaque-owner.json')==receipt['owner_sha256'],'same exact bounded host receipt and durable owner')
        for n,_ in expiry.PRE[:12]:copy_immutable(work/n,evidence/n)
        start_utc=provider.all_live('batch');batch_begin=time.monotonic_ns()
        intent={'kind':'riverbench-typed-correctness-batch-intent-v1','ci':ci,'order':list(ORDER),'runtime_source_sha256':context['sha256'],'source_set_sha256':source,'provider_sha256':provider_sha,'transport_receipt_sha256':trsha,'owner_sha256':receipt['owner_sha256'],'typed_reference_sha256':receipt['reference_sha256'],'image_id':image_id(),'current_benign_authority':18296255932,'current_kernel_qualification':18297405093,'batch_start_utc':start_utc,'batch_start_monotonic_ns':batch_begin,'performance_claim':False}
        write(evidence/'batch-intent.json',intent);intent_sha=g.sha(canon(intent))
        need(time.monotonic_ns()<end_deadline,'aggregate batch deadline before one arm')
        provider.all_live('arm')
        i=0;aroot=work/'arm0';coord=prepare_arm(aroot,work,source,provider_sha,trsha,ci,intent_sha,metadata,raw,evidence)
        expiry.record(aroot,'expiry-host-before-container.json')
        label=ci['run_id']+'-0';cidfile=work/'cid-0';need(not cidfile.exists(),'fresh unique container cid')
        cmd=['docker','run','--rm','--cidfile',str(cidfile),'--label','triplebit.j2.arm='+label,'--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--user',str(os.getuid())+':'+str(os.getgid()),'--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=3221225472','--mount',f'type=bind,src={RENEWED},dst=/bench-code,readonly','--mount',f'type=bind,src={CODE},dst=/bench-db,readonly','--mount',f'type=bind,src={aroot},dst=/bench','--mount',f'type=bind,src={raw},dst=/bench/provider-raw,readonly','--mount',f'type=bind,src={shared},dst=/bench/real-transport,readonly',*sum([['-e',k] for k in ('GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_REF')],[]),image_id(),'/bin/bash','/bench-db/run_arm.sh']
        need(os.getuid()!=0 and os.getgid()!=0,'unprivileged host UID/GID')
        t=time.monotonic_ns();outer_start=provider.all_live('arm');a_evidence=evidence/'arm0'
        container_absent=False
        try:
            timeout=min(180.0,(end_deadline-t)/1e9);need(timeout>0,'remaining aggregate deadline')
            result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
        except subprocess.TimeoutExpired as ex:
            result=subprocess.CompletedProcess(cmd,124,ex.stdout or b'',ex.stderr or b'')
        finally:
            cleanup_witness=docker_cleanup(cidfile,label)
            container_absent=cleanup_witness['owned_after']==[]
            armfiles=publish_bounded_arm(aroot,a_evidence,shared)
        elapsed=time.monotonic_ns()-t;outer_finish=provider.all_live('finish')
        need(len(result.stdout)<=g.MIB and len(result.stderr)<=g.MIB,'bounded actual external container streams')
        expiry.write_immutable(a_evidence/'container.stdout',result.stdout,allow_empty=True)
        expiry.write_immutable(a_evidence/'container.stderr',result.stderr,allow_empty=True)
        rec={'kind':'fixed-riverbench-external-container-return-v1','coordinate':coord,'returncode':result.returncode,'stdout_sha256':g.sha(result.stdout),'stderr_sha256':g.sha(result.stderr),'elapsed_ns':elapsed,'start_utc':outer_start,'finish_utc':outer_finish,'container_owned_cleanup':cleanup_witness}
        write(a_evidence/'container-return.json',rec)
        need(result.returncode==0 and result.stderr==b'' and result.stdout==armfiles['corpus-controller-normal-return.json'] and 0<elapsed<180_000_000_000,'actual external normal bounded container return')
        v=offline.verify_files(armfiles,ci,coord,raw)
        need(v['actual_normal_return_sha256']==g.sha(result.stdout) and 0<v['guard_elapsed_s']<=v['launcher_elapsed_s'] and math.ceil(v['launcher_elapsed_s']*1e9)<=elapsed,'actual same coordinate exact guard/launcher/container elapsed nesting')
        expiry.ordered(expiry.epoch('arm',outer_start),[('finish',v['final_expiry']),('finish',outer_finish)])
        write(a_evidence/'independent-arm-verification.json',v);result_proof=v
        need(g.logical_size((work,raw,evidence),g.root_inventory((work,raw,evidence)))<=g.SCRATCH_MAX,'whole retained workspace conservative scratch cap')
    finally:
        # Original always-cleanup edge. Parent subprocess.run has reaped
        # fixed host child; Docker cleanup must independently establish absence.
        need(container_absent,'container absence unproven: retain opaque input HOLD')
        transport.cleanup(work,end_deadline/1e9)
        copy_immutable(work/'transport-cleanup.json',evidence/'transport-cleanup.json')
    end=time.monotonic_ns();need(intent is not None and result_proof is not None and 0<end-start<=CAP_NS,'bounded full one-arm correctness completion including transport cleanup')
    cleanup=g.unique_json(expiry.read_immutable(work/'transport-cleanup.json'));finish_utc=provider.all_live('finish')
    need(cleanup['opaque_file_absent'] is True and cleanup['held_inode_unlinked'] is True and cleanup['owner_sha256']==intent['owner_sha256'] and cleanup['transport_receipt_sha256']==intent['transport_receipt_sha256'],'exact owned opaque input actually removed')
    expiry.ordered(expiry.epoch('finish',cleanup['expiry_cleanup']),[('finish',finish_utc)])
    out={'kind':'riverbench-typed-correctness-batch-observed-v1','ci':ci,'batch_intent_sha256':g.sha(canon(intent)),'batch_elapsed_ns':end-start,'finish_utc':finish_utc,'cleanup_sha256':g.sha(expiry.read_immutable(work/'transport-cleanup.json')),'arm_normal_sha256':result_proof['actual_normal_return_sha256'],'typed_reference_sha256':intent['typed_reference_sha256'],'performance_claim':False}
    write(evidence/'batch-observed.json',out);print(canon(out).decode(),end='',flush=True)
if __name__=='__main__':main()
