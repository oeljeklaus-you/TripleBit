"""Exercise source capture with the real guarded database transaction path."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

EXPERIMENT = Path(__file__).resolve().parents[1] / "experiments" / "offline_batch"
sys.path.insert(0, str(EXPERIMENT))
from verify import FORMAT, canonical, verify

GRAPH = "urn:fixture:source-data"
JOURNAL = "urn:fixture:operator-journal"
STREAM = "fixture-source"


def row(name, value):
    return [f"urn:fixture:{name}", "urn:fixture:p", {"text": value}]


def block(graph, remove, add):
    return {"graph": graph, "delete": remove, "insert": add}


def exercise(cli, work):
    source, archive = work / "source", work / "before"

    def run(argv, *, data=None, status=0, lost=False):
        options = dict(cwd=work, input=data, stderr=subprocess.PIPE, timeout=40)
        if lost:
            read_end, write_end = os.pipe()
            os.close(read_end)
            with os.fdopen(write_end, "wb") as pipe:
                result = subprocess.run(argv, stdout=pipe, **options)
            assert result.returncode != 0, result
            return b""
        result = subprocess.run(argv, stdout=subprocess.PIPE, **options)
        assert result.returncode == status and (status == 0 or not result.stdout), result
        return result.stdout

    def db(*args, **kwargs):
        return run([cli, *args], **kwargs)

    def pin(target=source):
        return json.loads(db("dataset-list", target, "--json", "--limit", "1"))["version"]

    def quads(target=source):
        # Ordinary RDF query is independent of the journal reader.
        return {line for line in db("dataset-export", target, "nquads").splitlines()
                if not line.endswith((" <" + JOURNAL + "> .").encode())}

    def call(*flags, token=None, target=source, executable=cli, **kwargs):
        return run([sys.executable, "-I", EXPERIMENT / "record.py", "--triplebit", executable,
                    "--source", target, "--journal-graph", JOURNAL, "--expect-version", token or pin(target),
                    "--expect-stream", STREAM, "--expect-archive", archive_id, *flags], **kwargs)

    def request(seq, previous, *changes):
        body = {"format": FORMAT, "stream": STREAM, "archive": archive_id,
                "sequence": seq, "previous": previous, "graphs": list(changes)}
        return canonical({**body, "sha256": hashlib.sha256(canonical(body)).hexdigest()})

    def read(target=source):
        return json.loads(call("--read", target=target))["records"]

    def emit(data, **kwargs):
        return call(data=data, **kwargs)

    def fingerprint(directory):
        return {p.relative_to(directory): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in directory.rglob("*") if p.is_file()}

    # Impose the file limit only on the native writer, after the source tool
    # has staged its temporary input. The second wrapper advances the live
    # catalog after every preflight read and before the guarded native commit.
    def writer_wrapper(name, injection):
        path = work / name
        binary = str(cli)
        path.write_text(
            f"#!{sys.executable}\n"
            "import os, resource, signal, subprocess, sys\n"
            'if sys.argv[1] == "dataset-transaction":\n'
            f'    with open({str(work / (name + ".entered"))!r}, "w") as marker: marker.write("yes")\n'
            f"    {injection}\n"
            f"os.execv({binary!r}, [{binary!r}, *sys.argv[1:]])\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    db("dataset-create", source)
    db("dataset-update", source, "-", data=(
        f"CREATE GRAPH <{JOURNAL}>; INSERT DATA {{ "
        '<urn:fixture:default> <urn:fixture:p> "old" . '
        f'GRAPH <{GRAPH}> {{ <urn:fixture:named> <urn:fixture:p> "old" }} }}').encode())
    archive_id = json.loads(db("dataset-backup", source, archive, "--with-archive-id"))["archive_id"]
    assert json.loads(db("dataset-backup-verify", archive, "--expect-archive-id", archive_id))["status"] == "verified"
    frozen = fingerprint(archive)
    initial_quads, start = quads(), pin()
    assert read() == []

    no_writer = writer_wrapper("capacity-only", "sys.exit(78)")

    def capacity(expected_used):
        before, token = fingerprint(source), pin()
        observed = json.loads(call("--capacity", token=token, executable=no_writer, data=b"not an edit envelope"))
        assert observed == {"status": "capacity", "observed_version": token, "max_events": 8,
                            "recorded_events": expected_used, "remaining_events": 8 - expected_used}
        assert fingerprint(source) == before and fingerprint(archive) == frozen
        assert not (work / "capacity-only.entered").exists()
        return token

    assert capacity(0) == start
    call("--capacity", "--read", token=start, status=2)

    older = [row("default", "old"), row("named", "old")]
    newer = [row("default", '北京 "引号" \\ 😀'), row("named", "new")]
    first = request(1, None,
                    block(GRAPH, [older[1], row("missing", "absent")], [newer[1]]),
                    block(None, [older[0]], [newer[0]]))
    assert json.loads(emit(request(1, None, block(None, [row("missing", "absent")], [older[0]])))) == {
        "status": "noop", "observed_version": start, "next_sequence": 1}
    assert pin() == start and read() == [] and quads() == initial_quads
    emit(request(1, None, block(JOURNAL, [], [newer[0]])), status=1)
    emit(request(2, "0" * 64, block(None, [older[0]], [newer[0]])), status=1)
    obsolete = pin()
    db("dataset-update", source, "-", data=b'CREATE GRAPH <urn:fixture:unrelated>')
    emit(first, token=obsolete, status=4)
    call("--capacity", token=obsolete, executable=no_writer, status=4)
    assert read() == [] and quads() == initial_quads
    racer = writer_wrapper("race", (
        f'subprocess.run([{str(cli)!r}, "dataset-update", {str(source)!r}, "-"], '
        'input=b"CREATE GRAPH <urn:fixture:raced>", check=True, '
        'stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)'))
    emit(first, executable=racer, status=4)
    assert (work / "race.entered").read_text() == "yes" and read() == [] and quads() == initial_quads
    assert b"<urn:fixture:raced>" in db("dataset-list", source)
    stable = pin()
    large = request(1, None, block(None, [], [row(f"large:{n}", "D" * 480) for n in range(5)]))
    emit(large, status=1)
    assert read() == [] and pin() == stable
    capped = request(1, None, block(None, [older[0]], [row("long", "Z" * 485)]),
                     block(GRAPH, [older[1]], [newer[1]]))
    capped_cli = writer_wrapper("capped", (
        'signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))'))
    emit(capped, status=1, executable=capped_cli)
    assert (work / "capped.entered").read_text() == "yes"
    assert pin() == stable and read() == [] and quads() == initial_quads

    rec = json.loads(emit(first))
    records = read()
    assert rec["commit"]["previous_version"] == stable and rec["commit"]["committed_version"] == pin()
    assert rec["status"] == "recorded" and len(records) == 1 and rec["sha256"] == records[0]["sha256"]
    assert records[0]["graphs"] == [block(None, [older[0]], [newer[0]]),
                                     block(GRAPH, [older[1]], [newer[1]])]
    assert verify(canonical(records[0]), stream=STREAM, archive=archive_id, sequence=1, previous=None)["edits"] == 4
    assert quads() != initial_quads
    after_first = pin()
    reverse = request(2, rec["sha256"], block(None, [newer[0]], [older[0]]), block(GRAPH, [newer[1]], [older[1]]))
    emit(reverse, lost=True)
    assert pin() != after_first and quads() == initial_quads
    found = read()
    assert found[0] == records[0] and len(found) == 2
    assert verify(canonical(found[1]), stream=STREAM, archive=archive_id, sequence=2,
                  previous=rec["sha256"])["edits"] == 4
    assert found[1]["graphs"] == [block(None, [newer[0]], [older[0]]), block(GRAPH, [newer[1]], [older[1]])]
    same = pin()
    emit(reverse, status=1)
    assert pin() == same

    # The real native rollback of journal plus data never advances either.
    (work / "scratch.nt").write_text('<urn:fixture:x> <urn:fixture:y> "rollback" .\n')
    db("dataset-transaction", source, "-", "--expect-version", same, "--with-receipt",
       data=(f"BEGIN GRAPH EDITS\nINSERT DEFAULT scratch.nt\nINSERT <{JOURNAL}> scratch.nt\nROLLBACK\n").encode())
    assert read() == found and pin() == same and quads() == initial_quads
    db("dataset-checkpoint", source, "--wal-only")
    assert read() == found and quads() == initial_quads
    db("dataset-checkpoint", source)
    assert read() == found and quads() == initial_quads
    db("dataset-verify", source, "--expect-version", pin())
    restored = work / "old restore"
    db("dataset-restore", archive, restored, "--expect-archive-id", archive_id)
    assert quads(restored) == initial_quads and read(restored) == []
    assert fingerprint(archive) == frozen
    capacity(2)

    previous = found[-1]["sha256"]
    for sequence in range(3, 9):
        item = request(sequence, previous, block(None, [], [row(f"extra:{sequence}", "bounded")]))
        previous = json.loads(emit(item))["sha256"]
    full = capacity(8)
    emit(request(9, previous, block(None, [], [row("too-many", "never inserted")])), status=1)
    assert len(read()) == 8 and capacity(8) == full
    assert not any(b"too-many" in line for line in quads())
    call("--capacity", "--after-sequence", "8", "--after-digest", previous, status=2)

    db("dataset-update", source, "-", data=(f'INSERT DATA {{ GRAPH <{JOURNAL}> '
        '{ <urn:fixture:extra> <urn:fixture:unexpected> "invalid" } }').encode())
    call("--read", status=1)
    corrupted = fingerprint(source)
    call("--capacity", executable=no_writer, status=1)
    assert fingerprint(source) == corrupted and not (work / "capacity-only.entered").exists()
    print("Offline source capacity reports verified empty, partial and full journals without calling a writer")
    print("Offline source journal preserves ordered effective commits across lost output, checkpoint and reopen")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="triplebit-offline-source-") as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp))
