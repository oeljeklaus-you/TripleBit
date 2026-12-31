"""SOURCE HOLD. Exact V4 transport extracted; no entry point or authority adapter. Do not invoke fetch_sealed until reviewed protected controller exists."""
import collections
import datetime
import fcntl
import gzip
import io
import hashlib
import http.client
import json
import os
import re
import resource
import signal
import ssl
import stat
import sys
import time
import urllib.parse
import zlib

REPO_ID=636267741
RELEASE_ID=172628019
ASSET_ID=189165660
HOST="github.com"
SOURCE="/RiverBench/dataset-digital-agenda-indicators/releases/download/v1.0.3/flat_10K.nt.gz"
CDN="release-assets.githubusercontent.com"
CDN_PATH=re.compile(r"/github-production-release-asset/636267741/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
SIZE=435531
MD5="888d8e17eb951d7153479dd03224279c"
SHA1="62a677f3c18cee1b54ad9add4ddf46512552fca1"
RAW_CAP=32*1024*1024
OUTPUT_CAP=1024*1024
AS_SOFT=256*1024*1024
AS_HARD=1024*1024*1024
AGG_RSS=1024*1024*1024
SCRATCH=1280*1024*1024
LINE_CAP=65536
CHUNK=65536
STATEMENTS=82424
LITERAL_COUNTS=(12473,69951,2975,9498)
XSDSTRING="http://www.w3.org/2001/XMLSchema#string"
SCHEME=re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
IRI_BAD=set('<>"{}|^' + chr(96) + '\\')
SIMPLE_ESC={"t":"\t","b":"\b","n":"\n","r":"\r","f":"\f",'"':'"',"'":"'","\\":"\\"}
CONTROL_SIGNALS={signal.SIGALRM,signal.SIGTERM}
STOP_REQUESTED=False
FILENAME=re.compile(r'(?i:attachment;[ \t]*filename=)(?:flat_10K\.nt\.gz|"flat_10K\.nt\.gz")')
QKEYS={"sp","sv","sr","spr","se","rscd","rsct","skoid","sktid","skt","ske","sks","skv","sig","jwt","response-content-disposition","response-content-type"}

class Hold(Exception):
    pass

def need(cond,code):
    if not cond:
        raise Hold(code)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canon(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")

def set_limits():
    out={}
    for name,key,soft,hard in [("AS",resource.RLIMIT_AS,AS_SOFT,AS_HARD),("FSIZE",resource.RLIMIT_FSIZE,OUTPUT_CAP,OUTPUT_CAP),("CORE",resource.RLIMIT_CORE,0,0)]:
        old=resource.getrlimit(key)
        need(all(a==resource.RLIM_INFINITY or a>=b for a,b in zip(old,(soft,hard))),"INHERITED_LIMIT_LOWER")
        resource.setrlimit(key,(soft,hard))
        need(resource.getrlimit(key)==(soft,hard),"LIMIT_READBACK")
        out[name]={"before":list(old),"after":[soft,hard]}
    return out

def framing(status,h,redirect):
    wanted=("location" if redirect else "content-length","content-encoding","transfer-encoding","content-disposition")
    d={k:[] for k in wanted}
    for k,v in h:
        k=k.lower()
        if k in d:
            d[k].append(v)
    need(all(len(v)<=1 for v in d.values()),"HEADER_DUPLICATE")
    need(d["content-encoding"] in ([],["identity"]) and not d["transfer-encoding"],"HEADER_CODING")
    if redirect:
        need(status==302 and len(d["location"])==1,"REDIRECT_STATUS")
        return d["location"][0]
    need(status==200 and d["content-length"]==[str(SIZE)],"FINAL_FRAMING")
    # Exact final filename is required if provider emits disposition; no filename substitution.
    disp=d["content-disposition"]
    if disp:
        need(FILENAME.fullmatch(disp[0]) is not None,"FINAL_FILENAME")
    return {"content_length":SIZE,"content_encoding":"identity","transfer_encoding":None,"content_disposition":bool(disp)}

def signed_continuation(location):
    need(type(location) is str and 0<len(location)<=8192 and all(33<=ord(c)<=126 for c in location),"REDIRECT_URL")
    u=urllib.parse.urlsplit(location)
    need(u.scheme=="https" and u.netloc==CDN and u.hostname==CDN and u.username is None and u.password is None and u.port is None and not u.fragment and CDN_PATH.fullmatch(u.path) and u.query,"REDIRECT_ORIGIN_PATH")
    need(re.search(r"%(?![0-9a-fA-F]{2})",u.query) is None,"REDIRECT_PERCENT")
    raw_fields=u.query.split("&")
    need(len(raw_fields)<=24 and ";" not in u.query and all("=" in f and f.partition("=")[0] in QKEYS and bool(f.partition("=")[2]) for f in raw_fields),"REDIRECT_RAW_QUERY_KEYS")
    pairs=urllib.parse.parse_qsl(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=24,encoding="utf-8",errors="strict")
    q=dict(pairs)
    need(len(q)==len(pairs) and all(q.values()) and set(q)<=QKEYS and {"sp","sr","spr","se","sig"}<=set(q),"REDIRECT_QUERY_KEYS")
    need(q["sp"]=="r" and q["sr"]=="b" and q["spr"]=="https" and len(q["sig"])<=256 and all(len(v)<=4096 and not any(ord(c)<32 or ord(c)==127 or c in "&#?" for c in v) for v in q.values()),"REDIRECT_QUERY_SCOPE")
    names=[q[k] for k in ("rscd","response-content-disposition") if k in q]
    need(names and all(FILENAME.fullmatch(x) is not None for x in names),"REDIRECT_FILENAME")
    # Returned target is deliberately never emitted in a receipt or error.
    return u.path+"?"+u.query

def bounded_deadline(end):
    left=end-time.monotonic()
    need(left>0 and not STOP_REQUESTED and signal.SIGTERM not in signal.sigpending(),"BODY_DEADLINE_OR_TERM")
    return min(5.0,left)

def connect(host,path,end):
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    need(tls.check_hostname and tls.verify_mode==ssl.CERT_REQUIRED,"FIXED_TLS_TRUST")
    c=http.client.HTTPSConnection(host,443,timeout=bounded_deadline(end),context=tls)
    try:
        c.request("GET",path,headers={"User-Agent":"TripleBit-fixed-byte-qualification/1","Accept-Encoding":"identity","Connection":"close"})
        r=c.getresponse()
        bounded_deadline(end)
        return c,r
    except BaseException:
        c.close()
        raise

def fd_identity(s):
    return {k:getattr(s,k) for k in ("st_dev","st_ino","st_mode","st_size","st_uid","st_gid","st_nlink")}

def read_exact(fd):
    h=hashlib.sha256()
    data=bytearray()
    while len(data)<SIZE:
        b=os.read(fd,min(CHUNK,SIZE-len(data)))
        need(bool(b),"CUSTODY_READ_SHORT")
        h.update(b)
        data.extend(b)
    need(os.read(fd,1)==b"","CUSTODY_READ_EXTRA")
    return data,h.hexdigest()

def fetch_sealed(end):
    c=r=None
    rw=ro=None
    keep=False
    try:
        c,r=connect(HOST,SOURCE,end)
        location=framing(r.status,r.getheaders(),True)
        path=signed_continuation(location)
        c.close()
        c=r=None
        c,r=connect(CDN,path,end)
        hdr=framing(r.status,r.getheaders(),False)
        need(r.length==SIZE and not r.chunked,"FINAL_DECLARED")
        rw=os.memfd_create("riverbench-byte-qualification",os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        hs=[hashlib.md5(usedforsecurity=False),hashlib.sha1(usedforsecurity=False),hashlib.sha256()]
        n=0
        while n<SIZE:
            bounded_deadline(end)
            if c.sock is not None:
                c.sock.settimeout(bounded_deadline(end))
            b=r.read(min(CHUNK,SIZE-n))
            need(0<len(b)<=min(CHUNK,SIZE-n),"BODY_SHORT")
            need(os.write(rw,b)==len(b),"CUSTODY_WRITE")
            n+=len(b)
            for h in hs:
                h.update(b)
        need(r.read(1)==b"" and r.length==0 and n==SIZE,"BODY_EOF")
        need(hs[0].hexdigest()==MD5 and hs[1].hexdigest()==SHA1,"PUBLISHER_DIGEST")
        os.fchmod(rw,0o400)
        seals=fcntl.F_SEAL_SEAL|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_GROW|fcntl.F_SEAL_WRITE
        fcntl.fcntl(rw,fcntl.F_ADD_SEALS,seals)
        need(fcntl.fcntl(rw,fcntl.F_GET_SEALS)==seals,"CUSTODY_SEALS")
        s=os.fstat(rw)
        ro=os.open("/proc/self/fd/"+str(rw),os.O_RDONLY|os.O_CLOEXEC|os.O_NONBLOCK)
        need(fd_identity(s)==fd_identity(os.fstat(ro)) and s.st_size==SIZE and s.st_uid==os.getuid() and s.st_nlink==0 and stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o400 and (fcntl.fcntl(ro,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_RDONLY and fcntl.fcntl(ro,fcntl.F_GET_SEALS)==seals,"CUSTODY_RO")
        os.close(rw)
        rw=None
        c.close()
        c=r=None
        data,digest=read_exact(ro)
        need(digest=="bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f" and digest==hs[2].hexdigest() and fd_identity(s)==fd_identity(os.fstat(ro)) and fcntl.fcntl(ro,fcntl.F_GET_SEALS)==seals,"CUSTODY_STABLE")
        keep=True
        return ro,data,{"initial_https":HOST+SOURCE,"redirect_host":CDN,"redirect_repo_id":REPO_ID,"redirect_count":1,"requests":2,"response":hdr,"size":SIZE,"publisher_md5":MD5,"publisher_sha1":SHA1,"actual_sha256":digest,"sealed_file":fd_identity(s),"seals":seals,"read_only":True,"readback_sha256":digest,"signed_url_recorded":False}
    finally:
        if c is not None:
            c.close()
        if rw is not None:
            os.close(rw)
        if ro is not None and not keep:
            os.close(ro)


# Pure bounded decompress from already verified packed bytes. No standalone GET or raw output file.
def pinned_raw(data,end):
    need(type(data) in (bytes,bytearray) and len(data)==SIZE and sha(data)=="bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f","COMPRESSED_PIN")
    raw=bytearray();z=zlib.decompressobj(16+zlib.MAX_WBITS)
    for i in range(0,len(data),CHUNK):
        b=bytes(data[i:i+CHUNK]);need(not z.eof,"GZIP_TRAILING")
        while b:
            before=len(b);out=z.decompress(b,min(CHUNK,RAW_CAP+1-len(raw)));raw.extend(out)
            need(len(raw)<=RAW_CAP and not z.unused_data,"GZIP_CAP_OR_TRAILING")
            b=z.unconsumed_tail
            need(len(b)<before or bool(out),"GZIP_PROGRESS");bounded_deadline(end)
    need(z.eof and not z.unused_data and not z.unconsumed_tail and len(raw)==20343535 and sha(raw)=="c59cdd427a869ad4708ed069214b75d6285ad39db976994626a1fab1f154aad7","RAW_PIN")
    h=hashlib.sha256();n=0
    with gzip.GzipFile(fileobj=io.BytesIO(data),mode="rb") as f:
        while True:
            bounded_deadline(end);b=f.read(min(CHUNK,RAW_CAP+1-n))
            if not b:break
            n+=len(b);need(n<=RAW_CAP,"SECOND_CAP");h.update(b)
    need(n==len(raw) and h.hexdigest()==sha(raw),"SECOND_RAW_PIN")
    return bytes(raw)
# No controller integration. Original V4 CI identity is not admitted or reused here.
# Original native FD198 sealed raw handoff, G+EOF, group cleanup and provider/approval adapter are
# intentionally unimplemented here. No raw fd creation or granting utility; integration HOLD.
