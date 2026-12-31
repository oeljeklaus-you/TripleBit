"""SOURCE HOLD: pure opaque ownership handoff record and parent cleanup model.
No live caller until exact protected host controller review. No GET/native.
"""
import json,hashlib,stat,re
DIR="real-transport"
FILE="opaque-riverbench-digital-agenda.nt.gz"
OWNER="opaque-owner.json"
RECEIPT="transport-receipt.json"
SIZE=435531
SHA="bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f"
FIELDS={'st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_rdev'}
class Hold(Exception):pass
def need(z,m):
    if not z:raise Hold(m)
def canonical(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n").encode()
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def parse(raw):
    def unique(rows):
        d={}
        for k,v in rows:
            need(k not in d,"DUPLICATE_JSON_KEY");d[k]=v
        return d
    need(type(raw) is bytes and 0<len(raw)<=16384,"BOUNDED_OWNER_RECORD")
    x=json.loads(raw,object_pairs_hook=unique)
    need(raw==canonical(x),"EXACT_CANONICAL_OWNER_RECORD")
    return x
def inode(x,kind,modes):
    need(type(x) is dict and set(x)==FIELDS and all(type(v) is int and v>=0 for v in x.values()) and x['st_ino']>0 and stat.S_IFMT(x['st_mode'])==kind and stat.S_IMODE(x['st_mode']) in modes and x['st_nlink']>=1,"FIXED_INODE_FIELDS")
    if kind==stat.S_IFREG:need(x['st_nlink']==1,"ONE_LINK")
    return x
def same_inode(a,b):
    return all(a[k]==b[k] for k in ('st_dev','st_ino','st_uid','st_gid','st_rdev','st_nlink')) and stat.S_IFMT(a['st_mode'])==stat.S_IFMT(b['st_mode'])
def validate_owner(raw,ci,root_live,owner_live,payload_live):
    # All live identities must be derived independently from original parent
    # held dirfd and fixed names, never passed as arbitrary user inputs.
    x=parse(raw)
    need(type(x) is dict and set(x)=={'kind','ci','root','owner','payload','payload_name','payload_expected_bytes','payload_expected_sha256'} and x['kind']=='riverbench-fixed-opaque-owner-v1' and x['ci']==ci and x['payload_name']==FILE and type(x['payload_expected_bytes']) is int and x['payload_expected_bytes']==SIZE and x['payload_expected_sha256']==SHA,"EXACT_OWNER_SCHEMA")
    root=inode(x['root'],stat.S_IFDIR,{0o700});live_root=inode(root_live,stat.S_IFDIR,{0o700})
    owner=inode(x['owner'],stat.S_IFREG,{0o600});live_owner=inode(owner_live,stat.S_IFREG,{0o400})
    payload=inode(x['payload'],stat.S_IFREG,{0o600});live_payload=inode(payload_live,stat.S_IFREG,{0o600,0o400})
    need(root==live_root and same_inode(owner,live_owner) and same_inode(payload,live_payload),"EXACT_RETAINED_INODE_CONTINUITY")
    need(len({(v['st_dev'],v['st_ino']) for v in (root,owner,payload)})==3 and root['st_uid']==owner['st_uid']==payload['st_uid'] and root['st_gid']==owner['st_gid']==payload['st_gid'],"DISTINCT_OWNED_IDENTITIES")
    return x
def build_owner(ci,root_pin,owner_pin,payload_pin):
    # Constructed from immediate exclusive create pins before any payload write.
    x={'kind':'riverbench-fixed-opaque-owner-v1','ci':ci,'root':inode(root_pin,stat.S_IFDIR,{0o700}),'owner':inode(owner_pin,stat.S_IFREG,{0o600}),'payload':inode(payload_pin,stat.S_IFREG,{0o600}),'payload_name':FILE,'payload_expected_bytes':SIZE,'payload_expected_sha256':SHA}
    need(len({(v['st_dev'],v['st_ino']) for v in (root_pin,owner_pin,payload_pin)})==3 and root_pin['st_uid']==owner_pin['st_uid']==payload_pin['st_uid'] and root_pin['st_gid']==owner_pin['st_gid']==payload_pin['st_gid'],"DISTINCT_OWNED_IDENTITIES")
    return canonical(x)
def owner_summary(raw,ci,root_live,owner_live,payload_live):
    x=validate_owner(raw,ci,root_live,owner_live,payload_live)
    # Parent receipt must additionally bind actual unlink + held inode link count0,
    # exact name absence, deadline and original expiry. This summary alone is not cleanup proof.
    return {'kind':'riverbench-opaque-owner-observed-v1','ci':ci,'owner_sha256':hash_bytes(raw),'root':x['root'],'payload':x['payload'],'actual_unlink':False,'cleanup_admission':False}
def cleanup(*args,**kwargs):
    # Actual original parent dirfd/owned receipt/expiry/absolute deadline adapter
    # not integrated. Never turn a model into an operational cleanup.
    raise Hold("PARENT_CLEANUP_SOURCE_HOLD_NO_RUNTIME_AUTHORITY")
