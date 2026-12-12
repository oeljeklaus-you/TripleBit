"""Rehearse managed dataset backup, interrupted writes and restore via the installed CLI."""
import argparse
import fcntl
import json
import hashlib
import os
from pathlib import Path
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
        return json.loads(run("dataset-verify", path, "--with-version").stdout)["version"]

    run("dataset-create", directory)
    run("dataset-update", directory, "-", script="CREATE GRAPH <urn:g>")
    initial = current(directory)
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
    normal = run(*cmd, "--expect-version", initial, status=1, script="BEGIN\nCOMMIT\n")
    assert "--expect-version requires BEGIN GRAPH EDITS" in normal.stderr
    run("dataset-update", directory, "-", "--expect-version", initial, status=1, script="CLEAR ALL")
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
    assert fingerprint(directory) == after and current(directory) == published
    print("Installed graph edits enforce the expected local catalog version without partial publication")


def exercise(binary, work):
    prepared_vacuum_cli(binary, work / "prepared-vacuum")
    guarded_graph_edits(binary, work)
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
