"""Pure exact stage-posting-run focused stdout verifier. No runtime, I/O or timing."""
import hashlib

SCENES = (
    ("sparse8202",8202,True),
    ("dense64x64",4096,True),
    ("skew8202",8202,True),
    ("crossblock2050",2050,True),
    ("multi65x17x3",3315,True),
    *((f"boundary{n}",n,False) for n in (1023,1024,1025,2047,2048,2049)),
)
OUTPUT_CAP = 8192

def need(ok, text):
    if not ok:
        raise ValueError(text)

def frames():
    result = []
    for name,n,extended in SCENES:
        result.extend(((name,"seed",n,0,0,n),
                       (name,"delete",n-1,1,0,n),
                       (name,"restore_held",n,0,1,n-1)))
        if extended:
            if name == "sparse8202":
                result.extend(((name,"existing_swap",n,2,2,n),
                               (name,"existing_restore",n,2,2,n)))
            result.extend(((name,"noop",n,0,0,n),
                           (name,"novel",n+1,0,1,n),
                           (name,"net_zero",n+1,1,1,n+1),
                           (name,"pre_cancel",n+1,0,0,n+1),
                           (name,"unsupported",n+1,0,0,n+1)))
    need(len(result)==60 and len({(x[0],x[1]) for x in result})==60, "fixed unique frame inventory")
    return tuple(result)

def expected_stdout():
    lines=["TBPR1 BEGIN"]
    lines.extend("TBPR1 "+" ".join(map(str,row)) for row in frames())
    lines.append("TBPR1 END 60")
    return ("\n".join(lines)+"\n").encode("ascii")

def verify(stdout,stderr,returncode):
    need(type(returncode) is int and returncode==0,"actual zero exit")
    need(type(stdout) is bytes and 0<len(stdout)<=OUTPUT_CAP and type(stderr) is bytes and stderr==b"","bounded exact stdout and quiet stderr")
    wanted=expected_stdout()
    need(stdout==wanted,"exact ordered complete lexical-bag and stage receipt frames; no extra bytes")
    return {"kind":"stage-posting-run-memo-focused-exact-receipt-v1",
            "frames":len(frames()),"scenes":len(SCENES),"stdout_bytes":len(stdout),
            "stdout_sha256":hashlib.sha256(stdout).hexdigest(),
            "no_timing":True,"external_role_binding_required":True}

def selftest():
    good=expected_stdout()
    need(verify(good,b"",0)["frames"]==60,"positive pure receiver model")
    altered=[
        (good+b"unexpected\n",b"",0),
        (good[:-1],b"",0),
        (good.replace(b"TBPR1 BEGIN",b"TBPR1 START",1),b"",0),
        (good.replace(b"sparse8202 delete 8201 1 0 8202",b"sparse8202 delete 8200 1 0 8202",1),b"",0),
        (good.replace(b"sparse8202 existing_swap 8202 2 2 8202",b"sparse8202 existing_swap 8202 1 2 8202",1),b"",0),
        (good.replace(b"TBPR1 END 60",b"TBPR1 END 59",1),b"",0),
        (good,b"warning\n",0),
        (good,b"",1),
        (good,b"",False),
        (good.replace(b"TBPR1 boundary1024 seed 1024 0 0 1024\n",b"",1),b"",0),
        (b"x"*8193,b"",0),
    ]
    for a,b,c in altered:
        try:
            verify(a,b,c)
        except ValueError:
            continue
        raise AssertionError("invalid focused receipt accepted")
    return verify(good,b"",0)

if __name__=="__main__":
    import json,sys
    need(sys.argv==[sys.argv[0],"--selftest"],"pure selftest only; no arbitrary file input")
    print(json.dumps(selftest(),sort_keys=True,separators=(",",":")))
