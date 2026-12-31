"""Fixed first-redirect header-shape diagnostic only. No continuation or body read."""
import datetime
import email.utils
import json
import os
import re
import resource
import signal
import socket
import ssl
import sys
import time
import urllib.parse

HOST="github.com"
SOURCE="/RiverBench/dataset-digital-agenda-indicators/releases/download/v1.0.3/flat_10K.nt.gz"
REPO_ID=636267741
RELEASE_ID=172628019
ASSET_ID=189165660
SIZE=435531
AS_SOFT=256*1024*1024
AS_HARD=1024*1024*1024
OUTPUT_CAP=1024*1024
HEADER_CAP=16384
LOC_CAP=8192
BRANCH="refs/heads/validation/riverbench-fixed-redirect-shape-v2-20261231"
JOB="riverbench-redirect-shape"
# Classification only; not an authorization list and never a connection target.
HOST_ENUM={"release-assets.githubusercontent.com","objects.githubusercontent.com","github-releases.githubusercontent.com","github.com","api.github.com"}
CDN="release-assets.githubusercontent.com"
CDN_PATH=re.compile(r"/github-production-release-asset-2e65be/636267741/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
UUID=re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
PREFIX=re.compile(r"github-production-release-asset-[0-9a-fA-F]{6}")
FILENAME=re.compile(r'(?i:attachment;[ \t]*filename=)(?:flat_10K\.nt\.gz|"flat_10K\.nt\.gz")')
QKEYS={"sp","sv","sr","spr","se","rscd","rsct","skoid","sktid","skt","ske","sks","skv","sig","jwt","response-content-disposition","response-content-type"}
REQUEST=("GET "+SOURCE+" HTTP/1.1\r\nHost: github.com\r\nUser-Agent: TripleBit-fixed-byte-qualification/1\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n").encode("ascii")

class Hold(Exception):
    pass

def need(cond,code):
    if not cond:
        raise Hold(code)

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


def remaining(end):
    left=end-time.monotonic()
    need(left>0 and signal.SIGTERM not in signal.sigpending(),"DEADLINE_OR_TERM")
    return min(5.0,left)

def read_header(tls,end):
    # Application requests exactly one octet until header delimiter. TLS
    # may buffer records internally, but no body byte is consumed/exposed.
    buf=bytearray()
    while len(buf)<HEADER_CAP:
        tls.settimeout(remaining(end))
        b=tls.recv(1)
        need(len(b)==1,"HEADER_EOF")
        buf.extend(b)
        if buf.endswith(b"\r\n\r\n"):
            return bytes(buf)
    raise Hold("HEADER_CAP")

def first_response(end):
    ctx=ssl.create_default_context()
    need(ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED,"TLS_VERIFY")
    # Sole fixed origin; Location not parsed until connection closed.
    with socket.create_connection((HOST,443),timeout=remaining(end)) as raw:
        with ctx.wrap_socket(raw,server_hostname=HOST) as tls:
            tls.settimeout(remaining(end))
            tls.sendall(REQUEST)
            header=read_header(tls,end)
    remaining(end)
    return header

def parse_header(raw,utc_now):
    need(type(raw) is bytes and 0<len(raw)<=HEADER_CAP and raw.endswith(b"\r\n\r\n"),"HEADER_BOUND")
    text=raw.decode("ascii","strict")
    parts=text[:-4].split("\r\n")
    need(1<len(parts)<=64 and re.fullmatch(r"HTTP/1\.[01] 302(?: [ -~]{1,64})?",parts[0]),"STATUS_NOT_302")
    selected={"location":[],"date":[],"content-encoding":[],"transfer-encoding":[],"content-length":[]}
    for line in parts[1:]:
        need(":" in line and not line.startswith((" ","\t")),"HEADER_FOLD")
        key,value=line.split(":",1)
        need(re.fullmatch(r"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+",key) is not None and all(c=="\t" or 32<=ord(c)<=126 for c in value),"HEADER_SYNTAX")
        key=key.lower()
        if key in selected:
            selected[key].append(value.strip(" \t"))
    need(len(selected["location"])==len(selected["date"])==1 and all(len(v)<=1 for v in selected.values()),"HEADER_CARDINALITY")
    date=selected["date"][0]
    need(re.fullmatch(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), [0-9]{2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT",date) is not None,"HEADER_DATE_GRAMMAR")
    dt=email.utils.parsedate_to_datetime(date)
    need(dt.tzinfo is not None and dt.utcoffset()==datetime.timedelta(0) and email.utils.format_datetime(dt,usegmt=True)==date and abs((utc_now-dt).total_seconds())<=120,"HEADER_DATE_FRESH")
    location=selected["location"][0]
    need(0<len(location)<=LOC_CAP and all(33<=ord(c)<=126 for c in location),"LOCATION_ASCII_BOUND")
    return location,{"status":302,"response_date_utc":dt.isoformat().replace("+00:00","Z"),"date_within_120_seconds":True,"header_bytes":len(raw),"headers":len(parts)-1,"v3_initial_header_coding_ok":selected["content-encoding"] in ([],["identity"]) and not selected["transfer-encoding"],"content_length_present":bool(selected["content-length"])}

def segment_class(s):
    # Constant enum values only. No arbitrary path segment or UUID emitted.
    if s=="":return "empty"
    if s=="github-production-release-asset-2e65be":return "release_prefix_exact"
    if PREFIX.fullmatch(s):return "release_prefix_other_hex6"
    if s==str(REPO_ID):return "expected_repo_id"
    if s==str(ASSET_ID):return "expected_asset_id"
    if UUID.fullmatch(s):return "uuid_shape"
    if re.fullmatch(r"[0-9]{1,19}",s):return "other_decimal"
    if s=="flat_10K.nt.gz":return "expected_filename"
    if s=="github-production-release-asset":return "release_prefix_unversioned"
    if "%" in s:return "encoded_other"
    return "other"

def summarize(location):
    # Never include raw URI/unknown host/path/query names or values/hash.
    need(type(location) is str and 0<len(location)<=LOC_CAP and all(33<=ord(c)<=126 for c in location),"LOCATION_INPUT")
    try:
        u=urllib.parse.urlsplit(location)
        hostname=u.hostname
        username=u.username
        password=u.password
        port=u.port
    except (ValueError,UnicodeError):
        return {"parse_ok":False,"host":"unclassified","path_template":[],"known_raw_query_keys":[],"known_decoded_query_keys":[]}
    norm=hostname if hostname in HOST_ENUM else "unclassified"
    parts=u.path.split("/")
    need(len(parts)<=16,"PATH_SEGMENT_CAP")
    shape=[segment_class(s) for s in parts]
    raw_fields=u.query.split("&") if u.query else []
    need(len(raw_fields)<=24,"QUERY_FIELD_CAP")
    rawkeys=[f.partition("=")[0] for f in raw_fields]
    known_raw=sorted({k for k in rawkeys if k in QKEYS})
    q={}
    parsed=[]
    parsed_ok=True
    try:
        parsed=urllib.parse.parse_qsl(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=24,encoding="utf-8",errors="strict")
        q=dict(parsed)
    except (ValueError,UnicodeError):
        parsed_ok=False
    decoded_names=[k for k,_ in parsed]
    known_decoded=sorted({k for k in decoded_names if k in QKEYS})
    filename_values=[q[k] for k in ("rscd","response-content-disposition") if k in q]
    origin_path_ok=(u.scheme=="https" and u.netloc==CDN and hostname==CDN and username is None and password is None and port is None and not u.fragment and CDN_PATH.fullmatch(u.path) is not None and bool(u.query))
    return {
        "parse_ok":True,"scheme_https":u.scheme=="https","host":norm,
        "host_exact_v3":hostname==CDN,"netloc_exact_v3":u.netloc==CDN,
        "userinfo_present":username is not None or password is not None,
        "port_present":port is not None,"fragment_present":bool(u.fragment),
        "path_template":shape,"path_segment_count":len(parts),"path_leading_slash":u.path.startswith("/"),
        "path_contains_percent":"%" in u.path,"path_contains_backslash":"\\" in u.path,
        "path_exact_v3_regex":CDN_PATH.fullmatch(u.path) is not None,
        "expected_repo_id_present":str(REPO_ID) in parts,"expected_repo_id_position":len(parts)>2 and parts[2]==str(REPO_ID),
        "expected_repo_id":REPO_ID,"uuid_shape_present":any(UUID.fullmatch(s) for s in parts),"uuid_at_expected_position":len(parts)==4 and UUID.fullmatch(parts[3]) is not None,
        "query_present":bool(u.query),"query_field_count":len(raw_fields),"known_raw_query_keys":known_raw,
        "known_decoded_query_keys":known_decoded,"query_parse_ok":parsed_ok,
        "raw_unknown_key_count":sum(k not in QKEYS for k in rawkeys),
        "raw_duplicate_key":len(set(rawkeys))!=len(rawkeys),
        "raw_blank_value":any(not f.partition("=")[2] for f in raw_fields),
        "raw_semicolon_present":";" in u.query,
        "raw_invalid_percent":re.search(r"%(?![0-9a-fA-F]{2})",u.query) is not None,
        "decoded_unknown_key_count":sum(k not in QKEYS for k in decoded_names),
        "decoded_duplicate_key":len(q)!=len(parsed),
        "decoded_blank_value":any(not v for _,v in parsed),
        "decoded_forbidden_value_char":any(any(ord(c)<32 or ord(c)==127 or c in "&#?" for c in v) for _,v in parsed),
        "expected_read_sas_flags":q.get("sp")=="r" and q.get("sr")=="b" and q.get("spr")=="https",
        "expected_filename_disposition":bool(filename_values) and all(FILENAME.fullmatch(v) is not None for v in filename_values),
        "would_pass_v3_origin_path":origin_path_ok,
    }

def main():
    need(len(sys.argv)==1,"ARGUMENT_SCOPE")
    ci=ci_context()
    start=time.monotonic()
    body=start+20
    outer=start+25
    previous=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM})
    need(signal.SIGALRM not in previous and signal.SIGALRM not in signal.sigpending(),"ALARM_INHERITED_MASK")
    signal.signal(signal.SIGTERM,signal.SIG_DFL)
    def alarm(_s,_f):raise Hold("DEADLINE_OR_TERM")
    signal.signal(signal.SIGALRM,alarm)
    left=body-time.monotonic()
    need(left>0,"DEADLINE_OR_TERM")
    signal.setitimer(signal.ITIMER_REAL,left)
    limits=set_limits()
    raw=first_response(body)
    loc,hdr=parse_header(raw,datetime.datetime.now(datetime.timezone.utc))
    shape=summarize(loc)
    del raw,loc
    remaining(body)
    record={"kind":"riverbench-fixed-first-redirect-shape-v2","ci":ci,"fixed_release_id":RELEASE_ID,"fixed_asset_id":ASSET_ID,"fixed_asset_size":SIZE,"response":hdr,"shape":shape,"requests":1,"continuation_requests":0,"application_body_bytes_read":0,"socket_closed_before_summary":True,"signed_url_or_query_values_recorded":False,"native_authority":False,"dataset_qualified":False,"limits":limits,"elapsed_ns":int((time.monotonic()-start)*1e9)}
    payload=("RIVERBENCH_REDIRECT_SHAPE_V1 "+json.dumps(record,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
    need(len(payload)<=4096,"OUTPUT_BOUND")
    signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGALRM,signal.SIGTERM})
    signal.setitimer(signal.ITIMER_REAL,0)
    need(time.monotonic()<body and time.monotonic()<outer and not signal.sigpending()&{signal.SIGALRM,signal.SIGTERM},"FINAL_DEADLINE")
    need(os.write(1,payload)==len(payload),"OUTPUT_WRITE")
    need(time.monotonic()<body and time.monotonic()<outer and not signal.sigpending()&{signal.SIGALRM,signal.SIGTERM},"FINAL_DEADLINE")
    os._exit(0)

if __name__=="__main__":
    try:
        main()
    except BaseException:
        # No exception, Location value, URI string or response data is printed.
        os.write(2,b"RIVERBENCH_REDIRECT_SHAPE_HOLD\n")
        os._exit(1)
