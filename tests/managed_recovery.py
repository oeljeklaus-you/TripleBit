"""Rehearse managed dataset backup, interrupted writes and restore via the installed CLI."""
import argparse
from dataclasses import dataclass, replace
import fcntl
import json
import hashlib
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import tempfile


def cap_output_file():
    # Leave SIGXFSZ ignored so that the kernel reports EFBIG to the
    # normal write path and the program can clean up its staging files.
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))


def fingerprint(directory):
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in directory.iterdir()}


def prepared_vacuum_cli(binary, directory):
    def run(*args, data=None):
        return subprocess.run([binary, *args], input=data, text=True, capture_output=True, timeout=25)

    def checked(*args, data=None):
        result = run(*args, data=data)
        assert result.returncode == 0, (args, result.stderr)
        return result.stdout

    checked("dataset-create", directory)
    checked("dataset-update", directory, "-", data="INSERT DATA { <urn:a> <urn:p> <urn:b> }")
    checked("dataset-checkpoint", directory)
    checked("dataset-update", directory, "-", data="INSERT DATA { <urn:c> <urn:p> <urn:d> }")
    head = (directory / "HEAD").read_bytes()
    before = fingerprint(directory)
    with (directory / "READERS").open("rb") as readers:
        fcntl.flock(readers, fcntl.LOCK_SH)
        attempt = run("dataset-vacuum", directory, "--progress", "--verify-before-exclusive")
        assert attempt.returncode == 75 and not attempt.stdout, attempt
        phases = [json.loads(row)["phase"] for row in attempt.stderr.splitlines()]
        assert phases[-1] == "deferred" and "reclaiming" not in phases, phases
        assert fingerprint(directory) == before
    attempt = run("dataset-vacuum", directory, "--verify-before-exclusive", "--progress")
    assert attempt.returncode == 0 and attempt.stdout == "removed\t2 files\n", attempt
    phases = [json.loads(row)["phase"] for row in attempt.stderr.splitlines()]
    assert phases.index("verifying") < phases.index("prepared") < phases.index("waiting_for_writer")
    assert phases[-1] == "complete" and (directory / "HEAD").read_bytes() == head
    assert sorted(checked("dataset-export", directory, "nquads").splitlines()) == [
        "<urn:a> <urn:p> <urn:b> .", "<urn:c> <urn:p> <urn:d> .",
    ]
    print("Installed prepared vacuum defers for readers and preserves the active WAL")


def guarded_graph_edits(binary, work):
    directory = work / "guarded-edits"
    backup, restored = work / "guard-backup", work / "guard-restored"

    def run(*args, script=None, status=0):
        result = subprocess.run(
            [binary, *args], cwd=work, input=script, encoding="utf-8",
            capture_output=True, timeout=30,
        )
        assert result.returncode == status, (args, result)
        return result

    def current(path):
        return json.loads(run("dataset-list", path, "--json", "--limit", "1").stdout)["version"]

    run("dataset-create", directory)
    run("dataset-update", directory, "-", script="CREATE GRAPH <urn:g>")
    initial = current(directory)
    assert initial == json.loads(run("dataset-verify", directory, "--with-version").stdout)["version"]
    run("dataset-backup", directory, backup)
    run("dataset-restore", backup, restored)
    foreign = current(restored)
    assert foreign != initial
    (work / "default.nt").write_text("<urn:default> <urn:p> <urn:o> .\n", encoding="utf-8")
    (work / "named.nt").write_text("<urn:named> <urn:p> <urn:o> .\n", encoding="utf-8")
    edits = "BEGIN GRAPH EDITS\nINSERT DEFAULT default.nt\nINSERT <urn:g> named.nt\nCOMMIT\n"
    cmd = ("dataset-transaction", directory, "-")
    before = fingerprint(directory)
    # Use a missing payload to prove the foreign token is rejected before
    # opening any edit file, even though the restored catalog has identical RDF.
    foreign_result = run(*cmd, "--expect-version", foreign, status=4,
                         script=edits.replace("default.nt", "missing.nt"))
    assert not foreign_result.stdout and "dataset changed before graph edits began" in foreign_result.stderr
    assert fingerprint(directory) == before
    run(*cmd, "--expect-version", status=1, script=edits)
    run(*cmd, "--expect-version", "", status=1, script=edits)
    run(*cmd, "--expect-version", initial, "--expect-version", initial, status=1, script=edits)
    normal = run(*cmd, "--expect-version", initial, script="BEGIN\nCOMMIT\n")
    assert not normal.stdout and "committed: deleted 0, inserted 0 triples" in normal.stderr
    assert fingerprint(directory) == before and current(directory) == initial
    foreign_normal = run(*cmd, "--expect-version", foreign, status=4,
                         script="BEGIN\nSPARQL missing.ru\nCOMMIT\n")
    assert not foreign_normal.stdout and "dataset changed before the transaction began" in foreign_normal.stderr
    assert "committed:" not in foreign_normal.stderr and fingerprint(directory) == before
    update = ("dataset-update", directory, "-")
    foreign_update = run(*update, "--expect-version", foreign, status=4, script="CLEAR ALL")
    assert not foreign_update.stdout and "dataset changed before the transaction began" in foreign_update.stderr
    ready = run(*update, "--expect-version", initial, script="CLEAR DEFAULT")
    assert not ready.stdout and "deleted 0, inserted 0" in ready.stderr
    assert fingerprint(directory) == before

    applied = run(*cmd, "--expect-version", initial, "--graph-memory-mib", "1", script=edits)
    assert not applied.stdout and "inserted 2 triples" in applied.stderr
    published = current(directory)
    assert published != initial
    expected = ["<urn:default> <urn:p> <urn:o> .", "<urn:named> <urn:p> <urn:o> <urn:g> ."]
    assert sorted(run("dataset-export", directory, "nquads").stdout.splitlines()) == expected
    after = fingerprint(directory)
    stale = run(*cmd, "--expect-version", initial, status=4, script=edits)
    assert not stale.stdout and "committed:" not in stale.stderr
    stale_normal = run(*cmd, "--expect-version", initial, status=4, script="BEGIN\nCOMMIT\n")
    assert not stale_normal.stdout and "dataset changed before the transaction began" in stale_normal.stderr
    assert "committed:" not in stale_normal.stderr and fingerprint(directory) == after and current(directory) == published
    stale_update = run(*update, "--expect-version", initial, status=4, script="CLEAR DEFAULT")
    assert not stale_update.stdout and fingerprint(directory) == after and current(directory) == published
    preview = json.loads(run(*update, "--expect-version", published, "--dry-run",
                             script="CLEAR DEFAULT").stdout)
    assert preview == {"status": "preview", "version": published, "staged_inserted": 0,
                       "staged_deleted": 1, "registered_graphs": [], "removed_graphs": []}
    assert fingerprint(directory) == after and current(directory) == published
    run(*update, "--expect-version", published, script="CLEAR DEFAULT")
    assert current(directory) != published
    assert run("dataset-export", directory, "nquads").stdout.splitlines() == expected[1:]
    print("Installed graph edits and SPARQL Update enforce local versions; preview leaves the catalog unchanged")


def graph_edit_commit_receipts(binary, work):
    source, archive, receiver = (work / name for name in ("receipt-source", "receipt-archive", "receipt-receiver"))

    def run(*args, data=None, status=0, limit=False):
        result = subprocess.run(
            [binary, *args], cwd=work, input=data, encoding="utf-8", capture_output=True, timeout=30,
            preexec_fn=cap_output_file if limit else None,
        )
        assert result.returncode == status, (args, result)
        if status:
            assert not result.stdout, result
        return result

    run("dataset-create", source)
    run("dataset-update", source, "-", data="INSERT DATA { <urn:old> <urn:p> <urn:o> }; CREATE GRAPH <urn:g>")
    backup = json.loads(run("dataset-backup", source, archive, "--with-archive-id").stdout)
    restored = json.loads(run("dataset-restore", archive, receiver, "--expect-archive-id",
                              backup["archive_id"], "--with-receipt").stdout)
    initial = restored["restored_version"]
    verified = json.loads(run("dataset-verify", receiver, "--expect-version", initial).stdout)
    assert verified["version"] == initial and initial != backup["source_version"]
    (work / "drop.nt").write_text("<urn:old> <urn:p> <urn:o> .\n", encoding="utf-8")
    (work / "add.nt").write_text("<urn:new> <urn:p> <urn:o> .\n", encoding="utf-8")
    edit = "BEGIN GRAPH EDITS\nDELETE DEFAULT drop.nt\nINSERT <urn:g> add.nt\nCOMMIT\n"
    cmd = ("dataset-transaction", receiver, "-")
    flags = ("--expect-version", initial, "--with-receipt")
    before = fingerprint(receiver)
    run(*cmd, "--with-receipt", data=edit, status=1)
    run(*cmd, *flags, "--with-receipt", data=edit, status=1)
    run(*cmd, *flags, data="BEGIN\nCOMMIT\n", status=1)
    run(*cmd, *flags, data=edit + "BEGIN GRAPH EDITS\n", status=1)
    run(*cmd, *flags, data=edit.replace("add.nt", "missing.nt"), status=1)
    run(*cmd, "--expect-version", backup["source_version"], "--with-receipt", data=edit, status=4)
    rollback = run(*cmd, *flags, data=edit.replace("COMMIT", "ROLLBACK"))
    assert not rollback.stdout and "rolled back" in rollback.stderr
    (work / "large.nt").write_text('<urn:large> <urn:p> "' + "x" * 4096 + '" .\n', encoding="utf-8")
    failed = run(*cmd, *flags, data=edit.replace("add.nt", "large.nt"), status=1, limit=True)
    assert "File too large" in failed.stderr and fingerprint(receiver) == before

    noop = run(*cmd, *flags, data="BEGIN GRAPH EDITS\nCOMMIT\n")
    assert json.loads(noop.stdout) == {
        "status": "committed", "previous_version": initial, "committed_version": initial,
        "inserted": 0, "deleted": 0,
    } and not noop.stderr and fingerprint(receiver) == before
    applied = run(*cmd, *flags, data=edit)
    result = json.loads(applied.stdout)
    published = result["committed_version"]
    assert result == {
        "status": "committed", "previous_version": initial, "committed_version": published,
        "inserted": 1, "deleted": 1,
    } and initial != published and not applied.stderr and len(applied.stdout.splitlines()) == 1
    assert json.loads(run("dataset-verify", receiver, "--expect-version", published).stdout)["version"] == published
    assert run("dataset-export", receiver, "nquads").stdout == "<urn:new> <urn:p> <urn:o> <urn:g> .\n"
    after = fingerprint(receiver)
    run(*cmd, *flags, data=edit, status=4)
    assert fingerprint(receiver) == after
    print("Installed guarded graph edits return the exact commit receipt, no success on failure or rollback")


def backup_net_edits(binary, work):
    # This drill uses known small ground fixtures, not a general RDF diff or a
    # change feed. Source and receiver are deliberately independent directories.
    fixture = work / "backup-net-edits"
    fixture.mkdir()
    source = fixture / "source"
    graph = "urn:net:graph"
    empty = "urn:net:empty"

    def run(*args, data=None, status=0):
        result = subprocess.run([binary, *args], cwd=fixture, input=data, encoding="utf-8",
                                capture_output=True, timeout=30)
        assert result.returncode == status, (args, result)
        if status != 0:
            assert not result.stdout, result
        return result.stdout

    def page(path):
        catalog = json.loads(run("dataset-list", path, "--json", "--limit", "10"))
        assert catalog["next_offset"] is None, "this drill is only for small fixtures"
        return catalog["version"], set(catalog["graphs"])

    def archive(name):
        version, _ = page(source)
        path = fixture / name
        receipt = json.loads(run("dataset-backup", source, path, "--expect-version", version, "--with-archive-id"))
        assert receipt["source_version"] == version
        return path, receipt["archive_id"], version

    def restore(backup, name):
        path, archive_id, source_version = backup
        verified = json.loads(run("dataset-backup-verify", path, "--expect-archive-id", archive_id))
        result = fixture / name
        receipt = json.loads(run("dataset-restore", path, result, "--expect-archive-id", archive_id, "--with-receipt"))
        assert receipt["archive_id"] == verified["archive_id"] == archive_id
        token = receipt["restored_version"]
        assert token != source_version and page(result)[0] == token
        checked = json.loads(run("dataset-verify", result, "--expect-version", token))
        assert checked["version"] == token and checked["graphs"] == receipt["graphs"]
        return result, token

    # Check only the fixture subset of the writer's one-triple-per-line output.
    # A literal containing "_:" is ground; a blank subject or object is not.
    iri = r"<[^\s<>]+>"
    literal = r'"(?:[^"\\\r\n]|\\.)*"(?:@[a-zA-Z0-9-]+|\^\^' + iri + r")?"
    ground = re.compile(iri + " " + iri + " (?:" + iri + "|" + literal + r") \.")

    def rows(path, name, version):
        out = run("dataset-export", path, "turtle", "--graph", name or "DEFAULT", "--expect-version", version)
        lines = out.removesuffix("\n").split("\n") if out else []
        if any(not ground.fullmatch(line) for line in lines):
            raise ValueError("only ground fixture triples are supported")
        assert len(lines) == len(set(lines)), lines
        return set(lines)

    def diff(left, right):
        before, before_names = page(left)
        after, after_names = page(right)
        if before_names != after_names:
            raise ValueError("graph names changed")
        changes = {}
        for name in sorted(before_names, key=lambda n: n or ""):
            a, b = rows(left, name, before), rows(right, name, after)
            if a != b:
                changes[name] = (a - b, b - a)
        return before, changes

    def require_refusal(left, right, reason):
        try:
            diff(left, right)
        except ValueError as error:
            assert str(error) == reason, error
        else:
            raise AssertionError(f"missing refusal: {reason}")

    keep_default = '<urn:keep-default> <urn:p> "_:literal remains ground" .'
    keep_named = '<urn:keep-named> <urn:p> "北京"@zh .'
    remove_default = '<urn:remove-default> <urn:p> <urn:o> .'
    remove_named = '<urn:remove-named> <urn:p> <urn:o> .'
    add_default = '<urn:add-default> <urn:p> <urn:o> .'
    add_named = '<urn:add-named> <urn:p> "line\\nbreak" .'
    run("dataset-create", source)
    run("dataset-update", source, "-", data=(
        f"CREATE GRAPH <{empty}>; INSERT DATA {{ {keep_default} {remove_default} "
        f"GRAPH <{graph}> {{ {keep_named} {remove_named} }} }}"))
    a = archive("older")
    run("dataset-update", source, "-", data=(
        f"DELETE DATA {{ {remove_default} GRAPH <{graph}> {{ {remove_named} }} }}; "
        f"INSERT DATA {{ {add_default} GRAPH <{graph}> {{ {add_named} }} }}"))
    run("dataset-checkpoint", source)
    b = archive("newer")
    run("dataset-update", source, "-", data="INSERT DATA { <urn:post-backup> <urn:p> <urn:o> }")
    untouched = {path: fingerprint(path) for path in (source, a[0], b[0])}
    run("dataset-backup-verify", b[0], "--expect-archive-id", a[1], status=4)
    left, left_token = restore(a, "receiver")
    right, right_token = restore(b, "reference")
    pinned, edits = diff(left, right)
    assert pinned == left_token and right_token != left_token
    assert edits == {None: ({remove_default}, {add_default}), graph: ({remove_named}, {add_named})}, edits

    script = ["BEGIN GRAPH EDITS"]
    for i, (name, (removed, inserted)) in enumerate(edits.items()):
        for verb, triples in (("DELETE", removed), ("INSERT", inserted)):
            if not triples:
                continue
            path = fixture / f"edit-{i}-{verb}.nt"
            path.write_text("\n".join(sorted(triples)) + "\n", encoding="utf-8")
            scope = "DEFAULT" if name is None else f"<{name}>"
            script.append(f"{verb} {scope} {path.name}")
    script.extend(("COMMIT", ""))
    batch = "\n".join(script)
    # Neither source catalog version nor a different catalog's version can
    # authorize the same bytes on the receiver.
    before = fingerprint(left)
    run("dataset-transaction", left, "-", "--expect-version", a[2], data=batch, status=4)
    run("dataset-transaction", left, "-", "--expect-version", right_token, data=batch, status=4)
    assert fingerprint(left) == before
    run("dataset-transaction", left, "-", "--expect-version", pinned, data=batch)
    new_token, names = page(left)
    assert new_token != left_token and names == {None, graph, empty}
    assert diff(left, right) == (new_token, {})
    assert set(run("dataset-export", left, "nquads").splitlines()) == {
        keep_default, add_default, keep_named[:-2] + f" <{graph}> .", add_named[:-2] + f" <{graph}> .",
    }
    after = fingerprint(left)
    run("dataset-transaction", left, "-", "--expect-version", pinned, data=batch, status=4)
    assert fingerprint(left) == after

    conflict, conflict_token = restore(a, "conflict")
    assert diff(conflict, right) == (conflict_token, edits)
    run("dataset-update", conflict, "-", data=f"INSERT DATA {{ GRAPH <{empty}> {{ <urn:other> <urn:p> <urn:o> }} }}")
    current, _ = page(conflict)
    conflict_before = fingerprint(conflict)
    run("dataset-transaction", conflict, "-", "--expect-version", conflict_token, data=batch, status=4)
    assert fingerprint(conflict) == conflict_before
    assert rows(conflict, empty, current) == {"<urn:other> <urn:p> <urn:o> ."}
    assert rows(conflict, None, current) == {keep_default, remove_default}
    assert rows(conflict, graph, current) == {keep_named, remove_named}

    different, _ = restore(b, "different-topology")
    run("dataset-update", different, "-", data="CREATE GRAPH <urn:net:new>")
    require_refusal(left, different, "graph names changed")
    blank, _ = restore(b, "blank-reference")
    run("dataset-update", blank, "-", data=f"INSERT DATA {{ GRAPH <{graph}> {{ <urn:has-blank> <urn:p> _:node }} }}")
    require_refusal(left, blank, "only ground fixture triples are supported")
    assert fingerprint(left) == after
    assert all(fingerprint(path) == saved for path, saved in untouched.items())
    print("Installed two-backup drill reapplies only net ground RDF edits to a version-guarded restored catalog")


def atomic_receiver_marker(binary, work):
    """A fixture-only application cursor, committed as ordinary RDF with its data."""
    scratch = work / "receiver-marker"
    scratch.mkdir()
    source, backup, target = (scratch / name for name in ("source", "archive", "target"))
    cursor, named, unrelated = "urn:rx:10-cursor", "urn:rx:20-data", "urn:rx:30-other"
    stream = "urn:rx:fixture-stream"
    # One ground triple stores the test stream's current sequence and batch ID.
    # Fixture IDs are labels, not cryptographic content commitments.
    predicate = "<urn:rx:applied>"
    marker_shape = re.compile(r"<" + stream + r"> " + predicate + r" <urn:rx:item:(\d+):([a-z0-9-]+)> \.\n")

    def marker(seq, batch_id):
        return f"<{stream}> {predicate} <urn:rx:item:{seq}:{batch_id}> ."

    def data(graph, value):
        return f'<urn:rx:{graph}> <urn:rx:value> "{value}" .'

    def run(*args, script=None, status=0, limit=False):
        r = subprocess.run([binary, *args], cwd=scratch, input=script, encoding="utf-8",
                           capture_output=True, timeout=30, preexec_fn=cap_output_file if limit else None)
        assert r.returncode == status, (args, r)
        if status:
            assert not r.stdout, r
        return r.stdout, r.stderr

    run("dataset-create", source)
    run("dataset-update", source, "-", script=(
        f"CREATE GRAPH <{unrelated}>; INSERT DATA {{ {data('default', 'zero')} "
        f"GRAPH <{named}> {{ {data('named', 'zero')} }} GRAPH <{cursor}> {{ {marker(0, 'base')} }} }}"))
    canonical = json.loads(run("dataset-backup", source, backup, "--with-archive-id")[0])
    archive_id = canonical["archive_id"]
    restored = json.loads(run("dataset-restore", backup, target, "--with-receipt",
                              "--expect-archive-id", archive_id)[0])
    original_version = restored["restored_version"]
    assert original_version != canonical["source_version"]
    unchanged = {path: fingerprint(path) for path in (source, backup)}

    @dataclass(frozen=True)
    class FixtureBatch:
        stream: str
        anchor: str
        seq: int
        parent_id: str
        batch_id: str
        old: str
        new: str

    first = FixtureBatch(stream, archive_id, 1, "base", "one", "zero", "first")
    second = FixtureBatch(stream, archive_id, 2, "one", "two", "first", "second")

    def version():
        return json.loads(run("dataset-list", target, "--json", "--limit", "1")[0])["version"]

    def graph_at(graph, pinned):
        return run("dataset-export", target, "turtle", "--graph", graph, "--expect-version", pinned)[0]

    def received(pinned):
        match = marker_shape.fullmatch(graph_at(cursor, pinned))
        assert match is not None, "the application graph must contain one well-formed marker"
        return int(match[1]), match[2]

    def prepare(batch):
        pinned = version()
        seq, batch_id = received(pinned)
        if batch.stream != stream or batch.anchor != archive_id:
            return "wrong source", None
        if batch.seq == seq and batch.batch_id == batch_id:
            return "already applied", None
        if batch.seq != seq + 1 or batch.parent_id != batch_id:
            return "wrong sequence or predecessor", None
        edits = (
            ("DELETE", "DEFAULT", data("default", batch.old)),
            ("INSERT", "DEFAULT", data("default", batch.new)),
            ("DELETE", f"<{cursor}>", marker(seq, batch_id)),
            ("INSERT", f"<{cursor}>", marker(batch.seq, batch.batch_id)),
            ("DELETE", f"<{named}>", data("named", batch.old)),
            ("INSERT", f"<{named}>", data("named", batch.new)),
        )
        script = ["BEGIN GRAPH EDITS"]
        for i, (verb, scope, row) in enumerate(edits):
            path = scratch / f"staged-{i}.nt"
            path.write_text(row + "\n", encoding="utf-8")
            script.append(f"{verb} {scope} {path.name}")
        return "ready", (pinned, "\n".join((*script, "COMMIT", "")))

    def argv(pinned):
        return ("dataset-transaction", target, "-", "--expect-version", pinned, "--with-receipt")

    def assert_state(expected_seq, tag, value):
        pinned = version()
        assert received(pinned) == (expected_seq, tag)
        assert graph_at("DEFAULT", pinned) == data("default", value) + "\n"
        assert graph_at(named, pinned) == data("named", value) + "\n"
        return pinned

    initial = fingerprint(target)
    for invalid, reason in (
        (second, "wrong sequence or predecessor"),
        (replace(first, anchor="wrong-archive"), "wrong source"),
        (replace(first, stream="urn:rx:wrong-stream"), "wrong source"),
        (replace(first, parent_id="wrong-parent"), "wrong sequence or predecessor"),
    ):
        assert prepare(invalid) == (reason, None)
        assert fingerprint(target) == initial
    state, (pinned, script) = prepare(first)
    assert state == "ready" and pinned == original_version
    (scratch / "staged-5.nt").write_text(data("named", "x" * 4096) + "\n", encoding="utf-8")
    _, error = run(*argv(pinned), script=script, status=1, limit=True)
    assert "File too large" in error and fingerprint(target) == initial
    assert assert_state(0, "base", "zero") == original_version

    # The consumer can disappear after commit. Close the read end before
    # starting the child, but leave its data directory and disk untouched.
    state, (pinned, script) = prepare(first)
    assert state == "ready"
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    with os.fdopen(write_fd, "wb") as closed_pipeline:
        lost = subprocess.run(
            [binary, *argv(pinned)], cwd=scratch, input=script, encoding="utf-8",
            stdout=closed_pipeline, stderr=subprocess.PIPE, timeout=30,
        )
    assert lost.returncode == -signal.SIGPIPE or (
        lost.returncode == 1 and "output write failed" in lost.stderr), lost
    after_first = assert_state(1, "one", "first")
    assert after_first != pinned
    already = fingerprint(target)
    assert prepare(first) == ("already applied", None)
    assert prepare(replace(first, batch_id="wrong-id")) == ("wrong sequence or predecessor", None)
    assert fingerprint(target) == already

    state, (pinned, script) = prepare(second)
    assert state == "ready" and pinned == after_first
    run("dataset-update", target, "-", script=f"INSERT DATA {{ GRAPH <{unrelated}> {{ <urn:other> <urn:p> <urn:o> }} }}")
    changed = fingerprint(target)
    run(*argv(pinned), script=script, status=4)
    assert fingerprint(target) == changed
    assert assert_state(1, "one", "first") != pinned

    state, (pinned, script) = prepare(second)
    assert state == "ready"
    result = json.loads(run(*argv(pinned), script=script)[0])
    committed = assert_state(2, "two", "second")
    assert result == {"status": "committed", "previous_version": pinned, "committed_version": committed,
                      "inserted": 3, "deleted": 3}, result
    run("dataset-checkpoint", target)
    checkpointed = assert_state(2, "two", "second")
    assert checkpointed != committed
    assert graph_at(unrelated, checkpointed) == "<urn:other> <urn:p> <urn:o> .\n"
    assert prepare(second) == ("already applied", None)
    assert prepare(first) == ("wrong sequence or predecessor", None)
    assert json.loads(run("dataset-verify", target, "--expect-version", checkpointed)[0])["graphs"] == 4
    assert all(fingerprint(path) == original for path, original in unchanged.items())
    print("Installed offline drill commits an application marker with cross-graph data and detects a lost receipt")


def exercise(binary, work):
    prepared_vacuum_cli(binary, work / "prepared-vacuum")
    guarded_graph_edits(binary, work)
    graph_edit_commit_receipts(binary, work)
    backup_net_edits(binary, work)
    atomic_receiver_marker(binary, work)
    source, backup, restored = (work / p for p in ("managed", "backup", "restored"))

    def cli(*args, data=None, failure=None, limit=False):
        completed = subprocess.run(
            [binary, *args], input=data, capture_output=True,
            text=True, encoding="utf-8", timeout=30, env={**os.environ, "LC_ALL": "C"},
            preexec_fn=cap_output_file if limit else None,
        )
        if failure is None:
            assert completed.returncode == 0, (args, completed.stderr)
        else:
            assert completed.returncode == 1, (args, completed.returncode, completed.stderr)
            assert failure in completed.stderr, completed.stderr
            assert not completed.stdout, completed.stdout
        return completed.stdout

    def graph_names(directory):
        return cli("dataset-list", directory).splitlines()

    def read_contents(directory):
        # The fixture has one blank node reused across two graphs. Blank
        # labels may differ on reopen, but exactly one identity must remain.
        rows = cli("dataset-export", directory, "nquads").splitlines()
        blank_rows = [row.split(" ", 1) for row in rows if row.startswith("_:")]
        assert len(blank_rows) == 2 and len({label for label, _ in blank_rows}) == 1, blank_rows
        return sorted([row for row in rows if not row.startswith("_:")] +
                      ["_:shared " + tail for _, tail in blank_rows])

    text = "0123456789abcdef" * 256
    expected = sorted([
        '<urn:device> <urn:status> "ready" .',
        f'<urn:device> <urn:payload> "{text}" .',
        '<urn:device> <urn:placed> <urn:room> <urn:fixture> .',
        '_:shared <urn:label> "北京"@zh .',
        '_:shared <urn:located> <urn:room> <urn:fixture> .',
    ])
    names = ["DEFAULT", "<urn:empty>", "<urn:fixture>"]
    cli("dataset-create", source)
    cli("dataset-update", source, "-", data="""
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
            <urn:device> <urn:status> "initial" .
            GRAPH <urn:fixture> { <urn:device> <urn:placed> <urn:room> }
        }""")
    cli("dataset-update", source, "-", data=f"""
        DELETE DATA {{ <urn:device> <urn:status> "initial" }};
        INSERT DATA {{
            <urn:device> <urn:status> "ready" ; <urn:payload> "{text}" .
            _:shared <urn:label> "北京"@zh .
            GRAPH <urn:fixture> {{ _:shared <urn:located> <urn:room> }}
        }}""")
    info = cli("dataset-info", source).splitlines()[1:]
    assert any(int(row.rsplit("\t", 1)[1]) > 0 for row in info), info
    assert read_contents(source) == expected and graph_names(source) == names

    source_before = fingerprint(source)
    siblings = set(work.iterdir())
    cli("dataset-backup", source, backup, limit=True, failure="File too large")
    assert set(work.iterdir()) == siblings and fingerprint(source) == source_before
    cli("dataset-backup", source, backup)
    backup_before = fingerprint(backup)
    assert cli("dataset-backup-verify", backup) == "verified\t3 graphs\n"
    siblings = set(work.iterdir())
    cli("dataset-restore", backup, restored, "--with-receipt", limit=True, failure="File too large")
    assert set(work.iterdir()) == siblings and fingerprint(backup) == backup_before

    corrupt = work / "corrupt"
    shutil.copytree(backup, corrupt)
    damaged = max(corrupt.glob("graph-*.tb"), key=lambda path: path.stat().st_size)
    with damaged.open("r+b") as stream:
        stream.truncate(damaged.stat().st_size - 17)
    corrupt_before = fingerprint(corrupt)
    siblings = set(work.iterdir())
    cli("dataset-backup-verify", corrupt, failure="triplebit:")
    cli("dataset-restore", corrupt, restored, failure="triplebit:")
    assert set(work.iterdir()) == siblings and fingerprint(corrupt) == corrupt_before

    cli("dataset-update", source, "-", data="DROP GRAPH <urn:empty>; CLEAR DEFAULT")
    cli("dataset-checkpoint", source)
    assert graph_names(source) != names and "ready" not in cli("dataset-export", source, "nquads")
    cli("dataset-restore", backup, restored)
    assert cli("dataset-verify", restored) == "verified\t3 graphs\n"
    assert graph_names(restored) == names and read_contents(restored) == expected
    assert cli("dataset-query", restored, "-", data="""
        ASK {
            ?node <urn:label> "北京"@zh .
            GRAPH <urn:fixture> { ?node <urn:located> <urn:room> }
        }""") == "true\n"
    assert fingerprint(backup) == backup_before
    print("Installed CLI: managed backup and restore preserve all quads and graph names; "
          "truncation and the OS file write limit publish no destination; fresh reopen verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        exercise(args.binary.resolve(), Path(directory))
