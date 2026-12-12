"""Exercise the source-only verifier as a subprocess, including stale inputs."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

VERIFY = Path(__file__).resolve().parents[1] / "experiments" / "offline_batch" / "verify.py"
FIRST_BODY = (
    b'{"archive":"archive-01","format":"triplebit-offline-ground-v1",'
    b'"graphs":[{"delete":[["urn:ex:s","urn:ex:p",{"iri":"urn:ex:old"}]],'
    b'"graph":null,"insert":[["urn:ex:s","urn:ex:p",{"text":"\\u5317\\u4eac"}]]}],'
    b'"previous":null,"sequence":1,"stream":"stream-A"}'
)
FIRST_SHA = hashlib.sha256(FIRST_BODY).hexdigest()


def seal(body):
    clean = {key: body[key] for key in body if key != "sha256"}
    value = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {**clean, "sha256": hashlib.sha256(value.encode("ascii")).hexdigest()}


def run(folder, raw, seq="1", prior="genesis", *, archive="archive-01", stream="stream-A", digest=None):
    argv = [sys.executable, "-I", str(VERIFY), "--expect-stream", stream, "--expect-archive", archive,
            "--expect-sequence", seq, "--expect-previous", prior]
    if digest:
        argv += ["--expect-digest", digest]
    if isinstance(raw, dict):
        raw = json.dumps(raw, ensure_ascii=False).encode()
    return subprocess.run(argv, cwd=folder, input=raw, capture_output=True, timeout=15, check=False)


def expect(result, status, marker=None):
    assert result.returncode == status, result
    if status:
        assert not result.stdout and (not marker or marker in result.stderr), result
        return None
    assert not result.stderr and len(result.stdout.splitlines()) == 1, result
    return json.loads(result.stdout)


def check(folder):
    base = json.loads(FIRST_BODY)
    original = {**base, "sha256": FIRST_SHA}
    receipt = expect(run(folder, original, digest=FIRST_SHA), 0)
    assert receipt == {"status": "verified", "sha256": FIRST_SHA, "sequence": 1, "graphs": 1, "edits": 2}
    spaced = json.dumps(original, ensure_ascii=True, indent=2, sort_keys=False).encode()
    reordered = dict(sorted(original.items(), reverse=True))
    assert expect(run(folder, spaced), 0) == expect(run(folder, reordered), 0) == receipt

    follow = deepcopy(base)
    follow["sequence"], follow["previous"] = 2, FIRST_SHA
    follow["graphs"][0]["graph"] = "urn:ex:named"
    follow["graphs"][0]["insert"][0][2] = {"text": "東京"}
    later = seal(follow)
    assert expect(run(folder, later, "2", FIRST_SHA), 0)["sha256"] == later["sha256"]
    expect(run(folder, later), 1, b"unexpected sequence or predecessor")
    expect(run(folder, later, "2", "f" * 64), 1, b"unexpected sequence or predecessor")
    expect(run(folder, later, "2", FIRST_SHA, archive="archive-02"), 1, b"unexpected stream or archive")
    expect(run(folder, later, "2", FIRST_SHA, stream="stream-B"), 1, b"unexpected stream or archive")
    expect(run(folder, later, "2", FIRST_SHA, digest="f" * 64), 1, b"unexpected trusted digest")

    # Unchanged claimed digest must fail even after valid syntax mutations.
    cases = {"stream": "stream-B", "archive": "archive-02", "sequence": 3, "previous": "f" * 64}
    for key, replacement in cases.items():
        expect(run(folder, {**later, key: replacement}, "2", FIRST_SHA), 1, b"batch SHA-256 mismatch")
    graph_changed = deepcopy(later)
    graph_changed["graphs"][0]["graph"] = None
    expect(run(folder, graph_changed, "2", FIRST_SHA), 1, b"batch SHA-256 mismatch")
    altered = deepcopy(later)
    altered["graphs"][0]["insert"][0][2]["text"] = "大阪"
    expect(run(folder, altered, "2", FIRST_SHA), 1, b"batch SHA-256 mismatch")
    expect(run(folder, seal(altered), "2", FIRST_SHA, digest=later["sha256"]), 1, b"unexpected trusted digest")
    expect(run(folder, {**later, "format": "unsupported"}, "2", FIRST_SHA), 1, b"unsupported batch format")

    for raw, marker in [
        (b"", b"batch size"),
        (b" " * (64 * 1024 + 1), b"batch size"),
        (b"[" * 1200 + b"0" + b"]" * 1200, b"offline batch:"),
        (b"{}", b"unexpected or missing"),
        (b"\xff", b"invalid UTF-8 JSON"),
        (b'{"n":12345678901234567890}', b"invalid integer"),
        (b'{"n":NaN}', b"only bounded"),
        (b'{"n":1.5}', b"only bounded"),
        (b'{"stream":"A","stream":"B"}', b"duplicate JSON key"),
        (b'{"graphs":[{"graph":null,"graph":"urn:ex:g"}]}', b"duplicate JSON key"),
    ]:
        expect(run(folder, raw), 1, marker)
    expect(run(folder, seal({**base, "sequence": True})), 1, b"invalid sequence")
    expect(run(folder, seal({**base, "previous": "0" * 64})), 1, b"invalid predecessor")
    expect(run(folder, {**original, "sha256": "ABC"}), 1, b"invalid SHA-256")
    expect(run(folder, {**original, "include": "/some/file"}), 1, b"unexpected or missing")
    expect(run(folder, {**original, "graphs": []}), 1, b"invalid graph count")
    expect(run(folder, {**original, "graphs": base["graphs"] * 17}), 1, b"invalid graph count")
    expect(run(folder, {**original, "graphs": base["graphs"] * 2}), 1, b"duplicate graph block")
    bad = deepcopy(base)
    bad["graphs"][0]["insert"] *= 512
    expect(run(folder, seal(bad)), 1, b"invalid edit count")
    bad = deepcopy(base)
    bad["graphs"][0]["insert"] = bad["graphs"][0]["delete"]
    expect(run(folder, seal(bad)), 1, b"duplicate or overlapping edit")
    for value in ({"iri": "_:blank"}, {"iri": "file:/some/file"}, {"text": "\u0000"}, {"text": "中" * 200},
                  {"text": "a", "lang": "en"}, {"text": "a", "datatype": "urn:ex:t"}):
        bad = deepcopy(base)
        bad["graphs"][0]["insert"][0][2] = value
        expect(run(folder, seal(bad)), 1, b"invalid ground object")
    raw = json.dumps(original).encode().replace(b"\\u5317\\u4eac", b"\\ud800")
    expect(run(folder, raw), 1, b"invalid ground object")
    assert not list(folder.iterdir()), "the source-only verifier must not write anything"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="triplebit-offline-batch-") as work:
        check(Path(work))
    print("Offline ground batch verifier checks deterministic digests, strict bounds and chain preconditions")
