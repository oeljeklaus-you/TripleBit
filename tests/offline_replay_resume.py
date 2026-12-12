"""Replay actual captured commits into an independently restored catalog."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

EXPERIMENT = Path(__file__).resolve().parents[1] / "experiments" / "offline_batch"
NAMED = "urn:fixture:business"
EMPTY = "urn:fixture:empty"
JOURNAL = "urn:fixture:source-events"
CURSOR = "urn:fixture:target-position"
STREAM = "fixture-independent-replay"
POSITION = "<urn:tb-offline:receiver> <urn:tb-offline:position>"


def wire(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def seal(body):
    return {**body, "sha256": hashlib.sha256(wire(body)).hexdigest()}


def row(subject, value):
    return ["urn:fixture:" + subject, "urn:fixture:p", {"text": value}]


def block(graph, delete, insert):
    return {"graph": graph, "delete": delete, "insert": insert}


def triple(row):
    return f'<{row[0]}> <{row[1]}> {json.dumps(row[2]["text"])} .'


def fingerprint(root):
    return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def exercise(native, work):
    source, backup, target, baseline_copy = (work / part for part in (
        "source", "anchor", "target restore", "baseline restore"))

    def run(argv, *, data=None, status=0, error=None, lose_output=False):
        opts = dict(input=data, cwd=work, stderr=subprocess.PIPE, timeout=40)
        if lose_output:
            read_fd, write_fd = os.pipe()
            os.close(read_fd)
            with os.fdopen(write_fd, "wb") as unobserved:
                failed = subprocess.run(argv, stdout=unobserved, **opts)
            assert failed.returncode != 0 and b"BrokenPipeError" in failed.stderr, failed
            return
        result = subprocess.run(argv, stdout=subprocess.PIPE, **opts)
        assert result.returncode == status, result
        assert status == 0 or not result.stdout, result
        if error:
            assert error.encode() in result.stderr, result
        return result.stdout

    def db(*args, **opts):
        return run([native, *args], **opts)

    def script(name, *args, **opts):
        return run([sys.executable, "-I", EXPERIMENT / name, *args], **opts)

    def catalog(path):
        return json.loads(db("dataset-list", path, "--json", "--limit", "100"))

    def version(path):
        return catalog(path)["version"]

    def graph(path, name, pinned):
        return db("dataset-export", path, "turtle", "--graph", name, "--expect-version", pinned).decode()

    def state(path, extra, slots, pinned):
        listing = catalog(path)
        assert listing["version"] == pinned and listing["next_offset"] is None, listing
        assert set(listing["graphs"]) == {None, NAMED, EMPTY, *extra}, listing
        for name, expected in zip(("DEFAULT", NAMED, EMPTY), (*slots, None)):
            assert graph(path, name, pinned) == (triple(expected) + "\n" if expected else "")

    before = (row("default", "original"), row("named", "original"))
    once = (row("default", "changed"), row("named", "changed"))
    end = (row("default", "final"), before[1])
    db("dataset-create", source)
    db("dataset-update", source, "-", data=(
        f'CREATE GRAPH <{EMPTY}>; INSERT DATA {{ {triple(before[0])} '
        f'GRAPH <{NAMED}> {{ {triple(before[1])} }} }}').encode())
    db("dataset-verify", source, "--expect-version", version(source))
    archive = json.loads(db("dataset-backup", source, backup, "--with-archive-id"))["archive_id"]
    checked = json.loads(db("dataset-backup-verify", backup, "--expect-archive-id", archive))
    assert checked["status"] == "verified" and checked["archive_id"] == archive
    frozen_backup = fingerprint(backup)
    db("dataset-restore", backup, target, "--expect-archive-id", archive)
    state(target, set(), before, version(target))
    db("dataset-update", source, "-", data=f"CREATE GRAPH <{JOURNAL}>".encode())

    def capture(payload=None):
        opts = ["--read"] if payload is None else []
        return json.loads(script("record.py", "--triplebit", native, "--source", source, "--journal-graph",
                                 JOURNAL, "--expect-version", version(source), "--expect-stream", STREAM,
                                 "--expect-archive", archive, *opts,
                                 data=None if payload is None else wire(payload)))

    def envelope(sequence, previous, *blocks):
        return seal({"format": "triplebit-offline-ground-v1", "stream": STREAM, "archive": archive,
                     "sequence": sequence, "previous": previous, "graphs": list(blocks)})

    one = envelope(1, None, block(None, [before[0]], [once[0]]), block(NAMED, [before[1]], [once[1]]))
    two = envelope(2, one["sha256"], block(None, [once[0]], [before[0]]), block(NAMED, [once[1]], [before[1]]))
    three = envelope(3, two["sha256"], block(None, [before[0]], [end[0]]))
    expected = (one, two, three)
    # The first request also deletes a nonexistent row. Trust the independently
    # determined effective digest, not the requested or exported claimed digest.
    requested = envelope(1, None, block(None, [before[0], row("missing", "no row")], [once[0]]),
                         block(NAMED, [before[1]], [once[1]]))
    assert requested["sha256"] != one["sha256"]
    for payload, want, business in zip((requested, two, three), expected, (once, before, end)):
        pin = version(source)
        receipt = capture(payload)
        assert receipt["status"] == "recorded" and receipt["sequence"] == want["sequence"]
        assert receipt["sha256"] == want["sha256"]
        commit = receipt["commit"]
        assert commit["previous_version"] == pin and commit["committed_version"] != pin
        state(source, {JOURNAL}, business, commit["committed_version"])
    db("dataset-checkpoint", source)
    reads = capture()["records"]
    assert reads == list(expected)
    for event, want in zip(reads, expected):
        verified = json.loads(script("verify.py", "--expect-stream", STREAM, "--expect-archive", archive,
                                     "--expect-sequence", str(want["sequence"]), "--expect-previous",
                                     want["previous"] or "genesis", "--expect-digest", want["sha256"],
                                     data=wire(event)))
        assert verified == {"status": "verified", "sequence": want["sequence"], "sha256": want["sha256"],
                            "graphs": len(want["graphs"]), "edits": 2 * len(want["graphs"])}
    frozen_source = fingerprint(source)

    def mark(sequence, digest):
        return f'{POSITION} "{STREAM}:{archive}:{sequence}:{digest}" .\n'

    def apply(event, pinned, trusted, **opts):
        return script("receive.py", "--triplebit", native, "--target", target, "--cursor-graph", CURSOR,
                      "--expect-version", pinned, "--expect-stream", STREAM, "--expect-archive", archive,
                      "--expect-digest", trusted, data=wire(event), **opts)

    def target_state(business, sequence, digest, pinned):
        state(target, {CURSOR}, business, pinned)
        assert graph(target, CURSOR, pinned) == mark(sequence, digest)
        db("dataset-verify", target, "--expect-version", pinned)

    db("dataset-update", target, "-", data=(
        f"CREATE GRAPH <{CURSOR}>; INSERT DATA {{ GRAPH <{CURSOR}> {{ {mark(0, 'genesis')} }} }}").encode())
    genesis = version(target)
    frozen_target = fingerprint(target)
    apply(reads[1], genesis, two["sha256"], status=1, error="unexpected sequence or predecessor")
    assert fingerprint(target) == frozen_target
    target_state(before, 0, "genesis", genesis)

    apply(reads[0], genesis, one["sha256"], lose_output=True)
    first = version(target)
    assert first != genesis
    target_state(once, 1, one["sha256"], first)
    # Every CLI invocation exits. A full checkpoint now proves the next
    # receiver process resumes from a durable marker, not cached Python state.
    db("dataset-checkpoint", target)
    resumed = version(target)
    assert resumed != first
    target_state(once, 1, one["sha256"], resumed)
    no_replay = fingerprint(target)
    assert json.loads(apply(reads[0], resumed, one["sha256"])) == {
        "status": "already_applied", "sequence": 1, "sha256": one["sha256"], "observed_version": resumed}
    fork_body = {k: v for k, v in two.items() if k != "sha256"}
    wrong_parent = seal({**fork_body, "previous": "f" * 64})
    apply(wrong_parent, resumed, wrong_parent["sha256"], status=1, error="unexpected sequence or predecessor")
    apply(reads[2], resumed, three["sha256"], status=1, error="unexpected sequence or predecessor")
    assert fingerprint(target) == no_replay

    pin = resumed
    for event, want, business in zip(reads[1:], expected[1:], (before, end)):
        receipt = json.loads(apply(event, pin, want["sha256"]))
        assert receipt["status"] == "applied" and receipt["sequence"] == want["sequence"]
        assert receipt["sha256"] == want["sha256"]
        commit = receipt["commit"]
        # The native receipt counts the business edits and marker replacement together.
        assert commit["inserted"] == commit["deleted"] == 1 + len(want["graphs"])
        assert commit["previous_version"] == pin and commit["committed_version"] != pin
        pin = commit["committed_version"]
        target_state(business, want["sequence"], want["sha256"], pin)

    final = fingerprint(target)
    apply(reads[0], pin, one["sha256"], status=1, error="unexpected sequence or predecessor")
    assert json.loads(apply(reads[2], pin, three["sha256"])) == {
        "status": "already_applied", "sequence": 3, "sha256": three["sha256"], "observed_version": pin}
    assert fingerprint(target) == final
    db("dataset-restore", backup, baseline_copy, "--expect-archive-id", archive)
    state(baseline_copy, set(), before, version(baseline_copy))
    assert fingerprint(backup) == frozen_backup and fingerprint(source) == frozen_source
    print("Offline source-to-target replay resumes after checkpoint without skipping or reapplying commits")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="triplebit-offline-resume-") as temp:
        exercise(Path(sys.argv[1]).resolve(strict=True), Path(temp))
