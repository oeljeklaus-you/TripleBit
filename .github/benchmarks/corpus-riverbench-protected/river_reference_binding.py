"""SOURCE HOLD: pure RiverBench reference and receipt schema.
No network, file, process or native invocation. Authority is deliberately absent.
"""
import hashlib,json,re,struct,zlib,stat
from math import ceil
import typed_reference as ref
import river_transport_codec as codec
PAIR_QUERY_IDS=tuple(range(6))
MAX_WIRE=(1<<20)-4096
def require(x,m):
    if not x:raise ValueError(m)
def canonical(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
def digest(b):return hashlib.sha256(b).hexdigest()
def shape(x):return type(x) is str and re.fullmatch(r'[0-9a-f]{64}',x) is not None
def exact_int(x,n):return type(x) is int and x==n
def build_reference(packed,raw):
    # Pure only; the caller must already have reviewed exact transport and
    # dual bounded decompression proof. Neither a receipt nor this helper is authorization.
    require(type(packed) is bytes and len(packed)==codec.COMPRESSED_SIZE and digest(packed)==codec.COMPRESSED_SHA,"exact packed identity")
    require(type(raw) is bytes and len(raw)==codec.RAW_SIZE and digest(raw)==codec.RAW_SHA and raw.count(b"\n")==codec.RAW_LF and raw.endswith(b"\n"),"exact raw identity")
    crc,isize=struct.unpack('<II',packed[-8:])
    require(isize==codec.RAW_SIZE and crc==zlib.crc32(raw),"exact pinned trailer and independent raw CRC")
    bags=ref.qualify_raw(raw)
    bound={"kind":"riverbench-typed-reference-bound-v1","transport_reference":{"compressed_sha256":codec.COMPRESSED_SHA,"compressed_bytes":codec.COMPRESSED_SIZE,"raw_sha256":codec.RAW_SHA,"raw_bytes":codec.RAW_SIZE,"raw_lf":codec.RAW_LF,"crc32":f"{crc:08x}"},"query_reference":bags}
    validate_reference(bound)
    return bound
def validate_reference(bound):
    require(type(bound) is dict and set(bound)=={"kind","transport_reference","query_reference"} and bound["kind"]=="riverbench-typed-reference-bound-v1","exact reference schema")
    t=bound["transport_reference"]
    require(type(t) is dict and set(t)=={"compressed_sha256","compressed_bytes","raw_sha256","raw_bytes","raw_lf","crc32"} and t["compressed_sha256"]==codec.COMPRESSED_SHA and exact_int(t["compressed_bytes"],codec.COMPRESSED_SIZE) and t["raw_sha256"]==codec.RAW_SHA and exact_int(t["raw_bytes"],codec.RAW_SIZE) and exact_int(t["raw_lf"],codec.RAW_LF) and type(t["crc32"]) is str and re.fullmatch(r"[0-9a-f]{8}",t["crc32"]),"exact fixed transport reference")
    q=bound["query_reference"]
    require(type(q) is dict and set(q)=={"kind","raw_sha256","canonical_graph_sha256","classes","ordinal_wire_bytes"} and q["kind"]=="riverbench-typed-reference-v1" and q["raw_sha256"]==ref.RAW_SHA and q["canonical_graph_sha256"]==ref.GRAPH_SHA,"exact typed reference identity")
    rows=q["classes"];require(type(rows) is list and len(rows)==6,"exact six reference classes")
    count=0
    for i,(c,query) in enumerate(zip(rows,ref.QUERIES)):
        require(type(c) is dict and set(c)=={"id","query","projection","count","bag_sha256"} and exact_int(c["id"],i) and c["query"]==query[-1] and c["projection"]==list(query[:-1]) and type(c["count"]) is int and 0<=c["count"]<=MAX_WIRE//4 and shape(c["bag_sha256"]),"exact class reference")
        require(i!=0 or c["count"]==ref.N,"exact graph count")
        require(i not in (1,2,3,4) or c["count"]>0,"prospective query absent")
        count+=c["count"]
    require(exact_int(q["ordinal_wire_bytes"],10+6*38+4*count) and q["ordinal_wire_bytes"]<=MAX_WIRE,"exact bounded ordinal proof")
    return bound
def validate_host_transport(v,ci):
    keys={"kind","ci","repo_id","release_id","asset_id","source","response","redirect_host","requests","redirect_count","compressed_size","compressed_sha256","readback_sha256","file_identity","reference","reference_sha256","expiry_before","expiry_after","elapsed_ns","framed_eof","opaque_only","signed_url_recorded","owner_sha256","acquisition","host_limits","host_hwm_bytes"}
    require(type(v) is dict and set(v)==keys and v["kind"]=="riverbench-fixed-opaque-host-transport-v1" and v["ci"]==ci and exact_int(v["repo_id"],636267741) and exact_int(v["release_id"],172628019) and exact_int(v["asset_id"],189165660),"exact host identity")
    require(v["source"]=="github.com/RiverBench/dataset-digital-agenda-indicators/releases/download/v1.0.3/flat_10K.nt.gz" and v["redirect_host"]=="release-assets.githubusercontent.com" and exact_int(v["requests"],2) and exact_int(v["redirect_count"],1) and exact_int(v["compressed_size"],codec.COMPRESSED_SIZE) and v["compressed_sha256"]==v["readback_sha256"]==codec.COMPRESSED_SHA and v["framed_eof"] is True and v["opaque_only"] is True and v["signed_url_recorded"] is False,"exact fixed two-request transport receipt")
    require(shape(v["owner_sha256"]),"exact durable owner digest")
    expected_limits={"AS":[256*1024*1024,1024*1024*1024],"FSIZE":[1<<20,1<<20],"CORE":[0,0]}
    lim=v["host_limits"];require(type(lim) is dict and set(lim)==set(expected_limits),"exact host resource limit rows")
    for k,after in expected_limits.items():
        row=lim[k];require(type(row) is dict and set(row)=={"before","after"} and row["after"]==after and type(row["before"]) is list and len(row["before"])==2 and all(type(a) is int and (a==-1 or a>=b) for a,b in zip(row["before"],after)),"exact host inherited no-raise limit proof")
    require(type(v["host_hwm_bytes"]) is int and 0<v["host_hwm_bytes"]<=1024*1024*1024,"host process HWM within aggregate RSS cap")
    ac=v["acquisition"];require(type(ac) is dict and set(ac)=={"sealed_file","seals","read_only","publisher_md5","publisher_sha1"} and ac["seals"]==15 and ac["read_only"] is True and ac["publisher_md5"]=="888d8e17eb951d7153479dd03224279c" and ac["publisher_sha1"]=="62a677f3c18cee1b54ad9add4ddf46512552fca1","exact V4 acquisition evidence")
    f=ac["sealed_file"];require(type(f) is dict and set(f)=={"st_dev","st_ino","st_mode","st_size","st_uid","st_gid","st_nlink"} and all(type(x) is int and x>=0 for x in f.values()) and f["st_ino"]>0 and f["st_mode"]==(stat.S_IFREG|0o400) and f["st_size"]==codec.COMPRESSED_SIZE and f["st_nlink"]==0,"exact acquisition sealed inode")
    a=v["response"];require(type(a) is dict and set(a)=={"content_length","content_encoding","transfer_encoding","content_disposition"} and exact_int(a["content_length"],codec.COMPRESSED_SIZE) and a["content_encoding"]=="identity" and a["transfer_encoding"] is None and type(a["content_disposition"]) is bool,"exact framing")
    z=v["file_identity"];require(type(z) is dict and set(z)=={"st_dev","st_ino","st_mode","st_size","st_mtime_ns","st_ctime_ns"} and all(type(x) is int and x>=0 for x in z.values()) and z["st_ino"]>0 and z["st_mode"]==(stat.S_IFREG|0o400) and z["st_size"]==codec.COMPRESSED_SIZE,"exact immutable opaque file identity")
    require(type(v["elapsed_ns"]) is int and 0<v["elapsed_ns"]<120_000_000_000,"original host deadline")
    validate_reference(v["reference"]);require(v["reference_sha256"]==digest(canonical(v["reference"]))=="6c84fa640f4ff9ac0ab524717f09b3a5896b0231e2d5079985d546980814fc0e","exact typed reference identity")
    # Absolute live expiry chain must be independently validated by original expiry module,
    # not supplied as a caller opinion. This function only checks local fields.
    return v
def verify_native_correctness_prefix(stdout,stderr,bound):
    validate_reference(bound)
    prefix=b"TB_DB_CORPUS_READY_V1\nTB_DB_CORPUS_DIGEST_COMPLETE_V1\nTB_DB_CORPUS_CLOSED_V1\n"
    require(type(stdout) is bytes and type(stderr) is bytes and stderr==b"" and len(stdout)<=1<<20 and stdout.startswith(prefix),"exact original prework marker prefix")
    require(ref.verify_wire(stdout[len(prefix):],bound["query_reference"]) is True,"exact typed ordinal receiver and terminal")
    return {"verified":True,"probe_only":False,"stdout_sha256":digest(stdout),"payload_sha256":codec.RAW_SHA,"payload_bytes":codec.RAW_SIZE,"product_native_executed":True,"typed_reference_sha256":digest(canonical(bound)),"classes":bound["query_reference"]["classes"],"logical_rows":ref.N,"performance_claim":False}
# No main, OS operation, input acquisition or execution.

def verify_native_stdout(stdout,stderr,bound):
    import timing_receipt as timing
    import timed_batch_receipt as batch
    require(type(stdout) is bytes and len(stdout)==timing.OUT_BYTES and stderr==b"","exact complete timed raw stream")
    prefix=verify_native_correctness_prefix(stdout[:timing.PREFIX_BYTES],stderr,bound)
    # Original reference-bound typed checks are required on exact preflight
    # prefix; independent timing receiver then validates every warmed/timed
    # canonical typed ordinal digest and positive sample.
    summary=batch.compact(stdout,stderr)
    return {**prefix,"stdout_sha256":digest(stdout),"timed_receipt":summary,
            "performance_claim":False}
