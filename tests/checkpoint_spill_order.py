"""Exact 40k-row spilled checkpoint controls, with an optional independent base CLI."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile

from live_wal_verify import active, resign, wal_sequence
from static_verify import call, manifest

BUDGET = ("--memory-mib", "1", "--timeout-ms", "120000")


def verify(binary, root, expected):
    version = json.loads(call(binary, root, "dataset-list", "--json").stdout)["version"]
    rows = sorted(call(binary, root, "dataset-export", "nquads", "--expect-version", version).stdout.splitlines())
    assert rows == expected, (len(rows), len(expected))
    call(binary, root, "dataset-verify", "--expect-version", version)
    return version


def exercise(base, candidate, work):
    arms = [("candidate", candidate)] if base == candidate else [("baseline", base), ("candidate", candidate)]
    for mixed in (False, True):
        label = "mixed" if mixed else "single"
        source = work / f"source-{label}"
        native = work / f"rows-{label}.nt"
        indexes = range(199, -1, -1) if mixed else range(200)
        lines = [f"<urn:s{s:03d}> <urn:p{int(mixed and (s+o)%2)}> <urn:o{o:03d}> ."
                 for s in indexes for o in indexes]
        native.write_text("\n".join(lines)+"\n", encoding="ascii")
        expected = sorted(lines)
        call(base, source, "dataset-create")
        call(base, source, "dataset-update", "-", "--load-source", "<urn:rows>", native, data="LOAD <urn:rows>")
        version = verify(base, source, expected)
        original = manifest(source)
        for arm, binary in arms:
            root = work / f"{label}-{arm}"
            shutil.copytree(source, root)
            call(binary, root, "dataset-checkpoint", "--expect-version", version, *BUDGET)
            assert verify(binary, root, expected) != version
        print(f"{label} 40000-row exact checkpoint: {len(arms)} arm(s)", flush=True)
        # One complete physical WAL batch. All records are short, but the
        # 40k effective rows exceed the 1 MiB paired spool workspace.
        wal, = active(source)
        raw = wal.read_bytes()
        _, pos = wal_sequence(raw)
        assert struct.unpack_from("<Q", raw, pos+8)[0] == 1
        tag, length = struct.unpack_from("<BQ", raw, pos+16)
        body = raw[pos+25:-4]
        assert tag == 1 and len(body) == length
        records = body.splitlines(keepends=True)
        assert len(records) == 40000 and records[0].split()[0] == records[1].split()[0]
        # Move distinct row of the first lexical subject after other subjects,
        # preserving repeated physical ID and recomputing valid CRC.
        records.append(records.pop(1))
        reordered = b"".join(records)
        assert len(reordered) == length and reordered != body
        reversed_wal = resign(raw[:pos+25]+reordered)
        for arm, binary in arms:
            root = work / f"{label}-reverse-{arm}"
            shutil.copytree(source, root)
            (root/wal.name).write_bytes(reversed_wal)
            call(binary, root, "dataset-checkpoint", "--expect-version", version, *BUDGET)
            assert verify(binary, root, expected) != version
        print(f"{label} valid-CRC physical reversal: {len(arms)} arm(s) exact", flush=True)
        duplicate = body + body.splitlines(keepends=True)[0]
        mutations = {"crc": raw[:-1]+bytes([raw[-1]^1]),
                     "duplicate-effective-valid-crc": resign(raw[:pos+17]+struct.pack("<Q", len(duplicate))+duplicate)}
        for name, damaged in mutations.items():
            errors = []
            for arm, binary in arms:
                root = work / f"{label}-{name}-{arm}"
                shutil.copytree(source, root)
                (root/wal.name).write_bytes(damaged)
                before = manifest(root)
                result = call(binary, root, "dataset-checkpoint", "--expect-version", version, *BUDGET, check=False)
                assert result.returncode == 1 and not result.stdout, (name, arm, result)
                assert manifest(root) == before, (name, arm, "published or leaked temp")
                errors.append(result.stderr)
            assert all(error == errors[0] for error in errors), (name, errors)
            print(f"{label} {name}: {len(arms)} arm(s) refuse, exact input bytes unchanged", flush=True)
        assert manifest(source) == original


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb-spill-order-") as work:
        exercise((args.baseline or args.candidate).resolve(), args.candidate.resolve(), Path(work))
