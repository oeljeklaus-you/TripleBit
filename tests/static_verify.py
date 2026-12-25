"""Exact verification of checkpoint-only managed graphs, including re-signed corruption."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import zlib

WIDTHS = (5, 1, 4, 6, 3, 3)


def call(binary, root, command, *args, data=None, source=None, check=True, timeout=240):
    return subprocess.run([str(binary), command, str(root), *map(str, args)],
                          input=data, stdin=source, text=True, capture_output=True,
                          check=check, timeout=timeout)


def manifest(root):
    hashes = {}
    for p in root.iterdir():
        if p.is_file():
            with p.open("rb") as f:
                digest = hashlib.sha256()
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
                hashes[p.name] = digest.hexdigest()
    return hashes


def build(binary, root, rows, mode):
    call(binary, root, "dataset-create")
    # Use the actual managed write + checkpoint entry points. All fixtures are
    # synthetic and temporary; no manual catalog/identity manipulation.
    data = root.with_suffix(".ru")
    with data.open("w") as out:
        out.write("INSERT DATA {\n")
        side = math.isqrt(rows) + 1
        for i in range(rows):
            if mode == "dense":
                s, o = i // side, i % side
            else:
                s, o = i, i
            out.write(f"<https://example.test/s/{s:09}> <urn:p:large> <https://example.test/o/{o:09}> .\n")
        # Small predicates around the large bucket and nontrivial lexical data.
        out.write('<urn:s:a> <urn:p:a> <urn:o:a> .\n<urn:s:z> <urn:p:z> "é北京" .\n')
        out.write("}\n")
    with data.open() as source:
        call(binary, root, "dataset-update", "-", source=source)
    call(binary, root, "dataset-checkpoint", "--memory-mib", "64")
    info = json.loads(call(binary, root, "dataset-info", "--with-version").stdout)
    assert info["graphs"] == [{"graph": None, "triples": rows + 2, "wal_segments": 0}], info
    # Retired components may exist until vacuum, but the active catalog has no WAL.
    return info["version"]


def table(raw, index):
    footer = len(raw) - 124
    start, count = struct.unpack_from("<QQ", raw, footer + 16 + index * 16)
    return start, count, WIDTHS[index] * 8 + 4


def sign_record(raw, at, stride):
    struct.pack_into("<I", raw, at + stride - 4, zlib.crc32(raw[at:at+stride-4]))


def mutate_os(raw):
    """Keep both checksums, declared row count, min/max and OS sorting valid."""
    terms = table(raw, 0)[1]
    bucket_start, count, stride = table(raw, 2)
    buckets = [struct.unpack_from("<QQQQ", raw, bucket_start+i*stride) for i in range(count)]
    largest = max(buckets, key=lambda b: b[1])
    # SO and OS each have ceil(n/1024) blocks.
    os_last = largest[3] + (largest[1] + 1023)//1024 - 1
    chunk_start, _, chunk_stride = table(raw, 3)
    entry = chunk_start + os_last*chunk_stride
    _, _, pos, size, _, n = struct.unpack_from("<6Q", raw, entry)
    payload = raw[pos:pos+size]
    # The alternating role bit delimits each integer, including multi-byte varints.
    def decode(i, role):
        value, shift = 0, 0
        while i < len(payload) and payload[i] & 128 == role:
            value |= (payload[i] & 127) << shift
            shift += 7
            i += 1
        return i, value
    pairs = []
    i = 0
    for _ in range(n):
        i, obj = decode(i, 128)
        delta_start = i
        i, d = decode(i, 0)
        subject = obj + d//2 if d % 2 == 0 else obj - d//2 - 1
        pairs.append((obj, subject, delta_start, i))
    assert i == len(payload) and pairs, (i, size)
    obj, subject, a, b = pairs[-1]
    previous = pairs[-2][:2] if len(pairs) > 1 else (0, 0)
    def encode(value):
        delta = value - obj
        d = 2*delta if delta >= 0 else -2*delta-1
        result = bytearray()
        while True:
            result.append(d & 127)
            d >>= 7
            if not d:
                return result
    for alternate in (subject + 1, subject - 1, subject + 2, subject - 2):
        enc = encode(alternate)
        if 1 <= alternate <= terms and (obj, alternate) > previous and len(enc) == b-a:
            damaged = bytearray(raw)
            damaged[pos+a:pos+b] = enc
            struct.pack_into("<Q", damaged, entry+32, zlib.crc32(damaged[pos:pos+size]))
            sign_record(damaged, entry, chunk_stride)
            end = struct.unpack_from("<Q", raw, len(raw)-124)[0]
            struct.pack_into("<I", damaged, end-4, zlib.crc32(damaged[:end-4]))
            return damaged
    raise AssertionError((obj, subject, previous, terms, size))


def check_corruption(binaries, root, version):
    head = (root / "HEAD").read_bytes()
    graph, = [p for p in root.glob("graph-*.tb") if p.name.encode() in head]
    raw = graph.read_bytes()
    original = manifest(root)
    scope = ("--graph", "DEFAULT", "--expect-version", version)
    variants = []
    # Change a semantic field while keeping each index record's CRC valid.
    for t, field in ((0, 4), (1, 0), (2, 1), (3, 4), (4, 2), (5, 2)):
        start, count, stride = table(raw, t)
        assert count
        damaged = bytearray(raw)
        if t == 1:
            struct.pack_into("<Q", damaged, start, struct.unpack_from("<Q", raw, start+stride)[0])
        else:
            at = start + field*8
            struct.pack_into("<Q", damaged, at, struct.unpack_from("<Q", raw, at)[0] ^ 1)
        sign_record(damaged, start, stride)
        variants.append((f"table{t}", damaged))
    variants.append(("OS exact mismatch", mutate_os(raw)))
    for label, damaged in variants:
        graph.write_bytes(damaged)
        try:
            for binary in binaries:
                proc = call(binary, root, "dataset-verify", *scope, check=False)
                assert proc.returncode == 1 and not proc.stdout, (label, proc.returncode, proc.stdout, proc.stderr)
                if label == "OS exact mismatch":
                    assert "SO and OS contain different triples" in proc.stderr, proc.stderr
        finally:
            graph.write_bytes(raw)
    assert manifest(root) == original
    for binary in binaries:
        assert json.loads(call(binary, root, "dataset-verify", *scope).stdout)["version"] == version
    return len(variants)*len(binaries)


def verify(binary, root, version, cap=None):
    return measured_verify(binary, root, "dataset-verify",
                           ["--graph", "DEFAULT", "--expect-version", version], cap)


def measured_verify(binary, root, command, args, cap=None):
    args = list(args)
    if cap is not None:
        args += ["--address-space-mib", str(cap)]
    # wait4 can count pre-exec inherited RSS on Linux. Also sample the
    # executable's VmHWM after exec; the latter excludes the Python builder.
    # Very short processes may exit before any post-exec sample.
    with tempfile.TemporaryFile(mode="w+b") as stdout, tempfile.TemporaryFile(mode="w+b") as stderr:
        cmd = [str(binary), command, str(root), *args]
        start = time.perf_counter()
        observed_hwm = None
        with subprocess.Popen(cmd, stdout=stdout, stderr=stderr) as proc:
            while True:
                if sys.platform.startswith("linux"):
                    try:
                        if Path(f"/proc/{proc.pid}/exe").resolve(strict=True) == binary:
                            for field in Path(f"/proc/{proc.pid}/status").read_text().splitlines():
                                if field.startswith("VmHWM:"):
                                    observed_hwm = max(observed_hwm or 0, int(field.split()[1]))
                                    break
                    except (FileNotFoundError, ProcessLookupError):
                        pass
                done, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if done:
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    break
                if time.perf_counter() - start > 240:
                    proc.kill()
                    _, status, _ = os.wait4(proc.pid, 0)
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    raise TimeoutError(cmd)
                time.sleep(0.005)
            elapsed = time.perf_counter()-start
        stdout.seek(0)
        stderr.seek(0)
        raw = stdout.read()
        return {"seconds": elapsed,
                "wait4_rss_kib": usage.ru_maxrss // (1024 if sys.platform == "darwin" else 1),
                "sampled_executable_hwm_kib": observed_hwm,
                "code": proc.returncode, "receipt": json.loads(raw) if raw else None,
                "stderr": stderr.read().decode().strip()}



def run(candidate, baseline=None, scale=None, output=None):
    binaries = (candidate,) if baseline is None else (baseline, candidate)
    reports = {}
    with tempfile.TemporaryDirectory(prefix="tb-static-verify-") as tmp:
        root = Path(tmp)
        # Force the small vector, dense bitmap, and external sort lanes.
        fixtures = (("small", 17, "wide"), ("dense", 70000, "dense"), ("wide", 70000, "wide"))
        if scale:
            fixtures = ((f"{mode}-{size}", size, mode) for mode, size in scale)
        for label, rows, mode in fixtures:
            graph = root/label
            version = build(binaries[0], graph, rows, mode)
            expected = {"status":"verified", "scope":"single_graph", "version":version, "graph":None}
            before = manifest(graph)
            results = {"rows":rows+2, "mode":mode, "version":version, "samples":{}, "corruption_refusals":0}
            # For large timed fixtures keep the ABBA runs independent; retain
            # the complete re-signed suite on the three CI-sized inputs.
            if not scale:
                results["corruption_refusals"] = check_corruption(binaries, graph, version)
            sequence = ("candidate",) if baseline is None else ("baseline","candidate","candidate","baseline")
            for name in sequence:
                b = candidate if name == "candidate" else baseline
                trial = verify(b, graph, version)
                assert trial["code"] == 0 and trial["receipt"] == expected, trial
                results["samples"].setdefault(name, []).append(trial)
            if sys.platform.startswith("linux"):
                for name, b in (("candidate", candidate), ("baseline", baseline)):
                    if b is None:
                        continue
                    trial = verify(b, graph, version, 128)
                    if name == "candidate":
                        assert trial["code"] == 0 and trial["receipt"] == expected, trial
                    else:
                        assert trial["code"] != 0 or trial["receipt"] == expected, trial
                    results[name+"_128mib"] = trial
            assert manifest(graph) == before
            reports[label] = results
            print(json.dumps({label:results}), flush=True)
    if output:
        output.write_text(json.dumps(reports, indent=2)+"\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--scale", action="append", nargs=2, metavar=("MODE", "ROWS"))
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    scales = [(m, int(n)) for m,n in args.scale] if args.scale else None
    run(args.candidate.resolve(), args.baseline.resolve() if args.baseline else None, scales, args.output)
