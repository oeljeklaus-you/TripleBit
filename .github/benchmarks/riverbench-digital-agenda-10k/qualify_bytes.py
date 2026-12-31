"""Non-native one fixed public asset byte/lexical qualification; never executes a database."""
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
CDN_PATH=re.compile(r"/github-production-release-asset-2e65be/636267741/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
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
BRANCH="refs/heads/validation/riverbench-digital-agenda-10k-byte-qualification-v3-20261231"
JOB="riverbench-byte-qualification"
XSDSTRING="http://www.w3.org/2001/XMLSchema#string"
SCHEME=re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
IRI_BAD=set('<>"{}|^' + chr(96) + '\\')
SIMPLE_ESC={"t":"\t","b":"\b","n":"\n","r":"\r","f":"\f",'"':'"',"'":"'","\\":"\\"}
CONTROL_SIGNALS={signal.SIGALRM,signal.SIGTERM}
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

def ci_context():
    e=os.environ
    r={k:e.get(v,"") for k,v in [("run_id","GITHUB_RUN_ID"),("run_attempt","GITHUB_RUN_ATTEMPT"),("head_sha","GITHUB_SHA"),("job","GITHUB_JOB"),("source_tree","TRIPLEBIT_SOURCE_TREE"),("source_parent","TRIPLEBIT_SOURCE_PARENT")]}
    need(e.get("GITHUB_ACTIONS")=="true" and e.get("GITHUB_REF")==BRANCH and e.get("GITHUB_EVENT_NAME")=="push" and r["run_attempt"]=="1" and r["job"]==JOB and re.fullmatch(r"[1-9][0-9]{0,19}",r["run_id"]) and re.fullmatch(r"[0-9a-f]{40}",r["head_sha"]) and re.fullmatch(r"[0-9a-f]{40}",r["source_tree"]) and r["source_parent"]=="c488ccf8c06819e51d739878225f368909c0ad56" and e.get("TRIPLEBIT_PUSH_CREATED")=="true" and e.get("TRIPLEBIT_PUSH_BEFORE")=="0"*40,"CI_SCOPE")
    return r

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
    need(left>0 and signal.SIGTERM not in signal.sigpending(),"BODY_DEADLINE_OR_TERM")
    return min(5.0,left)

def connect(host,path,end):
    c=http.client.HTTPSConnection(host,443,timeout=bounded_deadline(end),context=ssl.create_default_context())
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
        need(digest==hs[2].hexdigest() and fd_identity(s)==fd_identity(os.fstat(ro)) and fcntl.fcntl(ro,fcntl.F_GET_SEALS)==seals,"CUSTODY_STABLE")
        keep=True
        return ro,data,{"initial_https":HOST+SOURCE,"redirect_host":CDN,"redirect_repo_id":REPO_ID,"redirect_count":1,"requests":2,"response":hdr,"size":SIZE,"publisher_md5":MD5,"publisher_sha1":SHA1,"actual_sha256":digest,"sealed_file":fd_identity(s),"seals":seals,"read_only":True,"readback_sha256":digest,"signed_url_recorded":False}
    finally:
        if c is not None:
            c.close()
        if rw is not None:
            os.close(rw)
        if ro is not None and not keep:
            os.close(ro)

def scalar(n):
    need(0<=n<=0x10ffff and not 0xd800<=n<=0xdfff,"UNICODE_SCALAR")
    return chr(n)

def iri_ok(s):
    need(bool(SCHEME.match(s)) and SCHEME.match(s).end()<len(s) and re.search(r'%(?![0-9a-fA-F]{2})',s) is None and not any(ord(c)<=32 or c in IRI_BAD or ord(c)==127 or 0xd800<=ord(c)<=0xdfff for c in s),"IRI_VALUE")
    return s

def scan_token(s,i,iri):
    delim=">" if iri else '"'
    need(i<len(s) and s[i]==("<" if iri else '"'),"TOKEN_START")
    i+=1
    out=[]
    while i<len(s):
        c=s[i]
        i+=1
        if c==delim:
            return ("".join(out),i)
        if c=="\\":
            need(i<len(s),"ESCAPE_TRUNCATED")
            k=s[i]
            i+=1
            if k in ("u","U"):
                w=4 if k=="u" else 8
                v=s[i:i+w]
                need(len(v)==w and re.fullmatch(r"[0-9a-fA-F]+",v),"ESCAPE_HEX")
                out.append(scalar(int(v,16)))
                i+=w
            else:
                need(not iri and k in SIMPLE_ESC,"ESCAPE_KIND")
                out.append(SIMPLE_ESC[k])
        else:
            need(not (ord(c)<=32 or c in IRI_BAD or ord(c)==127) if iri else c not in "\r\n" and ord(c)>=32,"UNESCAPED_TOKEN_CHAR")
            out.append(c)
    raise Hold("TOKEN_UNTERMINATED")

def scan_line(s):
    i=0
    def ws(required):
        nonlocal i
        start=i
        while i<len(s) and s[i] in " \t":
            i+=1
        need(not required or i>start,"TOKEN_SEPARATOR")
    def ir():
        nonlocal i
        a,i=scan_token(s,i,True)
        return iri_ok(a)
    ws(False)
    if i==len(s) or s[i]=="#":
        return None
    subj=ir()
    ws(True)
    pred=ir()
    ws(True)
    need(i<len(s),"OBJECT_MISSING")
    if s[i]=="<":
        obj=("I",ir(),"")
    else:
        v,i=scan_token(s,i,False)
        datatype=XSDSTRING
        if s[i:i+2]=="^^":
            i+=2
            datatype=ir()
        obj=("L",v,datatype)
    ws(False)
    need(i<len(s) and s[i]==".","TRIPLE_DOT")
    i+=1
    ws(False)
    need(i==len(s) or s[i]=="#","TRIPLE_TRAILING")
    return (subj,pred,*obj)

# Independent regex lexer and replacement-based decoder; no scanner token logic.
UCHAR=r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})"
IRE=r"<(?:[^\x00-\x20\x7f<>\"{}|^\x60\\]|"+UCHAR+r")*>"
LIT=r'"(?:[^\x00-\x1f"\\]|'+UCHAR+r"|\\[tbnrf\"'\\])*"+'"'
REG=re.compile(r"^[ \t]*(?P<s>"+IRE+r")[ \t]+(?P<p>"+IRE+r")[ \t]+(?:(?P<oi>"+IRE+r")|(?P<ol>"+LIT+r")(?:(?:\^\^)(?P<dt>"+IRE+r"))?)[ \t]*\.[ \t]*(?:#.*)?$")
ESC=re.compile(r"\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[tbnrf\"'\\])")
def re_unescape(s):
    trans=dict(zip("tbnrf\"'\\",("\t","\b","\n","\r","\f",'"',"'","\\")))
    def sub(m):
        v=m.group(1)
        if len(v)>1:
            n=int(v[1:],16)
            need(n<=0x10ffff and not 0xd800<=n<=0xdfff,"REGEX_SCALAR")
            return chr(n)
        return trans[v]
    return ESC.sub(sub,s)

def regex_line(s):
    if not s.strip(" \t") or s.lstrip(" \t").startswith("#"):
        return None
    m=REG.fullmatch(s)
    need(m is not None,"REGEX_GRAMMAR")
    def ri(x):
        v=re_unescape(x[1:-1])
        need(re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:.+",v) and re.search(r'%(?![0-9a-fA-F]{2})',v) is None and not re.search(r"[\x00-\x20\x7f<>\"{}|^\x60\\\ud800-\udfff]",v),"REGEX_IRI")
        return v
    a,b=ri(m["s"]),ri(m["p"])
    if m["oi"] is not None:
        return (a,b,"I",ri(m["oi"]),"")
    return (a,b,"L",re_unescape(m["ol"][1:-1]),ri(m["dt"]) if m["dt"] is not None else XSDSTRING)

def analyze(data,end):
    raw=hashlib.sha256()
    z=zlib.decompressobj(16+zlib.MAX_WBITS)
    total=lines=statements=nonstatements=maximum=0
    pending=bytearray()
    graph=set()
    typed=collections.Counter()
    lexical=collections.Counter()
    ordered=hashlib.sha256()
    def row(b):
        nonlocal lines,statements,nonstatements,maximum
        lines+=1
        maximum=max(maximum,len(b))
        need(len(b)<=LINE_CAP and b"\r" not in b and b"\x00" not in b,"LINE_BOUND")
        s=b.decode("utf-8","strict")
        a=scan_line(s)
        v=regex_line(s)
        need(a==v,"ORACLE_DISAGREE")
        if a is None:
            nonstatements+=1
            return
        statements+=1
        need(statements<=STATEMENTS,"STATEMENT_CAP")
        ordered.update(canon(a))
        graph.add(a)
        lexical[a[2]]+=1
        if a[2]=="L":
            typed[a[4]]+=1
    def output(b):
        nonlocal total
        total+=len(b)
        need(total<=RAW_CAP,"RAW_CAP")
        raw.update(b)
        # Iterate complete LF-delimited rows; retain at most one bounded partial row.
        parts=b.split(b"\n")
        if len(parts)>1:
            row(bytes(pending)+parts[0])
            pending.clear()
            for p in parts[1:-1]:
                row(p)
            pending.extend(parts[-1])
        else:
            pending.extend(b)
        need(len(pending)<=LINE_CAP,"PARTIAL_LINE_CAP")
    for off in range(0,len(data),CHUNK):
        bounded_deadline(end)
        b=bytes(data[off:off+CHUNK])
        need(not z.eof,"GZIP_TRAILING")
        while b:
            before=len(b)
            out=z.decompress(b,min(CHUNK,RAW_CAP+1-total))
            output(out)
            need(not z.unused_data,"GZIP_TRAILING_OR_MEMBER")
            b=z.unconsumed_tail
            need(len(b)<before or bool(out),"GZIP_PROGRESS")
            bounded_deadline(end)
    need(z.eof and not z.unused_data and not z.unconsumed_tail and not pending and statements==STATEMENTS,"GZIP_EOF_OR_STATEMENT_COUNT")
    # EOF of gzip member implies zlib CRC32/ISIZE validated. No flush() that could overproduce.
    # Second standard-library interface independently recomputes complete raw bytes/hash.
    second=hashlib.sha256()
    second_size=0
    with gzip.GzipFile(fileobj=io.BytesIO(data),mode='rb') as gz:
        while True:
            bounded_deadline(end)
            b=gz.read(min(CHUNK,RAW_CAP+1-second_size))
            if not b:
                break
            second_size+=len(b)
            need(second_size<=RAW_CAP,'SECOND_RAW_CAP')
            second.update(b)
    need(second_size==total and second.hexdigest()==raw.hexdigest(),'RAW_INDEPENDENT_DIGEST')
    need((lexical.get('L',0),lexical.get('I',0),typed.get(XSDSTRING,0),sum(typed.values())-typed.get(XSDSTRING,0))==LITERAL_COUNTS,'PUBLISHER_LITERAL_COUNTS')
    # Canonical graph digest includes every distinct complete lexical RDF term, not numeric equality.
    digest=hashlib.sha256()
    subjects=set()
    predicates=set()
    objects=set()
    for a in sorted(graph):
        digest.update(canon(a))
        subjects.add(a[0])
        predicates.add(a[1])
        objects.add(a[2:])
    bounded_deadline(end)
    return {"raw_bytes":total,"raw_sha256":raw.hexdigest(),"gzip_eof_crc_isize":True,"second_raw_sha256":second.hexdigest(),"second_raw_bytes":second_size,"lines":lines,"nonstatement_lines":nonstatements,"max_line_bytes":maximum,"statements":statements,"distinct_triples":len(graph),"duplicates":statements-len(graph),"distinct_subjects":len(subjects),"distinct_predicates":len(predicates),"distinct_objects":len(objects),"ordered_canonical_statement_sha256":ordered.hexdigest(),"distinct_sorted_canonical_graph_sha256":digest.hexdigest(),"object_occurrences":dict(sorted(lexical.items())),"datatype_occurrences":dict(sorted(typed.items())),"typed_rdf_term_not_numeric_value":True,"parser_agreement_each_line":True,"blank_or_language_or_rdfstar_admitted":False}

def stable_inode(s):
    return tuple(getattr(s,k) for k in ("st_dev","st_ino","st_uid","st_gid","st_nlink"))

def owned_named(state):
    fd=state["fd"]
    need(fd is not None,"RECEIPT_NO_HELD_FD")
    held=os.fstat(fd)
    named=os.lstat(state["path"])
    identity=stable_inode(held)
    need(identity==stable_inode(named) and (state["inode"] is None or identity==state["inode"]) and stat.S_ISREG(held.st_mode) and stat.S_ISREG(named.st_mode) and held.st_uid==os.getuid() and held.st_nlink==1,"RECEIPT_OWNED_INODE")
    need(fd_identity(held)==fd_identity(named),"RECEIPT_NAMED_IDENTITY")
    return held

def immutable_receipt(state,payload):
    need(len(payload)<=OUTPUT_CAP,"RECEIPT_CAP")
    path=state["path"]
    # The signal mask covers O_EXCL and transfer of the held descriptor
    # plus initial inode into the shared owner before any handler can run.
    old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL_SIGNALS)
    try:
        state["fd"]=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        state["inode"]=stable_inode(os.fstat(state["fd"]))
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK,old)
    fd=state["fd"]
    need(os.write(fd,payload)==len(payload),"RECEIPT_WRITE")
    os.fchmod(fd,0o400)
    os.fsync(fd)
    s=owned_named(state)
    need(stat.S_IMODE(s.st_mode)==0o400 and s.st_size==len(payload),"RECEIPT_MODE_SIZE")
    rd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        need(fd_identity(os.fstat(rd))==fd_identity(s) and os.read(rd,len(payload)+1)==payload and os.read(rd,1)==b"","RECEIPT_READBACK")
    finally:
        os.close(rd)
    state["finalized"]=True
    # Held fd deliberately remains open until positive commit or exact cleanup.

def abort_receipt(state,ro,error,outer):
    # Repeated TERM/ALRM cannot interrupt the exact cleanup. External
    # timeout SIGKILL at 180 seconds remains unmasked and unchanged.
    signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL_SIGNALS)
    signal.setitimer(signal.ITIMER_REAL,0)
    code=str(error) if isinstance(error,Hold) else "UNEXPECTED"
    if not re.fullmatch(r"[A-Z_]+",code):
        code="UNEXPECTED"
    cleanup="CLEAN"
    if ro is not None:
        try:
            os.close(ro)
        except BaseException:
            cleanup="CLEANUP_RO_CLOSE"
    if state["fd"] is not None:
        try:
            owned_named(state)
            os.unlink(state["path"])
            need(not os.path.lexists(state["path"]),"RECEIPT_CLEANUP_ABSENCE")
        except BaseException:
            cleanup="CLEANUP_RECEIPT_UNPROVEN"
        finally:
            try:
                os.close(state["fd"])
            except BaseException:
                cleanup="CLEANUP_RECEIPT_CLOSE"
    elif os.path.lexists(state["path"]):
        # Unexpected unowned file: never delete or overwrite.
        cleanup="CLEANUP_UNOWNED_RECEIPT"
    if time.monotonic()>=outer:
        cleanup="CLEANUP_DEADLINE"
    try:
        os.write(2,("RIVERBENCH_BYTE_QUALIFICATION_HOLD "+code+" "+cleanup+"\n").encode("ascii"))
    finally:
        os._exit(1)

def commit_receipt(state,body,outer):
    # Short linearization window: success is not committed until the
    # post-marker time and pending-signal checks pass. A failure retains
    # the held inode for outer abort. No finally check can invalidate a
    # previously committed receipt; process exit closes descriptor.
    signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL_SIGNALS)
    signal.setitimer(signal.ITIMER_REAL,0)
    need(state["finalized"] and stat.S_IMODE(owned_named(state).st_mode)==0o400,"RECEIPT_FINALIZED")
    need(time.monotonic()<body and time.monotonic()<outer and not (signal.sigpending()&CONTROL_SIGNALS),"FINAL_DEADLINE_OR_SIGNAL")
    marker=b"RIVERBENCH_BYTE_QUALIFICATION_PENDING_EXIT\n"
    need(os.write(1,marker)==len(marker),"MARKER_WRITE")
    need(time.monotonic()<body and time.monotonic()<outer and not (signal.sigpending()&CONTROL_SIGNALS),"FINAL_DEADLINE_OR_SIGNAL")
    os._exit(0)

def run_owned_body(state,ro,body_func,outer):
    # SIGTERM is blocked for the entire body. The only async exception
    # source is one-shot SIGALRM. The outer boundary covers that single
    # interrupt even if a synchronous first error arrived just before it.
    first=None
    try:
        try:
            body_func()
            raise Hold("BODY_RETURNED")
        except BaseException as initial:
            first=initial
            abort_receipt(state,ro[0],initial,outer)
    except BaseException as boundary:
        # If ALRM hit before first assignment, Python's exception context
        # still retains the original failure. No second async source can
        # interrupt this last entry into masked abort.
        abort_receipt(state,ro[0],first if first is not None else (boundary.__context__ or boundary),outer)

def main():
    # First-ref authorization is external root review of exact source tree, not GITHUB_SHA alone.
    need(len(sys.argv)==2,"ARGUMENT_SCOPE")
    path=sys.argv[1]
    parent=os.path.dirname(path)
    runner=os.environ.get('RUNNER_TEMP','')
    need(os.path.isabs(path) and os.path.basename(path)=="qualification.json" and os.path.realpath(parent)==parent and os.path.realpath(runner)==runner and os.path.dirname(parent)==runner and re.fullmatch(r'riverbench-byte-[A-Za-z0-9]{8}',os.path.basename(parent)),"OUTPUT_PATH")
    ps=os.lstat(parent)
    need(stat.S_ISDIR(ps.st_mode) and stat.S_IMODE(ps.st_mode)==0o700 and ps.st_uid==os.getuid() and not os.listdir(parent),"OUTPUT_OWNED_FRESH")
    ci=ci_context()
    start=time.monotonic()
    body=start+175
    outer=start+180
    def alarm(_s,_f):
        raise Hold("BODY_DEADLINE")
    # Record external TERM only as a pending blocked signal. It cannot
    # independently raise into the one-shot ALRM exception/cleanup handoff.
    previous=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM})
    need(signal.SIGALRM not in previous and signal.SIGALRM not in signal.sigpending(),"ALARM_INHERITED_MASK")
    signal.signal(signal.SIGTERM,signal.SIG_DFL)
    signal.signal(signal.SIGALRM,alarm)
    remaining=body-time.monotonic()
    need(remaining>0 and signal.SIGTERM not in signal.sigpending(),'BODY_DEADLINE_OR_TERM')
    signal.setitimer(signal.ITIMER_REAL,remaining)
    ro=[None]
    state={"path":path,"fd":None,"inode":None,"finalized":False}
    def body_func():
        limits=set_limits()
        ro[0],data,transport=fetch_sealed(body)
        oracle=analyze(data,body)
        os.close(ro[0])
        ro[0]=None
        del data
        bounded_deadline(body)
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
        need(0<rss<=AGG_RSS,"RSS_CAP")
        record={"kind":"riverbench-digital-agenda-10k-nonnative-byte-qualification-v3","ci":ci,"release_id":RELEASE_ID,"asset_id":ASSET_ID,"repo_id":REPO_ID,"dataset_version":"1.0.3","metadata_license":"CC-BY-4.0","transport":transport,"oracle":oracle,"limits":limits,"body_elapsed_ns":int((time.monotonic()-start)*1e9),"process_hwm_bytes":rss,"scratch_raw_file":False,"all_owned_memfds_closed":True,"corpus_payload_artifact":False,"database_native_executed":False,"native_guard_authority":False,"performance_claim":False}
        need(not os.path.lexists(path),"RECEIPT_EXISTS")
        immutable_receipt(state,canon(record))
        bounded_deadline(body)
        commit_receipt(state,body,outer)
    run_owned_body(state,ro,body_func,outer)

if __name__=="__main__":
    try:
        main()
    except Hold as e:
        code=str(e)
        print("RIVERBENCH_BYTE_QUALIFICATION_HOLD "+(code if re.fullmatch(r"[A-Z_]+",code) else "UNEXPECTED"),file=sys.stderr)
        raise SystemExit(1) from None
    except BaseException:
        # Never print signed Location, HTTP library error, data lexical content, or traceback.
        print("RIVERBENCH_BYTE_QUALIFICATION_HOLD UNEXPECTED",file=sys.stderr)
        raise SystemExit(1) from None
