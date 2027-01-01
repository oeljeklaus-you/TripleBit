"""Exact pure focused receipt receiver. No native, ref or performance authority."""
import hashlib,json
CERT_BYTES=9519
CERT_SHA="6b8392d024ad961c65c8ef899a83467441dc29b37902b7e793d0a5dcd328671a"
CAP=65536
def need(ok,why):
    if not ok:raise ValueError(why)
def expected_rows(cert,mode,s2,persist=0):
    need(type(cert) is bytes and len(cert)==CERT_BYTES and hashlib.sha256(cert).hexdigest()==CERT_SHA,"exact frozen verifier cases")
    need(type(mode) is str and mode in ("off","on") and type(s2) is int and s2 in (0,1) and type(persist) is int and persist in (0,1),"exact correctness roles and isolated persistence opt-in")
    rows=json.loads(cert)
    need(type(rows) is list and len(rows)==82 and all(type(r["id"]) is int and r["id"]==i and type(r["name"]) is str and all(type(v) is int for v in r[mode]) and len(r[mode])==14 for i,r in enumerate(rows,1)),"exact case order and typed receipt")
    n=82 if persist else 77
    return b"".join(("LF_CASE "+str(r["id"])+" "+r["name"]+" "+" ".join(str(x) for x in r[mode])+"\n").encode("ascii") for r in rows[:n])+f"LF_LIFECYCLE {s2}\nLF_TERMINAL {n}\n".encode("ascii")
def parse(raw,cert,mode,s2,persist=0):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw==expected_rows(cert,mode,s2,persist),"exact output no missing/extra rows, no wrong route/lookup/cold-enter/empty/proof-return/receipt/bound")
    return {"cases":82 if persist else 77,"mode":mode,"s2":s2,"persist":persist,"raw_sha256":hashlib.sha256(raw).hexdigest(),"performance_claim":False}
if __name__=="__main__":raise RuntimeError("HARD source-only receiver; no runtime authority")
