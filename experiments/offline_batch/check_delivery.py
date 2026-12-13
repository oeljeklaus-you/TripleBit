"""Preflight a delivered archive, journal prefix and retained cut, without restoring."""
import argparse
import hmac
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catch_up import MAX_JOURNAL_BYTES, checked_journal
from receive import json_reply, native
from record import MAX_EVENTS
from verify import DIGEST, InvalidBatch, matches, require
from verify_cut import MAX_CUT_BYTES, decode_cut


def read_bounded(path, limit):
    require(path.is_file(), "delivery input must be a regular file")
    with path.open("rb") as stream:
        return stream.read(limit + 1)


def preflight(args, *, raw_cut=None, raw_journal=None):
    # The detached cut hash and per-event digests are independent operator inputs.
    # Inspect both envelopes before resolving the archive or invoking the native CLI.
    if raw_cut is None:
        raw_cut = read_bounded(args.retained_cut, MAX_CUT_BYTES)
    cut = decode_cut(raw_cut, args.expect_cut_sha256)
    require(len(args.expect_digest) == cut["sequence"], "trusted journal digests must cover the entire retained prefix")
    require(hmac.compare_digest(args.expect_digest[-1], cut["digest"]),
            "trusted journal tail does not match the retained cut")
    expected = SimpleNamespace(expect_stream=cut["stream"], expect_archive=cut["archive"],
                               expect_digest=args.expect_digest, cursor_graph=cut["cursor_graph"])
    if raw_journal is None:
        raw_journal = read_bounded(args.journal, MAX_JOURNAL_BYTES)
    entries, graphs = checked_journal(raw_journal, expected, 0, None, expected_source_version=cut["source_version"])
    require(graphs <= set(cut["graph_names"]), "journal edits a graph outside the retained business roster")
    try:
        archive = str(args.archive_dir.resolve(strict=True))
        cli = str(args.triplebit.resolve(strict=True))
        receipt = json_reply(native(cli, ["dataset-backup-verify", archive, "--expect-archive-id", cut["archive"]]))
        require(set(receipt) == {"status", "archive_id", "graphs"} and receipt["status"] == "verified"
                and receipt["archive_id"] == cut["archive"] and type(receipt["graphs"]) is int
                and receipt["graphs"] > 0, "unexpected archive receipt")
    except (InvalidBatch, OSError) as error:
        raise InvalidBatch("backup archive does not verify against the retained cut") from error
    return {"status": "delivery_checked", "scope": "pre_restore_inputs_only", "archive_id": cut["archive"],
            "archive_graphs": receipt["graphs"], "source_version_at_cut": cut["source_version"],
            "stream": cut["stream"], "verified_through": len(entries), "tail_sha256": entries[-1][1]}


def delivery_parser(description):
    parser = argparse.ArgumentParser(description=description, allow_abbrev=False)
    for name in ("triplebit", "archive-dir", "journal", "retained-cut"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--expect-cut-sha256", required=True, help="independently retained SHA-256 of the cut bytes")
    parser.add_argument("--expect-digest", action="append", required=True,
                        help="separately trusted SHA-256 for each event, from genesis in order")
    return parser


def parse_delivery(parser):
    args = parser.parse_args()
    if (not matches(DIGEST, args.expect_cut_sha256) or not 1 <= len(args.expect_digest) <= MAX_EVENTS
            or not all(matches(DIGEST, digest) for digest in args.expect_digest)):
        parser.error("invalid trusted delivery hashes or event count")
    return args


def main():
    args = parse_delivery(delivery_parser(__doc__))
    try:
        report = preflight(args)
    except (InvalidBatch, UnicodeError, OSError) as error:
        print(f"offline delivery preflight: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
