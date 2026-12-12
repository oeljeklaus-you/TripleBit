"""Apply a separately trusted, bounded journal prefix or continuation to an offline copy."""
import argparse
import hmac
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from receive import StaleCatalog, read_position, receive
from record import MAX_EVENT_BYTES, MAX_EVENTS
from verify import (DIGEST, InvalidBatch, LABEL, canonical, decode_batch, iri, limited_int,
                    matches, require, unique_object, unsupported_number)

MAX_JOURNAL_BYTES = 32 * 1024


def checked_journal(raw, args, base, previous, *, expected_source_version=None):
    require(0 < len(raw) <= MAX_JOURNAL_BYTES, "journal input exceeds bounds or is empty")
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_int=limited_int,
                              parse_float=unsupported_number, parse_constant=unsupported_number)
        require(type(document) is dict and set(document) == {"status", "observed_version", "records"} and
                document["status"] == "read" and matches(LABEL, document["observed_version"]),
                "expected a pinned source journal export")
        if expected_source_version is not None:
            require(document["observed_version"] == expected_source_version,
                    "journal source version does not match the retained cut")
        records = document["records"]
        require(type(records) is list and len(records) == len(args.expect_digest) and
                1 <= len(records) <= MAX_EVENTS, "journal and trusted digest counts must match within bounds")
        entries, graphs = [], set()
        for sequence, (record, expected) in enumerate(zip(records, args.expect_digest), base + 1):
            event = canonical(record)
            require(len(event) <= MAX_EVENT_BYTES, "journal event exceeds bounds")
            body, digest, _ = decode_batch(event)
            require(body["stream"] == args.expect_stream and body["archive"] == args.expect_archive and
                    body["sequence"] == sequence and body["previous"] == previous,
                    "unexpected source stream, archive, sequence or predecessor")
            require(hmac.compare_digest(digest, expected), "unexpected trusted journal digest")
            names = {block["graph"] for block in body["graphs"]}
            require(args.cursor_graph not in names, "batch must not edit the receiving marker graph")
            graphs.update(names)
            entries.append((event, digest))
            previous = digest
        return entries, graphs
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise InvalidBatch("invalid UTF-8 source journal export") from error


def target_position(args, graphs):
    cli = str(Path(args.triplebit).resolve(strict=True))
    target = str(Path(args.target).resolve(strict=True))
    pinned = args.expect_version
    _, position, digest = read_position(cli, target, pinned, args.cursor_graph, args.expect_stream,
                                       args.expect_archive, graphs)
    return cli, target, pinned, position, digest


def check_position(args):
    _, _, pinned, position, digest = target_position(args, ())
    require(position == args.after_sequence and hmac.compare_digest(digest, args.after_digest),
            "target marker does not match the trusted position")
    return {"status": "position_checked", "observed_target_version": pinned,
            "observed_through": position, "observed_digest": digest}, 0


def catch_up(raw, args, *, check_only=False):
    # Trust the start only from operator inputs, never from the source JSON or target.
    # A malformed final event must be found before any target read or write.
    base = args.after_sequence or 0
    entries, graphs = checked_journal(raw, args, base, args.after_digest)
    cli, target, pinned, position, digest = target_position(args, graphs)
    offset = position - base
    require(0 <= offset <= len(entries) and
            hmac.compare_digest(digest, entries[offset - 1][1] if offset else (args.after_digest or "genesis")),
            "target marker is not in the trusted journal " + ("continuation" if base else "prefix"))

    if check_only:
        # This is an observation at the supplied target pin, not a receipt.
        # Return before receive() can stage a native write transaction.
        pending = [{"sequence": seq, "sha256": sha}
                   for seq, (_, sha) in enumerate(entries[offset:], position + 1)]
        return {"status": "checked", "observed_target_version": pinned,
                "observed_through": position, "pending": pending}, 0

    report = {"status": "caught_up" if offset < len(entries) else "already_current",
              "starting_sequence": position, "confirmed_through": position, "confirmed_version": pinned,
              "receipts": []}
    for sequence, (event, trusted) in enumerate(entries[offset:], position + 1):
        try:
            commit = receive(event, SimpleNamespace(triplebit=cli, target=target, cursor_graph=args.cursor_graph,
                            expect_version=pinned, expect_stream=args.expect_stream,
                            expect_archive=args.expect_archive, expect_digest=trusted))
            require(commit["status"] == "applied" and commit["sequence"] == sequence and
                    commit["sha256"] == trusted, "unexpected receiver receipt")
        except (InvalidBatch, OSError, UnicodeError) as error:
            # Earlier receipts remain confirmed. This attempt may have committed
            # without a receipt. Don't guess its outcome or refresh/retry.
            report.update(status="stopped", attempted_sequence=sequence, marker_check_required=True,
                          reason=str(error))
            return report, 4 if isinstance(error, StaleCatalog) else 1
        pinned = commit["commit"]["committed_version"]
        report["receipts"].append(commit)
        report.update(confirmed_through=sequence, confirmed_version=pinned)
    return report, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for option in ("triplebit", "target", "cursor-graph", "expect-version", "expect-stream", "expect-archive"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--expect-digest", action="append", default=[],
                        help="separately trusted SHA-256 per supplied entry, in sequence order")
    parser.add_argument("--after-sequence", type=int,
                        help="independently trusted sequence before the supplied entries (omit for genesis)")
    parser.add_argument("--after-digest", help="independently trusted SHA-256 at --after-sequence")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true",
                      help="verify the journal and pinned target position without applying events")
    mode.add_argument("--check-position", action="store_true",
                      help="verify only an exact trusted target position, without reading a journal")
    args = parser.parse_args()
    if (not iri(args.cursor_graph) or not all(matches(LABEL, s) for s in
            (args.expect_version, args.expect_stream, args.expect_archive)) or
            not all(matches(DIGEST, digest) for digest in args.expect_digest)):
        parser.error("invalid trusted catch-up inputs")
    if args.check_position:
        if (args.expect_digest or args.after_sequence is None or not 0 < args.after_sequence <= MAX_EVENTS or
                not matches(DIGEST, args.after_digest)):
            parser.error("--check-position requires a trusted sequence and digest, without entry digests")
    elif not 1 <= len(args.expect_digest) <= MAX_EVENTS:
        parser.error("invalid trusted catch-up inputs")
    elif args.after_sequence is not None or args.after_digest is not None:
        if (args.after_sequence is None or not 0 < args.after_sequence < MAX_EVENTS or
                not matches(DIGEST, args.after_digest) or args.after_sequence + len(args.expect_digest) > MAX_EVENTS):
            parser.error("invalid trusted continuation position or journal bounds")
    try:
        if args.check_position:
            report, status = check_position(args)
        else:
            report, status = catch_up(sys.stdin.buffer.read(MAX_JOURNAL_BYTES + 1), args, check_only=args.check_only)
    except StaleCatalog as error:
        print(f"offline catch-up: {error}", file=sys.stderr)
        return 4
    except (InvalidBatch, OSError, UnicodeError) as error:
        print(f"offline catch-up: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
