"""Rebuild a new private catalog from a verified offline delivery."""
import json
from pathlib import Path
import shutil
import sys
from tempfile import mkdtemp
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catch_up import MAX_JOURNAL_BYTES, catch_up
from check_delivery import delivery_parser, parse_delivery, preflight, read_bounded
from receive import POSITION, json_reply, native
from record import pinned_graphs
from verify import InvalidBatch, LABEL, matches, require
from verify_cut import MAX_CUT_BYTES, decode_cut, verify_cut


def rebuild(args):
    # Keep the exact same checked documents for replay and final verification.
    cut_bytes = read_bounded(args.retained_cut, MAX_CUT_BYTES)
    cut = decode_cut(cut_bytes, args.expect_cut_sha256)
    journal = read_bounded(args.journal, MAX_JOURNAL_BYTES)
    archive = args.archive_dir.resolve(strict=True)
    cli = args.triplebit.resolve(strict=True)
    checked = preflight(SimpleNamespace(archive_dir=archive, triplebit=cli, expect_digest=args.expect_digest,
                                       expect_cut_sha256=args.expect_cut_sha256),
                        raw_cut=cut_bytes, raw_journal=journal)

    parent = args.output_parent.resolve(strict=True)
    require(parent.is_dir() and parent != archive and archive not in parent.parents,
            "output parent must be an existing directory outside the backup archive")
    private = Path(mkdtemp(prefix="triplebit-rebuilt-", dir=parent))
    target = private / "catalog"
    complete = False
    try:
        cli, archive, target = str(cli), str(archive), str(target)
        restored = json_reply(native(cli, ["dataset-restore", archive, target, "--expect-archive-id",
                                           cut["archive"], "--with-receipt"], write=True))
        require(set(restored) == {"status", "archive_id", "restored_version", "graphs"}
                and restored["status"] == "restored" and restored["archive_id"] == cut["archive"]
                and matches(LABEL, restored["restored_version"])
                and type(restored["graphs"]) is int and restored["graphs"] == checked["archive_graphs"],
                "unexpected private restore receipt")
        graphs = pinned_graphs(cli, target, ["--expect-version", restored["restored_version"]])
        require(graphs == set(cut["graph_names"]), "archive graph roster differs from the retained business roster")
        cursor = cut["cursor_graph"]
        marker = f'{POSITION} "{cut["stream"]}:{cut["archive"]}:0:genesis" .'
        native(cli, ["dataset-update", target, "-"], write=True,
               script=f"CREATE GRAPH <{cursor}>; INSERT DATA {{ GRAPH <{cursor}> {{ {marker} }} }}")
        seeded = json_reply(native(cli, ["dataset-list", target, "--json", "--limit", "100"]))
        version = seeded.get("version")
        require(matches(LABEL, version) and version != restored["restored_version"],
                "private receiver initialization did not produce a new version")
        replayed, status = catch_up(journal, SimpleNamespace(
            triplebit=cli, target=target, cursor_graph=cursor, expect_version=version,
            expect_stream=cut["stream"], expect_archive=cut["archive"], expect_digest=args.expect_digest,
            after_sequence=None, after_digest=None))
        require(status == 0 and replayed["status"] == "caught_up" and replayed["starting_sequence"] == 0
                and replayed["confirmed_through"] == cut["sequence"],
                "private replay did not confirm the full retained prefix")
        verified = verify_cut(cut_bytes, args.expect_cut_sha256, cli, target,
                              reconstructed_version=replayed["confirmed_version"])
        report = {**verified, "status": "delivery_rebuilt", "archive_id": cut["archive"], "catalog": target}
        complete = True
        return report
    finally:
        if not complete:
            # No caller-supplied target is ever opened or removed.
            shutil.rmtree(private)


def main():
    parser = delivery_parser(__doc__)
    parser.add_argument("--output-parent", required=True, type=Path,
                        help="existing directory outside the archive where a new private child is created")
    args = parse_delivery(parser)
    try:
        report = rebuild(args)
    except (InvalidBatch, OSError, UnicodeError) as error:
        print(f"offline delivery rebuild: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
