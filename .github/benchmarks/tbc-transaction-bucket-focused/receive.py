"""Prospective exact TBC focused two-role receiver; correctness only."""
import hashlib
CAP=65536
PINS=[{"bytes":1468,"sha256":"3a82bd5350f66e2eeeb359240c3e7cf904f6dedc352ef145834c7b14214581b1"},{"bytes":1466,"sha256":"72cbb518185d2fcd8a744c9d5340e98c0d87b6e4e3bc9a1d1abece6bfc8311da"}]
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
