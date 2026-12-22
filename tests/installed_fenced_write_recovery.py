"""Cross-check exact-catalog receipt protection through the installed bounded and ordinary workers."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.append(str(Path(__file__).resolve().parent))
from installed_http_crash_receipts import service
from triplebit_http import Client, ServiceError, __file__ as wheel_module


def rehearse(binary, launcher, root, bounded):
    assert Path(wheel_module).is_relative_to(sys.prefix), wheel_module
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher
    live, archive, restored = (root / n for n in ("live", "archive", "restored"))
    token = secrets.token_urlsafe(32)
    auth = root / "auth.json"
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump({"version": 1, "tokens": [{"role": "write",
                   "sha256": hashlib.sha256(token.encode()).hexdigest()}]}, out)

    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], timeout=30, input=data)

    def rdf(path):
        return sorted(cli("dataset-export", path, "nquads").splitlines())

    def proof_size(path):
        return (path / "HEAD").read_bytes(), rdf(path)

    cli("dataset-create", live)
    foundation = "\n".join(f"<urn:base:{i}> <urn:p> <urn:o> ." for i in range(4096))
    cli("dataset-update", live, "-", data=f"INSERT DATA {{ {foundation} }}".encode())
    cli("dataset-checkpoint", live, "--memory-mib", "64")

    # The DATA form is eligible for the bounded strategy when enabled.
    # An explicit WHERE form must take the ordinary route even then.
    updates = (
        ("1"*32, "INSERT DATA { <urn:retained:data> <urn:p> <urn:o> }"),
        ("2"*32, "INSERT { <urn:retained:where> <urn:p> <urn:o> } WHERE {}"),
        ("3"*32, "INSERT DATA { <urn:omitted:data> <urn:p> <urn:o> }"),
        ("4"*32, "INSERT { <urn:omitted:where> <urn:p> <urn:o> } WHERE {}"),
    )
    known = {}

    def submit(client, batch):
        for rid, text in batch:
            version = client.write_receipt_usage().version
            client.update_recorded_at(text, request_id=rid, expected_version=version)
            record = client.write_receipt(rid)
            assert record.previous_version == version and (record.inserted, record.deleted) == (1, 0)
            known[rid] = version, record

    def verify_replay(client, batch):
        for rid, text in batch:
            version, record = known[rid]
            assert client.write_receipt(rid) == record
            client.update_recorded_at(text, request_id=rid, expected_version=version)
            assert client.write_receipt(rid) == record

    with service(launcher, binary, live, auth, bounded) as (_, port):
        submit(Client(f"http://127.0.0.1:{port}", token=token), updates[:2])

    cutoff = rdf(live)
    assert len(cutoff) == 4098
    cli("dataset-backup", live, archive)

    with service(launcher, binary, live, auth, bounded) as (child, port):
        submit(Client(f"http://127.0.0.1:{port}", token=token), updates[2:])
        os.killpg(child.pid, signal.SIGKILL)
        assert child.wait(timeout=10) == -signal.SIGKILL

    live_success = proof_size(live)
    assert len(live_success[1]) == 4100
    with service(launcher, binary, live, auth, bounded) as (_, port):
        verify_replay(Client(f"http://127.0.0.1:{port}", token=token), updates)
    assert proof_size(live) == live_success

    cli("dataset-restore", archive, restored)
    restored_cutoff = proof_size(restored)
    assert restored_cutoff[1] == cutoff
    with service(launcher, binary, restored, auth, bounded) as (_, port):
        client = Client(f"http://127.0.0.1:{port}", token=token)
        verify_replay(client, updates[:2])
        for rid, text in updates[2:]:
            assert client.write_receipt(rid) is None
            try:
                client.update_recorded_at(text, request_id=rid, expected_version=known[rid][0])
            except ServiceError as err:
                assert (err.status, err.code, err.write_outcome) == (409, "stale_write_catalog", "not_committed")
            else:
                raise AssertionError("an old request modified the recovered data")
            assert client.write_receipt(rid) is None
        assert client.write_receipt_usage().used == 2
    assert proof_size(restored) == restored_cutoff
    print(f"bounded={bounded}: four exact restart receipts; both retained replay and both omitted rejects, no HEAD or RDF change")


if __name__ == "__main__":
    binary, launcher = (Path(path).absolute() for path in sys.argv[1:3])
    for bounded in (False, True):
        with TemporaryDirectory(prefix="triplebit-fence-recovery-") as root:
            rehearse(binary, launcher, Path(root), bounded)
