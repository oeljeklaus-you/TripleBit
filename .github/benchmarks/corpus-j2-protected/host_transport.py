"""Exactly one fixed public HTTPS conditional opaque GET; invoked only by reviewed host workflow.
No dataset parsing, helper execution, network within container, or public corpus output."""
import argparse,hashlib,http.client,os,pathlib,ssl,stat,time
import recovery_guard as g
import corpus_provider as provider
import expiry_chain as expiry
import transport_codec as t
DIR='real-transport'
FILE='opaque-diseases.nt.gz'
RECEIPT='transport-receipt.json'
def utc():return provider.all_live('batch')
def stable(s,z):return all(getattr(s,k)==getattr(z,k) for k in ('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns'))
def receipt_identity(s):return {k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')}
def validate(r,ci):
    g.need(type(r) is dict and set(r)=={'kind','ci','url','headers','header_rows','headers_sha256','bytes','compressed_sha256','file_identity','expiry_before','expiry_after','elapsed_ns','framed_eof','one_get','opaque_only'} and r['kind']=='fixed-official-opaque-host-transport-v1' and r['ci']==ci and r['url']==t.URL and type(r['header_rows']) is list and all(type(v) is list and len(v)==2 and type(v[0]) is str and type(v[1]) is str and v[0].lower() in set(t.HEADERS)|{'content-encoding','transfer-encoding'} for v in r['header_rows']) and t.check_headers(200,r['header_rows'])==r['headers'] and r['headers_sha256']==g.sha(g.canon(r['headers'])) and r['bytes']==t.COMPRESSED_SIZE and r['compressed_sha256']==t.COMPRESSED_SHA and r['one_get'] is True and r['opaque_only'] is True and r['framed_eof'] is True,'exact fixed transport receipt')
    z=r['file_identity'];g.need(type(z) is dict and set(z)=={'st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns'} and all(type(v) is int and v>=0 for v in z.values()) and z['st_ino']>0 and z['st_mode']==stat.S_IFREG|0o400 and z['st_size']==t.COMPRESSED_SIZE,'exact owned immutable compressed file identity')
    g.need(type(r['elapsed_ns']) is int and 0<r['elapsed_ns']<120_000_000_000,'bounded host elapsed')
    expiry.ordered(expiry.epoch('batch',r['expiry_before']),[('batch',r['expiry_after'])]);return r
def ci_context():
    ci={k:os.environ[v] for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    g.need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/validation/corpus-uniprot-mandatory-count-sink-expanded-protected-abba-20270101' and ci['run_attempt']=='1' and ci['job']=='corpus-j2-protected-abba' and g.shape(ci['head_sha'],40),'exact host first CI')
    return ci
def download(w):
    import historical_external_review as external
    external.require_authenticated_review()
    ci=ci_context();before=utc();start=time.monotonic_ns()
    root=w/DIR;g.need(not root.exists() and not root.is_symlink(),'fresh fixed opaque transport root');root.mkdir(mode=0o700)
    path=root/FILE;g.need(not path.exists() and not path.is_symlink(),'fresh fixed compressed file')
    conn=None;fd=None;ok=False
    try:
        # Direct HTTPSConnection uses no proxy configuration or redirects.
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);tls.load_verify_locations(cafile='/etc/ssl/certs/ca-certificates.crt')
        g.need(tls.check_hostname and tls.verify_mode==ssl.CERT_REQUIRED,'verified fixed host TLS trust without environment CA override')
        conn=http.client.HTTPSConnection(t.HOST,443,timeout=5,context=tls)
        conn.request('GET',t.PATH,headers={'If-Match':t.HEADERS['etag'],'Accept-Encoding':'identity','Connection':'close','x-amz-checksum-mode':'ENABLED'})
        r=conn.getresponse();rows=[[k,v] for k,v in r.getheaders() if k.lower() in set(t.HEADERS)|{'content-encoding','transfer-encoding'}];headers=t.check_headers(r.status,rows)
        g.need(not r.chunked and r.length==t.COMPRESSED_SIZE,'exact HTTP declared framing')
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        h=hashlib.sha256();n=0
        while n<t.COMPRESSED_SIZE:
            g.need(time.monotonic_ns()-start<120_000_000_000,'host deadline')
            b=r.read(min(t.CHUNK,t.COMPRESSED_SIZE-n));g.need(0<len(b)<=min(t.CHUNK,t.COMPRESSED_SIZE-n),'exact bounded framed read')
            g.need(os.write(fd,b)==len(b),'exact bounded write; no retry');h.update(b);n+=len(b)
        g.need(r.read(1)==b'' and r.length==0 and n==t.COMPRESSED_SIZE and h.hexdigest()==t.COMPRESSED_SHA,'exact framed body EOF length digest')
        os.fchmod(fd,0o400);os.fsync(fd);os.close(fd);fd=None
        rd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:
            s=os.fstat(rd);digest=hashlib.sha256();size=0
            while size<t.COMPRESSED_SIZE:
                b=os.read(rd,min(t.CHUNK,t.COMPRESSED_SIZE-size));g.need(b,'exact opaque readback');digest.update(b);size+=len(b)
            g.need(os.read(rd,1)==b'' and stable(s,os.fstat(rd)) and digest.hexdigest()==t.COMPRESSED_SHA,'exact stable opaque file readback')
        finally:os.close(rd)
        after=utc();rec={'kind':'fixed-official-opaque-host-transport-v1','ci':ci,'url':t.URL,'headers':headers,'header_rows':rows,'headers_sha256':g.sha(g.canon(headers)),'bytes':n,'compressed_sha256':h.hexdigest(),'file_identity':receipt_identity(s),'expiry_before':before,'expiry_after':after,'elapsed_ns':time.monotonic_ns()-start,'framed_eof':True,'one_get':True,'opaque_only':True}
        validate(rec,ci);expiry.write_immutable(root/RECEIPT,expiry.canonical(rec));ok=True
    finally:
        if fd is not None:os.close(fd)
        if conn is not None:conn.close()
        if not ok and path.exists():path.unlink()
def cleanup(w):
    root=w/DIR;path=root/FILE
    if root.exists():
        g.need(root.is_dir() and not root.is_symlink(),'owned transport root cleanup')
        if path.exists() or path.is_symlink():
            s=path.lstat();g.need(stat.S_ISREG(s.st_mode) and not path.is_symlink(),'only exact owned regular transport cleanup')
            path.unlink()
        g.need(not path.exists() and not path.is_symlink(),'actual opaque transport absent')
    # Record even when download/guard held; no raw data in archive.
    rec={'kind':'fixed-opaque-transport-cleanup-v1','ci':ci_context(),'opaque_file_absent':True,'transport_receipt_sha256':g.sha(expiry.read_immutable(root/RECEIPT)) if (root/RECEIPT).exists() else None,'expiry_cleanup':provider.all_live('finish')}
    expiry.write_immutable(w/'transport-cleanup.json',expiry.canonical(rec))
def main():
    a=argparse.ArgumentParser();a.add_argument('--workspace',required=True);a.add_argument('--cleanup',action='store_true');q=a.parse_args();w=pathlib.Path(q.workspace).resolve(strict=True)
    g.need(w.is_dir() and not w.is_symlink(),'canonical owned workspace')
    (cleanup if q.cleanup else download)(w)
if __name__=='__main__':main()
