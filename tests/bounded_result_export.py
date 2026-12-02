"""Verify a streamed CLI result larger than the HTTP interactive response cap."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http_service import serving

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

COUNT = 48_000
LITERAL = b'"' + b"x" * 768 + b'"'
MIB = 1024 * 1024
URI = b"<urn:row:"
QUERY = b"SELECT ?subject ?value { ?subject <urn:p> ?value }"


def stream_with_rss(binary, db, query, output):
    args = [str(binary), "query", str(db), str(query), "--memory-mib", "1", "--format", "tsv"]
    pid = os.posix_spawn(str(binary), args, os.environ, file_actions=[
        (os.POSIX_SPAWN_OPEN, 1, str(output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
    ])
    deadline = time.monotonic() + 45
    while True:
        completed, status, usage = os.wait4(pid, os.WNOHANG)
        if completed:
            assert os.waitstatus_to_exitcode(status) == 0, status
            # Darwin reports bytes, while Linux reports KiB.
            return usage.ru_maxrss if sys.platform == "darwin" else usage.ru_maxrss * 1024
        if time.monotonic() > deadline:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            raise TimeoutError("bounded CLI query")
        time.sleep(0.02)


def verify_output(path):
    seen = bytearray(COUNT)
    with path.open("rb") as result:
        assert result.readline() == b"?subject\t?value\n"
        for record in result:
            subject, value = record.removesuffix(b"\n").split(b"\t", 1)
            assert subject.startswith(URI) and value == LITERAL
            row = int(subject[len(URI):-1])
            assert 0 <= row < COUNT and subject == URI + f"{row:05d}>".encode()
            assert not seen[row], row
            seen[row] = 1
    assert all(seen)


def check(binary, root):
    source, db, query, output = (root / s for s in ("input.nt", "db.tb", "query.rq", "result.tsv"))
    with source.open("wb") as triples:
        for row in range(COUNT):
            triples.write(URI + f"{row:05d}> <urn:p> ".encode() + LITERAL + b" .\n")
    subprocess.run([binary, "build", source, db, "--memory-mib", "1"],
                   check=True, timeout=45, capture_output=True)
    query.write_bytes(QUERY)
    rss = stream_with_rss(binary, db, query, output)
    verify_output(output)
    size = output.stat().st_size
    assert size > 32 * MIB and 0 < rss < 32 * MIB, (size, rss)
    with serving(binary, db, False) as url:
        def request(sparql):
            return Request(url + "/v1/sparql", data=sparql,
                           headers={"Content-Type": "application/sparql-query"})
        try:
            with urlopen(request(QUERY), timeout=30):
                raise AssertionError("interactive HTTP did not enforce its response limit")
        except HTTPError as error:
            with error:
                assert error.code == 413 and json.load(error)["code"] == "result_too_large"
        with urlopen(request(b"ASK { <urn:row:00000> <urn:p> ?value }"), timeout=10) as response:
            assert json.load(response)["boolean"]
    print(f"Verified {COUNT:,} rows, {size / MIB:.2f} MiB output, "
          f"{rss / MIB:.2f} MiB CLI peak RSS with 1 MiB query workspace")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(args.binary.resolve(), Path(tmp))
