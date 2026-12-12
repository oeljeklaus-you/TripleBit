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

Run the verifier fixtures with `python3 tests/offline_batch_verify.py`.

## Build the first batch from two small backups

`build.py` checks two different independently supplied archive IDs, then
restores both archives into a private temporary directory. It compares
ground triples at pinned versions and writes the deterministic net
batch (sequence 1, no predecessor) to stdout. Its archive field names
the older, verified starting point.

```sh
python3 -I experiments/offline_batch/build.py \
  --triplebit ./build/triplebit --before ./older-backup --before-id "$old_id" \
  --after ./newer-backup --after-id "$new_id" --stream stream-A > batch.json
```

Supply the right archive order yourself: matching IDs prove neither
lineage nor chronology. The net difference does not preserve intermediate
commits. Each archive must be a flat directory of at most 64 regular
files and 16 MiB, with a snapshot of at most 1,024 triples; tool replies
are bounded. Both archives must have exactly the same graph names and
only supported ground terms (including unchanged data). Empty differences
and batches outside the envelope limits are rejected. The originals are
not changed; only the temporary restores are written. Use trusted local
files, not archives being changed concurrently or production workload
sizes. A failed build yields no valid batch; check the exit status.

See `python3 tests/offline_batch_build.py build/triplebit` for a generated,
verified batch applied to a separate restore and compared with the newer
archive's RDF.

## Apply one verified batch to a disposable catalog

`receive.py` is a **separate**, source-only write experiment. Stop all
writers for this exercise. Restore an independently verified backup into a
disposable directory. In that copy only, create an application-owned
marker graph, and put exactly one triple in it:

```text
<urn:tb-offline:receiver> <urn:tb-offline:position> "stream-A:archive-01:0:genesis" .
```

Substitute the chosen stream label and **the actual verified archive ID**.
The marker is ordinary RDF supplied by the application, not a TripleBit
system graph. Data graphs must already exist and a batch cannot edit the
marker graph. Read the local version after initializing the marker. Obtain
the digest of this specific batch from a separate trusted source, then run:

```sh
python3 -I experiments/offline_batch/receive.py \
  --triplebit ./build/triplebit --target ./disposable-copy \
  --cursor-graph urn:example:application-marker --expect-version "$version" \
  --expect-stream stream-A --expect-archive "$archive_id" \
  --expect-digest "$trusted_digest" < batch.json
```

The receiver validates the bounded envelope and trusted digest before
opening the target, then reads the catalog and marker under that version.
It applies just the next correctly chained batch, changing the marker
and all edits in one guarded transaction. A stale local version exits 4.
The same most recent sequence and digest can be observed as
`already_applied` without writing again; older history is not retained.
The `applied` response includes the native commit receipt, not a later
lookup of HEAD. If output is lost, independently read the marker before
doing anything else. Do not automatically rerun with a refreshed version.

There is no retained receipt history, authenticated source transport,
concurrent writer coordination beyond the local version guard, or
exactly-once or failover guarantee. This tool is not part of an installer,
and is not for production databases. Exercise it with
`python3 tests/offline_batch_receive.py build/triplebit`.
