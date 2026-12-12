"""Build a real two-archive net batch, then verify and receive it independently."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

EXPERIMENT = Path(__file__).resolve().parents[1] / "experiments" / "offline_batch"
GRAPH, EMPTY, CURSOR = "urn:fixture:products", "urn:fixture:empty", "urn:fixture:position"


def fingerprint(path):
    return {f.name: sha256(f.read_bytes()).hexdigest() for f in path.iterdir()}


def exercise(cli, work):
    source, target = work / "source", work / "receiver"

    def run(argv, data=None, status=0, error=None, quiet=True):
        r = subprocess.run(argv, cwd=work, input=data, encoding="utf-8", capture_output=True, timeout=45)
        assert r.returncode == status, r
        if status:
            assert not r.stdout and (error is None or error in r.stderr), r
        elif quiet:
            assert not r.stderr, r
        return r.stdout

    def db(*argv, **kw):
        return run([cli, *argv], quiet=False, **kw)

    def experiment(name, *argv, **kw):
        return run([sys.executable, "-I", EXPERIMENT / f"{name}.py", *argv], **kw)

    def backup(name):
        path = work / name
        receipt = json.loads(db("dataset-backup", source, path, "--with-archive-id"))
        return path, receipt["archive_id"]

    db("dataset-create", source)
    db("dataset-update", source, "-", data=(
        f"CREATE GRAPH <{EMPTY}>; INSERT DATA {{ <urn:fixture:a> <urn:fixture:p> <urn:fixture:old> "
        f". GRAPH <{GRAPH}> {{ <urn:fixture:keep> <urn:fixture:p> \"原样保留\" }} }}"))
    before = backup("before")
    text = '北京 "引号" \\ 😀'
    db("dataset-update", source, "-", data=(
        "DELETE DATA { <urn:fixture:a> <urn:fixture:p> <urn:fixture:old> }; "
        "INSERT DATA { <urn:fixture:a> <urn:fixture:p> " + json.dumps(text, ensure_ascii=False) +
        f" . GRAPH <{GRAPH}> {{ <urn:fixture:s> <urn:fixture:p> <urn:fixture:o> }} }}"))
    db("dataset-checkpoint", source)
    after = backup("after")
    same = backup("same-rdf")
    unchanged = {path: fingerprint(path) for path in (source, before[0], after[0], same[0])}

    def build(right, left=before, **kw):
        return experiment("build", "--triplebit", cli, "--before", left[0], "--before-id", left[1],
                          "--after", right[0], "--after-id", right[1], "--stream", "fixture-build", **kw)

    blob = build(after)
    assert build(after) == blob
    body = json.loads(blob)
    assert body["archive"] == before[1] and body["sequence"] == 1 and body["previous"] is None
    assert [g["graph"] for g in body["graphs"]] == [None, GRAPH]
    digest = body["sha256"]
    checked = json.loads(experiment("verify", "--expect-stream", "fixture-build", "--expect-archive", before[1],
                                    "--expect-sequence", "1", "--expect-previous", "genesis",
                                    "--expect-digest", digest, data=blob))
    assert checked == {"status": "verified", "sha256": digest, "sequence": 1, "graphs": 2, "edits": 3}
    restored = json.loads(db("dataset-restore", before[0], target, "--expect-archive-id", before[1], "--with-receipt"))
    assert restored["archive_id"] == before[1]
    db("dataset-update", target, "-", data=(
        f"INSERT DATA {{ GRAPH <{CURSOR}> {{ <urn:tb-offline:receiver> "
        f'<urn:tb-offline:position> "fixture-build:{before[1]}:0:genesis" }} }}'))
    pinned = json.loads(db("dataset-list", target, "--json", "--limit", "1"))["version"]
    receipt = json.loads(experiment("receive", "--triplebit", cli, "--target", target, "--cursor-graph", CURSOR,
                                    "--expect-version", pinned, "--expect-stream", "fixture-build",
                                    "--expect-archive", before[1], "--expect-digest", digest, data=blob))
    assert receipt["status"] == "applied" and receipt["sha256"] == digest
    ref = work / "reference"
    db("dataset-restore", after[0], ref, "--expect-archive-id", after[1])
    for name in ("DEFAULT", GRAPH, EMPTY):
        assert set(db("dataset-export", target, "turtle", "--graph", name).splitlines()) == set(
            db("dataset-export", ref, "turtle", "--graph", name).splitlines())
    assert db("dataset-list", target).splitlines() == ["DEFAULT", f"<{EMPTY}>", f"<{CURSOR}>", f"<{GRAPH}>"]
    assert all(fingerprint(path) == saved for path, saved in unchanged.items())

    build((after[0], "wrong-id"), status=4, error="did not match")
    build(same, left=after, status=1, error="no ground edits")
    build((before[0], after[1]), status=1, error="different archives")
    db("dataset-update", source, "-", data="CREATE GRAPH <urn:fixture:changed-topology>")
    build(backup("topology"), status=1, error="graph names changed")
    db("dataset-update", source, "-", data="DROP GRAPH <urn:fixture:changed-topology>")
    db("dataset-update", source, "-", data=f"INSERT DATA {{ GRAPH <{GRAPH}> {{ _:blank <urn:fixture:p> <urn:fixture:s> }} }}")
    build(backup("blank"), status=1, error="unsupported RDF term")
    db("dataset-update", source, "-", data=f"CLEAR GRAPH <{GRAPH}>")
    db("dataset-update", source, "-", data='INSERT DATA { <urn:fixture:lang> <urn:fixture:p> "text"@en }')
    build(backup("lang"), status=1, error="unsupported RDF term")
    db("dataset-update", source, "-", data="DELETE WHERE { <urn:fixture:lang> <urn:fixture:p> ?o }")
    # Enough edits to exceed the envelope but below the snapshot row cap.
    db("dataset-update", source, "-", data="INSERT DATA { " + " ".join(
        f'<urn:a:{n}> <urn:a:p> <urn:a:o> .' for n in range(513)) + " }")
    heavy = backup("heavy")
    build(heavy, status=1, error="invalid edit count")
    with (heavy[0] / "extra-large").open("wb") as extra:
        extra.truncate(16 * 1024 * 1024 + 1)
    build(heavy, status=1, error="archive exceeds experimental size limit")
    print("Offline archive builder produces a deterministic first batch that the real receiver can apply")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="triplebit-offline-build-") as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp))
