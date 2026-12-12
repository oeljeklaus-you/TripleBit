"""Capture effective ground edits in a disposable source's local RDF journal."""
import argparse
import base64
import binascii
import hashlib
import hmac
import json
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import read_snapshot, structured
from receive import StaleCatalog, json_reply, native, triple
from verify import DIGEST, InvalidBatch, LABEL, MAX_BYTES, MAX_GRAPHS, canonical, decode_batch, iri, matches, require

# Bound the whole journal below native()'s response cap even after RDF/base64
# overhead. This exercise never silently expires an entry or wraps its sequence.
MAX_EVENTS, MAX_EVENT_BYTES = 8, 2048
JOURNAL_MAX_NAME = 220


def pinned_graphs(cli, target, pin):
    page = json_reply(native(cli, ["dataset-list", target, "--json", "--limit", str(MAX_GRAPHS), *pin]))
    names = page.get("graphs")
    require(page.get("version") == pin[1] and page.get("next_offset", 0) is None and
            type(names) is list and all(n is None or iri(n) for n in names), "unsupported pinned graph directory")
    require(None in names and len(set(names)) == len(names), "invalid graph directory")
    return set(names)


def journal(cli, target, pin, args):
    graph = args.journal_graph
    output = native(cli, ["dataset-export", target, "turtle", "--graph", graph, *pin])
    pattern = re.compile(r"<" + re.escape(graph) + r':commit:([1-9][0-9]{0,2})> <' + re.escape(graph) +
                         r':entry> "([A-Za-z0-9+/]+={0,2})" \.')
    require(not output or output.endswith("\n"), "incomplete journal export")
    entries = {}
    for line in output.split("\n")[:-1]:
        match = pattern.fullmatch(line)
        require(match is not None, "invalid journal row")
        number, encoded = match.groups()
        try:
            wire = base64.b64decode(encoded, validate=True)
        except binascii.Error as error:
            raise InvalidBatch("invalid journal encoding") from error
        require(len(wire) <= MAX_EVENT_BYTES and base64.b64encode(wire).decode("ascii") == encoded,
                "invalid journal event encoding")
        body, digest, _ = decode_batch(wire)
        number = int(number)
        entry = {**body, "sha256": digest}
        require(number <= MAX_EVENTS and number not in entries and body["sequence"] == number and
                canonical(entry) == wire and
                body["stream"] == args.expect_stream and body["archive"] == args.expect_archive and
                all(block["graph"] != graph for block in body["graphs"]), "unexpected journal event")
        entries[number] = entry
    previous = None
    records = []
    for number in range(1, len(entries) + 1):
        entry = entries.get(number)
        require(entry is not None and entry["previous"] == previous, "journal chain has a gap or wrong digest")
        records.append(entry)
        previous = entry["sha256"]
    return records


def row_keys(rows):
    return {(s, p, kind, value) for s, p, obj in rows for kind, value in obj.items()}


def capture(raw, args):
    # Validate the caller's requested batch before inspecting the source.
    proposed = decode_batch(raw)[0] if raw is not None else None
    if proposed is not None:
        require(proposed["stream"] == args.expect_stream and proposed["archive"] == args.expect_archive and
                all(block["graph"] != args.journal_graph for block in proposed["graphs"]),
                "unexpected stream, anchor or journal graph in requested edits")
    cli = str(Path(args.triplebit).resolve(strict=True))
    target = str(Path(args.source).resolve(strict=True))
    pinned = args.expect_version
    pin = ["--expect-version", pinned]
    names = pinned_graphs(cli, target, pin)
    require(args.journal_graph in names, "journal graph must already be registered")
    records = journal(cli, target, pin, args)
    if proposed is None:
        if args.capacity:
            return {"status": "capacity", "observed_version": pinned, "max_events": MAX_EVENTS,
                    "recorded_events": len(records), "remaining_events": MAX_EVENTS - len(records)}
        if args.after_sequence is not None:
            # Validate the entire pinned chain first. An observed hash is not
            # a substitute for the caller's independent continuation position.
            start = args.after_sequence
            require(start <= len(records) and hmac.compare_digest(records[start - 1]["sha256"], args.after_digest),
                    "trusted continuation position is not in the pinned source journal")
            records = records[start:]
        return {"status": "read", "observed_version": pinned, "records": records}

    previous = records[-1]["sha256"] if records else None
    sequence = len(records) + 1
    require(proposed["sequence"] == sequence and proposed["previous"] == previous,
            "unexpected sequence or predecessor; read the current journal before retrying")
    touched = {block["graph"] for block in proposed["graphs"]}
    require(touched <= names, "data graphs must already be registered")
    # Reads use a common local version. Under the native writer lock, this
    # exact version must still be current. No optimistic change is logged
    # if another write changed even an unrelated graph.
    snapshot = read_snapshot(cli, target, pin, touched)
    changes = []
    for block in sorted(proposed["graphs"], key=lambda b: b["graph"] or ""):
        name = block["graph"]
        before = snapshot[name]
        removed = structured(row_keys(block["delete"]) & before)
        added = structured(row_keys(block["insert"]) - before)
        if removed or added:
            changes.append({"graph": name, "delete": removed, "insert": added})
    if not changes:
        return {"status": "noop", "observed_version": pinned, "next_sequence": sequence}
    require(len(records) < MAX_EVENTS, "journal reached its eight-entry experimental limit")
    body = {**proposed, "graphs": changes}
    digest = hashlib.sha256(canonical(body)).hexdigest()
    wire = canonical({**body, "sha256": digest})
    require(len(wire) <= MAX_EVENT_BYTES, "effective event exceeds 2048 bytes")
    decode_batch(wire)
    encoded = base64.b64encode(wire).decode("ascii")
    graph = args.journal_graph
    with tempfile.TemporaryDirectory(prefix="triplebit-record-") as work:
        statements = ["BEGIN GRAPH EDITS"]

        def stage(verb, scope, nt):
            name = f"edit-{len(statements)}.nt"
            (Path(work) / name).write_text(nt, encoding="utf-8")
            statements.append(f"{verb} {scope} {name}")

        for block in changes:
            graph_name = block["graph"]
            scope = "DEFAULT" if graph_name is None else f"<{graph_name}>"
            for verb, key in (("DELETE", "delete"), ("INSERT", "insert")):
                if block[key]:
                    stage(verb, scope, "".join(triple(row) for row in block[key]))
        stage("INSERT", f"<{graph}>", f'<{graph}:commit:{sequence}> <{graph}:entry> "{encoded}" .\n')
        try:
            raw_receipt = native(cli, ["dataset-transaction", target, "-", *pin, "--with-receipt"],
                                 cwd=work, script="\n".join((*statements, "COMMIT", "")), write=True)
            receipt = json_reply(raw_receipt)
        except StaleCatalog:
            raise
        except (InvalidBatch, OSError, UnicodeError) as error:
            raise InvalidBatch("commit not confirmed; read the current journal before retrying") from error
        require(receipt.get("status") == "committed" and receipt.get("previous_version") == pinned and
                matches(LABEL, receipt.get("committed_version")) and receipt["committed_version"] != pinned and
                receipt.get("inserted") == 1 + sum(len(b["insert"]) for b in changes) and
                receipt.get("deleted") == sum(len(b["delete"]) for b in changes),
                "unexpected commit receipt; read the current journal before retrying")
    return {"status": "recorded", "sequence": sequence, "sha256": digest, "commit": receipt}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for option in ("triplebit", "source", "journal-graph", "expect-version", "expect-stream", "expect-archive"):
        parser.add_argument("--" + option, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--read", action="store_true", help="read the pinned journal without reading stdin or writing")
    mode.add_argument("--capacity", action="store_true",
                      help="inspect event slots in the pinned journal without reading stdin or writing")
    parser.add_argument("--after-sequence", type=int, help="with --read, omit records through this trusted sequence")
    parser.add_argument("--after-digest", help="independently trusted SHA-256 at --after-sequence")
    args = parser.parse_args()
    if (not iri(args.journal_graph) or len(args.journal_graph) > JOURNAL_MAX_NAME or
            not all(matches(LABEL, text) for text in (args.expect_version, args.expect_stream, args.expect_archive))):
        parser.error("invalid trusted source inputs")
    if args.after_sequence is not None or args.after_digest is not None:
        if (not args.read or args.after_sequence is None or not 0 < args.after_sequence <= MAX_EVENTS or
                not matches(DIGEST, args.after_digest)):
            parser.error("a trusted continuation pair requires --read and a positive bounded sequence")
    try:
        raw = None if args.read or args.capacity else sys.stdin.buffer.read(MAX_BYTES + 1)
        print(json.dumps(capture(raw, args), sort_keys=True))
    except StaleCatalog as error:
        print(f"offline source: {error}", file=sys.stderr)
        return 4
    except (InvalidBatch, OSError, UnicodeError) as error:
        print(f"offline source: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
