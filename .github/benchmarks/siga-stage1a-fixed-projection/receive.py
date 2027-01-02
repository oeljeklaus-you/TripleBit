"""Prospective exact synthetic SIGA fixed-projection diagnostic receipt only; never performance."""
import hashlib
CAP=65536
EXPECTED_SHA="5f7850640512a715cbbe38f1c736c5161a778c093cd2728a9a9fff000f4eb57e"
EXPECTED_BYTES=1723
def need(x,msg):
    if not x:raise ValueError(msg)
def parse(raw,expected):
    need(type(expected) is bytes and len(expected)==EXPECTED_BYTES and hashlib.sha256(expected).hexdigest()==EXPECTED_SHA,"pinned exact SIGA fixture")
    need(type(raw) is bytes and 0<len(raw)<=CAP,"bounded SIGA receipt")
    lines=raw.decode("ascii","strict").splitlines(keepends=True)
    need(len(lines)==19 and lines[0]=="SIGA_FIXED_PROJECTION_START\n" and lines[-1]=="SIGA_FIXED_PROJECTION_END 17\n" and all(l.startswith("SIGA_CASE ") for l in lines[1:-1]),"exact case closure")
    need(raw==expected,"exact modeled receipt; actual diagnostic output must match")
    return {"cases":17,"diagnostic_only":True,"fixed_projection_diagnostic":True,"performance_claim":False,"raw_sha256":hashlib.sha256(raw).hexdigest()}
