"""Prospective exact synthetic SIGA diagnostic receipt only; never performance."""
import hashlib
CAP=65536
EXPECTED_SHA="48c2e73ba6537073f9171ff9539a47874cab4e011158a6d1c319c63645df4342"
EXPECTED_BYTES=1165
def need(x,msg):
    if not x:raise ValueError(msg)
def parse(raw,expected):
    need(type(expected) is bytes and len(expected)==EXPECTED_BYTES and hashlib.sha256(expected).hexdigest()==EXPECTED_SHA,"pinned exact SIGA fixture")
    need(type(raw) is bytes and 0<len(raw)<=CAP,"bounded SIGA receipt")
    lines=raw.decode("ascii","strict").splitlines(keepends=True)
    need(len(lines)==16 and lines[0]=="SIGA_START\n" and lines[-1]=="SIGA_END 14\n" and all(l.startswith("SIGA_CASE ") for l in lines[1:-1]),"exact case closure")
    need(raw==expected,"exact modeled receipt; actual diagnostic output must match")
    return {"cases":14,"diagnostic_only":True,"performance_claim":False,"raw_sha256":hashlib.sha256(raw).hexdigest()}
