"""RiverBench host custody adapter, source only.
Operational admission remains tied to independently reviewed external/provider modules.
One fixed child acquisition and one fixed parent cleanup; no arbitrary path/URL.
"""
import argparse,hashlib,os,pathlib,signal,stat,time
import recovery_guard as g
import corpus_provider as provider
import expiry_chain as expiry
import river_reference_binding as reference
import opaque_custody as custody
import opaque_owner_handoff as ownership
import fixed_transport as transport
import historical_external_review as external
DIR=custody.DIR
FILE=custody.FILE
OWNER=custody.OWNER
RECEIPT=custody.RECEIPT
def ci_context():
    ci={k:os.environ[v] for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    g.need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/validation/corpus-riverbench-typed-historical-old-protected-correctness-20270101' and ci['run_attempt']=='1' and ci['job']=='corpus-riverbench-protected-correctness' and g.shape(ci['head_sha'],40),'exact host first CI')
    return ci
def stopped(signum,frame):
    # Never raise asynchronously: a second TERM/ALRM cannot jump over cleanup.
    custody.STOP_REQUESTED=True
    transport.STOP_REQUESTED=True
def validate(r,ci,owner_raw=None):
    reference.validate_host_transport(r,ci)
    if owner_raw is not None:
        g.need(type(owner_raw) is bytes and g.sha(owner_raw)==r['owner_sha256'],'same durable owner bytes')
    expiry.ordered(expiry.epoch('batch',r['expiry_before']),[('batch',r['expiry_after'])])
    return r
def readonly_owner(state,ci,deadline):
    # Reserve payload and owner under immediate exclusive held-inode capture.
    # No compressed body may be written until the owner record is durably read back.
    own=custody.capture_leaf(state,OWNER,deadline)
    leaf=custody.capture_leaf(state,FILE,deadline)
    raw=ownership.build_owner(ci,state.dirpin,own['pin'],leaf['pin'])
    custody.write_captured(state,OWNER,raw,g.sha(raw),16384,deadline)
    os.fsync(state.root);custody.tick(deadline)
    ownership.validate_owner(raw,ci,state.dirpin,custody.identity(os.fstat(own['fd'])),custody.identity(os.fstat(leaf['fd'])))
    return raw
def download(w):
    external.require_authenticated_review()
    ci=ci_context()
    start=time.monotonic_ns();deadline=start/1e9+120.0
    body_deadline=deadline-5.0
    previous={sig:signal.signal(sig,stopped) for sig in (signal.SIGALRM,signal.SIGTERM)}
    signal.setitimer(signal.ITIMER_REAL,max(.001,body_deadline-time.monotonic()))
    parent=None;state=None;ro=None;first=None;committed=False
    try:
        host_limits=transport.set_limits()
        before=provider.all_live('batch');custody.tick(body_deadline)
        parent=os.open(w,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);state=custody.State(parent)
        custody.capture_root(state,body_deadline)
        owner_raw=readonly_owner(state,ci,body_deadline)
        ro,packed_raw,acq=transport.fetch_sealed(body_deadline)
        packed=bytes(packed_raw);del packed_raw
        g.need(acq['size']==custody.SIZE and acq['actual_sha256']==acq['readback_sha256']==custody.SHA,'exact V4 sealed acquisition')
        file_id=custody.write_captured(state,FILE,packed,custody.SHA,custody.SIZE,body_deadline)
        raw=transport.pinned_raw(packed,body_deadline)
        ref=reference.build_reference(packed,raw);del raw,packed
        custody.tick(body_deadline)
        os.close(ro);ro=None
        after=provider.all_live('batch');custody.tick(body_deadline)
        rec={'kind':'riverbench-fixed-opaque-host-transport-v1','ci':ci,'repo_id':transport.REPO_ID,'release_id':transport.RELEASE_ID,'asset_id':transport.ASSET_ID,'source':acq['initial_https'],'response':acq['response'],'redirect_host':acq['redirect_host'],'requests':acq['requests'],'redirect_count':acq['redirect_count'],'compressed_size':custody.SIZE,'compressed_sha256':custody.SHA,'readback_sha256':acq['readback_sha256'],'file_identity':file_id,'reference':ref,'reference_sha256':g.sha(reference.canonical(ref)),'expiry_before':before,'expiry_after':after,'elapsed_ns':time.monotonic_ns()-start,'framed_eof':True,'opaque_only':True,'signed_url_recorded':False,'owner_sha256':g.sha(owner_raw),'host_limits':host_limits,'host_hwm_bytes':transport.resource.getrusage(transport.resource.RUSAGE_SELF).ru_maxrss*1024,'acquisition':{k:acq[k] for k in ('sealed_file','seals','read_only','publisher_md5','publisher_sha1')}}
        validate(rec,ci,owner_raw)
        rb=reference.canonical(rec);custody.write_leaf(state,RECEIPT,rb,g.sha(rb),g.MIB,body_deadline)
        os.fsync(state.root);custody.tick(body_deadline)
        custody.check_root(state)
        g.need(set(os.listdir(state.root))=={OWNER,FILE,RECEIPT},'closed host custody inventory')
        custody.tick(body_deadline)
        committed=True
    except BaseException as err:
        first=err
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        if ro is not None:
            try:os.close(ro)
            except OSError as err:first=first or err;committed=False
        if state is not None:
            if not committed or custody.STOP_REQUESTED:
                result=custody.abort(state,deadline)
                if not result['clean']:first=first or RuntimeError('HOST_CUSTODY_CLEANUP_HOLD')
                committed=False
            else:
                # Successful handoff: close exact owned descriptors, retain names.
                for item in state.files.values():
                    try:os.close(item['fd'])
                    except OSError as err:first=first or err
                try:os.close(state.root)
                except OSError as err:first=first or err
        if parent is not None:
            try:os.close(parent)
            except OSError as err:first=first or err
        # A late signal after child handoff cannot be called success. Parent
        # always reaps and performs exact durable-owner cleanup on HOLD.
        if first is None and (not committed or custody.STOP_REQUESTED or time.monotonic()>=deadline):
            first=RuntimeError('HOST_HANDOFF_FINAL_HOLD')
        for sig,old in previous.items():signal.signal(sig,old)
    if first is not None:raise RuntimeError('RIVERBENCH_HOST_TYPED_CUSTODY_HOLD') from None

def exact_open(parent,name,kind,mode):
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
    if kind==stat.S_IFDIR:flags|=os.O_DIRECTORY
    fd=os.open(name,flags,dir_fd=parent)
    try:
        st=os.fstat(fd);n=os.stat(name,dir_fd=parent,follow_symlinks=False)
        pin=custody.identity(st)
        g.need(pin==custody.identity(n) and stat.S_IFMT(st.st_mode)==kind and stat.S_IMODE(st.st_mode) in mode and st.st_uid==os.getuid() and (kind!=stat.S_IFREG or st.st_nlink==1),'exact held named inode')
        return fd,pin
    except BaseException:
        os.close(fd);raise
def read_small(fd,maximum):
    a=os.fstat(fd);g.need(0<a.st_size<=maximum,'bounded immutable metadata')
    out=bytearray()
    while len(out)<a.st_size:
        chunk=os.read(fd,min(65536,a.st_size-len(out)))
        g.need(bool(chunk),'exact metadata read');out.extend(chunk)
    g.need(os.read(fd,1)==b'' and custody.file_identity(a)==custody.file_identity(os.fstat(fd)),'stable exact metadata EOF')
    return bytes(out)
def cleanup(w,deadline):
    # Invoked only by original parent after exact child/container normal or HOLD
    # reaping. Never signal, remove unknown objects, or recursively delete.
    ci=ci_context();parent=os.open(w,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    opened=[];owner_digest=None;transport_digest=None;unlinked=False;had_root=False
    try:
        g.need(time.monotonic()<deadline,'cleanup admission deadline')
        try:d,dp=exact_open(parent,DIR,stat.S_IFDIR,{0o700})
        except FileNotFoundError:d=None
        if d is not None:
            had_root=True;opened.append(d)
            names=set(os.listdir(d));g.need(names<={OWNER,FILE,RECEIPT},'closed transport inventory')
            if FILE in names:
                g.need(OWNER in names,'unknown compressed inode: do not unlink')
                o,op=exact_open(d,OWNER,stat.S_IFREG,{0o400});opened.append(o)
                p,pp=exact_open(d,FILE,stat.S_IFREG,{0o600,0o400});opened.append(p)
                owner_raw=read_small(o,16384);owner_digest=g.sha(owner_raw)
                ownership.validate_owner(owner_raw,ci,dp,op,pp)
                if RECEIPT in names:
                    rf,rpin=exact_open(d,RECEIPT,stat.S_IFREG,{0o400});opened.append(rf)
                    rr=read_small(rf,g.MIB);v=validate(g.unique_json(rr),ci,owner_raw)
                    g.need(rr==reference.canonical(v) and v['file_identity']==custody.file_identity(os.fstat(p)),'exact retained transport inode')
                    transport_digest=g.sha(rr)
                # Exact current identity immediately before single unlink.
                g.need(time.monotonic()<deadline and pp==custody.identity(os.fstat(p))==custody.identity(os.stat(FILE,dir_fd=d,follow_symlinks=False)) and dp==custody.identity(os.fstat(d))==custody.identity(os.stat(DIR,dir_fd=parent,follow_symlinks=False)),'same owned compressed inode at unlink')
                os.unlink(FILE,dir_fd=d)
                g.need(os.fstat(p).st_nlink==0,'held compressed inode unlink witness')
                unlinked=True
            try:os.stat(FILE,dir_fd=d,follow_symlinks=False)
            except FileNotFoundError:pass
            else:raise RuntimeError('OPAQUE_NAME_REMAINS')
        g.need(time.monotonic()<deadline,'cleanup final deadline')
    finally:
        for fd in reversed(opened):os.close(fd)
        os.close(parent)
    # Owner and metadata stay (no corpus in any evidence); no unknown path removal.
    rec={'kind':'riverbench-fixed-opaque-transport-cleanup-v1','ci':ci,'opaque_file_absent':True,'held_inode_unlinked':unlinked,'host_root_observed':had_root,'owner_sha256':owner_digest,'transport_receipt_sha256':transport_digest,'expiry_cleanup':provider.all_live('finish')}
    g.need(time.monotonic()<deadline,'cleanup receipt deadline')
    expiry.write_immutable(w/'transport-cleanup.json',expiry.canonical(rec))
    g.need(time.monotonic()<deadline,'cleanup receipt final deadline')
    return rec

def main():
    # This source remains nonlaunchable until the exact external/provider
    # adapter verifies independently observed root approval and renewed source.
    external.require_authenticated_review()
    a=argparse.ArgumentParser();a.add_argument('--workspace',required=True);q=a.parse_args()
    w=pathlib.Path(q.workspace).resolve(strict=True)
    g.need(w.is_dir() and not w.is_symlink() and w==pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'j2-protected-batch','exact fixed canonical host workspace')
    download(w)
if __name__=='__main__':main()
