"""Exact native guarded-write receipts, refusals and lost-response handling."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from triplebit_http.guarded_write import (
    GuardedWriteStale, GuardedWriteStorageRefused, GuardedWriteUnknown, decode_guarded_result, run_guarded_write,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not sys.platform.startswith("linux"):
        print("guarded write process test is Linux-only")
        return

    def require_unknown(callback):
        try:
            callback()
        except GuardedWriteUnknown as error:
            assert "inspect receipt" in str(error) and "secret" not in str(error)
        else:
            raise AssertionError("unverified process output must be unknown")

    with TemporaryDirectory(prefix="triplebit-guarded-process-") as tmp:
        root = Path(tmp)
        db = root / "dataset"

        def run(*words, input=None):
            p = subprocess.run([binary, *words], input=input, text=True, capture_output=True, timeout=30)
            assert p.returncode == 0, (words, p.returncode, p.stderr)
            return p.stdout

        run("dataset-create", db)
        run("dataset-update", db, "-", input="""INSERT DATA {
          <urn:focus> <urn:p> <urn:old> .
          GRAPH <urn:rules> {
            <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
              <http://www.w3.org/ns/shacl#path> <urn:p> ;
              <http://www.w3.org/ns/shacl#minCount> 1 .
          }
        }""")
        version = json.loads(run("dataset-list", db, "--json"))["version"]
        request_id, stale_id, lost_id = "a" * 32, "b" * 32, "c" * 32
        opts = dict(request_id=request_id, version=version, data_graph=None, shapes_graph="urn:rules")
        bad = b"DELETE DATA { <urn:focus> <urn:p> <urn:old> }"
        good = b"INSERT DATA { <urn:focus> <urn:p> <urn:new> }"

        def submit(body, *, tool=binary, seconds=30, **overrides):
            return run_guarded_write(tool, db, body, time.monotonic() + seconds,
                                     address_space_mib=256, **{**opts, **overrides})

        before = run("dataset-export", db, "nquads")
        rejected = submit(bad)
        assert rejected["status"] == "rejected" and rejected["request_id"] == request_id
        assert rejected["version"] == version and rejected["shacl_conforms"] is False
        assert rejected["results"][0]["focus"] == "<urn:focus>"
        assert json.loads(run("dataset-write-receipt", db, request_id))["status"] == "not_observed"
        assert run("dataset-export", db, "nquads") == before

        saved = submit(good)
        assert saved["previous_version"] == version and saved["inserted"] == 1 and saved["deleted"] == 0
        assert saved == json.loads(run("dataset-write-receipt", db, request_id))
        assert submit(good) == saved
        try:
            submit(good, request_id=stale_id)
        except GuardedWriteStale:
            pass
        else:
            raise AssertionError("new request on the previous version must be stale")
        assert json.loads(run("dataset-write-receipt", db, stale_id))["status"] == "not_observed"
        require_unknown(lambda: submit(bad))

        # Strict native decoder refuses mixed streams, false counters, duplicate
        # fields, fabricated version/scope, conforming rejection and bad JSON.
        encode = lambda doc: json.dumps(doc).encode("utf-8")
        for changed in (
            {**saved, "inserted": True}, {**saved, "inserted": 2**64},
            {**saved, "request_id": stale_id}, {**saved, "previous_version": "1-2"},
            {**saved, "committed_version": version}, {**saved, "status": "preview"},
            {**saved, "extra": "secret"},
        ):
            require_unknown(lambda: decode_guarded_result(0, encode(changed), b"", **opts))
        require_unknown(lambda: decode_guarded_result(0, encode(saved), b"secret", **opts))
        duplicate = b'{"status":"committed",' + encode(saved)[1:]
        require_unknown(lambda: decode_guarded_result(0, duplicate, b"", **opts))
        require_unknown(lambda: decode_guarded_result(3, b"", b'{"conforms":true,"results":[]}', **opts))
        require_unknown(lambda: decode_guarded_result(4, b"secret", b"", **opts))
        require_unknown(lambda: decode_guarded_result(1, b"", b"secret", **opts))
        for code, diagnostic, reason in (
            (5, b"guarded recorded write refused: storage reserve reached\n", "reserve"),
            (6, b"guarded recorded write refused: storage probe unavailable\n", "probe_unavailable"),
        ):
            try:
                decode_guarded_result(code, b"", diagnostic, **opts)
            except GuardedWriteStorageRefused as e:
                assert e.reason == reason
            else:
                raise AssertionError("missing typed reserve refusal")
            require_unknown(lambda: decode_guarded_result(code, b"secret", diagnostic, **opts))
            require_unknown(lambda: decode_guarded_result(code, b"", b"secret", **opts))

        def executable(name, source):
            path = root / name
            path.write_text(f"#!{sys.executable}\n" + source, encoding="utf-8")
            path.chmod(0o700)
            return path

        for stream, size in (("stdout", 8193), ("stderr", 8 * 1024 * 1024 + 1)):
            fake = executable("overflow-" + stream,
                f"import sys\nsys.{stream}.buffer.write(b'x'*{size})\nsys.{stream}.flush()\n")
            require_unknown(lambda: submit(good, tool=fake))
        fake = executable("timeout", "import time\ntime.sleep(20)\n")
        require_unknown(lambda: submit(good, tool=fake, seconds=0.25))

        # The actual guarded engine commits and the wrapper intentionally
        # withholds all output. Killing its sleeping process cannot undo it.
        lost_marker = root / "published"
        lost = executable("lost-response", f"""import os, subprocess, sys, time
result = subprocess.run([{str(binary)!r}, *sys.argv[1:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
if result.returncode == 0:
    with open({str(lost_marker)!r}, "w") as f:
        f.write(str(os.getpid()))
time.sleep(30)
""")
        lost_body = b"INSERT DATA { <urn:focus> <urn:p> <urn:another> }"
        lost_version = saved["committed_version"]
        require_unknown(lambda: submit(lost_body, tool=lost, seconds=5,
                                       request_id=lost_id, version=lost_version))
        assert lost_marker.exists(), "fixture must actually publish before the simulated lost reply"
        try:
            os.kill(int(lost_marker.read_text()), 0)
        except ProcessLookupError:
            pass
        else:
            raise AssertionError("timed out process was not reaped")
        observed = json.loads(run("dataset-write-receipt", db, lost_id))
        assert observed["status"] == "committed" and observed["previous_version"] == lost_version
        assert submit(lost_body, request_id=lost_id, version=lost_version) == observed
        committed_data = run("dataset-export", db, "nquads")
        assert committed_data.count("<urn:another>") == 1
        assert json.loads(run("dataset-list", db, "--json"))["version"] == observed["committed_version"]
        run("dataset-verify", db)
        print("Guarded process: strict structured results, bounded pipes, deadline reaping, real lost reply and exact receipt replay passed")


if __name__ == "__main__":
    main()
