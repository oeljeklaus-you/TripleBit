"""Exact no-file-write DSDM raw receipt gate; no native invocation."""
import hashlib
import json
import sys
from pathlib import Path
import os, stat

MATRIX_SHA256 = "dd752a7ef43f3f1819989e9d1a4a0746b11a32687501dcb0880001c7cc5cf84d"
MAX_OUTPUT_BYTES = 65536
CASE_COUNT = 34
COUNTER_COUNT = 21

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def matrix():
    path = Path(__file__).with_name("expected.json")
    body = path.read_bytes()
    require(len(body) <= MAX_OUTPUT_BYTES and hashlib.sha256(body).hexdigest() == MATRIX_SHA256,
            "exact expected matrix")
    x = json.loads(body)
    require(len(x["rows"]) == CASE_COUNT and len(x["counter_fields"]) == COUNTER_COUNT,
            "expected schema")
    require(len({r["label"] for r in x["rows"]}) == CASE_COUNT, "unique case labels")
    for row in x["rows"]:
        for role in ("off", "on"):
            require(len(row[role]) == COUNTER_COUNT + 2, "column count")
            require(all(type(v) is int and v >= 0 for v in row[role]), "unsigned integer fields")
    return x

def expected_wire(x, role):
    require(role in (0, 1) and type(role) is int, "role")
    key = "on" if role else "off"
    lines = ["DSDM_CASE " + r["label"] + " " + " ".join(map(str, r[key])) for r in x["rows"]]
    lines.append(x["footer"] + " " + str(role) + " " + str(CASE_COUNT))
    result = ("\n".join(lines) + "\n").encode("ascii")
    require(len(result) <= MAX_OUTPUT_BYTES, "output cap")
    return result

def verify_raw(x, role, actual):
    require(type(actual) is bytes and 0 < len(actual) <= MAX_OUTPUT_BYTES, "bounded raw bytes")
    require(actual == expected_wire(x, role), "exact raw witness/footer mismatch")
    return {"role": role, "cases": CASE_COUNT, "raw_sha256": hashlib.sha256(actual).hexdigest(),
            "performance_claim": False}

def selftest():
    if not __debug__:
        raise RuntimeError("optimized Python forbidden")
    x = matrix()
    for role in (0, 1):
        data = expected_wire(x, role)
        verify_raw(x, role, data)
        lines = data.splitlines(keepends=True)
        first = lines[0].split()
        first[-1] = b"1" if first[-1] == b"0" else b"0"
        mutants = [
            b" ".join(first) + b"\n" + b"".join(lines[1:]),
            b"".join(lines[1:]),
            b"".join(lines[:1] + lines),
            b"".join(lines[1:2] + lines[:1] + lines[2:]),
            data + b"\n",
            data[:-1],
            expected_wire(x, 1 - role),
            b"X" * (MAX_OUTPUT_BYTES + 1),
        ]
        for m in mutants:
            try:
                verify_raw(x, role, m)
            except ValueError:
                continue
            raise RuntimeError("mutated raw witness accepted")
    print("PURE_SOURCE_RECEIVER_SELFTEST_ONLY 2 positive 16 mutants refused")

def bounded_raw(path, empty=False):
    p = Path(path)
    before = p.lstat()
    require(stat.S_ISREG(before.st_mode) and (0 if empty else 1) <= before.st_size <= MAX_OUTPUT_BYTES,
            "bounded regular raw receipt")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        require(stat.S_ISREG(opened.st_mode) and (opened.st_dev, opened.st_ino, opened.st_size) ==
                (before.st_dev, before.st_ino, before.st_size), "same raw receipt file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(opened.st_size + 1)
        after = os.fstat(fd)
        require(len(raw) == opened.st_size and (after.st_dev, after.st_ino, after.st_size,
                after.st_mtime_ns, after.st_ctime_ns) == (opened.st_dev, opened.st_ino,
                opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns), "stable exact raw receipt")
        return raw
    finally:
        os.close(fd)

def verify_files(role, stdout, stderr, exit_status):
    require(__debug__, "optimized Python forbidden")
    require(bounded_raw(stderr, True) == b"" and bounded_raw(exit_status) == b"0\n",
            "exact raw empty stderr and zero process status")
    return verify_raw(matrix(), role, bounded_raw(stdout))

if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) == 6 and sys.argv[1] == "--verify-role" and sys.argv[2] in ("0", "1"):
        print(json.dumps(verify_files(int(sys.argv[2]), *sys.argv[3:]), sort_keys=True))
    else:
        raise SystemExit("exact --selftest or --verify-role 0/1 stdout stderr exit-status only")
