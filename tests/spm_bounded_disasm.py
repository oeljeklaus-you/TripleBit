"""Static objdump witness only; never executes workload ELF. Pure model tests use only bytes."""
import hashlib,os,selectors,subprocess,time
CAP=2_000_000
ERR_CAP=65536
TIMEOUT_S=120
def need(x,why):
    if not x:raise RuntimeError(why)
def read_record(digest,n,overflow,rc,stderr,cleanup,reason):
    need(type(n) is int and 0<=n<=CAP+1 and type(rc) is int and cleanup is True and type(stderr) is bytes and len(stderr)<=ERR_CAP+1,'exact bounded static witness and cleanup')
    good=reason=='complete' and not overflow and 0<n<=CAP and rc==0 and not stderr
    if good:
        need(type(digest) is str and len(digest)==64,'complete full text hash')
        return {'kind':'expanded-text-v1','status':'COMPLETE','stdout_bytes':n,'stdout_sha256':digest,'cap_bytes':CAP,'returncode':rc,'cleanup_reaped':True,'stderr_bytes':0}
    if reason=='stdout-cap' and overflow:
        need(n==CAP+1 and digest is None and not stderr,'only exact observed cap crossing, no complete digest')
        return {'kind':'expanded-text-v1','status':'UNAVAILABLE_CAP_CROSSED','observed_prefix_bytes':n,'complete_stdout_bytes':None,'complete_stdout_sha256':None,'cap_bytes':CAP,'returncode':rc,'cleanup_reaped':True,'observed_stderr_prefix_bytes':0}
    return {'kind':'expanded-text-v1','status':'HOLD_STATIC_TOOL_FAILURE','observed_prefix_bytes':n,'complete_stdout_bytes':None,'complete_stdout_sha256':None,'cap_bytes':CAP,'returncode':rc,'cleanup_reaped':True,'observed_stderr_prefix_bytes':len(stderr),'reason':reason}
def witness(helper):
    # Exact argv, no helper execution. Static tool only runs as a single owned child.
    start=time.monotonic();sel=selectors.DefaultSelector();h=hashlib.sha256();n=0;err=bytearray();overflow=False;reason='complete'
    child=subprocess.Popen(['/usr/bin/objdump','-drC',str(helper)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True)
    rc=None
    try:
        for f,k in ((child.stdout,'stdout'),(child.stderr,'stderr')):
            os.set_blocking(f.fileno(),False);sel.register(f,selectors.EVENT_READ,k)
        while sel.get_map():
            remaining=TIMEOUT_S-(time.monotonic()-start)
            if remaining<=0:reason='timeout';break
            ready=sel.select(remaining)
            if not ready:reason='timeout';break
            for key,_ in ready:
                limit=(CAP+1-n) if key.data=='stdout' else (ERR_CAP+1-len(err))
                need(limit>0,'exact finite read allowance')
                try:chunk=os.read(key.fileobj.fileno(),min(65536,limit))
                except BlockingIOError:continue
                if not chunk:sel.unregister(key.fileobj);continue
                if key.data=='stdout':
                    n+=len(chunk)
                    if n>CAP:overflow=True;reason='stdout-cap';break
                    h.update(chunk)
                else:
                    err.extend(chunk)
                    if len(err)>ERR_CAP:reason='stderr-cap';break
            if reason!='complete':break
        if reason=='complete':
            remaining=TIMEOUT_S-(time.monotonic()-start)
            if remaining<=0:reason='timeout'
            else:
                try:rc=child.wait(timeout=remaining)
                except subprocess.TimeoutExpired:reason='timeout'
    finally:
        # On any incomplete drain, never read beyond cap. Close pipes and reap exact child.
        if child.poll() is None:child.kill()
        rc=child.wait(timeout=5)
        sel.close();child.stdout.close();child.stderr.close()
    need(child.poll()==rc and type(rc) is int,'exact child cleanup')
    if reason=='complete' and rc!=0:reason='nonzero-exit'
    if reason=='complete' and err:reason='stderr'
    if reason=='complete' and n==0:reason='empty-output'
    return read_record(h.hexdigest() if reason=='complete' else None,n,overflow,rc,bytes(err),True,reason)
if __name__=='__main__':
    x=read_record(hashlib.sha256(b'a').hexdigest(),1,False,0,b'',True,'complete');need(x['status']=='COMPLETE','valid complete model')
    x=read_record(None,CAP+1,True,-9,b'',True,'stdout-cap');need(x['status']=='UNAVAILABLE_CAP_CROSSED' and x['complete_stdout_sha256'] is None and x['complete_stdout_bytes'] is None,'valid bounded overflow model')
    x=read_record(None,10,False,-9,b'',True,'timeout');need(x['status']=='HOLD_STATIC_TOOL_FAILURE','actual failure not overflow success')
    for args in [(None,CAP+2,True,-9,b'',True,'stdout-cap'),('x'*64,CAP+1,True,-9,b'',True,'stdout-cap'),(None,CAP+1,True,-9,b'',False,'stdout-cap')]:
        try:read_record(*args)
        except RuntimeError:pass
        else:raise AssertionError('invalid model accepted')
    print('PURE STATIC WITNESS MODEL PASS, no objdump or native invoked')
