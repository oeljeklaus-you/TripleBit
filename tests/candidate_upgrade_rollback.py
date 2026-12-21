"""Rehearse an operator upgrade and pre-cutover rollback with two real CLIs."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def run(binary, *args, data=None, status=0):
    result = subprocess.run([binary, *args], input=data, capture_output=True, text=True, timeout=30)
    assert result.returncode == status, (args, result.returncode, result.stderr)
    if status:
        assert not result.stdout, result.stdout
    return result.stdout


def quads(binary, path):
    return sorted(run(binary, "dataset-export", path, "nquads").splitlines())


def version(binary, path):
    return json.loads(run(binary, "dataset-list", path, "--json"))["version"]


def snapshot_tree(path):
    return {item.name: item.read_bytes() for item in path.iterdir() if item.is_file()}


def rehearse(released, candidate, root, *, check_expanded_quota=False):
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
    body = 'INSERT DATA { <urn:new-only> <urn:p> "candidate write" }'
    prior = snapshot_tree(new)
    preview = json.loads(run(candidate, "dataset-update", new, "-", "--expect-version", restored,
                             "--dry-run", data=body))
    assert preview["staged_inserted"] == 1 and snapshot_tree(new) == prior
    run(candidate, "dataset-update", new, "-", "--expect-version", restored, data=body)
    output = root / "review.json"
    assert run(candidate, "dataset-query", new, "-", "--expect-version", version(candidate, new),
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
        assert snapshot_tree(expanded) == expanded_before and quads(candidate, expanded) == candidate_before
    print("Previous release restores a receipt-free candidate archive and resumes writes independently")
    print("Released backup to candidate restore and old-binary rollback preserve exact RDF and isolate new writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--released", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--check-v0130-expanded-quota", action="store_true",
                        help="require the previous CLI to reject the expanded live catalog")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as dest:
        rehearse(args.released.resolve(), args.candidate.resolve(), Path(dest),
                 check_expanded_quota=args.check_v0130_expanded_quota)
