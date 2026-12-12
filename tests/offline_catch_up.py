"""Exercise one-shot offline catch-up with captured source events and a real restored target."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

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

    def state(path, seq, digest, default, named, *, extra=""):
        token = version(path)
        listing = json.loads(db("dataset-list", path, "--json", "--limit", "100", "--expect-version", token))
        assert set(listing["graphs"]) == {None, EMPTY, NAMED, CURSOR}
        assert pinned_graph(path, "DEFAULT", token) == triple(default) + "\n"
        assert pinned_graph(path, NAMED, token) == triple(named) + "\n"
        assert pinned_graph(path, EMPTY, token) == extra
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

    def source_entry(*flags, pinned=None, stream=STREAM, anchor=None, **opts):
        return script("record.py", "--source", source, "--journal-graph", JOURNAL,
                      "--expect-version", pinned or version(source), "--expect-stream", stream,
                      "--expect-archive", anchor or archive, *flags, **opts)[0]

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

    def catch_up(target, pinned, payload=source_export, digests=expected, flags=(),
                 *, stream=STREAM, archive_id=archive, **opts):
        inputs = [part for digest in digests for part in ("--expect-digest", digest)]
        return script("catch_up.py", "--target", target, "--cursor-graph", CURSOR, "--expect-version", pinned,
                      "--expect-stream", stream, "--expect-archive", archive_id, *inputs, *flags, data=payload, **opts)

    # The preview route is allowed to call only the two existing read commands.
    # A successful check through this wrapper is stronger than a final hash alone:
    # it proves no native writer or temporary edit execution was requested.
    only_read = work / "preview read-only cli"
    observed_cmds = work / "preview native calls"
    only_read.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\nfrom pathlib import Path\n"
        f"cli = {str(cli)!r}\n"
        f"with Path({str(observed_cmds)!r}).open('a', encoding='utf-8') as log:\n"
        "    log.write(sys.argv[1] + chr(10))\n"
        "if sys.argv[1] not in ('dataset-list', 'dataset-export'): sys.exit(78)\n"
        "os.execv(cli, [cli, *sys.argv[1:]])\n", encoding="utf-8")
    only_read.chmod(0o755)

    def preflight(path, token, seq, pending, *, payload=source_export, digests=expected, flags=()):
        before = fingerprint(path)
        observed_cmds.write_text("", encoding="utf-8")
        out, err = catch_up(path, token, payload, digests, flags=(*flags, "--check-only"), executable=only_read)
        observed = json.loads(out)
        assert not err and observed == {
            "status": "checked", "observed_target_version": token, "observed_through": seq,
            "pending": [{"sequence": n, "sha256": sha} for n, sha in pending]}
        assert observed_cmds.read_text().splitlines() == ["dataset-list", "dataset-export"]
        assert fingerprint(path) == before
        return observed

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
    preflight(genesis_target, genesis, 0, list(enumerate(expected, 1)))
    short = wire({**export, "records": [one]})
    genesis_report = json.loads(catch_up(genesis_target, genesis, short, expected[:1])[0])
    assert genesis_report["starting_sequence"] == 0 and genesis_report["confirmed_through"] == 1
    assert genesis_report["receipts"][0]["sequence"] == 1
    assert state(genesis_target, 1, expected[0], *new) == genesis_report["confirmed_version"]

    target = restore("normal target")
    first = first_on(target)
    frozen_target = fingerprint(target)
    preflight(target, first, 1, list(enumerate(expected[1:], 2)))

    def position_flags(seq, digest):
        return ("--check-position", "--after-sequence", str(seq), "--after-digest", digest)

    def check_position(pinned, seq, digest, *, status=0, native_reads=("dataset-list", "dataset-export"),
                       **opts):
        before = fingerprint(target)
        observed_cmds.write_text("", encoding="utf-8")
        out, err = catch_up(target, pinned, b"not a journal", (), position_flags(seq, digest),
                            executable=only_read, status=status, **opts)
        assert observed_cmds.read_text().splitlines() == list(native_reads)
        assert fingerprint(target) == before and fingerprint(archive_dir) == frozen_archive
        return out, err

    hidden_source = work / "source offline for position check"
    source.rename(hidden_source)
    try:
        out, err = check_position(first, 1, expected[0])
        assert not err and json.loads(out) == {
            "status": "position_checked", "observed_target_version": first,
            "observed_through": 1, "observed_digest": expected[0]}
        assert not source.exists() and fingerprint(hidden_source) == frozen_source
    finally:
        hidden_source.rename(source)
    for seq, sha in ((1, "f" * 64), (2, expected[1])):
        out, err = check_position(first, seq, sha, status=1)
        assert not out and b"target marker does not match the trusted position" in err
    for identity in ({"stream": "different-stream"}, {"archive_id": "different-archive"}):
        out, err = check_position(first, 1, expected[0], status=1, **identity)
        assert not out and b"unexpected marker stream or archive" in err
    for position_args, entry_digests in ((position_flags(0, expected[0]), ()),
                                         (position_flags(9, expected[0]), ()),
                                         (position_flags(1, expected[0]), expected[:1]),
                                         ((*position_flags(1, expected[0]), "--check-only"), ())):
        out, err = catch_up(target, first, b"", entry_digests, position_args, status=2)
        assert not out and err
    empty = wire({**export, "records": []})
    continuation_args = ("--after-sequence", "1", "--after-digest", expected[0])
    for mode in ((), ("--check-only",)):
        out, err = catch_up(target, first, empty, (), (*continuation_args, *mode), status=2)
        assert not out and b"invalid trusted catch-up inputs" in err
        out, err = catch_up(target, first, empty, expected[1:2], (*continuation_args, *mode), status=1)
        assert not out and b"journal and trusted digest counts must match" in err
    assert fingerprint(target) == frozen_target and fingerprint(source) == frozen_source

    mutated = trusted(3, two["sha256"], block(None, [orig[0]], [row("d", "other")]))
    fork_export = wire({**export, "records": [one, two, mutated]})
    out, err = catch_up(target, first, fork_export, status=1)
    assert not out and b"unexpected trusted journal digest" in err
    observed_cmds.write_text("", encoding="utf-8")
    out, err = catch_up(target, first, fork_export, flags=("--check-only",), executable=only_read, status=1)
    assert not out and b"unexpected trusted journal digest" in err and not observed_cmds.read_bytes()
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
    observed_cmds.write_text("", encoding="utf-8")
    out, err = catch_up(wrong, version(wrong), flags=("--check-only",), executable=only_read, status=1)
    assert not out and b"target marker is not in the trusted journal prefix" in err
    assert observed_cmds.read_text().splitlines() == ["dataset-list", "dataset-export"]
    assert fingerprint(wrong) == wrong_snapshot

    def check_clean_end(path, token):
        frozen = fingerprint(path)
        assert json.loads(catch_up(path, token)[0]) == {
            "status": "already_current", "starting_sequence": 3, "confirmed_through": 3,
            "confirmed_version": token, "receipts": []}
        assert fingerprint(path) == frozen

    db("dataset-checkpoint", target)
    resumed = version(target)
    out, err = check_position(first, 1, expected[0], status=4, native_reads=("dataset-list",))
    assert not out and b"local catalog version is stale" in err
    print("Offline target position verifies the trusted marker without a journal, source or writer")
    out, err = catch_up(target, first, status=4)
    assert not out and b"local catalog version is stale" in err
    after_checkpoint = fingerprint(target)
    observed_cmds.write_text("", encoding="utf-8")
    out, err = catch_up(target, first, flags=("--check-only",), executable=only_read, status=4)
    assert not out and b"local catalog version is stale" in err
    assert observed_cmds.read_text().splitlines() == ["dataset-list"]
    assert fingerprint(target) == after_checkpoint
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
    preflight(target, end, 3, [])
    final_snapshot = fingerprint(target)
    out, err = catch_up(target, end, short, expected[:1], status=1)
    assert not out and b"target marker is not in the trusted journal prefix" in err
    assert fingerprint(target) == final_snapshot

    # Finish a separate preview, then commit an ordinary business write in
    # a graph untouched by the pending events. The receiver's marker stays
    # genuinely unchanged; the preview pin must still reject the new state.
    drift_target = restore("changed after preview")
    drift_pin = first_on(drift_target)
    pending = list(enumerate(expected[1:], 2))
    preview = preflight(drift_target, drift_pin, 1, pending)
    extra = triple(row("independent", "local-only")) + "\n"
    db("dataset-update", drift_target, "-", data=f"INSERT DATA {{ GRAPH <{EMPTY}> {{ {extra} }} }}".encode())
    changed = state(drift_target, 1, expected[0], *new, extra=extra)
    assert changed != preview["observed_target_version"]
    after_write = fingerprint(drift_target)
    observed_cmds.write_text("", encoding="utf-8")
    out, err = catch_up(drift_target, preview["observed_target_version"], executable=only_read, status=4)
    assert not out and b"local catalog version is stale" in err
    assert observed_cmds.read_text().splitlines() == ["dataset-list"]
    assert fingerprint(drift_target) == after_write
    fresh = preflight(drift_target, changed, 1, pending)
    assert fresh["pending"] == preview["pending"]
    applied = json.loads(catch_up(drift_target, fresh["observed_target_version"])[0])
    completed = state(drift_target, 3, expected[2], *final, extra=extra)
    assert (applied["status"], applied["starting_sequence"],
            applied["confirmed_through"], applied["confirmed_version"]) == ("caught_up", 1, 3, completed)
    assert [(r["sequence"], r["sha256"]) for r in applied["receipts"]] == pending
    assert applied["receipts"][0]["commit"]["previous_version"] == changed
    check_clean_end(drift_target, completed)
    db("dataset-verify", drift_target, "--expect-version", completed)
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    print("Offline catch-up rejects a stale preview after a separate business write without advancing the marker")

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

    # Both processes read the same target pin and marker. Pause the first
    # just before its real native transaction, then publish that event with
    # a second receiver. This isolates the checked-read-to-commit race without
    # depending on scheduler timing or relying on concurrent operation.
    race_target = restore("overlapping reader target")
    race_pin = first_on(race_target)
    race_wrapper = work / "pause before native guard"
    arrived, release = work / "receiver checked", work / "receiver release"
    race_wrapper.write_text(
        f"#!{sys.executable}\n"
        "import os, sys, time\nfrom pathlib import Path\n"
        f"cli = {str(cli)!r}\n"
        'if sys.argv[1] == "dataset-transaction":\n'
        f"    assert sys.argv[sys.argv.index('--expect-version') + 1] == {race_pin!r}\n"
        f"    Path({str(arrived)!r}).write_text('at native transaction')\n"
        f"    release = Path({str(release)!r})\n"
        "    deadline = time.monotonic() + 20\n"
        "    while not release.exists():\n"
        "        if time.monotonic() >= deadline: sys.exit(75)\n"
        "        time.sleep(.01)\n"
        "os.execv(cli, [cli, *sys.argv[1:]])\n", encoding="utf-8")
    race_wrapper.chmod(0o755)

    with ThreadPoolExecutor(max_workers=1) as pool:
        paused = pool.submit(catch_up, race_target, race_pin, executable=race_wrapper, status=4)
        try:
            deadline = monotonic() + 10
            while not arrived.exists() and not paused.done() and monotonic() < deadline:
                sleep(.01)
            assert arrived.exists(), "the paused receiver never reached the guarded native transaction"
            prefix = wire({**export, "records": [one, two]})
            winner = json.loads(catch_up(race_target, race_pin, prefix, expected[:2])[0])
            assert winner["confirmed_through"] == 2
            assert [r["sequence"] for r in winner["receipts"]] == [2]
            second = state(race_target, 2, expected[1], *orig)
            assert winner["confirmed_version"] == second and second != race_pin
            after_winner = fingerprint(race_target)
        finally:
            release.touch()
        loser = json.loads(paused.result(timeout=12)[0])

    assert loser == {"status": "stopped", "starting_sequence": 1, "confirmed_through": 1,
                     "confirmed_version": race_pin, "receipts": [], "attempted_sequence": 2,
                     "marker_check_required": True, "reason": "local catalog version is stale"}, loser
    assert fingerprint(race_target) == after_winner
    assert state(race_target, 2, expected[1], *orig) == second
    resumed_race = json.loads(catch_up(race_target, second)[0])
    assert resumed_race["starting_sequence"] == 2 and resumed_race["confirmed_through"] == 3
    assert [r["sequence"] for r in resumed_race["receipts"]] == [3]
    assert resumed_race["receipts"][0]["commit"]["previous_version"] == second
    final_race = state(race_target, 3, expected[2], *final)
    assert final_race == resumed_race["confirmed_version"]
    check_clean_end(race_target, final_race)
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    print("Offline catch-up rejects an overlapping stale receiver before replaying the same event")

    # Both independent targets first observed the real three-event prefix. Only
    # now let the original source publish three more events and reopen its journal.
    later = row("d", "later"), row("n", "later")
    four = trusted(4, expected[2], block(None, [final[0]], [later[0]]), block(NAMED, [final[1]], [later[1]]))
    five = trusted(5, four["sha256"], block(None, [later[0]], [orig[0]]), block(NAMED, [later[1]], [orig[1]]))
    six = trusted(6, five["sha256"], block(None, [orig[0]], [new[0]]), block(NAMED, [orig[1]], [new[1]]))
    suffix_digests = [four["sha256"], five["sha256"], six["sha256"]]
    flags = ("--after-sequence", "3", "--after-digest", expected[2])
    old_source_version = version(source)
    first_suffix = None
    for event in (four, five, six):
        got = json.loads(source_entry(data=wire(event)))
        assert got["status"] == "recorded" and got["sha256"] == event["sha256"]
        if event is four:
            first_suffix = source_entry("--read", *flags)
            assert json.loads(first_suffix)["records"] == [four]
    db("dataset-checkpoint", source)
    reopened = json.loads(source_entry("--read"))
    assert reopened["records"] == [one, two, three, four, five, six]
    frozen_source = fingerprint(source)
    suffix = source_entry("--read", *flags)
    assert json.loads(suffix) == {**reopened, "records": [four, five, six]}
    assert json.loads(source_entry("--read", "--after-sequence", "4", "--after-digest", suffix_digests[0])) == {
        **reopened, "records": [five, six]}
    assert json.loads(source_entry("--read", "--after-sequence", "6", "--after-digest", suffix_digests[2])) == {
        **reopened, "records": []}
    assert not source_entry("--read", *flags, pinned=old_source_version, status=4)
    assert not source_entry("--read", *flags, stream="another-stream", status=1)
    assert not source_entry("--read", *flags, anchor="another-archive", status=1)
    assert not source_entry("--read", "--after-sequence", "3", "--after-digest", "f" * 64, status=1)
    assert not source_entry("--read", "--after-sequence", "7", "--after-digest", suffix_digests[2], status=1)
    for invalid in (flags[:2], flags[2:], ("--after-sequence", "0", *flags[2:]),
                    ("--after-sequence", "9", *flags[2:])):
        assert not source_entry("--read", *invalid, status=2)
    assert not source_entry(*flags, data=wire(six), status=2)
    assert fingerprint(source) == frozen_source

    preflight(target, end, 3, list(enumerate(suffix_digests, 4)),
              payload=suffix, digests=suffix_digests, flags=flags)
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    print("Offline catch-up preflight lists only remaining trusted events without calling a writer")

    def continuation(path, pin, payload=suffix, digests=suffix_digests, options=flags, **opts):
        return catch_up(path, pin, payload, digests, flags=options, **opts)

    frozen = fingerprint(target)
    out, err = continuation(target, end, options=("--after-sequence", "3", "--after-digest", "f" * 64), status=1)
    assert not out and b"unexpected source stream, archive, sequence or predecessor" in err
    out, err = continuation(target, end, wire({**reopened, "records": [four, six]}),
                            [suffix_digests[0], suffix_digests[2]], status=1)
    assert not out and b"unexpected source stream, archive, sequence or predecessor" in err
    poisoned = trusted(6, five["sha256"], block(None, [orig[0]], [row("d", "poisoned")]))
    poisoned_suffix = wire({**reopened, "records": [four, five, poisoned]})
    for candidate in (target, work / "no such catalog"):
        out, err = continuation(candidate, end, poisoned_suffix, status=1)
        assert not out and b"unexpected trusted journal digest" in err
    for invalid in (flags[:2], flags[2:], ("--after-sequence", "0", *flags[2:]),
                    ("--after-sequence", "7", *flags[2:])):
        out, err = continuation(target, end, options=invalid, status=2)
        assert not out and b"invalid trusted continuation position or journal bounds" in err
    assert fingerprint(target) == frozen and state(target, 3, expected[2], *final) == end

    wrong_base = restore("wrong continuation position", 3, "f" * 64)
    wrong_inside = restore("wrong position inside continuation", 4, "f" * 64)
    for candidate in (genesis_target, wrong_base, wrong_inside):
        frozen = fingerprint(candidate)
        out, err = continuation(candidate, version(candidate), status=1)
        assert not out and b"target marker is not in the trusted journal continuation" in err
        assert fingerprint(candidate) == frozen

    def standby(candidate, pin, *, source_pin=None, sequence=6, digest=suffix_digests[2],
                journal=JOURNAL, cursor=CURSOR, **opts):
        return script("check_standby.py", "--source", source, "--target", candidate,
                      "--journal-graph", journal, "--cursor-graph", cursor,
                      "--expect-source-version", source_pin or version(source), "--expect-target-version", pin,
                      "--expect-stream", STREAM, "--expect-archive", archive, "--expect-sequence", str(sequence),
                      "--expect-digest", digest, **opts)

    frozen = fingerprint(target)
    behind = json.loads(standby(target, end, status=3)[0])
    assert behind == {"status": "behind", "source_version": version(source), "target_version": end,
                      "source_sequence": 6, "target_sequence": 3, "business_data_checked": False}
    wrong_frozen = fingerprint(wrong_base)
    other = json.loads(standby(wrong_base, version(wrong_base), status=1)[0])
    assert other["status"] == "different" and other["reason"] == "marker_not_on_source"
    assert fingerprint(target) == frozen and fingerprint(wrong_base) == wrong_frozen
    assert fingerprint(source) == frozen_source

    # A direct application from the base uses all three new events. Another
    # restored copy has independently confirmed the first event of this suffix.
    report = json.loads(continuation(target, end)[0])
    last = state(target, 6, suffix_digests[2], *new)
    assert report["starting_sequence"] == 3 and report["confirmed_version"] == last
    assert [r["sequence"] for r in report["receipts"]] == [4, 5, 6]
    assert report["receipts"][0]["commit"]["previous_version"] == end
    report = json.loads(continuation(lost_target, recovered, first_suffix, suffix_digests[:1])[0])
    middle = state(lost_target, 4, suffix_digests[0], *later)
    assert report["confirmed_version"] == middle and report["confirmed_through"] == 4
    report = json.loads(continuation(lost_target, middle)[0])
    assert report["starting_sequence"] == 4 and [r["sequence"] for r in report["receipts"]] == [5, 6]
    assert state(lost_target, 6, suffix_digests[2], *new) == report["confirmed_version"]
    frozen = fingerprint(target)
    assert json.loads(continuation(target, last)[0]) == {
        "status": "already_current", "starting_sequence": 6, "confirmed_through": 6,
        "confirmed_version": last, "receipts": []}
    out, err = continuation(target, last, first_suffix, suffix_digests[:1], status=1)
    assert not out and b"target marker is not in the trusted journal continuation" in err
    assert fingerprint(target) == frozen and fingerprint(source) == frozen_source
    assert fingerprint(archive_dir) == frozen_archive
    print("Offline continuation resumes from a trusted position without retransmitting or reapplying its prefix")
    print("Offline source continuation export validates its trusted pin and supplies only later records")

    good = json.loads(standby(target, last)[0])
    assert good == {"status": "aligned", "source_version": version(source), "target_version": last,
                    "source_sequence": 6, "target_sequence": 6, "business_data_checked": True,
                    "business_graphs": 3, "business_triples": 2}
    assert not standby(target, end, status=4)[0]
    assert not standby(target, last, source_pin=old_source_version, status=4)[0]
    # A real but older source position cannot pass as the pinned source tail.
    assert not standby(target, last, sequence=3, digest=expected[2], status=1)[0]
    assert not standby(target, last, digest="f" * 64, status=1)[0]
    alias = work / "source alias"
    alias.symlink_to(source, target_is_directory=True)
    assert not standby(alias, version(source), status=1)[0]
    assert not standby(target, last, journal=NAMED, status=1)[0]
    assert not standby(target, last, cursor=JOURNAL, status=2)[0]
    assert fingerprint(target) == frozen

    # Keep the genuine receiving marker and row count, but change one
    # independent business value via the ordinary local writer.
    alternate = row("n", "independent")
    db("dataset-update", target, "-", data=(f"DELETE DATA {{ GRAPH <{NAMED}> {{ {triple(new[1])} }} }}; "
                                             f"INSERT DATA {{ GRAPH <{NAMED}> {{ {triple(alternate)} }} }}").encode())
    diverged = state(target, 6, suffix_digests[2], new[0], alternate)
    changed = fingerprint(target)
    other = json.loads(standby(target, diverged, status=1)[0])
    assert other["status"] == "different" and other["reason"] == "business_data_differ"
    assert other["business_data_checked"] and other["target_sequence"] == 6
    assert fingerprint(target) == changed

    # A graph with no rows still affects the business roster.
    db("dataset-update", target, "-", data=b"CREATE GRAPH <urn:fixture:extra-empty>")
    changed = fingerprint(target)
    other = json.loads(standby(target, version(target), status=1)[0])
    assert other["status"] == "different" and other["reason"] == "business_graphs_differ"
    assert fingerprint(target) == changed

    # On another aligned target, an unsupported term fails closed rather
    # than treating that graph as missing or returning a comparison verdict.
    db("dataset-update", lost_target, "-", data=b'INSERT DATA { <urn:fixture:lang> <urn:fixture:p> "text"@en . }')
    changed = fingerprint(lost_target)
    out, err = standby(lost_target, version(lost_target), status=1)
    assert not out and b"unsupported RDF term" in err
    assert fingerprint(lost_target) == changed
    db("dataset-update", lost_target, "-", data=b'DELETE DATA { <urn:fixture:lang> <urn:fixture:p> "text"@en . }')
    large = "".join(triple(row("extra", str(i))) for i in range(1024))
    db("dataset-update", lost_target, "-", data=f"INSERT DATA {{ {large} }}".encode())
    changed = fingerprint(lost_target)
    out, err = standby(lost_target, version(lost_target), status=1)
    assert not out and b"snapshot exceeds 1024 triples" in err
    assert fingerprint(lost_target) == changed
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    print("Offline standby check compares pinned business data independently of the receiving marker")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="triplebit-offline-catch-up-") as tmp:
        exercise(Path(sys.argv[1]).resolve(strict=True), Path(tmp))
