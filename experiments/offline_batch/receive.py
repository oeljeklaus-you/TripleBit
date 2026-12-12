"""Apply one independently checked ground batch to a disposable offline catalog."""
import argparse
import hmac
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
import time

# This source-only sibling import also works when Python runs in isolated mode.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import DIGEST, InvalidBatch, LABEL, MAX_BYTES, MAX_SEQUENCE, decode_batch, iri, matches, require

POSITION = "<urn:tb-offline:receiver> <urn:tb-offline:position>"
POSITION_LINE = re.compile(re.escape(POSITION) + r' "([A-Za-z0-9_-]+):([A-Za-z0-9_-]+):(\d{1,10}):([0-9a-z]+)" \.\n')
MAX_REPLY = 32 * 1024


class StaleCatalog(InvalidBatch):
    pass


def native(cli, args, *, cwd=None, script="", write=False):
    # Do not let a malformed or wrong marker produce an unbounded CLI reply.
    # Commands are argv lists and only trusted temp filenames enter the script.
    deadline = time.monotonic() + 30
    message = ("commit not confirmed; inspect the current marker before retrying"
               if write else "could not read the pinned local catalog")
    with tempfile.TemporaryFile() as source:
        source.write(script.encode("utf-8"))
        source.seek(0)
        with subprocess.Popen([cli, *args], cwd=cwd, stdin=source, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            completed = False
            try:
                out = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, deadline - time.monotonic())):
                        chunk = os.read(proc.stdout.fileno(), 4096)
                        if not chunk:
                            break
                        out.extend(chunk)
                        require(len(out) <= MAX_REPLY and time.monotonic() < deadline, message)
                    else:
                        raise InvalidBatch(message)
                try:
                    status = proc.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired as error:
                    raise InvalidBatch(message) from error
                completed = True
                if status == 4:
                    raise StaleCatalog("local catalog version is stale")
                require(status == 0, message)
                return out.decode("utf-8")
            finally:
                if not completed:
                    proc.kill()


def json_reply(data):
    try:
        value = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise InvalidBatch("invalid local CLI response; inspect the current marker before retrying") from error
    require(type(value) is dict, "invalid local CLI response; inspect the current marker before retrying")
    return value


def triple(row):
    subject, predicate, obj = row
    lexical = "<" + obj["iri"] + ">" if "iri" in obj else json.dumps(obj["text"], ensure_ascii=False)
    return f"<{subject}> <{predicate}> {lexical} .\n"


def read_position(cli, target, pinned, cursor_graph, stream, archive, graphs):
    flag = ["--expect-version", pinned]
    catalog = json_reply(native(cli, ["dataset-list", target, "--json", "--limit", "100", *flag]))
    require(catalog.get("version") == pinned and catalog.get("next_offset", 0) is None and
            type(catalog.get("graphs")) is list, "expected a single pinned catalog of at most 100 graphs")
    names = catalog["graphs"]
    require(cursor_graph in names and all(name in names for name in graphs),
            "marker and data graphs must already be registered")

    marker = native(cli, ["dataset-export", target, "turtle", "--graph", cursor_graph, *flag])
    position = POSITION_LINE.fullmatch(marker)
    require(position is not None, "invalid or missing application marker")
    found_stream, found_archive, number, previous = position.groups()
    sequence = int(number)
    require(number == str(sequence) and sequence <= MAX_SEQUENCE and
            (previous == "genesis" if sequence == 0 else matches(DIGEST, previous)),
            "invalid application marker")
    require(found_stream == stream and found_archive == archive, "unexpected marker stream or archive")
    return marker, sequence, previous


def receive(raw, args):
    body, digest, _ = decode_batch(raw)
    require(body["stream"] == args.expect_stream and body["archive"] == args.expect_archive,
            "unexpected stream or archive")
    require(hmac.compare_digest(digest, args.expect_digest), "unexpected trusted digest")
    require(all(block["graph"] != args.cursor_graph for block in body["graphs"]),
            "batch must not edit the receiving marker graph")

    cli, target = str(Path(args.triplebit).resolve(strict=True)), str(Path(args.target).resolve(strict=True))
    pinned = args.expect_version
    stream, archive = args.expect_stream, args.expect_archive
    marker, sequence, previous = read_position(cli, target, pinned, args.cursor_graph, stream, archive,
                                               (block["graph"] for block in body["graphs"]))
    flag = ["--expect-version", pinned]
    if body["sequence"] == sequence and hmac.compare_digest(digest, previous):
        return {"status": "already_applied", "sequence": sequence, "sha256": digest, "observed_version": pinned}
    require(body["sequence"] == sequence + 1 and body["previous"] == (previous if sequence else None),
            "unexpected sequence or predecessor")

    with tempfile.TemporaryDirectory(prefix="triplebit-receive-") as work:
        script = ["BEGIN GRAPH EDITS"]

        def stage(verb, scope, content):
            name = f"edit-{len(script)}.nt"
            (Path(work) / name).write_text(content, encoding="utf-8")
            script.append(f"{verb} {scope} {name}")

        for block in body["graphs"]:
            scope = "DEFAULT" if block["graph"] is None else f'<{block["graph"]}>'
            for verb, key in (("DELETE", "delete"), ("INSERT", "insert")):
                if block[key]:
                    stage(verb, scope, "".join(triple(row) for row in block[key]))
        cursor = f"<{args.cursor_graph}>"
        stage("DELETE", cursor, marker)
        stage("INSERT", cursor, f'{POSITION} "{stream}:{archive}:{body["sequence"]}:{digest}" .\n')
        receipt = json_reply(native(
            cli, ["dataset-transaction", target, "-", *flag, "--with-receipt"],
            cwd=work, script="\n".join((*script, "COMMIT", "")), write=True,
        ))
        require(receipt.get("status") == "committed" and receipt.get("previous_version") == pinned and
                matches(LABEL, receipt.get("committed_version")) and receipt["committed_version"] != pinned,
                "commit receipt not confirmed; inspect the current marker before retrying")
        return {"status": "applied", "sequence": body["sequence"], "sha256": digest, "commit": receipt}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for option in ("triplebit", "target", "cursor-graph", "expect-version", "expect-stream",
                   "expect-archive", "expect-digest"):
        parser.add_argument("--" + option, required=True)
    args = parser.parse_args()
    if (not iri(args.cursor_graph) or not all(matches(LABEL, s) for s in
            (args.expect_version, args.expect_stream, args.expect_archive)) or
            not matches(DIGEST, args.expect_digest)):
        parser.error("invalid trusted receiver inputs")
    try:
        print(json.dumps(receive(sys.stdin.buffer.read(MAX_BYTES + 1), args), sort_keys=True))
    except StaleCatalog as error:
        print(f"offline receiver: {error}", file=sys.stderr)
        return 4
    except (InvalidBatch, OSError, UnicodeError) as error:
        print(f"offline receiver: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
