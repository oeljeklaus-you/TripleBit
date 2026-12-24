"""Linux address-space limit for an explicitly guarded durable recorded write."""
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
        print("guarded recorded address-space limit test is Linux-only")
        return
    import resource

    binary = args.binary.resolve()
    with TemporaryDirectory(prefix="triplebit-guarded-recorded-limit-") as tmp:
        root = Path(tmp)
        db = root / "dataset"

        def run(*args, code=0, preexec_fn=None, input=None):
            p = subprocess.run([binary, *args], text=True, input=input,
                               capture_output=True, timeout=120, preexec_fn=preexec_fn)
            assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
            return p

        run("dataset-create", db)
        # A small request can require opening a much larger eager target graph.
        seed = root / "seed.ru"
        rows = 50000
        with seed.open("w", encoding="utf-8") as out:
            out.write("INSERT DATA { GRAPH <urn:guarded> {\n")
            for i in range(rows):
                out.write(f'<urn:subject:{i}> <urn:p> "{i}-' + "x" * 512 + '" .\n')
            out.write('''<urn:focus> <urn:p> <urn:old> .
            } GRAPH <urn:rules> {
              <urn:required> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
                <http://www.w3.org/ns/shacl#path> <urn:p> ;
                <http://www.w3.org/ns/shacl#minCount> 1 .
            } }''')
        run("dataset-update", db, seed)
        run("dataset-checkpoint", db)
        version = json.loads(run("dataset-list", db, "--json").stdout)["version"]
        before = run("dataset-export", db, "nquads").stdout
        def fingerprint():
            # First coordinated attempt can create the empty admission lock.
            files = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
            assert files.pop("HTTP-WRITER", b"") == b""
            return files
        files = fingerprint()
        request_id = "c" * 32
        lookup = ("dataset-write-receipt", db, request_id)
        assert json.loads(run(*lookup).stdout)["status"] == "not_observed"
        update = "INSERT DATA { GRAPH <urn:guarded> { <urn:focus> <urn:p> <urn:new> } }"
        cmd = ("dataset-update", db, "-", "--expect-version", version,
               "--validate", "<urn:guarded>", "<urn:rules>", "--request-id", request_id)

        def inherited():
            current, hard = resource.getrlimit(resource.RLIMIT_AS)
            requested = 32 * 1024 * 1024
            if current != resource.RLIM_INFINITY:
                requested = min(requested, current)
            resource.setrlimit(resource.RLIMIT_AS, (requested, hard))

        for limit, preexec in (("32", None), ("512", inherited)):
            refusal = run(*cmd, "--address-space-mib", limit, code=1,
                          preexec_fn=preexec, input=update)
            assert not refusal.stdout and "check the write receipt" in refusal.stderr, refusal.stderr
            # A tested prepublication refusal is observable on this quiet
            # fixture; in-flight or lost output cannot make that guarantee.
            assert json.loads(run(*lookup).stdout)["status"] == "not_observed"
            assert fingerprint() == files
            assert run("dataset-export", db, "nquads").stdout == before

        receipt = json.loads(run(*cmd, "--address-space-mib", "512", input=update).stdout)
        assert receipt == {"status": "committed", "request_id": request_id, "previous_version": version,
                           "committed_version": json.loads(run("dataset-list", db, "--json").stdout)["version"],
                           "inserted": 1, "deleted": 0}, receipt
        assert receipt["committed_version"] != version
        committed = fingerprint()
        # Replay the exact request even at the former refusal limit. No eager
        # graph opening is needed to retrieve an already published receipt.
        assert json.loads(run(*cmd, "--address-space-mib", "32", input=update).stdout) == receipt
        assert json.loads(run(*lookup).stdout) == receipt
        assert fingerprint() == committed
        old_quads = set(before.splitlines())
        new_quads = set(run("dataset-export", db, "nquads").stdout.splitlines())
        assert len(old_quads) == rows + 4 and new_quads - old_quads == {
            "<urn:focus> <urn:p> <urn:new> <urn:guarded> ."}
        assert not old_quads - new_quads
        run("dataset-verify", db)
        print(f"{rows} preexisting triples: 32 MiB refusal, inherited limit preserved, 512 MiB guarded commit, 32 MiB receipt replay")


if __name__ == "__main__":
    main()
