"""Exercise one-shot offline catch-up with captured source events and a real restored target."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from offline_replay_resume import (CURSOR, EMPTY, EXPERIMENT, JOURNAL, NAMED, POSITION, STREAM,
                                   block, fingerprint, row, seal, triple, wire)


def exercise(cli, work):
    source, archive_dir = work / "source", work / "archive"

    def run(argv, *, data=None, status=0):
        completed = subprocess.run(argv, cwd=work, input=data, capture_output=True, timeout=40)
        assert completed.returncode == status, completed
        return completed.stdout, completed.stderr

    def db(*args, **opts):
        return run([cli, *args], **opts)[0]

    def script(name, *args, executable=cli, **opts):
        return run([sys.executable, "-I", EXPERIMENT / name, "--triplebit", executable, *args], **opts)

    def version(path):
        return json.loads(db("dataset-list", path, "--json", "--limit", "1"))["version"]

    def pinned_graph(path, name, pinned):
        return db("dataset-export", path, "turtle", "--graph", name, "--expect-version", pinned).decode()

    def mark(seq, digest, stream=STREAM):
        return f'{POSITION} "{stream}:{archive}:{seq}:{digest}" .\n'

    def state(path, seq, digest, default, named):
        token = version(path)
        listing = json.loads(db("dataset-list", path, "--json", "--limit", "100", "--expect-version", token))
        assert set(listing["graphs"]) == {None, EMPTY, NAMED, CURSOR}
        assert pinned_graph(path, "DEFAULT", token) == triple(default) + "\n"
        assert pinned_graph(path, NAMED, token) == triple(named) + "\n"
        assert pinned_graph(path, EMPTY, token) == ""
        assert pinned_graph(path, CURSOR, token) == mark(seq, digest)
        return token

    orig, new, final = [(row("d", suffix), row("n", suffix)) for suffix in ("old", "new", "final")]
    db("dataset-create", source)
    db("dataset-update", source, "-", data=(
        f'CREATE GRAPH <{EMPTY}>; INSERT DATA {{ {triple(orig[0])} GRAPH <{NAMED}> {{ {triple(orig[1])} }} }}').encode())
    archive = json.loads(db("dataset-backup", source, archive_dir, "--with-archive-id"))["archive_id"]
    verified = json.loads(db("dataset-backup-verify", archive_dir, "--expect-archive-id", archive))
    assert verified["status"] == "verified" and verified["archive_id"] == archive
    frozen_archive = fingerprint(archive_dir)
    db("dataset-update", source, "-", data=f"CREATE GRAPH <{JOURNAL}>".encode())

    def trusted(seq, previous, *edits):
        return seal({"format": "triplebit-offline-ground-v1", "stream": STREAM, "archive": archive,
                     "sequence": seq, "previous": previous, "graphs": list(edits)})

    one = trusted(1, None, block(None, [orig[0]], [new[0]]), block(NAMED, [orig[1]], [new[1]]))
    two = trusted(2, one["sha256"], block(None, [new[0]], [orig[0]]), block(NAMED, [new[1]], [orig[1]]))
    three = trusted(3, two["sha256"], block(None, [orig[0]], [final[0]]), block(NAMED, [orig[1]], [final[1]]))
    expected = [one["sha256"], two["sha256"], three["sha256"]]

    def source_entry(*flags, **opts):
        return script("record.py", "--source", source, "--journal-graph", JOURNAL,
                      "--expect-version", version(source), "--expect-stream", STREAM,
                      "--expect-archive", archive, *flags, **opts)[0]

    for payload, digest in zip((one, two, three), expected):
        receipt = json.loads(source_entry(data=wire(payload)))
        assert receipt["status"] == "recorded" and receipt["sha256"] == digest
    db("dataset-checkpoint", source)
    source_export = source_entry("--read")
    export = json.loads(source_export)
    assert export["records"] == [one, two, three]
    frozen_source = fingerprint(source)

    def restore(label, seq=0, digest="genesis"):
        target = work / label
        db("dataset-restore", archive_dir, target, "--expect-archive-id", archive)
        db("dataset-update", target, "-", data=(
            f"CREATE GRAPH <{CURSOR}>; INSERT DATA {{ GRAPH <{CURSOR}> {{ {mark(seq, digest)} }} }}").encode())
        return target

    def catch_up(target, pinned, payload=source_export, digests=expected, **opts):
        inputs = [part for digest in digests for part in ("--expect-digest", digest)]
        return script("catch_up.py", "--target", target, "--cursor-graph", CURSOR, "--expect-version", pinned,
                      "--expect-stream", STREAM, "--expect-archive", archive, *inputs, data=payload, **opts)

    # Prepare an actual applied prefix with the existing single-event receiver.
    def first_on(target):
        start = state(target, 0, "genesis", *orig)
        received = json.loads(script("receive.py", "--target", target, "--cursor-graph", CURSOR,
                                    "--expect-version", start, "--expect-stream", STREAM, "--expect-archive",
                                    archive, "--expect-digest", expected[0], data=wire(export["records"][0]))[0])
        assert received["status"] == "applied" and received["commit"]["previous_version"] == start
        return state(target, 1, expected[0], *new)

    genesis_target = restore("genesis target")
    genesis = state(genesis_target, 0, "genesis", *orig)
    short = wire({**export, "records": [one]})
    genesis_report = json.loads(catch_up(genesis_target, genesis, short, expected[:1])[0])
    assert genesis_report["starting_sequence"] == 0 and genesis_report["confirmed_through"] == 1
    assert genesis_report["receipts"][0]["sequence"] == 1
    assert state(genesis_target, 1, expected[0], *new) == genesis_report["confirmed_version"]

    target = restore("normal target")
    first = first_on(target)
    frozen_target = fingerprint(target)
    mutated = trusted(3, two["sha256"], block(None, [orig[0]], [row("d", "other")]))
    fork_export = wire({**export, "records": [one, two, mutated]})
    out, err = catch_up(target, first, fork_export, status=1)
    assert not out and b"unexpected trusted journal digest" in err
    wrong_link = trusted(3, "f" * 64, block(None, [orig[0]], [final[0]]))
    out, err = catch_up(target, first, wire({**export, "records": [one, two, wrong_link]}),
                        [*expected[:2], wrong_link["sha256"]], status=1)
    assert not out and b"unexpected source stream, archive, sequence or predecessor" in err
    absent = trusted(3, two["sha256"], block("urn:fixture:missing-graph", [], [final[0]]))
    out, err = catch_up(target, first, wire({**export, "records": [one, two, absent]}),
                        [*expected[:2], absent["sha256"]], status=1)
    assert not out and b"data graphs must already be registered" in err
    for bad in (b'{"records": [], "records": []}', source_export + b" " * (32 * 1024),
                wire({**export, "records": export["records"] * 3})):
        assert not catch_up(target, first, bad, status=1)[0]
    assert fingerprint(target) == frozen_target and state(target, 1, expected[0], *new) == first

    wrong = restore("unrelated target marker", 1, "f" * 64)
    wrong_snapshot = fingerprint(wrong)
    out, err = catch_up(wrong, version(wrong), status=1)
    assert not out and b"target marker is not in the trusted journal prefix" in err
    assert fingerprint(wrong) == wrong_snapshot

    def check_clean_end(path, token):
        frozen = fingerprint(path)
        assert json.loads(catch_up(path, token)[0]) == {
            "status": "already_current", "starting_sequence": 3, "confirmed_through": 3,
            "confirmed_version": token, "receipts": []}
        assert fingerprint(path) == frozen

    db("dataset-checkpoint", target)
    resumed = version(target)
    out, err = catch_up(target, first, status=4)
    assert not out and b"local catalog version is stale" in err
    assert state(target, 1, expected[0], *new) == resumed
    report = json.loads(catch_up(target, resumed)[0])
    end = state(target, 3, expected[2], *final)
    assert (report["status"], report["starting_sequence"], report["confirmed_through"], report["confirmed_version"]) == (
        "caught_up", 1, 3, end)
    assert [r["sequence"] for r in report["receipts"]] == [2, 3]
    assert [r["sha256"] for r in report["receipts"]] == expected[1:]
    middle, last = (r["commit"] for r in report["receipts"])
    assert middle["previous_version"] == resumed and middle["committed_version"] == last["previous_version"]
    assert last["committed_version"] == end
    assert middle["deleted"] == middle["inserted"] == last["deleted"] == last["inserted"] == 3
    check_clean_end(target, end)
    final_snapshot = fingerprint(target)
    out, err = catch_up(target, end, short, expected[:1], status=1)
    assert not out and b"target marker is not in the trusted journal prefix" in err
    assert fingerprint(target) == final_snapshot

    lost_target = restore("second target")
    pinned = first_on(lost_target)
    # Let the real native writer commit the second pending event, then hide just
    # its receipt. The command must not report that tentative boundary as confirmed.
    wrapper = work / "lost receipt"
    counter = work / "attempts"
    wrapper.write_text(
        f"#!{sys.executable}\n"
        "import os, subprocess, sys\nfrom pathlib import Path\n"
        f"cli = {str(cli)!r}\n"
        'if sys.argv[1] == "dataset-transaction":\n'
        f"    count = Path({str(counter)!r})\n"
        "    n = 1 + (int(count.read_text()) if count.exists() else 0)\n"
        "    count.write_text(str(n))\n"
        "    if n == 2:\n"
        "        done = subprocess.run([cli, *sys.argv[1:]], stdout=subprocess.DEVNULL)\n"
        "        sys.exit(1 if done.returncode == 0 else done.returncode)\n"
        "os.execv(cli, [cli, *sys.argv[1:]])\n", encoding="utf-8")
    wrapper.chmod(0o755)
    stopped = json.loads(catch_up(lost_target, pinned, executable=wrapper, status=1)[0])
    assert stopped["status"] == "stopped" and stopped["attempted_sequence"] == 3
    assert stopped["confirmed_through"] == 2 and stopped["marker_check_required"] is True
    assert [r["sequence"] for r in stopped["receipts"]] == [2] and counter.read_text() == "2"
    recovered = state(lost_target, 3, expected[2], *final)
    assert recovered != stopped["confirmed_version"] == stopped["receipts"][0]["commit"]["committed_version"]
    check_clean_end(lost_target, recovered)
    db("dataset-verify", target, "--expect-version", end)
    db("dataset-verify", lost_target, "--expect-version", recovered)
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    print("Offline catch-up checks the complete trusted prefix before writes and recovers a stopped receipt")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="triplebit-offline-catch-up-") as tmp:
        exercise(Path(sys.argv[1]).resolve(strict=True), Path(tmp))
