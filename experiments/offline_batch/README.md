# Offline ground batch validation experiment

This Python standard-library program validates a **single** batch read from
stdin. It is a source-only experiment, not installed with TripleBit. It
does not open a database, read paths from the input, apply changes, create a
receiver cursor, or use the network. The experimental format may change.

```sh
python3 -I experiments/offline_batch/verify.py \
  --expect-stream stream-A --expect-archive archive-01 --expect-sequence 1 \
  --expect-previous genesis < batch.json
```

Set the expectations from separate trusted local state, **not from the batch
being verified**. Archive IDs are opaque labels copied from verified
backup receipts, not digests. Sequence starts at 1. Later batches specify
the SHA-256 of the preceding batch; supply that independently to
`--expect-previous`. Optionally pass `--expect-digest` with the digest of this
batch from an independently trusted source.

The envelope is a UTF-8 JSON object with exactly these keys:

- `format`: `triplebit-offline-ground-v1`.
- `stream`, `archive`: ASCII labels of 1 to 128 characters; first character
  alphanumeric; remaining characters alphanumeric, underscore or hyphen.
- `sequence`: integer from 1 to 2,147,483,647; `previous`: JSON null for 1,
  otherwise a 64-character lowercase hexadecimal SHA-256.
- `graphs`: 1 to 16 unique graph blocks, each with exactly `graph`, `delete`
  and `insert`. A null name denotes the default graph. Each list contains
  triples `[subject, predicate, object]`, with at least one operation per
  graph and at most 512 across the envelope. Duplicate or overlapping
  operations in one graph are rejected.
- `sha256`: 64 lowercase hex characters. Hash the complete object except
  this field with Python `json.dumps(body, ensure_ascii=True, sort_keys=True,
  separators=(",", ":")).encode("ascii")`. Object-key order, UTF-8 versus
  escaped JSON spellings, and outside whitespace do not matter; array order
  and literal codepoint sequences are kept exactly. This is not RDF
  canonicalization.

Inputs are capped at 65,536 bytes. JSON duplicate keys and non-integer
numbers are rejected. Graph names, subjects, predicates and IRI objects
are limited to a small URN-shaped ASCII subset (see `URN` in the verifier,
256 bytes max). Each object is exactly `{"iri":"urn:example:object"}` or
`{"text":"北京"}`; text is plain, at most 512 UTF-8 bytes, with no C0/C1
control codes or unpaired surrogates. Blank nodes, typed or language-tagged
literals, and arbitrary IRIs or file references are out of scope.

Success writes one JSON report with the verified digest and counts. Invalid
input writes no success report. An embedded SHA-256 catches corrupt
contents but does not authenticate who produced them: anyone who can change
the body can recompute that field. This is not a signed lineage, a backup
verification procedure, exactly-once delivery, or an application tool.

Run the reproducible fixtures with `python3 tests/offline_batch_verify.py`.
