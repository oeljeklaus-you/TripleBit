"""Exercise the source-only receiver against a real disposable restored catalog."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "experiments" / "offline_batch" / "receive.py"
CURSOR = "urn:fixture:apply-position"
NAMED = "urn:fixture:named"
POSITION = "<urn:tb-offline:receiver> <urn:tb-offline:position>"


def seal(body):
    clean = {k: v for k, v in body.items() if k != "sha256"}
    canon = json.dumps(clean, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {**clean, "sha256": hashlib.sha256(canon).hexdigest()}


def fingerprint(path):
    return {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in path.iterdir()}


def exercise(native, work):
    source, backup, target = (work / k for k in ("source", "archive", "target"))

    def cli(*args, data=None):
        return subprocess.run([native, *args], check=True, input=data, encoding="utf-8",
                              capture_output=True, timeout=30).stdout

    def version():
        return json.loads(cli("dataset-list", target, "--json", "--limit", "1"))["version"]

    def marker():
        return cli("dataset-export", target, "turtle", "--graph", CURSOR, "--expect-version", version())

    def call(body, local_version, *, status=0, digest=None, lost=False):
        argv = [sys.executable, "-I", str(SCRIPT), "--triplebit", str(native), "--target", str(target),
                "--cursor-graph", CURSOR, "--expect-version", local_version, "--expect-stream", "fixture-stream",
                "--expect-archive", archive, "--expect-digest", digest or body["sha256"]]
        options = dict(cwd=work, input=json.dumps(body, ensure_ascii=False), encoding="utf-8",
                       stderr=subprocess.PIPE, timeout=35)
        if lost:
            read_fd, write_fd = os.pipe()
            os.close(read_fd)
            with os.fdopen(write_fd, "wb") as pipe_without_reader:
                run = subprocess.run(argv, stdout=pipe_without_reader, **options)
            assert run.returncode != 0, run
            return
        run = subprocess.run(argv, stdout=subprocess.PIPE, **options)
        assert run.returncode == status, run
        if status != 0:
            assert not run.stdout, run
            return
        assert not run.stderr, run
        return json.loads(run.stdout)

    cli("dataset-create", source)
    cli("dataset-update", source, "-", data=(
        f"CREATE GRAPH <{NAMED}>; INSERT DATA {{ <urn:fixture:old> <urn:fixture:p> <urn:fixture:o> }}"))
    backed = json.loads(cli("dataset-backup", source, backup, "--with-archive-id"))
    archive = backed["archive_id"]
    assert json.loads(cli("dataset-backup-verify", backup, "--expect-archive-id", archive))["archive_id"] == archive
    cli("dataset-restore", backup, target, "--expect-archive-id", archive)
    read_only = {path: fingerprint(path) for path in (source, backup)}
    genesis = f'{POSITION} "fixture-stream:{archive}:0:genesis" .\n'
    cli("dataset-update", target, "-", data=f"CREATE GRAPH <{CURSOR}>; INSERT DATA {{ GRAPH <{CURSOR}> {{ {genesis} }} }}")
    one_text = '北京 "引号" \\ 😀'
    batch1 = seal({"format": "triplebit-offline-ground-v1", "archive": archive,
                   "stream": "fixture-stream", "sequence": 1, "previous": None,
                   "graphs": [
                       {"graph": None, "delete": [["urn:fixture:old", "urn:fixture:p", {"iri": "urn:fixture:o"}]],
                        "insert": [["urn:fixture:new", "urn:fixture:p", {"text": one_text}]]},
                       {"graph": NAMED, "delete": [], "insert": [["urn:fixture:s", "urn:fixture:p", {"iri": "urn:fixture:o"}]]},
                   ]})
    batch2 = seal({"format": "triplebit-offline-ground-v1", "archive": archive,
                   "stream": "fixture-stream", "sequence": 2, "previous": batch1["sha256"],
                   "graphs": [{"graph": NAMED, "delete": [["urn:fixture:s", "urn:fixture:p", {"iri": "urn:fixture:o"}]],
                               "insert": [["urn:fixture:s", "urn:fixture:p", {"text": "second"}]]}]})
    baseline = version()
    stable = fingerprint(target)
    call(batch2, baseline, status=1)
    call(batch1, baseline, status=1, digest="0" * 64)
    call(seal({**batch1, "archive": "other-archive"}), baseline, status=1)
    bad = deepcopy(batch1)
    bad["graphs"][1]["graph"] = "urn:fixture:missing"
    call(seal(bad), baseline, status=1)
    bad["graphs"][1]["graph"] = CURSOR
    call(seal(bad), baseline, status=1)
    assert fingerprint(target) == stable and marker() == genesis

    call(batch1, baseline, lost=True)
    applied = version()
    assert applied != baseline and marker() == f'{POSITION} "fixture-stream:{archive}:1:{batch1["sha256"]}" .\n'
    assert cli("dataset-export", target, "turtle", "--graph", "DEFAULT", "--expect-version", applied) == (
        '<urn:fixture:new> <urn:fixture:p> ' + json.dumps(one_text, ensure_ascii=False) + " .\n")
    assert cli("dataset-export", target, "turtle", "--graph", NAMED, "--expect-version", applied) == (
        "<urn:fixture:s> <urn:fixture:p> <urn:fixture:o> .\n")
    before_retry = fingerprint(target)
    call(batch1, baseline, status=4)
    assert call(batch1, applied) == {
        "status": "already_applied", "sequence": 1, "sha256": batch1["sha256"], "observed_version": applied,
    }
    fork = deepcopy(batch1)
    fork["graphs"][0]["insert"][0][2] = {"text": "different ground data"}
    call(seal(fork), applied, status=1)
    call(seal({**batch2, "previous": "0" * 64}), applied, status=1)
    assert fingerprint(target) == before_retry

    report = call(batch2, applied)
    assert report["status"] == "applied" and report["sequence"] == 2 and report["sha256"] == batch2["sha256"]
    second = version()
    assert report["commit"]["previous_version"] == applied and report["commit"]["committed_version"] == second
    assert report["commit"]["inserted"] == 2 and report["commit"]["deleted"] == 2
    cli("dataset-checkpoint", target)
    checkpointed = version()
    assert checkpointed != second and call(batch2, checkpointed)["status"] == "already_applied"
    call(batch1, checkpointed, status=1)
    assert cli("dataset-export", target, "turtle", "--graph", NAMED, "--expect-version", checkpointed) == (
        '<urn:fixture:s> <urn:fixture:p> "second" .\n')
    assert all(fingerprint(path) == prior for path, prior in read_only.items())

    cli("dataset-update", target, "-", data=f"INSERT DATA {{ GRAPH <{CURSOR}> {{ <urn:fixture:x> <urn:fixture:p> <urn:fixture:o> }} }}")
    damaged = fingerprint(target)
    call(batch2, version(), status=1)
    assert fingerprint(target) == damaged
    print("Offline batch receiver applies a checked next batch atomically and recovers a lost receipt without replay")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="triplebit-offline-receive-") as work:
        exercise(Path(sys.argv[1]).resolve(), Path(work))
