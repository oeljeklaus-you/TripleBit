"""Exact live checkpoint+WAL verification, tested against eager set semantics."""
import argparse
import math
import random
import subprocess
import json
from pathlib import Path
import struct
import sys
import tempfile
import zlib

from static_verify import build, call, manifest, measured_verify


def receipt_args(version, count=False, graph="DEFAULT"):
    return ["--graph", graph, "--expect-version", version] + (["--with-triple-count"] if count else [])


def receipt(version, count):
    return {"status": "verified", "scope": "single_graph", "version": version,
            "graph": None, "triples": count}


def active(root):
    head = (root / "HEAD").read_bytes()
    return sorted(p for p in root.glob("*.txn") if p.name.encode() in head)


def wal_sequence(raw):
    assert raw[:8] == b"TBWAL002", raw[:8]
    generation_size, = struct.unpack_from("<Q", raw, 8)
    pos = 16 + generation_size
    return struct.unpack_from("<Q", raw, pos)[0], pos


def resign(data):
    return data + struct.pack("<I", zlib.crc32(data))


def replace_batches(raw, batches):
    _, pos = wal_sequence(raw)
    payload = raw[:pos+8] + struct.pack("<Q", len(batches))
    for tag, body in batches:
        body = body.encode("utf-8")
        payload += struct.pack("<BQ", tag, len(body)) + body
    return resign(payload)


def exact(binary, root, expected):
    info = json.loads(call(binary, root, "dataset-info", "--with-version").stdout)
    triples = set(call(binary, root, "dataset-export", "turtle", "--graph", "DEFAULT").stdout.splitlines())
    assert triples == expected, (triples, expected)
    assert info["graphs"][0]["triples"] == len(expected), info
    return info["version"]


def exact_copy(binary, root, scratch, expected, version):
    scratch.mkdir()
    archive = scratch / "archive"
    restored = scratch / "restored"
    before = manifest(root)
    def limit():
        import resource
        amount = 128 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (amount, amount))
    def run(command, *args, code=0):
        result = subprocess.run([str(binary), command, *map(str, args)], capture_output=True,
                                timeout=45, preexec_fn=limit if sys.platform.startswith("linux") else None)
        assert result.returncode == code and (code == 0 or not result.stdout), result
        return result.stdout
    archive_id = json.loads(run("dataset-backup", root, archive, "--expect-version", version,
                                "--with-archive-id"))["archive_id"]
    inventory = json.loads(run("dataset-backup-verify", archive, "--expect-archive-id", archive_id,
                               "--with-graph-counts"))
    counts = {row["graph"]: row["triples"] for row in inventory["graph_counts"]}
    assert counts == {None: len(expected), "urn:other": 1}, counts
    archived = manifest(archive)
    restored_id = json.loads(run("dataset-restore", archive, restored, "--expect-archive-id",
                                 archive_id, "--with-receipt"))["restored_version"]
    assert restored_id not in (version, archive_id)
    assert exact(binary, restored, expected) == restored_id
    assert sorted(call(binary, restored, "dataset-export", "nquads").stdout.splitlines()) == sorted(
        call(binary, root, "dataset-export", "nquads").stdout.splitlines())
    assert not any(archive.glob("*.txn")) and not any(restored.glob("*.txn"))
    assert manifest(root) == before and manifest(archive) == archived
    stable = manifest(restored)
    # Existing final directories are never replaced by a competing copy.
    run("dataset-backup", root, archive, code=1)
    run("dataset-restore", archive, restored, code=1)
    assert manifest(root) == before and manifest(archive) == archived and manifest(restored) == stable
    return 2


def refused_copy(binary, root, target):
    before = manifest(root)
    result = subprocess.run([str(binary), "dataset-backup", str(root), str(target)],
                            capture_output=True, timeout=45)
    assert result.returncode == 1 and not result.stdout, result
    assert manifest(root) == before and not target.exists()
    assert not list(target.parent.glob(".triplebit-copy-*"))


def exercise(candidate, baseline, root):
    reference = baseline or candidate
    call(reference, root, "dataset-create")
    a = '<urn:a> <urn:p> <urn:x> .'
    b = '<urn:b> <urn:p> <urn:y> .'
    c = '<urn:c> <urn:q> "hello" .'
    d = '<urn:b> <urn:p> <urn:x> .'
    e = '<urn:e> <urn:r> "北京" .'
    f = '<urn:f> <urn:r> <urn:new> .'
    call(reference, root, "dataset-update", "-", data=f"INSERT DATA {{ {a} {b} {c} }}")
    call(reference, root, "dataset-update", "-", data="CREATE GRAPH <urn:other>; INSERT DATA { GRAPH <urn:other> { <urn:s> <urn:p> <urn:o> } }")
    call(reference, root, "dataset-checkpoint", "--memory-mib", "64")
    call(reference, root, "dataset-update", "-", data=f"DELETE DATA {{ {a} }}; INSERT DATA {{ {d} {e} }}")
    call(reference, root, "dataset-update", "-", data=f"DELETE DATA {{ {d} }}; INSERT DATA {{ {a} {f} }}")
    expected = {a, b, c, e, f}
    version = exact(reference, root, expected)
    # Real writer-generated multi-segment mixed update.
    assert json.loads(call(candidate, root, "dataset-verify", *receipt_args(version, True)).stdout) == receipt(version, len(expected))
    original = manifest(root)
    copies = exact_copy(candidate, root, root.parent / "real-copy", expected, version)
    segments = sorted(active(root), key=lambda p: wal_sequence(p.read_bytes())[0])
    assert len(segments) == 2, segments
    raw1, raw2 = [p.read_bytes() for p in segments]
    assert [wal_sequence(p.read_bytes())[0] for p in segments] == [1, 2]
    # WAL integrity verification has always applied set union/difference even
    # for valid-CRC redundant edits that the normal writer would coalesce.
    unknown = '<urn:unknown> <urn:never> <urn:missing> .'
    alias = '<urn:c> <urn:q> "hello"^^<http://www.w3.org/2001/XMLSchema#string> .'
    join = lambda *values: "\n".join(values) + "\n"
    first = replace_batches(raw1, [
        (1, join(a, a, alias)), (2, join(d, unknown, a, a)),
        (1, join(d, e, e)), (2, join(unknown)),
    ])
    second = replace_batches(raw2, [
        (1, join(e, d)), (2, join(d, d, unknown)),
        (1, join(a, a, f)), (2, join(f, f)), (1, join(f)),
    ])
    refusals = 0
    try:
        segments[0].write_bytes(first)
        segments[1].write_bytes(second)
        version = exact(reference, root, expected)
        assert json.loads(call(candidate, root, "dataset-verify", *receipt_args(version, True)).stdout) == receipt(version, len(expected))
        copies += exact_copy(candidate, root, root.parent / "redundant-copy", expected, version)
        # A different count catches naive tag arithmetic and wrong no-op handling.
        only = replace_batches(raw2, [(2, join(a, unknown, d, d, e)), (1, join(f, f, alias))])
        segments[1].write_bytes(only)
        alternate = {b, c, f}
        assert exact(reference, root, alternate) == version
        assert json.loads(call(candidate, root, "dataset-verify", *receipt_args(version, True)).stdout) == receipt(version, len(alternate))
        copies += exact_copy(candidate, root, root.parent / "alternate-copy", alternate, version)
        _, sequence_pos = wal_sequence(second)
        wrong_seq = bytearray(second[:-4])
        struct.pack_into("<Q", wrong_seq, sequence_pos, 99)
        wrong_gen = bytearray(second[:-4])
        wrong_gen[16] ^= 1
        damaged = {
            "checksum": second[:-1] + bytes([second[-1] ^ 1]),
            "sequence": resign(wrong_seq),
            "generation": resign(wrong_gen),
            "malformed RDF": replace_batches(raw2, [(1, "<urn:s> <urn:p> broken")]),
            "unknown tag": replace_batches(raw2, [(8, join(a))]),
            "truncated": second[:-5],
        }
        other = receipt_args(version, True, "<urn:other>")
        for label, payload in damaged.items():
            segments[1].write_bytes(payload)
            for binary in ([candidate, baseline] if baseline else [candidate]):
                for args in (receipt_args(version), ["--with-version"]):
                    bad = call(binary, root, "dataset-verify", *args, check=False)
                    assert bad.returncode == 1 and not bad.stdout, (label, bad)
                    refusals += 1
            assert json.loads(call(candidate, root, "dataset-verify", *other).stdout)["triples"] == 1
            refused_copy(candidate, root, root.parent / "must-not-publish")
            refusals += 1
        # Exceed both inline WAL dictionaries/overlays and vary both base
        # membership and repeated edits of previously spilled keys.
        rng = random.Random(20261225)
        population = [a, b, c, d, e, f] + [
            f'<urn:random:{i}> <urn:p:{i%7}> <urn:object:{i%53}> .' for i in range(900)]
        model = {a,b,c}
        batches = [(1, join(*population))]
        model.update(population)
        for _ in range(30):
            tag = rng.choice((1,2))
            rows = rng.choices(population + [unknown], k=80)
            batches.append((tag,join(*rows)))
            if tag == 1:
                model.update(rows)
            else:
                model.difference_update(rows)
        segments[0].write_bytes(replace_batches(raw1,batches[:16]))
        segments[1].write_bytes(replace_batches(raw2,batches[16:]))
        assert exact(reference,root,model) == version
        assert json.loads(call(candidate,root,"dataset-verify",*receipt_args(version,True)).stdout) == receipt(version,len(model))
        copies += exact_copy(candidate, root, root.parent / "spilled-copy", model, version)
        segments[0].write_bytes(first)
        segments[1].write_bytes(second)
        # Corruption of the validated base must also prevent replay success.
        base = max((p for p in root.glob("graph-*.tb") if p.name.encode() in (root/"HEAD").read_bytes()), key=lambda p: p.stat().st_size)
        base_raw = base.read_bytes()
        try:
            base.write_bytes(base_raw[:-8])
            bad = call(candidate, root, "dataset-verify", *receipt_args(version, True), check=False)
            assert bad.returncode == 1 and not bad.stdout, bad
            refusals += 1
            refused_copy(candidate, root, root.parent / "must-not-publish")
            refusals += 1
        finally:
            base.write_bytes(base_raw)
        bad = call(candidate, root, "dataset-verify", "--graph", "DEFAULT", "--with-triple-count", check=False)
        assert bad.returncode == 1 and not bad.stdout, bad
        bad = call(candidate, root, "dataset-verify", *receipt_args("0-0", True), check=False)
        assert bad.returncode == 4 and not bad.stdout, bad
        if sys.platform.startswith("linux"):
            good = call(candidate, root, "dataset-verify", *receipt_args(version, True), "--address-space-mib", "128")
            assert json.loads(good.stdout) == receipt(version, len(expected))
    finally:
        segments[0].write_bytes(raw1)
        segments[1].write_bytes(raw2)
    assert manifest(root) == original
    assert exact(reference, root, expected) == version
    print("exact active WAL backup/restore and no-clobber checks:", copies, flush=True)
    return refusals


def compatibility(binary, root):
    # A single oversized but valid-CRC WAL term exhausts the existing
    # 32 MiB replay charge. The explicit compatibility path must still
    # produce the exact archive, never change source or bless bad CRC.
    root.mkdir()
    source = root / "oversized-source"
    call(binary, source, "dataset-create")
    base = '<urn:base> <urn:p> <urn:o> .'
    call(binary, source, "dataset-update", "-", data=f"INSERT DATA {{ {base} }}")
    call(binary, source, "dataset-checkpoint")
    call(binary, source, "dataset-update", "-", data="INSERT DATA { <urn:s> <urn:p> <urn:o> }")
    segment, = active(source)
    huge = '<urn:huge> <urn:p> "' + "x" * (12 * 1024 * 1024) + '" .'
    original = segment.read_bytes()
    valid = replace_batches(original, [(1, huge + "\n")])
    try:
        segment.write_bytes(valid)
        wanted = {base, huge}
        version = exact(binary, source, wanted)
        before = manifest(source)
        archive = root / "archive"
        aid = json.loads(call(binary, source, "dataset-backup", archive, "--expect-version", version,
                              "--with-archive-id").stdout)["archive_id"]
        checked = manifest(archive)
        restored = root / "restored"
        call(binary, archive, "dataset-restore", restored, "--expect-archive-id", aid)
        exact(binary, restored, wanted)
        assert manifest(source) == before and manifest(archive) == checked
        segment.write_bytes(valid[:-1] + bytes([valid[-1] ^ 1]))
        refused_copy(binary, source, root / "must-not-publish")
    finally:
        segment.write_bytes(original)
    print("Explicit oversized-WAL resource compatibility and checksum refusal passed", flush=True)


def scale(candidate, baseline, root, rows, mode):
    reference = baseline or candidate
    build(reference, root, rows, mode)
    side = math.isqrt(rows) + 1
    def base_row(i):
        s, o = (i//side, i%side) if mode == "dense" else (i, i)
        return f"<https://example.test/s/{s:09}> <urn:p:large> <https://example.test/o/{o:09}> ."
    removed = [base_row(i) for i in range(24)]
    added = [f'<urn:wal:s:{i}> <urn:p:large> <urn:wal:o:{i}> .' for i in range(32)]
    call(reference, root, "dataset-update", "-", data="DELETE DATA { " + " ".join(removed) + " }; INSERT DATA { " + " ".join(added) + " }")
    call(reference, root, "dataset-update", "-", data="DELETE DATA { " + " ".join(added[:8]) + " }; INSERT DATA { " + " ".join(removed[:4]) + " }")
    info = json.loads(call(reference, root, "dataset-info", "--with-version").stdout)
    count = rows + 2 - 24 + 32 - 8 + 4
    assert info["graphs"] == [{"graph": None, "triples": count, "wal_segments": 2}], info
    version = info["version"]
    expected = receipt(version, count)
    before = manifest(root)
    samples = {}
    sequence = ("candidate",) if baseline is None else ("baseline", "candidate", "candidate", "baseline")
    for name in sequence:
        new = name == "candidate"
        p = measured_verify(candidate if new else baseline, root, "dataset-verify", receipt_args(version,new))
        assert p["code"] == 0 and p["receipt"] == (expected if new else {k:v for k,v in expected.items() if k!="triples"}), p
        samples.setdefault(name, []).append(p)
    if sys.platform.startswith("linux"):
        for name, binary in (("baseline",baseline),("candidate",candidate)):
            if binary is None:
                continue
            p = measured_verify(binary, root, "dataset-verify", receipt_args(version,name=="candidate"),128)
            if name == "candidate":
                assert p["code"] == 0 and p["receipt"] == expected,p
            elif p["code"]==0:
                assert p["receipt"] == {k:v for k,v in expected.items() if k!="triples"},p
            else:
                assert p["receipt"] is None,p
            samples[name+"_128mib"] = p
    assert manifest(root) == before
    return {"rows": count, "wal_segments":2, "version":version, "samples":samples}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--scale", action="append", nargs=2, metavar=("MODE","ROWS"))
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    candidate=a.candidate.resolve()
    baseline=a.baseline.resolve() if a.baseline else None
    with tempfile.TemporaryDirectory(prefix="tb-live-wal-verify-") as tmp:
        root=Path(tmp)
        results={}
        if not a.scale:
            results["semantic_refusals"]=exercise(candidate,baseline,root/"semantic")
            print(json.dumps(results),flush=True)
            compatibility(candidate, root / "compatibility")
        for mode,n in (a.scale or [("dense",70000),("wide",70000)]):
            label=f"{mode}-{n}"
            results[label]=scale(candidate,baseline,root/label,int(n),mode)
            print(json.dumps({label:results[label]}),flush=True)
        if a.output: a.output.write_text(json.dumps(results,indent=2)+"\n")
