"""Real ENOSPC recovery on a disposable Linux tmpfs, never a workspace disk."""
import argparse
import errno
import json
import os
from pathlib import Path
import subprocess
import tempfile

CAPACITY = 8 * 1024 * 1024


def check_volume(volume):
    fstype = subprocess.check_output(["findmnt", "-n", "-o", "FSTYPE", "--mountpoint", volume],
                                     text=True, timeout=10).strip()
    stats = os.statvfs(volume)
    if (fstype != "tmpfs" or stats.f_blocks * stats.f_frsize != CAPACITY
            or volume.stat().st_dev == volume.parent.stat().st_dev or any(volume.iterdir())):
        raise ValueError("expected a fresh, dedicated 8 MiB tmpfs")


def fill(volume, filler):
    payload = b"x" * (64 * 1024)
    allocated = 0
    with filler.open("xb", buffering=0) as out:
        while allocated < CAPACITY:
            try:
                size = out.write(payload[:min(len(payload), CAPACITY - allocated)])
            except OSError as error:
                if error.errno != errno.ENOSPC:
                    raise
                break
            if not size:
                raise OSError("filler write made no progress")
            allocated += size
        # Independently prove that the kernel now refuses more data.
        try:
            out.write(b"x")
        except OSError as error:
            if error.errno != errno.ENOSPC:
                raise
        else:
            raise AssertionError("isolated filesystem did not return ENOSPC")
    assert os.statvfs(volume).f_bavail == 0


def exercise(binary, volume, external):
    check_volume(volume)
    assert external.stat().st_dev != volume.stat().st_dev
    managed, snapshot = volume / "managed", volume / "graph.tb"
    backup, restored = external / "backup", volume / "restored"
    incomplete_backup, filler = volume / "incomplete-backup", volume / "filler"
    original_default = b'<urn:default> <urn:source> "old" .'
    original_named = b'<urn:entity> <urn:source> "old" <urn:one> .'
    standalone_base = b"<urn:base> <urn:p> <urn:old> .\n"
    standalone_pending = b"<urn:pending> <urn:p> <urn:old> .\n"
    standalone_update = b"<urn:new> <urn:p> <urn:committed> .\n"
    managed_edit = b"""INSERT DATA {
        <urn:default> <urn:source> "new" .
        GRAPH <urn:one> { <urn:entity> <urn:source> "new" }
    }"""

    def cli(*args, data=None, enospc=False):
        result = subprocess.run([binary, *args], input=data, capture_output=True,
                                timeout=30, env={**os.environ, "LC_ALL": "C"})
        if enospc:
            assert result.returncode == 1, (args, result.stdout, result.stderr)
            assert b"No space left on device" in result.stderr, (args, result.stderr)
            assert not result.stdout, (args, result.stdout)
        else:
            assert result.returncode == 0, (args, result.stdout, result.stderr)
        return result

    def managed_rows(directory):
        return set(cli("dataset-export", directory, "nquads").stdout.splitlines())

    def snapshot_rows():
        sparql = b"SELECT ?s ?p ?o WHERE { ?s ?p ?o }"
        return set(cli("query", snapshot, "-", "--memory-mib", "1", data=sparql).stdout.splitlines())

    cli("dataset-create", managed)
    cli("dataset-update", managed, "-", data=b"CREATE GRAPH <urn:one>; CREATE GRAPH <urn:empty>")
    cli("dataset-update", managed, "-", data=b"""INSERT DATA {
        <urn:default> <urn:source> "old" .
        GRAPH <urn:one> { <urn:entity> <urn:source> "old" }
    }""")
    original_catalog = (managed / "HEAD").read_bytes()
    catalog_names = cli("dataset-list", managed).stdout
    expected_managed = {original_default, original_named}
    assert expected_managed == managed_rows(managed)
    assert sum(int(row.rsplit(b"\t", 1)[1])
               for row in cli("dataset-info", managed).stdout.splitlines()[1:]) == 2
    cli("dataset-backup", managed, backup)
    assert cli("dataset-backup-verify", backup).stdout == b"verified\t3 graphs\n"

    cli("build", "-", snapshot, data=standalone_base)
    cli("insert", snapshot, "-", data=standalone_pending)
    frozen_snapshot = snapshot.read_bytes()
    expected_snapshot = {b"<urn:base>\t<urn:p>\t<urn:old>", b"<urn:pending>\t<urn:p>\t<urn:old>"}
    assert expected_snapshot == snapshot_rows()

    fill(volume, filler)
    try:
        cli("dataset-update", managed, "-", data=managed_edit, enospc=True)
        result = cli("dataset-checkpoint", managed, "--memory-mib", "1", "--progress", enospc=True)
        assert b'"phase":"complete"' not in result.stderr
        cli("dataset-backup", managed, incomplete_backup, enospc=True)
        cli("dataset-restore", backup, restored, enospc=True)
        assert not incomplete_backup.exists() and not restored.exists()
        assert (managed / "HEAD").read_bytes() == original_catalog
        assert cli("dataset-list", managed).stdout == catalog_names
        assert managed_rows(managed) == expected_managed

        cli("insert", snapshot, "-", "--memory-mib", "1", data=standalone_update, enospc=True)
        cli("checkpoint", snapshot, "--memory-mib", "1", "--timing", enospc=True)
        assert snapshot.read_bytes() == frozen_snapshot and snapshot_rows() == expected_snapshot
        assert os.statvfs(volume).f_bavail == 0
    finally:
        filler.unlink()

    # Retry the same operations with space available, and reopen both stores.
    cli("dataset-backup", managed, incomplete_backup)
    assert cli("dataset-backup-verify", incomplete_backup).stdout == b"verified\t3 graphs\n"
    cli("dataset-restore", backup, restored)
    assert cli("dataset-verify", restored).stdout == b"verified\t3 graphs\n"
    assert cli("dataset-list", restored).stdout == catalog_names
    assert managed_rows(restored) == expected_managed
    cli("dataset-update", managed, "-", data=managed_edit)
    cli("dataset-checkpoint", managed, "--memory-mib", "1")
    assert cli("dataset-verify", managed).stdout == b"verified\t3 graphs\n"
    assert cli("dataset-list", managed).stdout == catalog_names
    assert managed_rows(managed) == expected_managed | {
        b'<urn:default> <urn:source> "new" .', b'<urn:entity> <urn:source> "new" <urn:one> .'}
    cli("insert", snapshot, "-", "--memory-mib", "1", data=standalone_update)
    assert json.loads(cli("checkpoint", snapshot, "--memory-mib", "1", "--timing").stdout)["wrote_snapshot"]
    assert cli("verify", snapshot).stdout == b"verified\t3 triples\n"
    assert snapshot_rows() == expected_snapshot | {b"<urn:new>\t<urn:p>\t<urn:committed>"}
    print("Kernel ENOSPC verified: atomic updates, checkpoint, backup/restore and exact reopen after freeing space")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("isolated_tmpfs", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        exercise(args.binary.resolve(), args.isolated_tmpfs.resolve(), Path(directory))
