"""Linux process-bound, version-pinned update preview (never publishes)."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        print("address-space preview test is Linux-only")
        return
    import resource

    binary = args.binary.resolve()
    with TemporaryDirectory(prefix="triplebit-update-preview-limit-") as tmp:
        root = Path(tmp)
        db = root / "dataset"

        def run(*args, code=0, preexec_fn=None, input=None):
            p = subprocess.run([binary, *args], text=True, input=input,
                               capture_output=True, timeout=120, preexec_fn=preexec_fn)
            assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
            return p

        run("dataset-create", db)
        run("dataset-update", db, "-", input="INSERT DATA { <urn:seed> <urn:p> <urn:o> }")
        version = json.loads(run("dataset-list", db, "--json").stdout)["version"]
        before = run("dataset-export", db, "nquads").stdout
        head = (db / "HEAD").read_bytes()
        files = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        request = root / "request.ru"
        rows = 50000
        with request.open("w") as out:
            out.write("INSERT DATA { GRAPH <urn:preview> {\n")
            for i in range(rows):
                out.write(f'<urn:subject:{i}> <urn:p> "{i}-' + "x" * 512 + '" .\n')
            out.write("} }\n")
        cmd = ("dataset-update", db, request, "--expect-version", version, "--dry-run")
        low = run(*cmd, "--address-space-mib", "32", code=1)
        assert not low.stdout and "dataset update preview allocation failed under address-space limit" in low.stderr, low.stderr
        def inherited():
            current, hard = resource.getrlimit(resource.RLIMIT_AS)
            requested = 32 * 1024 * 1024
            if current != resource.RLIM_INFINITY:
                requested = min(requested, current)
            resource.setrlimit(resource.RLIMIT_AS, (requested, hard))
        inherited_refusal = run(*cmd, "--address-space-mib", "512", code=1, preexec_fn=inherited)
        assert not inherited_refusal.stdout and "dataset update preview allocation failed under address-space limit" in inherited_refusal.stderr
        success = json.loads(run(*cmd, "--address-space-mib", "512").stdout)
        assert success == {"status": "preview", "version": version, "staged_inserted": rows,
                           "staged_deleted": 0, "registered_graphs": ["urn:preview"], "removed_graphs": []}, success
        assert (db / "HEAD").read_bytes() == head and run("dataset-export", db, "nquads").stdout == before
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == files
        print(f"{rows} staged triples: 32 MiB refusal, inherited limit preserved, 512 MiB preview and no publication")


if __name__ == "__main__":
    main()
