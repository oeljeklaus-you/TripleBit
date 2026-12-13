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

## Record ordered commits on a disposable source

`record.py` is a separate, source-only write experiment. Supply a disposable
managed source that matches a verified starting archive. In that source,
create an **empty, application-owned named graph** for the journal. Choose
its IRI explicitly; its event subjects and predicate are derived from that
IRI inside the same graph. This is ordinary RDF, not an engine-reserved graph.
Keep all other writers off this exercise; changes made through other CLI
commands, APIs, or direct graph edits are **not captured**.

Obtain the source's current local version with
`dataset-list SOURCE --json --limit 1`. Prepare a v1 ground envelope
containing the *requested* edits. The existing schema and checksum rules
apply. Give the chosen stream and trusted starting archive ID separately:

```sh
python3 -I experiments/offline_batch/record.py \
  --triplebit ./build/triplebit --source ./disposable-source \
  --journal-graph urn:example:source-journal --expect-version "$version" \
  --expect-stream stream-A --expect-archive "$archive_id" < requested.json
```

Use sequence 1 and a null predecessor for the empty journal. Read later
records with the same arguments and `--read` (no stdin); pass a freshly
reopened local version to inspect current state. Use the last **recorded**
digest as the next predecessor, not the requested envelope's digest.
The source compares each touched graph with the same pinned catalog that
guards the ensuing native write. It removes absent deletes and existing
inserts from the request. When nothing remains it reports a no-op at the
pinned version and consumes no sequence. Otherwise it writes the effective
RDF edits and a single chained event together in one native CLI commit.
`--read` verifies and returns the full chain in sequence order, even when
two undoing commits leave the data equal to the original. The native
success receipt's insert count includes the journal row.

Use `--capacity` instead of `--read` to check how many event slots remain
at a pinned source version. It verifies the entire journal for the supplied
stream and archive and returns `observed_version`, `max_events`,
`recorded_events`, and `remaining_events`. A full journal reports zero
remaining slots. The command does not read stdin, write anything, or reserve
a slot. It counts events, not available bytes; it does not promise that a
later request will fit or that the source version will stay current. Its
report does not contain journal records: use the unchanged `--read` mode
to export events for a receiver.

If output is lost, use an independent `--read` before retrying. The journal
entry is durable with its data; the stdout receipt is not. A stale catalog,
malformed journal, invalid next event or a failed native publication is not
a successful capture. In addition to the existing term restrictions, the
experiment allows at most 16 registered graphs, up to 1,024 existing rows
among the graphs read, 2,048 canonical bytes per effective event and eight
retained entries. The native read path also caps each reply at 32 KiB. The tool
refuses to advance beyond the journal limit; there is no
pruning or wraparound. Both archive identity and journal ownership are
operator inputs, not authenticated lineage. Do not use production data.
Nothing is installed or enabled by default. This is not a general commit
feed, a transport, a managed receiver, or failover.

Run the real source fixture with
`python3 tests/offline_source_record.py build/triplebit`.

## Replay real source commits into an independent restore

`python3 tests/offline_replay_resume.py build/triplebit` exercises the source
journal, verifier and receiver together on two disposable catalogs. The
target is restored from the verified starting archive. The drill checks the
digest of each actual source event against independently known effective
edits, then applies those events to the target with a separate application
marker. The first two source commits undo each other, so the test checks
each intermediate default and named graph as well as the final state.
An empty named graph remains registered throughout.

The target rejects out-of-order events without changing data or its marker.
After the first commit loses its stdout receipt, the test reads the target
independently, checkpoints it, and starts a fresh receiver process. That
process recognizes the most recent batch without rewriting it and accepts
the next chained event. The original source and archive are unchanged by
the replay. This is a bounded offline drill, not ongoing replication,
general deduplication, or automatic failover.

## Catch up once from a trusted source journal prefix

`catch_up.py` takes the full JSON report from `record.py --read` on stdin
and one separately trusted `--expect-digest` per event, in sequence order
starting at 1. Use the same stream and verified starting archive as for
`receive.py`, but supply the **target's** current version and application
marker graph. The source's version in the JSON is not a target token.

```sh
python3 -I experiments/offline_batch/catch_up.py \
  --triplebit ./build/triplebit --target ./disposable-copy \
  --cursor-graph urn:example:application-marker --expect-version "$target_version" \
  --expect-stream stream-A --expect-archive "$archive_id" \
  --expect-digest "$first_trusted_digest" --expect-digest "$second_trusted_digest" \
  < source-journal.json
```

The command checks the complete one-to-eight-event prefix (32 KiB input
and 2,048 canonical bytes per event), then the pinned target graph roster
and marker. It starts only at genesis or at the exact sequence and digest
within that prefix. An already-current target is not rewritten. Keep other
target writers off this drill; a changed version is rejected, not refreshed
automatically. The only files it writes are the receiver's temporary edits
and the caller's explicit disposable target.

To preview without applying, add `--check-only` to the same command.
It uses the same full checks on the trusted input, graph roster and pinned
target marker, for either a complete prefix or a trusted continuation.
A `checked` report gives `observed_target_version`, `observed_through`,
and an ordered `pending` list of sequence numbers and SHA-256 digests. An
already-current target has an empty list. This path does not stage edits
or invoke a write transaction. This is a read-only observation, not a
commit receipt, a dry run of each transaction, or a guarantee that the
target will stay at the reported version. The ordinary invocation retains
its own version checks before any write. Even a change in an unrelated
business graph invalidates the preview version when the receiving marker
is unchanged. A write invocation with the old version exits 4 without a
receipt. Inspect the unexpected change and preview again at a freshly
observed version before deciding whether to continue. A successful
preview checks the receiving position, not equality of all business data.

If no events are being transferred and you only need to check an exact
receiving position, use `--check-position --after-sequence N --after-digest SHA`
with the same target, marker graph, pinned version, stream and archive
options. Use a separately trusted sequence (1–8) and digest. Omit
`--expect-digest` and do not supply a journal. This command needs no source
catalog, reads no stdin, and never writes. A `position_checked` result gives
the observed local version, sequence and digest. It confirms only that the
target marker matches at that version, not freshness, pending events,
business-data equality, or permission to write. Ordinary catch-up and
`--check-only` still require a nonempty set of separately trusted entries.

Keep a single catch-up command per receiving catalog. If two commands
have already read the same pinned position when one advances the
catalog, the other cannot apply that event under the old version. It
reports the last position it personally confirmed and stops. Inspect
the actual marker at a fresh local version before resuming; the next
invocation skips entries already applied with the same trusted digest.
This is a stale-write guard, not a concurrent replication guarantee.

Each event and its position commit together, not the whole prefix. If a
commit fails or its receipt is lost, a `stopped` report identifies previous
confirmed receipts and the attempted sequence; that final attempt might
already have committed. Read the target marker independently before
deciding whether to rerun. A rerun requires a freshly observed target
version and either the trusted full prefix or the trusted continuation
described below. A verified later marker in the supplied range is not
rewritten.
`python3 tests/offline_catch_up.py build/triplebit` exercises this path.
No installation, authenticated transport, background follower or
production failover is provided.

### Send only the continuation after a trusted position

After separately retaining a confirmed sequence and SHA-256 for this
stream and archive, ask the pinned source to export only later records
with `record.py --read --after-sequence N --after-digest HASH`. The source
validates its entire journal at the given source catalog version, then
checks that the independently supplied pair identifies an actual entry.
Both options must be given together and are forbidden in write mode.
Omit them to get the unchanged full report. If the pair is already at
the end, the read report has an empty `records` array; nothing needs to
be transferred. A stale source version or an unrelated pair is rejected.

```sh
python3 -I experiments/offline_batch/record.py --read \
  --triplebit ./build/triplebit --source ./disposable-source \
  --journal-graph urn:example:source-journal --expect-version "$source_version" \
  --expect-stream stream-A --expect-archive "$archive_id" \
  --after-sequence 3 --after-digest "$trusted_digest_3" > source-continuation.json
```

The export has the same envelope as a full read. Its inline hashes and
source token are not independent trust evidence for the receiver. Verify
the expected digests using a separate trusted source and do not take
them or the starting pair from the file being received or from a target
marker. If the verified source had five entries, the file above contains
only events 4 and 5. Supply the separate digests and the target's own
version on receipt:

```sh
python3 -I experiments/offline_batch/catch_up.py \
  --triplebit ./build/triplebit --target ./disposable-copy \
  --cursor-graph urn:example:application-marker --expect-version "$target_version" \
  --expect-stream stream-A --expect-archive "$archive_id" \
  --after-sequence 3 --after-digest "$trusted_digest_3" \
  --expect-digest "$trusted_digest_4" --expect-digest "$trusted_digest_5" \
  < source-continuation.json
```

The command validates the entire continuation before reading the target.
Its first entry must follow the trusted position exactly; all later
entries must link and have separately trusted digests. The target marker
must match the base or a supplied entry by both sequence and digest.
In this example a target at 3 applies 4 and 5, one at the matching 4
applies only 5, and one at the matching 5 makes no changes. A target
earlier than 3 or beyond 5 is rejected, not guessed or rewound. Omit both
continuation flags for a complete prefix from genesis; supplying only one
is an error.
This does not increase the eight-entry source journal limit, prune
history, move files automatically, or change per-event atomicity.

### Compare a caught-up copy before relying on it

A receiver receipt proves that the bounded journal reached a position; it
does not show whether the two catalogs contain the same business data.
After catch-up, independently retain the trusted source tail sequence and
digest and identify each catalog's own version. Use the two pinned copies:

```sh
python3 -I experiments/offline_batch/check_standby.py \
  --triplebit ./build/triplebit --source ./disposable-source --target ./disposable-copy \
  --journal-graph urn:example:source-journal --cursor-graph urn:example:application-marker \
  --expect-source-version "$source_version" --expect-target-version "$target_version" \
  --expect-stream stream-A --expect-archive "$archive_id" \
  --expect-sequence "$trusted_tail_sequence" --expect-digest "$trusted_tail_digest"
```

Do not infer trusted inputs from the target marker or the transported JSON.
The source's pinned journal must end at the trusted position, not merely
contain it. Each catalog must contain its own designated metadata graph
and not the other's. Once the receiving marker matches the source tail,
the check compares all other graph names, including empty graphs, and
canonical ground triples rather than row counts. It reads at most 16
graphs per catalog and 1,024 business triples per side using the same
bounded export reader as the archive builder. Unsupported RDF terms,
oversized exports and stale pins are errors; no data is silently skipped.

* Exit 0, `aligned`: marker, business graph names, and RDF rows agree.
* Exit 3, `behind`: the marker is on the checked source chain but has
  not reached its tail. Business rows have not been compared.
* Exit 1, `different`: marker, graph names or rows differ. An unreadable
  or unsupported catalog instead produces an error on stderr.
* Exit 4: a pinned version is stale. Inspect the new versions before
  explicitly checking again; the tool never changes the pins itself.

The check writes to neither catalog. Its result applies only to the
two supplied versions; it does not fence writers, verify that a primary
is stopped, grant permission to write to the copy, or perform promotion
or failover. This remains a bounded, local source experiment.

### Rehearse a local read handoff, not a writer promotion

Only use this drill with dedicated disposable catalogs. Keep the verified
anchor unchanged and retain the independently verified digests of each
post-backup event. Stop the fixture's source service and make sure its
writer is no longer running. Export from that pinned source, restore the
anchor into a different directory, and bring the copy up to the trusted
tail with `catch_up.py`. Run `check_standby.py` with both current pins.
If it says `behind` or `different`, fails, or either pin changes, do not
move the reader.

After an `aligned` report, start the existing managed service for the
copy in its default read-only mode on a different loopback address
(port). Point the test client to it explicitly, check the values that
were acknowledged after the backup, and verify that an ordinary update
is refused with HTTP 403. To withdraw the rehearsal, stop only the
copy's service and point the test client back to the unchanged source
reopened read-only at its original pin. The checked journal only covers
its own capture path. Nothing here fences other writers, redirects real
traffic, promotes a writable node, or proves automatic recovery.

The real CLI/HTTP fixture is `python3 tests/offline_read_handoff.py build/triplebit`; it exercises two committed post-backup changes, a
behind copy, matching marker with wrong RDF, and the read-only return
to the unchanged source.

### Read a retained cut when the source path is unavailable

While the source is still usable, rerun the aligned check above with
`--emit-cut` and redirect its output to `retained-cut.json`.
The option emits a cut only when both pinned catalogs are aligned and
all business graphs and rows compared equal. The normal report is
unchanged without it. The cut records both catalog versions, the exact
position, the business graph roster (including empty graphs), and a
SHA-256 over canonical business graph names and rows, not the rows
themselves. The namespace and shape are only for this bounded experiment.

Separately retain the SHA-256 of the exact issued bytes, including the
final newline, while the source and comparison are trusted. Do not take
the expected hash from the file being verified, or calculate it from
that copy after the source is unavailable. A detached hash checks
integrity against what the operator retained; it is not a signature.

```sh
python3 -I experiments/offline_batch/verify_cut.py \
  --triplebit ./build/triplebit --target ./disposable-copy \
  --expect-cut-sha256 "$trusted_cut_sha256" < retained-cut.json
```

The verifier validates the input before opening a catalog, then matches
the target's pinned version, marker, graph roster and actual business
data. It never opens the source, writes to a store, or starts any
service. If it cannot verify the copy, do not serve it as the retained
cut, even if its marker looks familiar. In this fixture there are no
concurrent writers. Describe the results as of the retained cut, not as
current data; there is no fresh comparison to the unavailable source.

A `dataset-restore` of a receiver backup creates a new local catalog
version, even when its data and marker are identical. The old cut does
not attest to that new catalog identity, and its fixed service version
will not start on the restored directory. With the trusted source still
available, compare both pinned copies again and use
`check_standby.py --emit-cut` to obtain a new cut. Retain its exact
SHA-256 separately, then verify it before serving. If the source is
unavailable, keep the original cut unchanged and use the separate
rebuilt-copy comparison below.

If serving the verified copy locally, explicitly use the **target**
version reported by the verifier, not the source's catalog version:

```sh
triplebit-serve ./disposable-copy --binary ./build/triplebit --port 7878 \
  --dataset --dataset-disk-reads --fixed-catalog-version "$verified_target_version"
```

Both startup and every native SELECT/ASK read check that version. Once
the target changes, valid queries fail with HTTP 409 (`stale_dataset`),
not a result from the new version. This opt-in service only exposes
SPARQL SELECT/ASK and liveness, not writes, scoped protocol selectors,
graph export, or exploration. Liveness does not validate the version.
Generic API credentials still apply if configured; restricted graph
profiles are not supported in this mode. It neither holds a catalog
open indefinitely nor fences an independent local writer. Without the
option, the local service retains its existing behavior.

The same `offline_read_handoff.py` drill also moves the disposable
source directory away from its original path. Two previously transferred
post-backup changes remain readable, while a third acknowledged change
left on the source is absent. This simulates an unavailable path;
it does not simulate physical drive or host loss and is not a guarantee
of recovery time, zero data loss, writer promotion, or failover.

### Check delivered materials before creating a recovery copy

With the original source offline, preflight the delivered original
anchor, full genesis-to-cut journal prefix and unchanged retained cut:

```sh
python3 -I experiments/offline_batch/check_delivery.py \
  --triplebit ./build/triplebit --archive-dir ./delivered-anchor \
  --journal ./delivered-journal.json --retained-cut ./retained-cut.json \
  --expect-cut-sha256 "$trusted_cut_sha256" \
  --expect-digest "$trusted_digest_1" --expect-digest "$trusted_digest_2"
```

The hashes must come from your own separately retained evidence, not
from the files being checked. The journal must end exactly at the cut,
with the same source version, stream and archive identity. This rejects
missing or extra events, mismatched source versions and wrong archives.
`delivery_checked` means the inputs match; it does not restore anything,
open a source or target, prove the replayed data, or authorize serving.
After restoring and replaying, verify the new copy as described below.
The normal scope and existing bounds of the offline experiment apply.

### Verify a separately rebuilt copy without the original source

The default verifier still requires the original local target version.
When the source is gone, use a separately retained, verified anchor,
the independently trusted event digests and journal prefix, and the
unchanged retained cut with its detached hash. Restore the original
anchor into a new directory, prepare its receiving marker, and replay
only through the retained position using the commands above. Independently
read the rebuilt catalog's local version. Never take that version from
the old cut or rewrite the old cut to match the rebuilt store.

```sh
python3 -I experiments/offline_batch/verify_cut.py \
  --triplebit ./build/triplebit --target ./disposable-rebuilt \
  --expect-cut-sha256 "$trusted_cut_sha256" \
  --expect-reconstructed-version "$rebuilt_version" < retained-cut.json
```

This read-only comparison requires a distinct local version. It verifies
the catalog at that version, the exact stream/archive/position marker,
all registered business graph names, and the digest of their canonical
ground data. A matching marker alone is insufficient. The
`verified_reconstructed_cut` result identifies both the retained and the
rebuilt versions. If starting a local fixed reader, use the reported
rebuilt `target_version`. This compares data against an earlier trusted
observation; it neither creates a new source attestation nor proves which
processes or storage created the supplied catalog. There is no source
connection, promotion, transport, or automatic failover.

### Rebuild a new private copy from the delivery in one step

When the original source is absent, the same retained anchor, journal
prefix and independent digests can rebuild a new local catalog and verify
it against the exact unchanged cut in one command:

```sh
python3 -I experiments/offline_batch/rebuild_delivery.py \
  --triplebit ./build/triplebit --archive-dir ./delivered-anchor \
  --journal ./journal.json --retained-cut ./retained-cut.json \
  --expect-cut-sha256 "$trusted_cut_sha256" \
  --expect-digest "$trusted_event_1" --expect-digest "$trusted_event_2" \
  --output-parent ./existing-private-recovery-parent
```

The output parent must already exist, be under the operator's control, and
be outside the archive. Preflight runs before creating a new private child.
The command restores only inside that child, seeds a fresh genesis marker,
replays the checked prefix, then verifies the actual catalog data, stream
position and version. Success emits one JSON object with
`status: delivery_rebuilt`, the new `catalog` path and its `target_version`.
Use that path and version if manually starting a fixed local reader. No
existing catalog is opened as a target or overwritten. Original inputs are
untouched.

Rejected runs remove their own incomplete child and emit no success
receipt. An interrupted process or host crash may leave an unreported
copy; do not serve it. The same small, ground-only experiment bounds
apply. Use local, immutable recovery materials. No promotion, source
connection, service startup, or production failover is performed.

### Produce a machine-readable report

To reproduce a machine-readable report of one complete local run:

```sh
python3 tests/offline_read_handoff.py ./build/triplebit --json-report > recovery-drill.json
```

Temporary synthetic catalogs and loopback HTTP only. Standard output
contains a single JSON report on success; progress goes to standard
error. The report identifies the tested native executable by SHA-256.
Elapsed milliseconds are measured with a monotonic clock, including
local process overhead. `source_withheld_to_verified_select` begins
after the source path is removed, includes cut verification and fixed
reader startup, and ends when a real SELECT returns the asserted row.
`fixed_reader_start_to_bound` alone is not a working-read check; the
intervals overlap and should not be summed.

`target_verified_through` comes from the verified cut.
`fixture_acknowledged_not_transferred` records only the deliberately
omitted event proven absent by ASK in this fixture. Neither field
predicts production data loss; these timings are not recovery objectives,
a service guarantee, or evidence of multi-host failover.
