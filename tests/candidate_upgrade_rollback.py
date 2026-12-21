"""Rehearse an operator upgrade and pre-cutover rollback with two real CLIs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from backup_read_takeover import post, receipt, service


def run(binary, *args, data=None, status=0, report=False):
    result = subprocess.run([binary, *args], input=data, capture_output=True, text=True, timeout=30)
    assert result.returncode == status, (args, result.returncode, result.stderr)
    if status and not report:
        assert not result.stdout, result.stdout
    return result.stdout


def quads(binary, path):
    return sorted(run(binary, "dataset-export", path, "nquads").splitlines())


def version(binary, path):
    return json.loads(run(binary, "dataset-list", path, "--json"))["version"]


def snapshot_tree(path):
    return {item.name: item.read_bytes() for item in path.iterdir() if item.is_file()}


def compare_graph(binary, archive, restored, archive_id, pin, graph, *flags, status=0):
    return run(binary, "dataset-backup-compare-graph", archive, restored,
               "--expect-archive-id", archive_id, "--expect-version", pin,
               "--graph", graph, "--graph-memory-mib", "1", *flags,
               status=status, report=status == 1)


def released_python_boundary(old_python, candidate, archive, archive_id, root):
    restored = root / "released-python-restore"
    run(candidate, "dataset-restore", archive, restored, "--expect-archive-id", archive_id)
    python_root = Path(__file__).resolve().parents[1] / "python"
    script = r"""
from importlib.metadata import version
from pathlib import Path
import sys
from triplebit_http import Client, __file__

assert version("triplebit-http") == "0.13.0"
assert Path(__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
client = Client(sys.argv[1])
rows = client.query('SELECT ?o { GRAPH <urn:rehearsal:named> { <urn:wal> <urn:p> ?o } }')
assert rows.columns == ("o",) and rows.rows == (('"from WAL"',),), rows
assert client.query('ASK { <urn:old-later> <urn:p> "only on old" }') is False
client.update('INSERT DATA { <urn:released-client> <urn:p> "after restore" }')
assert client.query('ASK { <urn:released-client> <urn:p> "after restore" }') is True
"""
    with service(candidate, restored, python_root, writable=True) as (_, port):
        subprocess.run([old_python, "-I", "-c", script, f"http://127.0.0.1:{port}"],
                       cwd=root, check=True, timeout=30)
    before = quads(candidate, restored)
    assert len(before) == 4 and sum("urn:released-client" in row for row in before) == 1
    assert json.loads(run(candidate, "dataset-write-receipts", restored))["used"] == 0
    run(candidate, "dataset-checkpoint", restored)
    assert quads(candidate, restored) == before and "verified" in run(candidate, "dataset-verify", restored)
    print("Installed v0.13.0 Python client reads recovered WAL data and writes through the candidate service")


def released_java_boundary(old_jar, dependencies, candidate, archive, archive_id, root):
    restored = root / "released-java-restore"
    run(candidate, "dataset-restore", archive, restored, "--expect-archive-id", archive_id)
    python_root = Path(__file__).resolve().parents[1] / "python"
    # Compile against the released jar only; do not use a method added in
    # the working tree or accidentally load this checkout's SDK classes.
    source = root / "ReleasedJavaClient.java"
    source.write_text(r"""
import java.net.URI;
import org.triplebit.sdk.TripleBitClient;

class ReleasedJavaClient {
    static void check(boolean value) {
        if (!value) throw new AssertionError("released Java read/write mismatch");
    }

    public static void main(String[] args) throws Exception {
        var client = new TripleBitClient(URI.create(args[0]));
        check(client.ask("ASK { GRAPH <urn:rehearsal:named> { <urn:wal> <urn:p> \"from WAL\" } }"));
        check(!client.ask("ASK { <urn:old-later> <urn:p> \"only on old\" }"));
        client.update("INSERT DATA { <urn:released-java> <urn:p> \"after restore\" }");
        check(client.ask("ASK { <urn:released-java> <urn:p> \"after restore\" }"));
    }
}
""", encoding="utf-8")
    jars = [old_jar] + [
        (dependencies / f"jackson-{module}-2.17.2.jar").resolve(strict=True)
        for module in ("annotations", "core", "databind")
    ]
    classpath = os.pathsep.join(map(str, jars))
    with service(candidate, restored, python_root, writable=True) as (_, port):
        subprocess.run(["java", "--class-path", classpath, source, f"http://127.0.0.1:{port}"],
                       cwd=root, check=True, timeout=45)
    observed = quads(candidate, restored)
    assert len(observed) == 4 and sum("urn:released-java" in row for row in observed) == 1
    assert json.loads(run(candidate, "dataset-write-receipts", restored))["used"] == 0
    run(candidate, "dataset-checkpoint", restored)
    assert quads(candidate, restored) == observed and "verified" in run(candidate, "dataset-verify", restored)
    print("Published v0.13.0 Java SDK reads recovered WAL data and writes through the candidate service")


def recorded_archive_boundary(released, candidate, root):
    source, archive, rejected, restored = (root / name for name in (
        "recorded-source", "recorded-archive", "old-recorded-restore", "recorded-restored"))
    python_root = Path(__file__).resolve().parents[1] / "python"
    options = ("--dataset-coordinate-writes", "--dataset-write-receipts")
    request_id = "01" * 16
    change = 'INSERT DATA { _:source <urn:recorded:p> "captured" }'
    run(candidate, "dataset-create", source)
    with service(candidate, source, python_root, writable=True, options=options) as (_, port):
        assert not post(port, change, update=True, status=204, write_id=request_id)
        captured = receipt(port, request_id)
    expected = quads(candidate, source)
    assert len(expected) == 1 and captured["inserted"] == 1
    archive_id = json.loads(run(candidate, "dataset-backup", source, archive,
                                "--with-archive-id"))["archive_id"]
    original = snapshot_tree(archive)
    for args in (("dataset-backup-verify", archive), ("dataset-restore", archive, rejected)):
        result = subprocess.run([released, *args], capture_output=True, text=True, timeout=30)
        assert result.returncode == 1 and not result.stdout, (args, result.returncode, result.stdout)
        assert "invalid dataset head" in result.stderr, (args, result.stderr)
        assert not rejected.exists() and snapshot_tree(archive) == original
    run(candidate, "dataset-restore", archive, restored, "--expect-archive-id", archive_id)
    assert quads(candidate, restored) == expected
    restored_head = (restored / "HEAD").read_bytes()
    with service(candidate, restored, python_root, writable=True, options=options) as (_, port):
        assert receipt(port, request_id) == captured
        assert not post(port, change, update=True, status=204, write_id=request_id)
        assert receipt(port, request_id) == captured
    assert (restored / "HEAD").read_bytes() == restored_head and quads(candidate, restored) == expected
    assert snapshot_tree(archive) == original
    print("v0.13.0 rejects receipt-bearing backups without publishing; the candidate restores and deduplicates")


def rehearse(released, candidate, root, *, check_expanded_quota=False, released_python=None, released_java=None, java_dependencies=None):
    old, backup, new, rollback = (root / name for name in ("old", "backup", "candidate", "rollback"))
    urn = "<urn:rehearsal:named>"
    run(released, "dataset-create", old)
    run(released, "dataset-update", old, "-", data=f"""CREATE GRAPH <urn:rehearsal:empty>;
        INSERT DATA {{ <urn:stable> <urn:p> "base" .
          GRAPH {urn} {{ <urn:stable> <urn:p> "named" }} }}""")
    run(released, "dataset-checkpoint", old)
    run(released, "dataset-update", old, "-", data=f"""INSERT DATA {{
        GRAPH {urn} {{ <urn:wal> <urn:p> "from WAL" }} }}""")
    before = quads(released, old)
    assert len(before) == 3
    reviewed = version(released, old)
    assert quads(candidate, old) == before and version(candidate, old) == reviewed
    assert json.loads(run(candidate, "dataset-info", old, "--expect-version", reviewed,
                          "--graph-memory-mib", "1"))["graphs"] == [
        {"graph": None, "triples": 1, "wal_segments": 0},
        {"graph": "urn:rehearsal:empty", "triples": 0, "wal_segments": 0},
        {"graph": "urn:rehearsal:named", "triples": 2, "wal_segments": 1}]
    run(released, "dataset-backup", old, backup)
    stored = snapshot_tree(backup)
    validated = json.loads(run(candidate, "dataset-backup-verify", backup, "--require-receipt-headroom", "1"))
    archive_id = validated["archive_id"]
    assert validated["required_receipt_headroom"] == 1
    assert run(candidate, "dataset-backup-query", backup, "-", "--graph", urn, "--expect-archive-id",
               archive_id, data='ASK { <urn:wal> <urn:p> "from WAL" }') == "true\n"
    # Keep the original release database running independently from the backup.
    run(released, "dataset-update", old, "-", data='INSERT DATA { <urn:old-later> <urn:p> "only on old" }')
    old_before = quads(released, old)
    assert len(old_before) == 4 and version(released, old) != reviewed
    run(candidate, "dataset-query", old, "-", "--expect-version", reviewed, data="ASK {}", status=4)

    receipt = json.loads(run(candidate, "dataset-restore", backup, new, "--expect-archive-id",
                             archive_id, "--require-receipt-headroom", "1", "--with-receipt"))
    restored = receipt["restored_version"]
    assert receipt["archive_id"] == archive_id and restored != reviewed
    assert version(candidate, new) == restored and quads(candidate, new) == before
    assert "urn:rehearsal:empty" in json.loads(run(candidate, "dataset-list", new, "--json"))["graphs"]
    counts = ("dataset-backup-compare-counts", backup, new, "--expect-archive-id", archive_id,
              "--expect-version", restored, "--graph-memory-mib", "1")
    assert json.loads(run(candidate, *counts)) == {
        "status": "match", "check": "graph_triple_counts", "archive_id": archive_id,
        "dataset_version": restored, "differences": []}
    for graph, name in (("DEFAULT", None), ("<urn:rehearsal:empty>", "urn:rehearsal:empty"),
                        (urn, "urn:rehearsal:named")):
        assert json.loads(compare_graph(candidate, backup, new, archive_id, restored, graph)) == {
            "status": "match", "check": "ground_rdf_triples", "archive_id": archive_id,
            "dataset_version": restored, "scope": "single_graph", "graph": name,
            "archive_only": 0, "dataset_only": 0}

    # Negative control in a separate restore: same graph names and counts,
    # but one term differs. An old copy of this branch's pin must also fail.
    drift = root / "drift"
    run(candidate, "dataset-restore", backup, drift, "--expect-archive-id", archive_id)
    drift_before = version(candidate, drift)
    run(candidate, "dataset-update", drift, "-", "--expect-version", drift_before,
        data=f'''DELETE DATA {{ GRAPH {urn} {{ <urn:wal> <urn:p> "from WAL" }} }};
                  INSERT DATA {{ GRAPH {urn} {{ <urn:wal> <urn:p> "changed" }} }}''')
    drift_after = version(candidate, drift)
    assert not compare_graph(candidate, backup, drift, archive_id, drift_before, urn, status=4)
    assert json.loads(run(candidate, "dataset-backup-compare-counts", backup, drift,
                          "--expect-archive-id", archive_id, "--expect-version", drift_after))["status"] == "match"
    difference = json.loads(compare_graph(candidate, backup, drift, archive_id, drift_after,
                                          urn, "--sample-limit", "1", status=1))
    assert difference["dataset_version"] == drift_after and difference["archive_id"] == archive_id
    assert difference["status"] == "mismatch" and difference["archive_only"] == difference["dataset_only"] == 1
    assert difference["samples"] == {
        "archive_only": {"truncated": False, "triples": [["<urn:wal>", "<urn:p>", '"from WAL"']]},
        "dataset_only": {"truncated": False, "triples": [["<urn:wal>", "<urn:p>", '"changed"']]}}
    assert version(candidate, new) == restored and snapshot_tree(backup) == stored
    print("Released archive recovery gate rejects same-count RDF drift and stale pins")

    body = 'INSERT DATA { <urn:new-only> <urn:p> "candidate write" }'
    prior = snapshot_tree(new)
    preview = json.loads(run(candidate, "dataset-update", new, "-", "--expect-version", restored,
                             "--dry-run", data=body))
    assert preview["staged_inserted"] == 1 and snapshot_tree(new) == prior
    run(candidate, "dataset-update", new, "-", "--expect-version", restored, data=body)
    assert not compare_graph(candidate, backup, new, archive_id, restored, "DEFAULT", status=4)
    current = version(candidate, new)
    assert current != restored
    first_write = json.loads(compare_graph(candidate, backup, new, archive_id, current, "DEFAULT", status=1))
    assert first_write["status"] == "mismatch" and first_write["archive_only"] == 0
    assert first_write["dataset_only"] == 1 and "samples" not in first_write
    assert json.loads(compare_graph(candidate, backup, new, archive_id, current, urn))["status"] == "match"
    output = root / "review.json"
    assert run(candidate, "dataset-query", new, "-", "--expect-version", current,
               "--format", "json", "--output", output, data="ASK { <urn:new-only> ?p ?o }") == ""
    assert json.loads(output.read_text())["boolean"] is True

    # Pre-cutover rollback means starting from the old archive, not opening
    # the post-write candidate directory with an older binary.
    run(released, "dataset-restore", backup, rollback)
    assert quads(released, rollback) == before and quads(released, old) == old_before
    assert snapshot_tree(backup) == stored
    assert any("urn:new-only" in row for row in quads(candidate, new))
    # Also rehearse the narrow, receipt-free archive interchange direction.
    # The released binary never opens the live candidate directory.
    assert json.loads(run(candidate, "dataset-write-receipts", new))["used"] == 0
    candidate_backup = root / "candidate-backup"
    old_restore_of_candidate = root / "old-restore-of-candidate"
    candidate_version = version(candidate, new)
    candidate_before = quads(candidate, new)
    capture = json.loads(run(candidate, "dataset-backup", new, candidate_backup,
                             "--expect-version", candidate_version, "--with-archive-id"))
    assert capture["source_version"] == candidate_version
    checked = json.loads(run(released, "dataset-backup-verify", candidate_backup,
                             "--expect-archive-id", capture["archive_id"]))
    assert checked["archive_id"] == capture["archive_id"]
    run(released, "dataset-restore", candidate_backup, old_restore_of_candidate,
        "--expect-archive-id", capture["archive_id"])
    assert quads(released, old_restore_of_candidate) == candidate_before
    assert json.loads(run(released, "dataset-list", old_restore_of_candidate, "--json"))["graphs"] == [
        None, "urn:rehearsal:empty", "urn:rehearsal:named"]
    assert snapshot_tree(backup) == stored and quads(released, old) == old_before
    archived_candidate = snapshot_tree(candidate_backup)
    run(released, "dataset-update", old_restore_of_candidate, "-",
        data='INSERT DATA { <urn:legacy-resumed> <urn:p> "only restored" }')
    assert run(released, "dataset-query", old_restore_of_candidate, "-",
               data="ASK { <urn:legacy-resumed> ?p ?o }") == "true\n"
    assert quads(candidate, new) == candidate_before and snapshot_tree(candidate_backup) == archived_candidate
    if check_expanded_quota:
        expanded = root / "expanded-receipt-quota"
        expanded_receipt = json.loads(run(candidate, "dataset-restore", candidate_backup, expanded,
            "--expect-archive-id", capture["archive_id"], "--restore-receipt-limit", "4096",
            "--require-receipt-headroom", "4096", "--with-receipt", "--with-receipt-usage"))
        assert expanded_receipt["receipt_usage_after_restore"] == {"used": 0, "limit": 4096, "remaining": 4096}
        expanded_before = snapshot_tree(expanded)
        failure = subprocess.run([released, "dataset-info", expanded], capture_output=True, text=True, timeout=30)
        assert failure.returncode == 1 and not failure.stdout, (failure.returncode, failure.stdout, failure.stderr)
        assert "invalid dataset head" in failure.stderr
        print("v0.13.0 refuses a candidate restore configured for 4,096 receipt slots")
        recorded_archive_boundary(released, candidate, root)
        assert snapshot_tree(expanded) == expanded_before and quads(candidate, expanded) == candidate_before
    if released_python is not None:
        released_python_boundary(released_python, candidate, backup, archive_id, root)
        assert snapshot_tree(backup) == stored and quads(released, old) == old_before
    if released_java is not None:
        released_java_boundary(released_java, java_dependencies, candidate, backup, archive_id, root)
        assert snapshot_tree(backup) == stored and quads(released, old) == old_before
    print("Previous release restores a receipt-free candidate archive and resumes writes independently")
    print("Released backup to candidate restore and old-binary rollback preserve exact RDF and isolate new writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--released", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--released-java", type=Path, help="the verified v0.13.0 Java SDK jar")
    parser.add_argument("--released-java-deps", type=Path, help="directory with the v0.13.0 SDK runtime dependencies")
    parser.add_argument("--released-python", type=Path, help="isolated Python with the v0.13.0 wheel installed")
    parser.add_argument("--check-v0130-expanded-quota", action="store_true",
                        help="check expanded live catalogs and receipt-bearing archive boundaries with v0.13.0")
    args = parser.parse_args()
    if bool(args.released_java) != bool(args.released_java_deps):
        parser.error("--released-java and --released-java-deps are required together")
    with tempfile.TemporaryDirectory() as dest:
        rehearse(args.released.resolve(), args.candidate.resolve(), Path(dest),
                 check_expanded_quota=args.check_v0130_expanded_quota,
                 released_python=args.released_python.absolute() if args.released_python else None,
                 released_java=args.released_java.resolve(strict=True) if args.released_java else None,
                 java_dependencies=args.released_java_deps.resolve(strict=True) if args.released_java_deps else None)
