#!/usr/bin/env python3
"""Offline exact-input UCD regeneration and tamper gate; no downloads.

Run from the checkout: python3 tests/unicode_case_provenance.py /path/to/official-ucd
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "tools" / "generate_unicode_case.py"
HEADER = ROOT / "src" / "rdf" / "unicode_case_data.hpp"
NAMES = ("ReadMe.txt", "UnicodeData.txt", "SpecialCasing.txt", "DerivedCoreProperties.txt")


def run(directory):
    return subprocess.run([sys.executable, str(GENERATOR), str(directory)],
                          capture_output=True, timeout=20, check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ucd", type=Path)
    args = parser.parse_args()
    exact = run(args.ucd)
    assert exact.returncode == 0, exact.stderr
    assert exact.stdout == HEADER.read_bytes(), "regenerated header differs"
    with tempfile.TemporaryDirectory() as temp:
        fixture = Path(temp)
        for name in NAMES:
            shutil.copyfile(args.ucd / name, fixture / name)
        for name in NAMES:
            target = fixture / name
            original = target.read_bytes()
            # Change just one valid comment/whitespace byte; version markers stay intact.
            target.write_bytes(original + b" ")
            changed = run(fixture)
            assert changed.returncode == 2 and changed.stdout == b"", name
            assert ("input checksum mismatch: " + name).encode() in changed.stderr, name
            target.write_bytes(original)
            target.unlink()
            missing = run(fixture)
            assert missing.returncode == 2 and missing.stdout == b"", name
            target.write_bytes(original)
    print("exact header and all four tamper/missing controls passed")


if __name__ == "__main__":
    main()
