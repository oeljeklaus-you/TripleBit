"""Independent raw four-arm batch verifier. Never fetches, runs native, or writes receipts."""
import pathlib,re,math
import recovery_guard as g,expiry_chain as expiry,arm_authority as arm,offline_verify as offline
import corpus_provider as provider,host_transport as transport,batch_compare as compare
import historical_external_review as external
def need(x,m):g.need(x,m)
def read(root,n):return expiry.read_immutable(root/n,g.MIB,allow_empty=True)
def record(root,n):
    b=read(root,n);x=g.unique_json(b);need(b==expiry.canonical(x),'exact canonical external record');return x
def verify(root,provider_root,ci,source):
    root=pathlib.Path(root);raw=pathlib.Path(provider_root)
    context=external.require_authenticated_review()
    g.need(read(root,external.NAME)==context['raw'] and ci==context['record']['ci'] and source==context['runtime']['source_set_sha256'],'exact actual batch runtime source receipt')
    intent=record(root,'batch-intent.json');ish=g.sha(read(root,'batch-intent.json'))
    need(set(intent)=={'kind','ci','order','runtime_source_sha256','source_set_sha256','provider_sha256','transport_receipt_sha256','image_id','current_benign_authority','current_kernel_qualification','batch_start_utc','batch_start_monotonic_ns'} and intent['kind']=='mandatory-count-sink-batch-intent-v1' and intent['ci']==ci and intent['order']==list(arm.ORDER) and intent['runtime_source_sha256']==context['sha256'] and intent['source_set_sha256']==source and intent['current_benign_authority']==18296255932 and intent['current_kernel_qualification']==18297405093 and re.fullmatch(r'sha256:[0-9a-f]{64}',intent['image_id']) and type(intent['batch_start_monotonic_ns']) is int and intent['batch_start_monotonic_ns']>0,'exact immutable batch intent')
    p=read(root,'corpus-provider.json');t=read(root,'transport-receipt.json')
    need(g.sha(p)==intent['provider_sha256'] and g.sha(t)==intent['transport_receipt_sha256'] and read(root,'corpus-provider-sha.txt')==(g.sha(p)+'\n').encode(),'exact batch shared provider and transport')
    provider.verify_compact_proof(p);need(transport.validate(g.unique_json(t),ci)==g.unique_json(t),'exact shared transport')
    last=expiry.epoch('batch',intent['batch_start_utc']);previous=None;arms=[];elapsed=0;prior_mono=intent['batch_start_monotonic_ns'];batch_mono=prior_mono;seen_cids=set()
    for i in range(4):
        q=root/('arm'+str(i));names=offline.required_receipts()
        want=names|{'container.stdout','container.stderr','container-return.json','independent-arm-verification.json'}
        need({str(f.relative_to(q)) for f in q.rglob('*') if f.is_file()}==want,'exact independently observed raw arm inventory')
        files={n:read(q,n) for n in names}
        need(files['corpus-provider.json']==p and files[external.NAME]==context['raw'] and files['real-transport/transport-receipt.json']==t and all(files[n]==read(root,n) for n,_ in expiry.PRE[:12]),'exact shared immutable prechain per arm')
        c=g.unique_json(files[arm.COORD]);need(arm.verify(c,ci,source,g.sha(p),g.sha(t))==c and c['index']==i and c['batch_intent_sha256']==ish and c['previous_arm_normal_sha256']==previous,'exact fresh serial arm coordinate')
        r=record(q,'container-return.json');out=read(q,'container.stdout');err=read(q,'container.stderr')
        need(set(r)=={'kind','coordinate','returncode','stdout_sha256','stderr_sha256','elapsed_ns','arm_start_monotonic_ns','arm_finish_monotonic_ns','start_utc','finish_utc','container_owned_cleanup'} and r['kind']=='fixed-j2-external-container-return-v1' and r['coordinate']==c and type(r['returncode']) is int and r['returncode']==0 and out==files['corpus-controller-normal-return.json'] and err==b'' and r['stdout_sha256']==g.sha(out) and r['stderr_sha256']==g.sha(err) and type(r['elapsed_ns']) is int and 0<r['elapsed_ns']<180_000_000_000,'strict actual external normal bounded return')
        start,finish=r['arm_start_monotonic_ns'],r['arm_finish_monotonic_ns'];need(type(start) is int and type(finish) is int and 0<=batch_mono<=prior_mono<=start<finish<=((1<<64)-1) and start-batch_mono<=720_000_000_000-180_000_000_000 and finish-batch_mono<720_000_000_000 and finish-start==r['elapsed_ns'],'exact full arm budget and serial actual monotonic bounds');prior_mono=finish
        clean=r['container_owned_cleanup'];need(set(clean)=={'cid','owned_before','owned_after'} and re.fullmatch(r'[0-9a-f]{64}',clean['cid'] or '') and clean['owned_before']==[] and clean['owned_after']==[],'normal --rm container exactly absent')
        cid=clean['cid'];need(type(cid) is str and cid not in seen_cids,'fresh distinct actual normal container CID');seen_cids.add(cid)
        v=offline.verify_files(files,ci,c,raw)
        need(v==record(q,'independent-arm-verification.json') and v['actual_normal_return_sha256']==g.sha(out) and 0<v['guard_elapsed_s']<=v['launcher_elapsed_s'] and math.ceil(v['launcher_elapsed_s']*1e9)<=r['elapsed_ns'],'exact independently recomputed raw arm result and guard/launcher/container elapsed nesting')
        last=expiry.ordered(last,[('arm',g.unique_json(files['expiry-host-before-container.json'])),('arm',r['start_utc']),('arm',g.unique_json(files['expiry-before-approval.json'])),('finish',v['final_expiry']),('finish',r['finish_utc'])])
        elapsed+=r['elapsed_ns'];previous=v['actual_normal_return_sha256'];m=v['receipt'];m['charged_peak_rss_bytes']=v['charged_peak_rss_bytes'];arms.append({'coordinate':c,'receipt':m})
    cleanup=record(root,'transport-cleanup.json');final=record(root,'batch-observed.json')
    need(set(cleanup)=={'kind','ci','opaque_file_absent','transport_receipt_sha256','expiry_cleanup'} and cleanup['kind']=='fixed-opaque-transport-cleanup-v1' and cleanup['ci']==ci and cleanup['opaque_file_absent'] is True and cleanup['transport_receipt_sha256']==g.sha(t),'exact observed host opaque cleanup')
    expiry.ordered(last,[('finish',cleanup['expiry_cleanup']),('finish',final['finish_utc'])])
    b=final['batch_elapsed_ns'];need(type(b) is int and max(elapsed,prior_mono-batch_mono)<=b<=720_000_000_000,'actual nonoverlapping serial wall lower bound and aggregate cap')
    expected={'kind':'mandatory-count-sink-batch-observed-v1','ci':ci,'batch_intent_sha256':ish,'batch_elapsed_ns':b,'finish_utc':final['finish_utc'],'cleanup_sha256':g.sha(read(root,'transport-cleanup.json')),'last_arm_normal_sha256':previous,'comparison':compare.decision(arms,b)}
    need(final==expected,'independent comparison matches actual raw source result')
    return final
