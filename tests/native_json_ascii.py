"""Compare the opportunistic native ASCII fast converter to existing Python."""
import argparse
from io import BytesIO
from pathlib import Path
import random
import subprocess

from triplebit_http.results import encode_bindings


def run(binary, payload, converts):
    proc=subprocess.run([binary],input=payload,capture_output=True,check=False,timeout=15)
    if not converts:
        assert proc.returncode==3 and not proc.stdout,(proc.returncode,proc.stderr)
        return
    assert proc.returncode==0,proc.stderr
    expected=BytesIO()
    encode_bindings(BytesIO(payload),expected,16*1024*1024)
    assert proc.stdout==expected.getvalue(),(len(proc.stdout),len(expected.getvalue()))


def fixture(columns, row, n=2000):
    return ("\t".join(columns)+"\n"+("\t".join(row)+"\n")*n).encode()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("driver",type=Path)
    a=p.parse_args()
    b=a.driver.resolve()
    cases=[
        ("<urn:base:abc@!$&'()+,;=>", '"text space & <> braces {} [ ]"'),
        ("_:blank_1-2", '"not an integer"^^<http://www.w3.org/2001/XMLSchema#integer>'),
        ("<urn:s>", '"001"^^<urn:datatype@xyz>'),
        ('"language"@fr-CA', ""),
        ("", ""),
        ("<urn:s>", '""'),
        ("", '"false"^^<http://www.w3.org/2001/XMLSchema#boolean>'),
    ]
    for row in cases:
        # All-unbound-only rows may be below threshold; repeat enough
        # to exercise conversion, but not exceed the raw size cap.
        n=max(2000,20000//max(1,len("\t".join(row))+1))
        run(b,fixture(("?_x","?label2"),row,n),True)
    rnd=random.Random(20261225)
    raw="?a\t?b\t?c\n"+"".join("\t".join(rnd.choice(rnd.choice(cases)) for _ in range(3))+"\n"
                                      for _ in range(5000))
    run(b,raw.encode(),True)
    # Conservative fallback for characters/lexical forms that require
    # escaping, malformed terms/headers/row counts, or unsupported shapes.
    for name, row in [
        (("?x","?x"), ("<urn:x>", '"value"')),
        (("?x","?y"), ("<urn:x>", '"a\\n"')),
        (("?x","?y"), ("<urn:x>", '"é"')),
        (("?x","?y"), ("<urn:x>", '"bad"^^<urn:bad"datatype>')),
        (("?x","?y"), ("<urn:x>", '"bad"^^<urn:has space>')),
        (("?x","?y"), ("<urn:x>", '"bad"junk')),
        (("?x","?y"), ("<urn:x>", '"badunterminated')),
        (("?x","?y"), ("<urn:x>", '"lang"@')),
        (("?x","?y"), ("<urn:x>", '"lang"@bad!')),
        (("?x","?y"), ("<urn:x>",)),
        (("?x","?y"), ("<urn:x>", '"val"', '"extra"')),
        (("?x","?y"), ("<urn:x>", '"a\x01b"')),
        (("?x","?9"), ("<urn:x>", '"value"')),
        (("?bad-name","?y"), ("<urn:x>", '"value"')),
        (("?x","?y"), ('<urn:bad"q>', '"value"')),
        (("?x","?y"), ("_:has:colon", '"value"')),
    ]:
        run(b,fixture(name,row,4000),False)
    run(b,b"?x\n<urn:x>\n",False)
    run(b,fixture(("?x",),("<urn:x>",),150000),False) # raw >1 MiB
    run(b,fixture(("?x",),("<x>",),100000),False) # raw <1 MiB; JSON >2 MiB
    run(b,fixture(("?x",),("<urn:x>",),4000)[:-1],False)
    run(b,fixture(tuple(f"?v{i}" for i in range(65)),tuple("<urn:x>" for _ in range(65)),100),False)
    # Exact threshold: below min falls back, at min can convert.
    run(b,fixture(("?x",),('"'+("a"*16377)+'"',),1),False) # 16383 bytes
    run(b,fixture(("?x",),('"'+("a"*16378)+'"',),1),True)
    print("Native ASCII converter byte parity, malformed/unsupported fallback, exact size bounds")


if __name__=="__main__": main()
