"""Rehearse a local read handoff after restoring and replaying post-backup changes."""
import argparse
from contextlib import ExitStack, closing, redirect_stdout
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns
from urllib.parse import urlencode

from backup_read_takeover import ask, post, service
from offline_replay_resume import (CURSOR, EMPTY, EXPERIMENT, JOURNAL, NAMED, POSITION, STREAM,
                                   block, fingerprint, row, seal, triple, wire)


def exercise(cli, python_root, work):
    source, archive_dir, target, different = (work / name for name in ("source", "archive", "target", "different"))
    elapsed_ms = {}

    def since(start):
        return round((monotonic_ns() - start) / 1_000_000, 3)

    def measure(stage, call, *args, **opts):
        if stage is None:
            return call(*args, **opts)
        assert stage not in elapsed_ms
        start = monotonic_ns()
        result = call(*args, **opts)
        elapsed_ms[stage] = since(start)
        return result

    def run(argv, *, data=None, status=0):
        result = subprocess.run(argv, cwd=work, input=data, capture_output=True, timeout=40)
        assert result.returncode == status, (argv, result)
        return result

    def db(*args, **opts):
        return run([cli, *args], **opts).stdout

    def script(name, *args, **opts):
        return run([sys.executable, "-I", EXPERIMENT / name, "--triplebit", cli, *args], **opts)

    def catalog(path, pin=None):
        guard = ["--expect-version", pin] if pin is not None else []
        return json.loads(db("dataset-list", path, "--json", "--limit", "16", *guard))

    def version(path):
        return catalog(path)["version"]

    def check_roster(pin, path, meta):
        listing = catalog(path, pin)
        assert listing["version"] == pin and listing["next_offset"] is None
        assert set(listing["graphs"]) == {None, NAMED, EMPTY, meta}
        assert db("dataset-export", path, "turtle", "--graph", EMPTY, "--expect-version", pin) == b""

    def read_http(port, values, *, source_withheld_at=None):
        selected = []
        for name, subject, expected in zip((None, NAMED), ("default", "named"), values):
            pattern = f"<urn:fixture:{subject}> <urn:fixture:p> ?value ."
            query = "SELECT ?value WHERE { " + (f"GRAPH <{name}> {{ {pattern} }}" if name else pattern) + " }"
            measured = source_withheld_at is not None and name is None
            reply = measure("first_fixed_select" if measured else None, post, port, query)
            bindings = json.loads(reply)["results"]["bindings"]
            assert [item["value"]["value"] for item in bindings] == [expected], bindings
            if measured:
                elapsed_ms["source_withheld_to_verified_select"] = since(source_withheld_at)
            selected.append(bindings)
        return selected

    old = row("default", "backup-default"), row("named", "backup-named")
    new = row("default", "acknowledged-default"), row("named", "acknowledged-named")
    db("dataset-create", source)
    db("dataset-update", source, "-", data=(
        f"CREATE GRAPH <{EMPTY}>; INSERT DATA {{ {triple(old[0])} GRAPH <{NAMED}> {{ {triple(old[1])} }} }}").encode())
    backup_pin = version(source)
    receipt = json.loads(measure("backup", db, "dataset-backup", source, archive_dir,
                                 "--expect-version", backup_pin, "--with-archive-id"))
    archive = receipt["archive_id"]
    assert receipt["source_version"] == backup_pin and receipt["graphs"] == 3
    assert json.loads(measure("verify_archive", db, "dataset-backup-verify", archive_dir,
                              "--expect-archive-id", archive)) == {
        "status": "verified", "archive_id": archive, "graphs": 3}
    frozen_archive = fingerprint(archive_dir)
    db("dataset-update", source, "-", data=f"CREATE GRAPH <{JOURNAL}>".encode())

    trust = ("--expect-stream", STREAM, "--expect-archive", archive)
    one = seal({"format": "triplebit-offline-ground-v1", "stream": STREAM, "archive": archive,
                "sequence": 1, "previous": None, "graphs": [block(None, [old[0]], [new[0]])]})
    two = seal({"format": "triplebit-offline-ground-v1", "stream": STREAM, "archive": archive,
                "sequence": 2, "previous": one["sha256"], "graphs": [block(NAMED, [old[1]], [new[1]])]})
    source_args = ("--source", source, "--journal-graph", JOURNAL, *trust)
    with service(cli, source, python_root) as (primary, primary_port):
        read_http(primary_port, ("backup-default", "backup-named"))
        pin = version(source)
        for event in (one, two):
            result = json.loads(script("record.py", *source_args, "--expect-version", pin, data=wire(event)).stdout)
            assert result["status"] == "recorded" and result["sequence"] == event["sequence"]
            assert result["sha256"] == event["sha256"] and result["commit"]["previous_version"] == pin
            next_pin = result["commit"]["committed_version"]
            assert next_pin != pin and version(source) == next_pin
            pin = next_pin
        before_stop = read_http(primary_port, ("acknowledged-default", "acknowledged-named"))
    assert primary.poll() is not None
    # Only the fixture owns its writer, and it stays idle during handoff.
    # Local catalog tokens are evidence, not a writer fence.
    source_pin = pin
    check_roster(source_pin, source, JOURNAL)
    frozen_source = fingerprint(source)
    exported = script("record.py", *source_args, "--expect-version", source_pin, "--read").stdout
    assert json.loads(exported) == {"status": "read", "observed_version": source_pin, "records": [one, two]}

    def restore(path, *, stage=None, source_archive=archive_dir):
        restored = json.loads(measure(stage, db, "dataset-restore", source_archive, path,
                                      "--expect-archive-id", archive, "--with-receipt"))
        assert restored["status"] == "restored" and restored["archive_id"] == archive
        assert restored["restored_version"] == version(path) and version(path) != backup_pin
        db("dataset-update", path, "-", data=(f"CREATE GRAPH <{CURSOR}>; INSERT DATA {{ GRAPH <{CURSOR}> "
                                              f'{{ {POSITION} "{STREAM}:{archive}:0:genesis" . }} }}').encode())
        return version(path)

    def check(path, target_pin, status=0, *, emit=False):
        mode = ["--emit-cut"] if emit else []
        return script("check_standby.py", "--source", source, "--target", path,
                      "--journal-graph", JOURNAL, "--cursor-graph", CURSOR, *trust,
                      "--expect-source-version", source_pin, "--expect-target-version", target_pin,
                      "--expect-sequence", "2", "--expect-digest", two["sha256"], *mode, status=status)

    def replay(path, target_pin, *, stage=None, journal=exported):
        result = json.loads(measure(stage, script, "catch_up.py", "--target", path, "--cursor-graph",
                                    CURSOR, *trust, "--expect-version", target_pin,
                                    "--expect-digest", one["sha256"], "--expect-digest", two["sha256"],
                                    data=journal).stdout)
        assert result["status"] == "caught_up" and result["starting_sequence"] == 0
        assert result["confirmed_through"] == 2 and [r["sequence"] for r in result["receipts"]] == [1, 2]
        return result["confirmed_version"]

    initial = restore(target, stage="restore_receiver")
    frozen_initial = fingerprint(target)
    behind = json.loads(check(target, initial, status=3).stdout)
    assert behind["status"] == "behind" and not behind["business_data_checked"] and behind["target_sequence"] == 0
    assert fingerprint(target) == frozen_initial
    assert not check(target, initial, status=3, emit=True).stdout
    # A matching marker alone must not justify this test's endpoint switch.
    other_pin = replay(different, restore(different))
    db("dataset-update", different, "-", data=(f"DELETE DATA {{ GRAPH <{NAMED}> {{ {triple(new[1])} }} }}; "
                                               f"INSERT DATA {{ GRAPH <{NAMED}> {{ {triple(old[1])} }} }}").encode())
    bad_pin = version(different)
    assert bad_pin != other_pin
    frozen_different = fingerprint(different)
    mismatch = json.loads(check(different, bad_pin, status=1).stdout)
    assert mismatch["reason"] == "business_data_differ" and mismatch["target_sequence"] == 2
    assert fingerprint(different) == frozen_different
    assert not check(different, bad_pin, status=1, emit=True).stdout

    target_pin = replay(target, initial, stage="replay_verified_events")
    assert not check(target, initial, status=4).stdout
    aligned = json.loads(measure("compare_source_and_receiver", check, target, target_pin).stdout)
    assert aligned == {"status": "aligned", "source_version": source_pin, "target_version": target_pin,
                       "source_sequence": 2, "target_sequence": 2, "business_data_checked": True,
                       "business_graphs": 3, "business_triples": 2}
    check_roster(target_pin, target, CURSOR)
    frozen_target = fingerprint(target)
    with ExitStack() as local_services:
        replica, port = local_services.enter_context(service(cli, target, python_root))
        # The OS may reassign the old ephemeral port. Hold it while picking a
        # different one: a client pointed at the old address is not switched.
        if port == primary_port:
            replica, port = local_services.enter_context(service(cli, target, python_root))
        assert port != primary_port
        assert read_http(port, ("acknowledged-default", "acknowledged-named")) == before_stop
        ask(port, triple(old[0]), False)
        ask(port, f"GRAPH <{NAMED}> {{ {triple(old[1])} }}", False)
        denied = post(port, f"INSERT DATA {{ {triple(old[0])} }}", update=True, status=403)
        assert json.loads(denied)["code"] == "read_only"
        assert version(target) == target_pin
        assert read_http(port, ("acknowledged-default", "acknowledged-named")) == before_stop
    assert replica.poll() is not None and fingerprint(target) == frozen_target
    # Withdraw the target and bring back the untouched source as a reader.
    with service(cli, source, python_root) as (returned_reader, rollback_port):
        assert version(source) == source_pin
        assert read_http(rollback_port, ("acknowledged-default", "acknowledged-named")) == before_stop
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    assert fingerprint(target) == frozen_target and fingerprint(different) == frozen_different
    print("Offline read handoff serves acknowledged post-backup edits and withdraws to the unchanged source")

    # Generate the real cut while source is still available; keep its hash
    # in the fixture's independent state, not from the saved input at check.
    cut_path = work / "verified-replay-cut.json"
    frozen_cut = check(target, target_pin, emit=True).stdout
    assert frozen_cut == check(target, target_pin, emit=True).stdout and len(frozen_cut) <= 8192
    assert b"acknowledged-default" not in frozen_cut and b"acknowledged-named" not in frozen_cut
    cut_path.write_bytes(frozen_cut)
    trusted_cut = hashlib.sha256(frozen_cut).hexdigest()
    cut = json.loads(cut_path.read_bytes())
    retained_pin = cut["target_version"]
    assert cut["format"] == "triplebit-offline-retained-cut-v1"
    assert retained_pin == target_pin and cut["source_version"] == source_pin
    assert cut["graph_names"] == [None, NAMED, EMPTY] and cut["cursor_graph"] == CURSOR
    position_row = f'{POSITION} "{cut["stream"]}:{cut["archive"]}:{cut["sequence"]}:{cut["digest"]}" .\n'

    def require_cut(path, status=0, *, raw=None, trusted=trusted_cut, error=None, expected_pin=retained_pin):
        result = script("verify_cut.py", "--target", path, "--expect-cut-sha256", trusted,
                        data=cut_path.read_bytes() if raw is None else raw, status=status)
        if status:
            assert not result.stdout and error.encode() in result.stderr, result
            return
        observed = json.loads(result.stdout)
        assert observed == {"status": "verified_cut", "source_version_at_cut": source_pin,
                            "target_version": expected_pin, "sequence": 2, "digest": two["sha256"],
                            "business_graphs": 3, "business_triples": 2}
        return observed

    # Restoring a verified backup of the receiver preserves its business
    # rows and marker, but gives the new catalog a different local version.
    receiver_archive = work / "receiver-archive"
    restored_receiver = work / "restored-receiver"
    backup = json.loads(db("dataset-backup", target, receiver_archive, "--expect-version", target_pin,
                           "--with-archive-id"))
    receiver_archive_id = backup["archive_id"]
    assert backup["source_version"] == target_pin and backup["graphs"] == 4
    assert receiver_archive_id != archive
    assert json.loads(db("dataset-backup-verify", receiver_archive, "--expect-archive-id", receiver_archive_id)) == {
        "status": "verified", "archive_id": receiver_archive_id, "graphs": 4}
    receiver_archive_state = fingerprint(receiver_archive)
    receipt = json.loads(db("dataset-restore", receiver_archive, restored_receiver, "--expect-archive-id",
                            receiver_archive_id, "--with-receipt"))
    restored_pin = version(restored_receiver)
    assert receipt["status"] == "restored" and receipt["archive_id"] == receiver_archive_id
    assert receipt["restored_version"] == restored_pin and restored_pin != target_pin
    check_roster(restored_pin, restored_receiver, CURSOR)
    assert db("dataset-export", restored_receiver, "turtle", "--graph", CURSOR,
              "--expect-version", restored_pin).decode() == position_row
    restored_rows = db("dataset-export", restored_receiver, "nquads").splitlines()
    assert sorted(restored_rows) == sorted(db("dataset-export", target, "nquads").splitlines())
    restored_state = fingerprint(restored_receiver)
    require_cut(restored_receiver, status=4, error="local catalog version is stale")
    old_service = [sys.executable, "-m", "triplebit_http.server", restored_receiver, "--binary", cli,
                   "--dataset", "--port", "0", "--dataset-disk-reads", "--fixed-catalog-version", retained_pin]
    refused = subprocess.run(old_service, env={**os.environ, "PYTHONPATH": str(python_root)},
                             capture_output=True, timeout=10)
    assert refused.returncode == 2 and not refused.stdout
    assert b"fixed catalog version is no longer available" in refused.stderr, refused
    assert fingerprint(restored_receiver) == restored_state
    fresh_cut = check(restored_receiver, restored_pin, emit=True).stdout
    assert json.loads(fresh_cut) == {**cut, "target_version": restored_pin}
    fresh_hash = hashlib.sha256(fresh_cut).hexdigest()
    assert fresh_hash != trusted_cut
    require_cut(restored_receiver, raw=fresh_cut, trusted=fresh_hash, expected_pin=restored_pin)
    with service(cli, restored_receiver, python_root,
                 options=("--dataset-disk-reads", "--fixed-catalog-version", restored_pin)) as (_, restored_port):
        assert read_http(restored_port, ("acknowledged-default", "acknowledged-named")) == before_stop
    require_cut(target)
    assert fingerprint(source) == frozen_source and fingerprint(archive_dir) == frozen_archive
    assert fingerprint(target) == frozen_target and cut_path.read_bytes() == frozen_cut
    assert fingerprint(receiver_archive) == receiver_archive_state and fingerprint(restored_receiver) == restored_state
    print("Offline receiver archive restore requires a newly verified local cut even with identical rows and marker")

    late = row("after-cut", "acknowledged-but-not-transferred")
    three = seal({"format": "triplebit-offline-ground-v1", "stream": STREAM, "archive": archive,
                  "sequence": 3, "previous": two["sha256"], "graphs": [block(NAMED, [], [late])]})
    committed = json.loads(script("record.py", *source_args, "--expect-version", source_pin,
                                  data=wire(three)).stdout)
    assert committed["status"] == "recorded" and committed["sequence"] == 3
    assert committed["sha256"] == three["sha256"] and committed["commit"]["previous_version"] == source_pin
    late_pin = committed["commit"]["committed_version"]
    assert late_pin != source_pin and late_pin == version(source)
    assert triple(late) in db("dataset-export", source, "turtle", "--graph", NAMED,
                              "--expect-version", late_pin).decode().splitlines()
    # Do not export or transfer position 3. Move only our synthetic catalog
    # after both source readers have stopped, so the original path is absent.
    frozen_late_source = fingerprint(source)
    sealed_source = work / "source-withheld"
    source.rename(sealed_source)
    source_withheld_at = monotonic_ns()
    assert not source.exists() and primary.poll() is not None and returned_reader.poll() is not None

    # Measure this actual source-withheld path, not the ordinary reader
    # above or the unrelated stale-version fixtures below. Binding a port
    # is not success: the fixed-version SELECT must return the expected row.
    recovery = measure("verify_retained_cut_without_source", require_cut, target)
    read_options = ("--dataset-disk-reads", "--fixed-catalog-version", recovery["target_version"])
    reader_start = monotonic_ns()
    with service(cli, target, python_root, options=read_options) as (_, recovery_port):
        elapsed_ms["fixed_reader_start_to_bound"] = since(reader_start)
        assert not source.exists()
        assert read_http(recovery_port, ("acknowledged-default", "acknowledged-named"),
                         source_withheld_at=source_withheld_at) == before_stop
        ask(recovery_port, triple(old[0]), False)
        ask(recovery_port, f"GRAPH <{NAMED}> {{ {triple(old[1])} }}", False)
        ask(recovery_port, f"GRAPH <{NAMED}> {{ {triple(late)} }}", False)
        denied = post(recovery_port, f"INSERT DATA {{ GRAPH <{NAMED}> {{ {triple(late)} }} }}",
                      update=True, status=403)
        assert json.loads(denied)["code"] == "read_only"
        require_cut(target)
        ask(recovery_port, f"GRAPH <{NAMED}> {{ {triple(late)} }}", False)

    # Rebuild from transferred inputs, not a copy of a previously running catalog.
    # Neither the original source service nor its original directory is available.
    delivery = work / "transferred"
    package_archive = delivery / "anchor"
    shutil.copytree(archive_dir, package_archive)
    package_journal, package_cut = delivery / "journal.json", delivery / "retained-cut.json"
    package_journal.write_bytes(exported)
    package_cut.write_bytes(frozen_cut)
    frozen_delivery = fingerprint(delivery)
    restore_outputs = work / "rebuilt-catalogs"
    restore_outputs.mkdir()
    unrelated = restore_outputs / "keep-existing"
    unrelated.write_bytes(b"existing operator data")
    before_rebuild = fingerprint(restore_outputs)

    def preflight(archive_path=package_archive, journal_path=package_journal, *,
                  hashes=(one["sha256"], two["sha256"]), cut_hash=trusted_cut, status=0, error=None):
        digests = tuple(arg for digest in hashes for arg in ("--expect-digest", digest))
        reply = script("check_delivery.py", "--archive-dir", archive_path, "--journal", journal_path,
                       "--retained-cut", package_cut, "--expect-cut-sha256", cut_hash, *digests, status=status)
        if status:
            assert not reply.stdout and error.encode() in reply.stderr, reply
            return
        return json.loads(reply.stdout)

    # No target or source is passed to preflight. Wrong documents fail even without an archive path.
    unchecked_archive = work / "must-not-open-unchecked-archive"
    variant = work / "alternate-delivery-journal.json"
    prefix = json.loads(exported)
    for records in ([one], [one, two, three]):
        variant.write_bytes(wire({**prefix, "records": records}))
        preflight(unchecked_archive, variant, status=1, error="journal and trusted digest counts")
    variant.write_bytes(wire({**prefix, "observed_version": late_pin}))
    preflight(unchecked_archive, variant, status=1, error="journal source version does not match")
    preflight(unchecked_archive, hashes=("0" * 64, two["sha256"]), status=1, error="unexpected trusted journal digest")
    preflight(unchecked_archive, hashes=(one["sha256"], "0" * 64), status=1, error="trusted journal tail")
    preflight(unchecked_archive, cut_hash="0" * 64, status=1, error="independently trusted SHA-256")
    preflight(receiver_archive, status=1, error="backup archive does not verify")
    assert preflight() == {"status": "delivery_checked", "scope": "pre_restore_inputs_only",
                           "archive_id": archive, "archive_graphs": 3, "source_version_at_cut": source_pin,
                           "stream": STREAM, "verified_through": 2, "tail_sha256": two["sha256"]}
    assert fingerprint(restore_outputs) == before_rebuild and not source.exists()
    assert fingerprint(delivery) == frozen_delivery
    print("Offline delivery preflight verifies the archive, trusted prefix and retained cut before any restore")

    def rebuild(*, parent=restore_outputs, cut_file=package_cut, cut_hash=trusted_cut,
                status=0, error=None):
        reply = script("rebuild_delivery.py", "--archive-dir", package_archive, "--journal", package_journal,
                       "--retained-cut", cut_file, "--expect-cut-sha256", cut_hash,
                       "--expect-digest", one["sha256"], "--expect-digest", two["sha256"],
                       "--output-parent", parent, status=status)
        if status:
            assert not reply.stdout and error.encode() in reply.stderr, reply
            return
        return json.loads(reply.stdout)

    rebuild(cut_hash="0" * 64, status=1, error="independently trusted SHA-256")
    rebuild(parent=package_archive, status=1, error="outside the backup archive")
    # The pinned material passes preflight, but the actual business bytes
    # disagree with this independently named cut: reject after replay and clean up.
    different_cut = work / "cut-with-different-business-data.json"
    different_cut_bytes = wire({**cut, "business_sha256": "0" * 64}) + b"\n"
    different_cut.write_bytes(different_cut_bytes)
    rebuild(cut_file=different_cut, cut_hash=hashlib.sha256(different_cut_bytes).hexdigest(),
            status=1, error="retained cut business data differs")
    assert list(restore_outputs.iterdir()) == [unrelated]
    assert fingerprint(restore_outputs) == before_rebuild and fingerprint(delivery) == frozen_delivery

    rebuilt = rebuild()
    reconstructed = Path(rebuilt["catalog"])
    rebuilt_pin = rebuilt["target_version"]
    assert rebuilt == {"status": "delivery_rebuilt", "archive_id": archive, "catalog": str(reconstructed),
                       "source_version_at_cut": source_pin, "retained_target_version": retained_pin,
                       "target_version": rebuilt_pin, "sequence": 2, "digest": two["sha256"],
                       "business_graphs": 3, "business_triples": 2}
    assert reconstructed.parent.parent == restore_outputs.resolve() and reconstructed.name == "catalog"
    assert stat.S_IMODE(reconstructed.parent.stat().st_mode) == 0o700
    assert sorted(p.name for p in restore_outputs.iterdir()) == sorted((unrelated.name, reconstructed.parent.name))
    assert unrelated.read_bytes() == b"existing operator data" and not source.exists()
    print("Offline delivery rebuild returns only a verified new local copy and cleans rejected restores")
    assert rebuilt_pin not in {retained_pin, restored_pin} and version(reconstructed) == rebuilt_pin
    frozen_reconstructed = fingerprint(reconstructed)

    def compare_reconstructed(path, pin, *, status=0, raw=None, error=None):
        reply = script("verify_cut.py", "--target", path, "--expect-cut-sha256", trusted_cut,
                       "--expect-reconstructed-version", pin,
                       data=package_cut.read_bytes() if raw is None else raw, status=status)
        if status:
            assert not reply.stdout and error.encode() in reply.stderr, reply
            return
        return json.loads(reply.stdout)

    require_cut(reconstructed, status=4, error="local catalog version is stale")
    compare_reconstructed(reconstructed, retained_pin, status=1, error="distinct local catalog version")
    compare_reconstructed(reconstructed, restored_pin, status=4, error="local catalog version is stale")
    compare_reconstructed(reconstructed, rebuilt_pin, status=1, raw=frozen_cut + b" ",
                          error="independently trusted SHA-256")
    assert compare_reconstructed(reconstructed, rebuilt_pin) == {
        "status": "verified_reconstructed_cut", "source_version_at_cut": source_pin,
        "retained_target_version": retained_pin, "target_version": rebuilt_pin,
        "sequence": 2, "digest": two["sha256"], "business_graphs": 3, "business_triples": 2}
    with service(cli, reconstructed, python_root,
                 options=("--dataset-disk-reads", "--fixed-catalog-version", rebuilt_pin)) as (_, rebuilt_port):
        assert read_http(rebuilt_port, ("acknowledged-default", "acknowledged-named")) == before_stop
        ask(rebuilt_port, f"GRAPH <{NAMED}> {{ {triple(late)} }}", False)

    changed_reconstruction = work / "changed-reconstruction"
    shutil.copytree(reconstructed, changed_reconstruction)
    db("dataset-update", changed_reconstruction, "-", data=(
        f"DELETE DATA {{ {triple(new[0])} }}; INSERT DATA {{ {triple(old[0])} }}").encode())
    changed_reconstruction_pin = version(changed_reconstruction)
    assert changed_reconstruction_pin != rebuilt_pin
    assert db("dataset-export", changed_reconstruction, "turtle", "--graph", CURSOR,
              "--expect-version", changed_reconstruction_pin).decode() == position_row
    frozen_changed_reconstruction = fingerprint(changed_reconstruction)
    compare_reconstructed(changed_reconstruction, rebuilt_pin, status=4, error="local catalog version is stale")
    compare_reconstructed(changed_reconstruction, changed_reconstruction_pin, status=1,
                          error="retained cut business data differs")
    assert fingerprint(changed_reconstruction) == frozen_changed_reconstruction
    assert not source.exists() and fingerprint(sealed_source) == frozen_late_source
    assert fingerprint(delivery) == frozen_delivery and fingerprint(reconstructed) == frozen_reconstructed
    print("Offline reconstruction from transferred anchor and events matches the retained cut at a distinct local pin")

    def check_mutated(path, raw, error):
        require_cut(path, 1, raw=raw, trusted=hashlib.sha256(raw).hexdigest(), error=error)

    missing_target = work / "must-not-open-nonexistent-target"
    # These malformed documents must be found before resolving a target path.
    require_cut(missing_target, 2, trusted="", error="invalid independently trusted")
    require_cut(missing_target, 1, raw=frozen_cut[:-1] + b" ", error="independently trusted SHA-256")
    require_cut(missing_target, 1, raw=b" " * 8193, error="size bound")
    check_mutated(missing_target, b'{"format":0,"format":1}\n', "duplicate JSON key")
    check_mutated(missing_target, wire({**cut, "unexpected": True}) + b"\n", "canonical v1 retained cut")
    check_mutated(missing_target, wire({**cut, "sequence": True}) + b"\n", "invalid retained cut version")
    check_mutated(target, wire({**cut, "digest": "f" * 64}) + b"\n", "retained cut marker differs")

    # Copy the already verified target, make a real business edit without
    # touching its marker, and prove its previous check cannot authorize it.
    changed = work / "changed-after-verification"
    shutil.copytree(target, changed)
    require_cut(changed)
    db("dataset-update", changed, "-", data=(f"DELETE DATA {{ {triple(new[0])} }}; "
                                             f"INSERT DATA {{ {triple(old[0])} }}").encode())
    changed_pin = version(changed)
    assert changed_pin != retained_pin
    assert db("dataset-export", changed, "turtle", "--graph", CURSOR,
              "--expect-version", changed_pin).decode() == position_row
    changed_state = fingerprint(changed)
    require_cut(changed, status=4, error="local catalog version is stale")
    # A fixture can independently name the newer pin to exercise the
    # digest check. A real operator never updates a trusted cut this way.
    check_mutated(changed, wire({**cut, "target_version": changed_pin}) + b"\n", "retained cut business data differs")
    stale_roster = {**cut, "graph_names": [None, NAMED]}
    check_mutated(target, wire(stale_roster) + b"\n", "retained cut business graph roster differs")

    assert not source.exists() and fingerprint(sealed_source) == frozen_late_source
    assert fingerprint(archive_dir) == frozen_archive and fingerprint(target) == frozen_target
    assert fingerprint(changed) == changed_state and cut_path.read_bytes() == frozen_cut
    print("Offline read recovery serves the verified replay cut without the source path or later untransferred edits")
    print("Offline retained cut verifies independent bytes, position and business data without the source")


    # A one-time audit is not sufficient to hold a version across HTTP
    # calls. Demonstrate independently changing a disposable, pinned copy.
    serving_copy = work / "fixed-service-copy"
    shutil.copytree(target, serving_copy)
    require_cut(serving_copy)
    options = ("--dataset-disk-reads", "--fixed-catalog-version", retained_pin)
    live_query = "SELECT ?v { <urn:fixture:default> <urn:fixture:p> ?v }"

    def http(port, path, *, method="GET", body=None, token=None):
        headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            headers["Content-Type"] = "application/sparql-query"
        with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as connection:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            assert response.getheader("X-TripleBit-API-Version") == "1"
            return response.status, response.getheader("Cache-Control"), response.read()

    with service(cli, serving_copy, python_root, options=options) as (_, fixed_port):
        assert read_http(fixed_port, ("acknowledged-default", "acknowledged-named")) == before_stop
        ask(fixed_port, f"GRAPH <{NAMED}> {{ {triple(new[1])} }}", True)
        assert json.loads(post(fixed_port, f"INSERT DATA {{ {triple(late)} }}", update=True,
                               status=403))["code"] == "read_only"
        assert json.loads(post(fixed_port, "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
                               status=400))["code"] == "query_form"
        assert http(fixed_port, "/v1/data?default")[0] == 404
        assert http(fixed_port, "/v1/ready")[0] == 404
        assert http(fixed_port, "/v1/live")[0] == 200
        get_query = "/v1/sparql?" + urlencode({"query": live_query})
        assert http(fixed_port, get_query)[0] == 200
        assert http(fixed_port, get_query + "&named-graph-uri=" + NAMED)[0] == 400
        db("dataset-update", serving_copy, "-", data=(f"DELETE DATA {{ {triple(new[0])} }}; "
                                                     f"INSERT DATA {{ {triple(old[0])} }}").encode())
        assert version(serving_copy) != retained_pin
        for query in (live_query, f"ASK {{ GRAPH <{NAMED}> {{ {triple(new[1])} }} }}"):
            status, cache, payload = http(fixed_port, "/v1/sparql", method="POST", body=query)
            assert status == 409 and cache == "no-store"
            assert json.loads(payload) == {"code": "stale_dataset", "message": "fixed catalog version is no longer available"}
            assert b"bindings" not in payload and b"boolean" not in payload
        status, cache, payload = http(fixed_port, get_query)
        assert status == 409 and cache == "no-store" and json.loads(payload)["code"] == "stale_dataset"

    # Startup at the stale pin fails closed. Without the option the old
    # service contract still returns the current snapshot.
    base = [sys.executable, "-m", "triplebit_http.server", serving_copy, "--binary", cli, "--dataset", "--port", "0"]
    env = {**os.environ, "PYTHONPATH": str(python_root)}
    for flags, error in ((options, "fixed catalog version is no longer available"),
                         ((*options, "--allow-update"), "requires read-only managed disk queries"),
                         (options[1:], "requires read-only managed disk queries")):
        result = subprocess.run([*base, *flags], env=env, capture_output=True, timeout=10)
        assert result.returncode == 2 and not result.stdout and error.encode() in result.stderr, result
    with service(cli, serving_copy, python_root, options=("--dataset-disk-reads",)) as (_, ordinary_port):
        read_http(ordinary_port, ("backup-default", "acknowledged-named"))

    # The operator option does not turn off existing API authentication.
    token = secrets.token_urlsafe(32)
    config = work / "fixed-reader-auth.json"
    config.write_bytes(wire({"version": 1, "tokens": [
        {"role": "read", "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}]}))
    config.chmod(0o600)
    with service(cli, target, python_root, options=(*options, "--auth-config", config)) as (_, auth_port):
        assert http(auth_port, "/v1/sparql", method="POST", body=live_query)[0] == 401
        status, cache, payload = http(auth_port, "/v1/sparql", method="POST", body=live_query, token=token)
        assert status == 200 and cache == "no-store" and b"acknowledged-default" in payload
    assert fingerprint(target) == frozen_target and fingerprint(sealed_source) == frozen_late_source
    assert fingerprint(archive_dir) == frozen_archive
    print("Fixed catalog HTTP serves the verified cut and refuses reads after the target version advances")

    assert set(elapsed_ms) == {"backup", "verify_archive", "restore_receiver", "replay_verified_events",
                               "compare_source_and_receiver", "verify_retained_cut_without_source",
                               "fixed_reader_start_to_bound", "first_fixed_select",
                               "source_withheld_to_verified_select"}
    assert elapsed_ms["source_withheld_to_verified_select"] >= max(
        elapsed_ms["verify_retained_cut_without_source"], elapsed_ms["fixed_reader_start_to_bound"],
        elapsed_ms["first_fixed_select"]) >= 0
    assert recovery["sequence"] < committed["sequence"]
    return {"format": "triplebit-local-recovery-drill-v1", "scope": "single_host_synthetic_loopback",
            "service_mode": "fixed_catalog_version", "elapsed_ms": elapsed_ms,
            "target_verified_through": recovery["sequence"],
            "fixture_acknowledged_not_transferred": [committed["sequence"]],
            "verified_business_graphs": recovery["business_graphs"],
            "verified_business_triples": recovery["business_triples"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("binary", type=Path, help="native TripleBit executable to test")
    parser.add_argument("--json-report", action="store_true", help="write only a successful local drill report to stdout")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    python_root = Path(__file__).resolve().parents[1] / "python"
    with TemporaryDirectory(prefix="triplebit-offline-read-handoff-") as directory:
        if args.json_report:
            with redirect_stdout(sys.stderr):
                report = exercise(binary, python_root, Path(directory))
            report["native_cli_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
            print(json.dumps(report, sort_keys=True))
        else:
            exercise(binary, python_root, Path(directory))
