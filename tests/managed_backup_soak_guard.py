"""Small Linux negative checks for the optional private soak driver."""
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import tempfile

if not sys.platform.startswith("linux") or len(sys.argv) != 3:
    raise SystemExit("usage Linux: managed_backup_soak_guard.py <triplebit> <soak-driver>")
binary, harness = (Path(arg).resolve() for arg in sys.argv[1:])
wrapper = Path(__file__).with_name("managed_backup_soak.py").resolve()
prefix = ("triplebit-managed-backup-soak-private-v1\n"
          "811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d\n")


def cap():
    resource.setrlimit(resource.RLIMIT_AS, (128 * 1024**2, 128 * 1024**2))


def native(work, text, early=True):
    result = subprocess.run([str(harness), str(work)], capture_output=True, text=True,
                            preexec_fn=cap, timeout=20)
    assert result.returncode == 1 and text in result.stderr and (not early or not result.stdout), result
    print(result.stderr.strip())


def source(work):
    dataset = work / "source"
    subprocess.run([str(binary), "dataset-create", str(dataset)], check=True, preexec_fn=cap, timeout=20)
    version = json.loads(subprocess.run([str(binary), "dataset-verify", str(dataset), "--with-version"],
                         check=True, capture_output=True, preexec_fn=cap, timeout=20).stdout)["version"]
    return version


def manifest(work):
    return {str(f.relative_to(work)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in work.rglob("*") if f.is_file() and not f.is_symlink()}


with tempfile.TemporaryDirectory(prefix="tb-soak-guards-") as scratch:
    root = Path(scratch)

    def make(name):
        work = root / name
        work.mkdir(mode=0o700)
        return work

    work = make("unmarked")
    before = manifest(work)
    native(work, "require verified private synthetic fixture marker")
    assert manifest(work) == before

    work = make("not-private")
    work.chmod(0o755)
    native(work, "require owned private work directory")
    assert not list(work.iterdir())

    work = make("wrong-token")
    source(work)
    (work / ".triplebit-soak-private-fixture").write_text(prefix + "0-0\n")
    before = manifest(work)
    native(work, "private synthetic fixture catalog changed")
    assert manifest(work) == before

    work = make("preexisting-output")
    version = source(work)
    (work / ".triplebit-soak-private-fixture").write_text(prefix + version + "\n")
    existing = work / "pinned-archive"
    existing.write_text("do not overwrite")
    before = manifest(work)
    native(work, "refuse pre-existing private test output")
    assert manifest(work) == before

    work = make("wrong-seed")
    version = source(work)
    (work / ".triplebit-soak-private-fixture").write_text(prefix + version + "\n")
    before = manifest(work)
    native(work, "expected exact one-million checkpoint seed", early=False)
    assert manifest(work) == before

    work = make("symlink-seed")
    (work / "link").symlink_to(existing)
    dest = root / "must-not-create"
    result = subprocess.run([sys.executable, str(wrapper), str(binary), str(harness), str(work), str(dest)],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode != 0 and "seed must be a flat synthetic directory of regular files" in result.stderr
    assert not dest.exists() and existing.read_text() == "do not overwrite"
    print(result.stderr.strip())

print("Six negative safety guards passed; private data and existing output manifests unchanged")
