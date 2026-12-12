"""Verify one experimental, bounded ground batch on stdin. Never open a store."""
import argparse
import hashlib
import hmac
import json
import re
import sys

FORMAT = "triplebit-offline-ground-v1"
MAX_BYTES = 64 * 1024
MAX_GRAPHS = 16
MAX_EDITS = 512
MAX_SEQUENCE = 2**31 - 1
MAX_IRI = 256
MAX_LITERAL = 512
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
DIGEST = re.compile(r"[0-9a-f]{64}")
URN = re.compile(r"urn:[a-z0-9][a-z0-9-]{0,31}:[A-Za-z0-9_./:~-]+")
FIELDS = {"format", "stream", "archive", "sequence", "previous", "graphs", "sha256"}


class InvalidBatch(ValueError):
    """Input was not a supported, matching batch."""


def require(ok, reason):
    if not ok:
        raise InvalidBatch(reason)


def canonical(value):
    # Ordering inside lists is part of this experiment's digest, not RDF
    # ordering. sort_keys only normalizes JSON object keys and whitespace.
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def limited_int(value):
    require(len(value) <= 10, "invalid integer")
    return int(value)


def unsupported_number(_):
    raise InvalidBatch("only bounded JSON integers are accepted")


def matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def iri(value):
    return matches(URN, value) and len(value) <= MAX_IRI


def literal(value):
    if type(value) is not str or len(value) > MAX_LITERAL:
        return False
    if any(ord(ch) < 32 or 127 <= ord(ch) <= 159 or 0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return False
    return len(value.encode("utf-8")) <= MAX_LITERAL


def validate_graphs(graphs):
    require(type(graphs) is list and 0 < len(graphs) <= MAX_GRAPHS, "invalid graph count")
    seen_graphs, count = set(), 0
    for block in graphs:
        require(type(block) is dict and set(block) == {"graph", "delete", "insert"}, "invalid graph block")
        name = block["graph"]
        require(name is None or iri(name), "invalid graph name")
        require(name not in seen_graphs, "duplicate graph block")
        seen_graphs.add(name)
        deletes, inserts = block["delete"], block["insert"]
        require(type(deletes) is list and type(inserts) is list, "edits must be arrays")
        block_count = len(deletes) + len(inserts)
        count += block_count
        require(block_count > 0 and count <= MAX_EDITS, "invalid edit count")
        seen_triples = set()
        for row in (*deletes, *inserts):
            require(type(row) is list and len(row) == 3 and iri(row[0]) and iri(row[1]), "invalid subject or predicate")
            obj = row[2]
            require(type(obj) is dict and (set(obj) == {"iri"} and iri(obj["iri"]) or
                                          set(obj) == {"text"} and literal(obj["text"])), "invalid ground object")
            # No ordering ambiguity involving repeated triples, including a
            # delete and insert of the same triple in one graph.
            key = canonical(row)
            require(key not in seen_triples, "duplicate or overlapping edit")
            seen_triples.add(key)
    return count


def decode_batch(raw):
    """Return the validated body and the digest computed from those exact values."""
    require(0 < len(raw) <= MAX_BYTES, "batch size outside 1..65536 bytes")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_int=limited_int,
                          parse_float=unsupported_number, parse_constant=unsupported_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise InvalidBatch("invalid UTF-8 JSON batch") from error
    require(type(body) is dict and set(body) == FIELDS, "unexpected or missing envelope field")
    require(body["format"] == FORMAT, "unsupported batch format")
    require(matches(LABEL, body["stream"]) and matches(LABEL, body["archive"]), "invalid stream or archive ID")
    number = body["sequence"]
    require(type(number) is int and 0 < number <= MAX_SEQUENCE, "invalid sequence")
    prior = body["previous"]
    require((number == 1 and prior is None) or (number > 1 and matches(DIGEST, prior)), "invalid predecessor")
    claimed = body["sha256"]
    require(matches(DIGEST, claimed), "invalid SHA-256")
    count = validate_graphs(body["graphs"])
    del body["sha256"]
    actual = hashlib.sha256(canonical(body)).hexdigest()
    require(hmac.compare_digest(actual, claimed), "batch SHA-256 mismatch")
    return body, actual, count


def verify(raw, *, stream, archive, sequence, previous, expected_digest=None):
    body, actual, count = decode_batch(raw)
    require(body["stream"] == stream and body["archive"] == archive, "unexpected stream or archive")
    require(body["sequence"] == sequence and body["previous"] == previous, "unexpected sequence or predecessor")
    require(expected_digest is None or hmac.compare_digest(actual, expected_digest), "unexpected trusted digest")
    return {"status": "verified", "sha256": actual, "sequence": sequence, "graphs": len(body["graphs"]), "edits": count}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--expect-stream", required=True)
    parser.add_argument("--expect-archive", required=True)
    parser.add_argument("--expect-sequence", required=True, type=int)
    parser.add_argument("--expect-previous", required=True, help="genesis for sequence 1, otherwise prior SHA-256")
    parser.add_argument("--expect-digest", help="optional separately trusted SHA-256")
    args = parser.parse_args()
    previous = None if args.expect_previous == "genesis" else args.expect_previous
    if (not matches(LABEL, args.expect_stream) or not matches(LABEL, args.expect_archive) or
            not 0 < args.expect_sequence <= MAX_SEQUENCE or
            not (previous is None if args.expect_sequence == 1 else matches(DIGEST, previous)) or
            (args.expect_digest is not None and not matches(DIGEST, args.expect_digest))):
        parser.error("invalid expected batch identity")
    try:
        receipt = verify(sys.stdin.buffer.read(MAX_BYTES + 1), stream=args.expect_stream,
                         archive=args.expect_archive, sequence=args.expect_sequence, previous=previous,
                         expected_digest=args.expect_digest)
    except (InvalidBatch, OSError) as error:
        print(f"offline batch: {error}", file=sys.stderr)
        return 1
    print(canonical(receipt).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
