"""Opt-in compatibility check with an independently verified old release CLI.

Provide OLD_CLI NEW_CLI COLD_FIXTURE. COLD_FIXTURE must contain a valid
TBDSET08 catalog; this script never modifies the provided fixture.
"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(binary, *args, ok=True, data=None):
    p = subprocess.run([binary, *map(str, args)], input=data,
                       capture_output=True, timeout=30)
    assert (p.returncode == 0) == ok, (binary, args, p.returncode, p.stdout, p.stderr)
    if not ok:
        assert not p.stdout and b"invalid dataset head" in p.stderr, p
    return p


def content(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.iterdir() if p.is_file()}


def verify(old, new, cold_fixture):
    with TemporaryDirectory() as d:
        root = Path(d)
        legacy = root / "legacy"
        run(old, "dataset-create", legacy)
        raw = (legacy / "HEAD").read_bytes()
        run(new, "dataset-verify", legacy)
        run(old, "dataset-verify", legacy)
        assert (legacy / "HEAD").read_bytes() == raw
        print("Legacy dataset still readable by new and old binary")
        cold = root / "cold"
        shutil.copytree(cold_fixture, cold)
        assert (cold / "HEAD").read_bytes().startswith(b"TBDSET08")
        run(new, "dataset-verify", cold)
        before = content(cold)
        run(old, "dataset-verify", cold, ok=False)
        run(old, "dataset-update", cold, "-", data=b"INSERT DATA { <urn:wrong> <urn:p> <urn:o> }", ok=False)
        assert content(cold) == before
        archive = root / "archive"
        run(new, "dataset-backup", cold, archive)
        assert (archive / "BACKUP").read_bytes().startswith(b"TBDBAK06")
        saved = content(archive)
        run(old, "dataset-backup-verify", archive, ok=False)
        run(old, "dataset-restore", archive, root / "wrong-restore", ok=False)
        assert not (root / "wrong-restore").exists() and content(archive) == saved
        print("Old release rejected cold live/backup verify, update and restore; all source bytes unchanged")


if __name__ == "__main__":
    verify(*(Path(p).absolute() for p in sys.argv[1:4]))
