"""Prospective exact TBC focused two-role receiver; correctness only."""
import hashlib
CAP=65536
PINS=[{"bytes":1548,"sha256":"1e67760ea0197ef455d89f02a3f134462891754040b671115f004c7fa4a5ca82"},{"bytes":1546,"sha256":"003958b55d7cf710c11dc4da94ed1c9bc7f4ce28c0b95d7e8800eeeb51647213"}]
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(raw,expected,mode):
    need(type(mode) is int and mode in (0,1),"exact role")
    pin=PINS[mode]
    need(type(expected) is bytes and len(expected)==pin['bytes'] and sha(expected)==pin['sha256'],"exact pinned role oracle")
    need(type(raw) is bytes and 0<len(raw)<=CAP,"bounded raw receipt")
    lines=raw.decode('ascii','strict').splitlines(keepends=True)
    need(len(lines)==22 and lines[0]==f"TBC_FOCUSED_START {mode}\n" and lines[-1]=="TBC_FOCUSED_END 20\n" and all(line.startswith("TBC_CASE ") for line in lines[1:-1]),"exact roster closure")
    need(raw==expected,"exact role transcript; actual native must match")
    return {'mode':mode,'cases':20,'diagnostic_only':True,'performance_claim':False,'raw_sha256':sha(raw)}
def paired(off,on,expected):
    need(type(expected) is tuple and len(expected)==2,"exact expected role pair")
    a=parse(off,expected[0],0);b=parse(on,expected[1],1)
    return {'off':a,'on':b,'case_count':40,'performance_claim':False}
