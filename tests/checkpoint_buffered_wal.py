"""Full bounded checkpoint large canonical WAL: exact RDF and failure atomicity."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile

from live_wal_verify import active, resign, wal_sequence
from static_verify import call, manifest

BUDGET = ("--memory-mib", "64", "--timeout-ms", "120000")
THRESHOLD = 16 * 1024 * 1024

def run(binary, root, *args, **kw):
    return call(binary, root, *args, **kw)

def exact(binary, root):
    return sorted(run(binary, root, "dataset-export", "nquads").stdout.splitlines())

def check(binary, root, expected):
    assert exact(binary, root) == expected
    version = json.loads(run(binary, root, "dataset-list", "--json").stdout)["version"]
    run(binary, root, "dataset-verify", "--expect-version", version)
    return version

def exercise(baseline, candidate, work):
    source = work / "source"
    data = work / "generated.nt"
    value = '"' + "x"*2300 + '"'
    regular = [f'<urn:fixture:bulk:{i:05d}> <urn:fixture:p> {value} .' for i in range(8192)]
    special = [
        '<urn:fixture:bulk:00000> <urn:fixture:p> <urn:fixture:other-value> .',
        '<urn:fixture:anchor> <urn:fixture:hasBlank> _:bulk .',
        r'_:bulk <urn:fixture:label> "L\"ine\n中"@en .',
        '<urn:fixture:typed> <urn:fixture:value> "42"^^<http://www.w3.org/2001/XMLSchema#integer> .',
        '<urn:fixture:long> <urn:fixture:value> "'+"x"*9000+'" .',
    ]
    data.write_text("\n".join(regular + special)+"\n",encoding="utf-8")
    assert data.stat().st_size > THRESHOLD
    run(baseline,source,"dataset-create")
    run(baseline,source,"dataset-update","-",data="INSERT DATA { <urn:fixture:old> <urn:fixture:p> <urn:fixture:oldValue> . }")
    run(baseline,source,"dataset-checkpoint",*BUDGET)
    run(baseline,source,"dataset-update","-","--load-source","<urn:fixture:source>",data,data="LOAD <urn:fixture:source>")
    run(baseline,source,"dataset-update","-",data="""DELETE DATA { <urn:fixture:old> <urn:fixture:p> <urn:fixture:oldValue> . };
        INSERT DATA { <urn:fixture:old> <urn:fixture:p> <urn:fixture:newValue> . };
        CREATE GRAPH <urn:fixture:named>;
        INSERT DATA { GRAPH <urn:fixture:named> { <urn:fixture:namedSubject> <urn:fixture:p> <urn:fixture:namedValue> . } }""")
    expected = exact(baseline,source)
    assert len(expected) == len(regular) + len(special) + 2
    assert set(regular) <= set(expected)
    del regular  # no need to retain a second 18 MiB copy of generated lexical rows
    assert "<urn:fixture:old> <urn:fixture:p> <urn:fixture:newValue> ." in expected
    assert "<urn:fixture:namedSubject> <urn:fixture:p> <urn:fixture:namedValue> <urn:fixture:named> ." in expected
    assert special[0] in expected and special[3] in expected and special[4] in expected
    blank = next(row.split()[2] for row in expected if row.startswith("<urn:fixture:anchor> "))
    assert blank.startswith("_:") and any(row.startswith(blank+" <urn:fixture:label> ") for row in expected)
    original_version = check(baseline,source,expected)
    original = manifest(source)
    # Find and prove a single physical canonical batch exceeds the threshold.
    large = max(active(source),key=lambda p:p.stat().st_size)
    raw = large.read_bytes()
    seq,pos = wal_sequence(raw)
    batch_count, = struct.unpack_from("<Q",raw,pos+8)
    assert batch_count == 1
    tag,length = struct.unpack_from("<BQ",raw,pos+16)
    assert tag == 1 and length >= THRESHOLD
    payload = raw[pos+25:pos+25+length]
    assert len(payload) == length and payload.rstrip().endswith(b".")
    # Both arms receive identical copies of the same catalog; data is compared
    # after a real scoped version-pinned full bounded checkpoint.
    arms = (("candidate",candidate),) if baseline == candidate else (("baseline",baseline),("candidate",candidate))
    for label,binary in arms:
        root = work/label
        shutil.copytree(source,root)
        run(binary,root,"dataset-checkpoint","--expect-version",original_version,*BUDGET)
        assert check(binary,root,expected) != original_version
        shutil.rmtree(root)
    # A valid CRC batch may arrive in a nonmonotonic physical ID order.
    # Move one of the first subject's two distinct rows to the very end,
    # after enough other subjects to have spilled the scratch tree. The
    # subject already has a physical ID, so this is a true reversal.
    rows = payload.splitlines(keepends=True)
    repeated = [i for i,row in enumerate(rows) if row.startswith(b"<urn:fixture:bulk:00000> ")]
    assert len(repeated) == 2 and repeated[-1] < len(rows)-1
    rows.append(rows.pop(repeated[-1]))
    reversed_body = b"".join(rows)
    assert len(reversed_body) == length and reversed_body != payload
    reversed_wal = resign(raw[:pos+25]+reversed_body)
    for label,binary in arms:
        root = work/f"reverse-{label}"
        shutil.copytree(source,root)
        (root/large.name).write_bytes(reversed_wal)
        run(binary,root,"dataset-checkpoint","--expect-version",original_version,*BUDGET)
        assert check(binary,root,expected) != original_version
        shutil.rmtree(root)
    print(f"valid-CRC reordered batch: {len(arms)} arm(s) exact after physical-key reversal")
    del rows,reversed_body,reversed_wal
    expected_count = len(expected)
    del expected  # corruption controls only inspect unchanged file hashes
    # Valid-CRC malformed late token and altered generation/sequence/length
    # must fail, as must CRC damage and unsupported legacy header in a managed
    # identity-pinned journal. Both product arms keep all catalog bytes intact.
    def changed_field(offset,field):
        altered=bytearray(raw[:-4])
        altered[offset:offset+len(field)]=field
        return resign(altered)
    def invalid_body():
        body=payload.rstrip()[:-1]+b"!\n"
        assert len(body)>=THRESHOLD
        return resign(raw[:pos+17]+struct.pack("<Q",len(body))+body)
    def duplicate_body():
        first = payload.split(b"\n",1)[0]+b"\n"
        body = payload+first
        return resign(raw[:pos+17]+struct.pack("<Q",len(body))+body)
    mutations={
        "duplicate-effective-valid-crc":duplicate_body,
        "crc":lambda:raw[:-1]+bytes([raw[-1]^1]),
        "malformed-valid-crc":invalid_body,
        "wrong-generation-valid-crc":lambda:changed_field(16,bytes([raw[16]^1])),
        "wrong-sequence-valid-crc":lambda:changed_field(pos,struct.pack("<Q",seq+1)),
        "wrong-length-valid-crc":lambda:changed_field(pos+17,struct.pack("<Q",length+1)),
        "legacy-managed-header":lambda:resign(b"TBWAL001"+raw[8:-4]),
    }
    for name,make_damaged in mutations.items():
        # Construct one mutation at a time to keep the large-literal fixture
        # bounded and disposable; never materialize six damaged WALs together.
        damaged=make_damaged()
        errors=[]
        for label,binary in arms:
            root=work/f"{name}-{label}"
            shutil.copytree(source,root)
            (root/large.name).write_bytes(damaged)
            before=manifest(root)
            result=run(binary,root,"dataset-checkpoint","--expect-version",original_version,*BUDGET,check=False)
            assert result.returncode==1 and not result.stdout,(name,label,result)
            assert manifest(root)==before,(name,label,"published or leaked temp")
            errors.append(result.stderr)
            shutil.rmtree(root)
        assert all(x==errors[0] for x in errors),(name,errors)
        print(name+f": {len(arms)} arm(s) refuse, catalog bytes unchanged")
        del damaged
    assert manifest(source)==original
    print(f"Large canonical {length}B batch and small tail: {expected_count} exact RDF rows; seven fail-closed controls")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate",type=Path)
    p.add_argument("--baseline",type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb-checkpoint-buffered-") as work:
        exercise((a.baseline or a.candidate).resolve(),a.candidate.resolve(),Path(work))
