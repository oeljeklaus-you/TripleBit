"""Verify a retained cut against its exact catalog, or compare a reconstructed copy."""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import read_snapshot, structured
from receive import StaleCatalog, json_reply, native, read_position
from record import MAX_EVENTS, pinned_graphs
from verify import (DIGEST, InvalidBatch, LABEL, MAX_GRAPHS, canonical, iri, limited_int, matches,
                    require, unique_object, unsupported_number)

FORMAT = "triplebit-offline-retained-cut-v1"
MAX_CUT_BYTES = 8 * 1024
FIELDS = {"format", "source_version", "target_version", "stream", "archive", "sequence", "digest",
          "cursor_graph", "graph_names", "business_sha256"}


def ordered_names(names):
    return sorted(names, key=lambda name: name or "")


def business_digest(snapshot):
    # Encode graph (including a default or empty graph) and actual rows;
    # exported row order is not evidence, and counts alone are insufficient.
    contents = [[name, structured(snapshot[name])] for name in ordered_names(snapshot)]
    return hashlib.sha256(canonical(contents)).hexdigest()


def make_cut(args, snapshot):
    body = {"format": FORMAT, "source_version": args.expect_source_version,
            "target_version": args.expect_target_version, "stream": args.expect_stream,
            "archive": args.expect_archive, "sequence": args.expect_sequence,
            "digest": args.expect_digest, "cursor_graph": args.cursor_graph,
            "graph_names": ordered_names(snapshot), "business_sha256": business_digest(snapshot)}
    output = canonical(body) + b"\n"
    require(len(output) <= MAX_CUT_BYTES, "retained cut exceeds its size bound")
    return output


def decode_cut(raw, trusted):
    require(0 < len(raw) <= MAX_CUT_BYTES, "retained cut exceeds its size bound or is empty")
    require(matches(DIGEST, trusted) and hmac.compare_digest(hashlib.sha256(raw).hexdigest(), trusted),
            "retained cut does not match the independently trusted SHA-256")
    try:
        cut = json.loads(raw.decode("ascii"), object_pairs_hook=unique_object, parse_int=limited_int,
                         parse_float=unsupported_number, parse_constant=unsupported_number)
        require(type(cut) is dict and set(cut) == FIELDS and cut["format"] == FORMAT
                and canonical(cut) + b"\n" == raw, "expected the canonical v1 retained cut")
        require(all(matches(LABEL, cut[name]) for name in ("source_version", "target_version", "stream", "archive"))
                and type(cut["sequence"]) is int and 0 < cut["sequence"] <= MAX_EVENTS
                and matches(DIGEST, cut["digest"]) and matches(DIGEST, cut["business_sha256"])
                and iri(cut["cursor_graph"]), "invalid retained cut version, position or digest")
        names = cut["graph_names"]
        require(type(names) is list and 1 <= len(names) < MAX_GRAPHS
                and all(name is None or iri(name) for name in names)
                and None in names and len(set(names)) == len(names)
                and cut["cursor_graph"] not in names and names == ordered_names(names),
                "invalid retained cut business graph roster")
        return cut
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise InvalidBatch("invalid retained cut JSON") from error


def verify_cut(raw, trusted, triplebit, target_path, *, reconstructed_version=None):
    # Check detached trust and structure before resolving/opening any catalog.
    cut = decode_cut(raw, trusted)
    retained_version, cursor = cut["target_version"], cut["cursor_graph"]
    if reconstructed_version is not None:
        require(matches(LABEL, reconstructed_version) and reconstructed_version != retained_version,
                "reconstructed verification requires a distinct local catalog version")
    version = retained_version if reconstructed_version is None else reconstructed_version
    cli = str(Path(triplebit).resolve(strict=True))
    target = str(Path(target_path).resolve(strict=True))
    pin = ["--expect-version", version]
    names = pinned_graphs(cli, target, pin)
    business = set(cut["graph_names"])
    require(names == business | {cursor}, "retained cut business graph roster differs")
    _, sequence, digest = read_position(cli, target, version, cursor, cut["stream"], cut["archive"], ())
    require(sequence == cut["sequence"] and hmac.compare_digest(digest, cut["digest"]),
            "retained cut marker differs")
    checked = json_reply(native(cli, ["dataset-verify", target, *pin]))
    require(checked == {"status": "verified", "scope": "dataset", "version": version, "graphs": len(names)},
            "retained cut catalog did not verify at its pinned version")
    observed = read_snapshot(cli, target, pin, business)
    require(hmac.compare_digest(business_digest(observed), cut["business_sha256"]),
            "retained cut business data differs")
    report = {"status": "verified_cut", "source_version_at_cut": cut["source_version"],
              "target_version": version, "sequence": sequence, "digest": digest,
              "business_graphs": len(observed), "business_triples": sum(len(rows) for rows in observed.values())}
    if reconstructed_version is not None:
        report.update(status="verified_reconstructed_cut", retained_target_version=retained_version)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--triplebit", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--expect-cut-sha256", required=True,
                        help="independently retained SHA-256 of the exact input bytes")
    parser.add_argument("--expect-reconstructed-version",
                        help="compare a separate reconstructed catalog at this exact local version")
    args = parser.parse_args()
    if not matches(DIGEST, args.expect_cut_sha256):
        parser.error("invalid independently trusted retained cut SHA-256")
    if (args.expect_reconstructed_version is not None and
            not matches(LABEL, args.expect_reconstructed_version)):
        parser.error("invalid expected reconstructed catalog version")
    try:
        report = verify_cut(sys.stdin.buffer.read(MAX_CUT_BYTES + 1), args.expect_cut_sha256,
                            args.triplebit, args.target, reconstructed_version=args.expect_reconstructed_version)
    except StaleCatalog as error:
        print(f"offline retained cut: {error}", file=sys.stderr)
        return 4
    except (ValueError, OSError, RuntimeError) as error:
        print(f"offline retained cut: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
