#!/usr/bin/env python3
"""Cross-version storage compatibility: run with scalar and sliced CRC CLI binaries."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    args = p.parse_args()
    old, new = args.baseline.resolve(), args.candidate.resolve()

    def call(binary, *argv, data=None, fail=False):
        result = subprocess.run([str(binary), *map(str, argv)], input=data,
                                capture_output=True, timeout=60)
        if fail:
            assert result.returncode != 0, (argv, result.stdout, result.stderr)
        else:
            assert result.returncode == 0, (argv, result.stdout, result.stderr)
        return result.stdout

    with tempfile.TemporaryDirectory(prefix="triplebit-crc-compat-") as temp:
        db = Path(temp)/"data"
        call(old, "dataset-create", db)
        body = ('INSERT DATA { <urn:s:a> <urn:p> "Unicode 测试" . '
                '<urn:s:b> <urn:p> "' + ('abcdef0123456789' * 2048) + '" . }').encode()
        call(old, "dataset-update", db, "-", data=body)
        before = call(old, "dataset-export", db, "nquads")
        assert call(new, "dataset-export", db, "nquads") == before
        assert call(old, "dataset-verify", db) == call(new, "dataset-verify", db)
        call(new, "dataset-update", db, "-", data=b'INSERT DATA { <urn:s:c> <urn:p> "candidate WAL" }')
        updated = call(new, "dataset-export", db, "nquads")
        assert call(old, "dataset-export", db, "nquads") == updated
        files = set(db.glob("graph-*.tb"))
        call(new, "dataset-checkpoint", db)
        new_bases = set(db.glob("graph-*.tb")) - files
        assert len(new_bases) == 1, new_bases
        base = new_bases.pop()
        assert call(old, "dataset-verify", db) == call(new, "dataset-verify", db)
        assert call(old, "dataset-export", db, "nquads") == updated
        deltas = set(db.glob("delta-*.txn"))
        call(old, "dataset-update", db, "-", data=b'INSERT DATA { <urn:s:d> <urn:p> "scalar WAL after sliced checkpoint" }')
        new_deltas = set(db.glob("delta-*.txn")) - deltas
        assert len(new_deltas) == 1, new_deltas
        delta = new_deltas.pop()
        final = call(old, "dataset-export", db, "nquads")
        assert call(new, "dataset-export", db, "nquads") == final
        assert len(final.splitlines()) == 4
        head = (db/"HEAD").read_bytes()
        # Both implementations must reject altered checksum bytes of the
        # active base and committed WAL, without rewriting HEAD.
        for component, offset in ((base, -9), (delta, -1)):
            original = component.read_bytes()
            damaged = bytearray(original)
            damaged[offset] ^= 1
            component.write_bytes(damaged)
            try:
                for binary in (old, new):
                    call(binary, "dataset-verify", db, fail=True)
                    assert (db/"HEAD").read_bytes() == head
            finally:
                component.write_bytes(original)
            assert call(old, "dataset-verify", db) == call(new, "dataset-verify", db)
            assert call(old, "dataset-export", db, "nquads") == call(new, "dataset-export", db, "nquads") == final
    print("Scalar/sliced CRC: exact old and new WAL/snapshot roundtrip, both corruption refusals")


if __name__ == "__main__":
    main()
