"""Prepare/verify the exact pinned SHACL fixture subset, never skip comparison."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

MANIFEST = Path(__file__).with_name("w3c-shacl-fixtures.json")
REVISION = "bbd8296379a019802b014ccf8d8597089bf8354d"
PREFIX = "data-shapes-test-suite/tests/core"
GROUP_COUNTS = {"property": 18, "node": 4, "path": 5}


def load_manifest():
    manifest = json.loads(MANIFEST.read_text())
    if (manifest["repository"] != "https://github.com/w3c/data-shapes"
            or manifest["revision"] != REVISION or manifest["path_prefix"] != PREFIX):
        raise ValueError("unexpected fixture source or revision")
    files = manifest["files"]
    counts = dict.fromkeys(GROUP_COUNTS, 0)
    for name, digest in files.items():
        if not re.fullmatch(r"(property|node|path)/[A-Za-z0-9-]+\.ttl", name):
            raise ValueError(f"unsafe fixture name: {name}")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"invalid fixture digest: {name}")
        counts[name.split("/")[0]] += 1
    if counts != GROUP_COUNTS:
        raise ValueError(f"unexpected fixture roster: {counts}")
    return files


def verify(cache, files):
    if not cache.is_dir() or cache.is_symlink():
        raise ValueError("fixture cache must be a regular directory")
    entries = {p.name for p in cache.iterdir()}
    if entries != set(GROUP_COUNTS):
        raise ValueError(f"unexpected fixture cache directories: {entries}")
    observed = {}
    for group in GROUP_COUNTS:
        directory = cache / group
        if not directory.is_dir() or directory.is_symlink():
            raise ValueError(f"unexpected fixture directory: {group}")
        for path in directory.iterdir():
            name = group + "/" + path.name
            if not path.is_file() or path.is_symlink() or name not in files:
                raise ValueError(f"unexpected fixture cache entry: {name}")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != files[name]:
                raise ValueError(f"fixture SHA-256 mismatch: {name}")
            observed[name] = digest
    if observed != files:
        raise ValueError(f"missing fixtures: {sorted(files.keys() - observed.keys())}")


def prepare(repo, cache, files):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], timeout=20)
    if git("rev-parse", "HEAD").decode().strip() != REVISION:
        raise ValueError("SHACL source checkout is not the pinned revision")
    if cache.exists() or cache.is_symlink():
        raise ValueError("cache-miss destination already exists")
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".shacl-fixtures-", dir=cache.parent) as temp:
        stage = Path(temp) / "verified"
        stage.mkdir()
        for group in GROUP_COUNTS:
            (stage / group).mkdir()
        for name, digest in sorted(files.items()):
            source = PREFIX + "/" + name
            # Compare checked-out bytes and the immutable Git blob. The
            # manifest was generated from the official pinned Git objects.
            entry = git("ls-tree", REVISION, "--", source).decode().strip()
            mode, kind, sha = entry.split("\t")[0].split()
            if mode != "100644" or kind != "blob":
                raise ValueError(f"unexpected upstream file mode: {name}")
            raw = git("cat-file", "blob", sha)
            path = repo / source
            if path.is_symlink() or path.read_bytes() != raw:
                raise ValueError(f"upstream checkout differs from Git object: {name}")
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f"upstream SHA-256 mismatch: {name}")
            (stage / name).write_bytes(raw)
        verify(stage, files)
        os.rename(stage, cache)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--checkout", type=Path)
    args = parser.parse_args()
    files = load_manifest()
    if args.checkout is not None:
        prepare(args.checkout, args.cache, files)
    verify(args.cache, files)
    print(f"Verified {len(files)} exact SHACL fixtures at {REVISION}")


if __name__ == "__main__":
    main()
