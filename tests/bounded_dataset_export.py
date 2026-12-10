"""Verify bounded managed RDF export, including a fixture with large distinct terms."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

MIB = 1024 * 1024
ROWS = 24_000
NAMED = b"<urn:export:named>"
EMPTY = b"<urn:export:empty>"
PREFIX = b"<urn:row:"
PREDICATE = b"<urn:payload>"
PAYLOAD = b"x" * 896
OPTION = ("--graph-memory-mib", "1")


def call(cli, *args, data=None, cwd=None, good=True):
    response = subprocess.run([cli, *args], input=data, cwd=cwd, capture_output=True, timeout=120)
    if good:
        assert response.returncode == 0, (args, response.stderr)
    else:
        assert response.returncode != 0 and not response.stdout, (args, response)
    return response.stdout


def check_formats(cli, home):
    db = home / "small"
    call(cli, "dataset-create", db)
    request = b"""PREFIX : <urn:export:>
        CREATE GRAPH :empty;
        INSERT DATA {
            _:shared :label "montr\\u00e9al"@fr .
            GRAPH :named { _:shared :version "001"^^<http://www.w3.org/2001/XMLSchema#integer> }
        }
    """
    call(cli, "dataset-update", db, "-", data=request)
    # Exercise both checkpointed base terms and newly committed WAL terms.
    call(cli, "dataset-checkpoint", db, "--memory-mib", "1")
    call(cli, "dataset-update", db, "-", data=b"""INSERT DATA {
      <urn:new> <urn:export:label> "line\\nnext"@en .
      GRAPH <urn:export:named> { <urn:new> <urn:export:label> "named"@en }
    }""")
    head = (db / "HEAD").read_bytes()
    seen = {}
    for fmt in ("turtle", "nquads", "trig"):
        eager = call(cli, "dataset-export", db, fmt).splitlines()
        disk = call(cli, "dataset-export", db, fmt, *OPTION).splitlines()
        assert sorted(disk) == sorted(eager), fmt
        seen[fmt] = disk
    assert len(seen["turtle"]) == 2 and all(NAMED not in line for line in seen["turtle"])
    assert b'<urn:new> <urn:export:label> "line\\nnext"@en .' in seen["turtle"]
    assert len(seen["nquads"]) == 4 and all(EMPTY not in line for line in seen["nquads"])
    default_blank = next(line for line in seen["nquads"] if line.endswith('"montréal"@fr .'.encode()))
    named_blank = next(line for line in seen["nquads"] if b'"001"^^' in line)
    assert default_blank.startswith(b"_:") and default_blank.split()[0] == named_blank.split()[0]
    assert named_blank.endswith(NAMED + b" .")
    empty = seen["trig"].index(EMPTY + b" {")
    assert seen["trig"][empty + 1] == b"}" and NAMED + b" {" in seen["trig"]
    for args in (("csv", *OPTION), ("nquads", OPTION[0]), ("nquads", OPTION[0], "0"),
                 ("nquads", OPTION[0], "-1"), ("nquads", *OPTION, *OPTION),
                 ("nquads", "--memory-mib", "1")):
        call(cli, "dataset-export", db, *args, good=False)
    assert (db / "HEAD").read_bytes() == head


def resource_export(cli, db, output, options):
    argv = [str(cli), "dataset-export", str(db), "nquads", *options]
    child = os.posix_spawn(str(cli), argv, os.environ, file_actions=[
        (os.POSIX_SPAWN_OPEN, 1, str(output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
    ])
    deadline = time.monotonic() + 120
    while True:
        pid, status, usage = os.wait4(child, os.WNOHANG)
        if pid:
            assert os.waitstatus_to_exitcode(status) == 0, (options, status)
            return usage.ru_maxrss if sys.platform == "darwin" else usage.ru_maxrss * 1024
        if time.monotonic() > deadline:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
            raise TimeoutError("managed RDF export timed out")
        time.sleep(0.01)


def verify_large(output):
    seen = (bytearray(ROWS), bytearray(ROWS))
    with output.open("rb") as stream:
        for line in stream:
            subject, predicate, rest = line.rstrip(b"\n").split(b" ", 2)
            assert predicate == PREDICATE and subject.startswith(PREFIX), (subject, predicate)
            row = int(subject[len(PREFIX):-1])
            assert 0 <= row < ROWS and subject == PREFIX + f"{row:05d}>".encode()
            literal = b'"' + PAYLOAD + f'{row:05d}"'.encode()
            if rest == literal + b" .":
                graph = 0
            else:
                assert rest == literal + b" " + NAMED + b" ."
                graph = 1
            assert not seen[graph][row], (graph, row)
            seen[graph][row] = 1
    assert all(seen[0]) and all(seen[1])


def check_large(cli, home, compare_eager=False):
    db, source, output = (home / name for name in ("large", "large.nt", "large.nq"))
    with source.open("wb") as triples:
        for row in range(ROWS):
            triples.write(PREFIX + f"{row:05d}> ".encode() + PREDICATE +
                          b' "' + PAYLOAD + f'{row:05d}" .\n'.encode())
    call(cli, "dataset-create", db)
    call(cli, "dataset-update", db, "-", data=b"CREATE GRAPH " + EMPTY + b"; CREATE GRAPH " + NAMED)
    script = b"BEGIN GRAPH EDITS\nINSERT DEFAULT large.nt\nINSERT " + NAMED + b" large.nt\nCOMMIT\n"
    call(cli, "dataset-transaction", db, "-", "--graph-memory-mib", "4", data=script, cwd=home)
    call(cli, "dataset-checkpoint", db, "--memory-mib", "4")
    head = (db / "HEAD").read_bytes()
    rss = resource_export(cli, db, output, OPTION)
    verify_large(output)
    assert (db / "HEAD").read_bytes() == head
    size = output.stat().st_size
    assert size > 40 * MIB and 0 < rss < 32 * MIB, (size, rss)
    if compare_eager:
        eager = home / "eager.nq"
        eager_rss = resource_export(cli, db, eager, ())
        verify_large(eager)
        print(f"Same verified export: eager {eager_rss / MIB:.2f} MiB vs. disk-indexed {rss / MIB:.2f} MiB RSS")
    print(f"Verified {ROWS * 2:,} quads; {size / MIB:.2f} MiB output, "
          f"{rss / MIB:.2f} MiB peak RSS with a 1 MiB per-graph workspace")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--formats-only", action="store_true")
    mode.add_argument("--compare-eager", action="store_true", help="also measure and verify the legacy eager export")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="triplebit-bounded-rdf-export-") as directory:
        cli = args.binary.resolve(strict=True)
        home = Path(directory)
        check_formats(cli, home)
        if not args.formats_only:
            check_large(cli, home, args.compare_eager)
