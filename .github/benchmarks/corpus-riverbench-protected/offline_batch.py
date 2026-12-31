"""Independent raw one-arm typed correctness verifier. Never fetches, runs native, or writes receipts."""
import pathlib,re,math
import recovery_guard as g,expiry_chain as expiry,arm_authority as arm,river_offline_verify as offline
import corpus_provider as provider,host_transport as transport
import historical_external_review as external
import timed_batch_receipt as timed_batch
def need(x,m):g.need(x,m)
def read(root,n):return expiry.read_immutable(root/n,g.MIB,allow_empty=True)
def record(root,n):
    b=read(root,n);x=g.unique_json(b);need(b==expiry.canonical(x),'exact canonical external record');return x
def verify(root,provider_root,ci,source):
    root=pathlib.Path(root);raw=pathlib.Path(provider_root)
    from historical_artifact_bound import allowed,inspect
    leaves,dirs=allowed();need(inspect(root)[0]==len(leaves) and {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==leaves,'exact closed whole successful ABBA artifact')
    context=external.require_authenticated_review()
    g.need(read(root,external.NAME)==context['raw'] and ci==context['record']['ci'] and source==context['runtime']['source_set_sha256'],'exact actual batch runtime source receipt')
    intent=record(root,'batch-intent.json');ish=g.sha(read(root,'batch-intent.json'))
    need(set(intent)=={'kind','ci','order','runtime_source_sha256','source_set_sha256','provider_sha256','transport_receipt_sha256','image_id','current_benign_authority','current_kernel_qualification','batch_start_utc','batch_start_monotonic_ns','owner_sha256','typed_reference_sha256','performance_claim'} and intent['kind']=='riverbench-historical-timed-batch-intent-v1' and intent['ci']==ci and intent['order']==list(timed_batch.ORDER) and intent['runtime_source_sha256']==context['sha256'] and intent['source_set_sha256']==source and intent['current_benign_authority']==18296255932 and intent['current_kernel_qualification']==18297405093 and re.fullmatch(r'sha256:[0-9a-f]{64}',intent['image_id']) and type(intent['batch_start_monotonic_ns']) is int and intent['batch_start_monotonic_ns']>0 and intent['performance_claim'] is False,'exact immutable batch intent')
    p=read(root,'corpus-provider.json');t=read(root,'transport-receipt.json')
    need(g.sha(p)==intent['provider_sha256'] and g.sha(t)==intent['transport_receipt_sha256'] and read(root,'corpus-provider-sha.txt')==(g.sha(p)+'\n').encode(),'exact batch shared provider and transport')
    owner=read(root,'opaque-owner.json');provider.verify_compact_proof(p);tr=transport.validate(g.unique_json(t),ci,owner)
    need(t==expiry.canonical(tr) and intent['owner_sha256']==g.sha(owner)==tr['owner_sha256'] and intent['typed_reference_sha256']==tr['reference_sha256'],'exact shared transport and typed reference')
    provider.verify_owner_receipt(owner,tr,ci)
    last=expiry.epoch('batch',intent['batch_start_utc']);previous=[];timed_arms=[];fresh_bindings=[];elapsed=0;last_mono=intent['batch_start_monotonic_ns'];cids=set()
    for i in range(4):
        q=root/('arm'+str(i));names=offline.required_receipts()
        want=names|{'container.stdout','container.stderr','container-return.json','independent-arm-verification.json'}
        need({str(f.relative_to(q)) for f in q.rglob('*') if f.is_file()}==want,'exact independently observed raw arm inventory')
        files={n:read(q,n) for n in names}
        need(files['corpus-provider.json']==p and files[external.NAME]==context['raw'] and files['real-transport/transport-receipt.json']==t and files['real-transport/opaque-owner.json']==owner and files['batch-intent.json']==read(root,'batch-intent.json') and all(files[n]==read(root,n) for n,_ in expiry.PRE[:12]),'exact shared immutable prechain per arm')
        c=g.unique_json(files[arm.COORD]);need(arm.verify(c,ci,source,g.sha(p),g.sha(t),tr['reference_sha256'],context['sha256'],ish,i)==c and c['index']==i and c['batch_intent_sha256']==ish,'exact fresh serial arm coordinate')
        r=record(q,'container-return.json');out=read(q,'container.stdout');err=read(q,'container.stderr')
        need(set(r)=={'kind','coordinate','returncode','stdout_sha256','stderr_sha256','elapsed_ns','start_monotonic_ns','finish_monotonic_ns','start_utc','finish_utc','container_owned_cleanup','retained_roles'} and r['kind']=='fixed-riverbench-external-container-return-v1' and r['coordinate']==c and type(r['returncode']) is int and r['returncode']==0 and out==files['corpus-controller-normal-return.json'] and err==b'' and r['stdout_sha256']==g.sha(out) and r['stderr_sha256']==g.sha(err) and type(r['elapsed_ns']) is int and 0<r['elapsed_ns']<180_000_000_000,'strict actual external normal bounded return')
        need(type(r['start_monotonic_ns']) is int and type(r['finish_monotonic_ns']) is int and last_mono<=r['start_monotonic_ns']<r['finish_monotonic_ns'] and r['finish_monotonic_ns']-r['start_monotonic_ns']==r['elapsed_ns'],'same-host serial monotonic nonoverlap')
        last_mono=r['finish_monotonic_ns']
        clean=r['container_owned_cleanup'];need(set(clean)=={'cid','owned_before','owned_after'} and re.fullmatch(r'[0-9a-f]{64}',clean['cid'] or '') and clean['owned_before']==[] and clean['owned_after']==[],'normal --rm container exactly absent')
        need(clean['cid'] not in cids,'four distinct observed container IDs');cids.add(clean['cid'])
        v=offline.verify_files(files,ci,c,raw)
        need(v==record(q,'independent-arm-verification.json') and v['actual_normal_return_sha256']==g.sha(out) and 0<v['guard_elapsed_s']<=v['launcher_elapsed_s'] and math.ceil(v['launcher_elapsed_s']*1e9)<=r['elapsed_ns'],'exact independently recomputed raw arm result and guard/launcher/container elapsed nesting')
        last=expiry.ordered(last,[('arm',g.unique_json(files['expiry-host-before-container.json'])),('arm',r['start_utc']),('arm',g.unique_json(files['expiry-before-approval.json'])),('finish',v['final_expiry']),('finish',r['finish_utc'])])
        fresh_bindings.append(timed_batch.fresh_arm_binding(files,c,r['retained_roles']));need(timed_batch.fresh_sequence(fresh_bindings,complete=False),'fresh per-arm raw product/benign terminal approval and retained identities')
        elapsed+=r['elapsed_ns'];previous.append(v['actual_normal_return_sha256']);timed_arms.append({'index':i,'role':c['role'],'stdout':files['corpus-probe-run1/native.stdout'],'stderr':files['corpus-probe-run1/native.stderr'],'g_to_exit_s':v['g_to_exit_s'],'verified_timing':v['receipt']['timed_receipt']})
    cleanup=record(root,'transport-cleanup.json');final=record(root,'batch-observed.json')
    need(set(cleanup)=={'kind','ci','opaque_file_absent','held_inode_unlinked','host_root_observed','owner_sha256','transport_receipt_sha256','expiry_cleanup'} and cleanup['kind']=='riverbench-fixed-opaque-transport-cleanup-v1' and cleanup['ci']==ci and cleanup['opaque_file_absent'] is True and cleanup['held_inode_unlinked'] is True and cleanup['host_root_observed'] is True and cleanup['owner_sha256']==g.sha(owner) and cleanup['transport_receipt_sha256']==g.sha(t),'exact observed host opaque cleanup')
    expiry.ordered(last,[('finish',cleanup['expiry_cleanup']),('finish',final['finish_utc'])])
    b=final['batch_elapsed_ns'];need(type(b) is int and elapsed<=b<=720_000_000_000,'actual nonoverlapping serial wall lower bound and aggregate cap')
    finish=final['batch_finish_monotonic_ns'];need(type(finish) is int and last_mono<=finish and 0<finish-intent['batch_start_monotonic_ns']<=b,'serial arm end before actual whole batch finish')
    need(timed_batch.fresh_sequence(fresh_bindings),'all four verified fresh arm bindings')
    held_final=[b['retained'] for b in fresh_bindings];need(final['final_retained_roles']==held_final,'all retained role files bound to observed whole batch final recheck')
    timing=timed_batch.verify_batch(timed_arms)
    expected={'kind':'riverbench-historical-timed-batch-observed-v1','ci':ci,'batch_intent_sha256':ish,'batch_elapsed_ns':b,'finish_utc':final['finish_utc'],'cleanup_sha256':g.sha(read(root,'transport-cleanup.json')),'arm_normal_sha256':previous,'batch_finish_monotonic_ns':finish,'timing':timing,'fresh_arm_bindings':fresh_bindings,'final_retained_roles':held_final,'typed_reference_sha256':tr['reference_sha256'],'performance_claim':False}
    need(read(root,'batch-observed.json')==expiry.canonical(expected),'exact raw recomputed typed timed batch including fresh retained arm bindings')
    return final
