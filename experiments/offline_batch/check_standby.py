"""Compare the business data of two explicitly pinned local offline catalogs."""
import argparse
import hmac
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import read_snapshot
from receive import StaleCatalog, read_position
from record import JOURNAL_MAX_NAME, MAX_EVENTS, journal, pinned_graphs
from verify import DIGEST, LABEL, iri, matches, require
from verify_cut import make_cut


def check_standby(args):
    cli = str(Path(args.triplebit).resolve(strict=True))
    source = Path(args.source).resolve(strict=True)
    target = Path(args.target).resolve(strict=True)
    require(source.is_dir() and target.is_dir() and not source.samefile(target)
            and source not in target.parents and target not in source.parents,
            "source and target must be independent local directories")

    source_pin = ["--expect-version", args.expect_source_version]
    target_pin = ["--expect-version", args.expect_target_version]
    source_names = pinned_graphs(cli, str(source), source_pin)
    require(args.journal_graph in source_names and args.cursor_graph not in source_names,
            "source must register its journal and not the receiver marker")
    entries = journal(cli, str(source), source_pin, args)
    require(len(entries) == args.expect_sequence and
            hmac.compare_digest(entries[-1]["sha256"], args.expect_digest),
            "pinned source tail does not match the independently trusted position")
    source_business = source_names - {args.journal_graph}
    require(all(block["graph"] in source_business for entry in entries for block in entry["graphs"]),
            "journal refers to a graph outside the pinned source business catalog")

    target_names = pinned_graphs(cli, str(target), target_pin)
    require(args.cursor_graph in target_names and args.journal_graph not in target_names,
            "target must register its marker and not the source journal")
    _, position, digest = read_position(cli, str(target), args.expect_target_version, args.cursor_graph,
                                        args.expect_stream, args.expect_archive, ())
    report = {"source_version": source_pin[1], "target_version": target_pin[1],
              "source_sequence": len(entries), "target_sequence": position, "business_data_checked": False}
    if position > len(entries) or not hmac.compare_digest(
            digest, entries[position - 1]["sha256"] if position else "genesis"):
        return dict(report, status="different", reason="marker_not_on_source"), 1
    if position < len(entries):
        return dict(report, status="behind"), 3

    target_business = target_names - {args.cursor_graph}
    if target_business != source_business:
        return dict(report, status="different", reason="business_graphs_differ"), 1
    # Compare canonical rows, not counts or exported file order. Empty graphs
    # remain part of the comparison; only the two explicit meta graphs are out.
    left = read_snapshot(cli, str(source), source_pin, source_business)
    right = read_snapshot(cli, str(target), target_pin, target_business)
    report["business_data_checked"] = True
    if left != right:
        return dict(report, status="different", reason="business_data_differ"), 1
    if args.emit_cut:
        return make_cut(args, right), 0
    return dict(report, status="aligned", business_graphs=len(left),
                business_triples=sum(len(rows) for rows in left.values())), 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for option in ("triplebit", "source", "target", "journal-graph", "cursor-graph", "expect-source-version",
                   "expect-target-version", "expect-stream", "expect-archive", "expect-digest"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--expect-sequence", type=int, required=True)
    parser.add_argument("--emit-cut", action="store_true", help="emit a retained cut only after equality is verified")
    args = parser.parse_args()
    if (not iri(args.journal_graph) or len(args.journal_graph) > JOURNAL_MAX_NAME or
            not iri(args.cursor_graph) or args.journal_graph == args.cursor_graph or
            not all(matches(LABEL, value) for value in (args.expect_source_version, args.expect_target_version,
                                                       args.expect_stream, args.expect_archive)) or
            not 0 < args.expect_sequence <= MAX_EVENTS or not matches(DIGEST, args.expect_digest)):
        parser.error("invalid trusted standby check inputs")
    try:
        report, status = check_standby(args)
    except StaleCatalog as error:
        print(f"offline standby check: {error}", file=sys.stderr)
        return 4
    except (ValueError, OSError, RuntimeError) as error:
        print(f"offline standby check: {error}", file=sys.stderr)
        return 1
    if args.emit_cut:
        if status:
            print(f"offline standby check: no cut emitted ({report.get('reason', report['status'])})", file=sys.stderr)
        else:
            sys.stdout.buffer.write(report)
    else:
        print(json.dumps(report, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
