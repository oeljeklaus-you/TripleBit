# TripleBit snapshot v5

All fixed-width integers are unsigned little-endian. Byte counts exclude
padding. The sequential section contains the following records. An indexed section follows its checksum in v4 and v5.

| Record | Fields |
| --- | --- |
| Header | Nine ASCII bytes `TRIPLEBIT`, one version byte `5`, database identity record, dictionary term count (`u32`), predicate count (`u32`) |
| Prefix table | Prefix count (`u32`), then a variable-length byte count and the IRI prefix bytes for each entry in ID order starting at 1 |
| Dictionary | In ID order starting at 1, a variable-length prefix ID (0 for no prefix), variable-length suffix byte count, then the suffix bytes |
| Predicate bucket | Predicate ID (`u32`) and distinct triple count (`u64`), then all SO chunks followed by all OS chunks. Buckets have strictly increasing predicate IDs. |
| Chunk | Payload byte length (`u32`) followed by the encoded pairs. Each order contains the bucket's full triple count. Every non-final chunk in each order contains 1,024 rows. |
| Trailer | CRC-32/ISO-HDLC (`u32`) over every preceding byte |

IRI prefixes contain the opening angle bracket through the last slash.
Concatenate the prefix and suffix to reconstruct the stored term.
Dictionary variable-length integers use unsigned LEB128, with the high bit
set on continuation bytes and a maximum of ten bytes per value.

A pair has two consecutive runs. Each byte holds seven integer bits, least
significant first, and an endpoint role bit. All bytes in the first run have
the subject role bit clear. The second run has the object role bit set. The
first run encodes the subject ID. The second encodes the signed delta
`object − subject` as `2 × delta` for nonnegative deltas and
`−2 × delta − 1` for negative deltas. An OS chunk uses the same
rule with the roles swapped and an object-relative delta. Each run uses
one to five bytes. The final digit of a multi-byte run is nonzero.

The eager reader checks the signature, format version, count and length
bounds, valid ID ranges, strictly sorted unique pairs, exact chunk consumption,
agreement between the two orders and the checksum. It rebuilds chunk boundaries,
the fitted ID–Chunk index, lookup offsets and auxiliary predicate indexes. The
checksum detects accidental corruption. The format provides no authentication.

The v5 identity record contains two `u64` words for the database ID,
a `u64` generation, and their CRC-32 (`u32`). Builds and restores create
a fresh ID at generation 1. A checkpoint keeps the ID and advances the
generation. The top bit of the generation marks portable backups.

## Disk index

Six contiguous tables follow the sequential CRC. Their records contain the
fields below as `u64` values followed by a record CRC-32 (`u32`).

| Table | Ordering and fields |
| --- | --- |
| Terms | ID order starting at 1. Prefix offset, prefix size, suffix offset, suffix size, lexical CRC-32. A zero prefix size means absent. |
| Lexical lookup | One term ID per record, sorted by reconstructed lexical bytes. |
| Predicate buckets | Increasing predicate ID. Predicate ID, triple count, first SO chunk index, first OS chunk index. |
| Chunks | Bucket order, SO before OS. Minimum key, maximum key, encoded payload offset, byte length, payload CRC-32, row count. |
| Outgoing postings | Sorted by subject ID then predicate ID. Subject ID, predicate ID, degree. |
| Incoming postings | Sorted by object ID then predicate ID. Object ID, predicate ID, degree. |

The 124-byte footer contains the sequential section's end offset, total
triple count, then an offset and record count for each of the six tables.
These fourteen `u64` values are followed by their CRC-32 (`u32`) and
the eight ASCII bytes `TBDISK04`. Offsets are relative to the start of the
file. Table indices are zero-based. The term and chunk tables point into the
sequential section, so the encoded graph is stored once.

Bounded opens validate the header and footer. Lookups validate index records
and payloads as they read them. An eager open checks the full sequential
section and cross-validates the two triple orders. An already-open disk
reader pins the inode across atomic replacement.

## Predicate statistics

Running `triplebit analyze graph.tb` scans the committed snapshot and WAL to count rows,
distinct subject and object IDs, and the most frequent ID and its degree on
each side of every predicate. The command writes a checksummed sibling file
with the suffix `.stats` by atomic rename. The database identity,
generation and committed WAL sequence bind it to one immutable read view.
Eager and bounded EXPLAIN report distinct counts and peak degrees for fixed
predicates. Bounded opens reserve at most one sixteenth of their workspace for
the table and preserve the minimum query workspace. Readers fall back to their
ordinary estimates when statistics are missing, stale, damaged or too large.
Run the command again after updates or checkpointing to refresh the estimates.

## Compatibility

| Snapshot version | Dictionary on disk | Triple orderings on disk | Current reader |
| --- | --- | --- | --- |
| v1 | Full lexical terms with `u64` lengths | SO | Reads SO and reconstructs OS |
| v2 | Full lexical terms with `u64` lengths | SO and OS | Reads and validates both orders |
| v3 | IRI prefix table and lexical suffixes | SO and OS | Reads and validates both orders |
| v4 | Same as v3 plus an indexed dictionary | SO and OS | Eager reads. Disk opens check the legacy dictionary and require an upgrade when aliases need merging. |
| v5 | Indexed canonical terms and a persistent database identity | SO and OS | Eager and bounded disk reads |

The eager reader also accepts the original seven-byte signature `TRIPBIT`
on v1–v3 snapshots. It replays legacy WAL over the original lexical
dictionary before canonicalizing aliases. Builds, saves and checkpoints
write v5. An edit can log changes over an older base format. Use
`triplebit pack old.tb new.tb` to migrate to a v5 snapshot.

## Bounded bulk build

`triplebit build input.nt graph.tb --memory-mib 8` reads N-Triples from a
file or standard input and uses external sorts to build the v5 dictionary,
both triple orders and both posting indexes. The dictionary assigns IDs in
canonical lexical order and writes full terms with prefix ID zero. This can
increase snapshot size when many IRIs share a prefix. Triple Matrix chunks
still use the same encoding.

`Store::build_snapshot(input, path, budget)` exposes the same operation
in C++. The minimum bounded workspace is 128 KiB. Temporary disk use
grows with input size, and a single very long term may require a larger
budget. The budget covers build workspace and excludes process overhead
and the caller's input stream buffers. A build publishes the synced
snapshot atomically under the directory lock after all indexes are
written. Open readers keep their previous snapshot.

## Publication and recovery

An effective v5 commit writes and syncs a transaction segment under
`graph.tb.wal/`. It renames the segment to its sequence name and syncs the
WAL directory. It then writes and syncs a new commit head, replaces the
old head atomically, and syncs the directory before returning success.
Readers replay sequences 1 through the committed head. They ignore
temporary files and segments beyond the head. A missing referenced
segment, a checksum failure, or a generation mismatch causes an error.

New segments start with eight ASCII bytes `TBWAL002`, a `u64` generation
key length, the generation key bytes, a `u64` sequence and a `u64` batch
count. Each batch contains a `u8` operation (1 for insert, 2 for delete),
a `u64` byte length and the canonical triples in N-Triples form. A
`u32` CRC-32 covers the preceding segment bytes. The head contains ASCII
`TBHEAD01`, database ID high and low words, generation and committed
sequence as `u64`, and their CRC-32 including the magic. The snapshot
identity determines the v5 generation key. Legacy bases keep the original
file-derived generation and accept `TBWAL001` records.

Readers take a shared directory lock while capturing their snapshot plus
committed segments. Existing readers retain that view. Writers and
checkpoints take an exclusive lock. An explicit write transaction checks
that its base generation and last committed sequence still match at
commit. A conflict aborts the transaction.

`checkpoint` writes and syncs the recovered graph as a new v5 generation,
renames it over the base and syncs the parent directory. It then removes
the checkpointed segments. If the process stops before replacement,
recovery finds the previous base and its WAL. If it stops after replacement
and before cleanup, the new base generation ignores the old segments.
Retrying the checkpoint validates the replacement's sequential checksum
and syncs its parent directory before removing retired WAL files for the
same database ID. If the active generation has no committed segments,
checkpoint also reclaims its staged transaction segments. Cleanup with no
committed changes leaves the base snapshot byte-for-byte intact. Future
generations and files outside that database's WAL naming scheme are
preserved.
A directory sync error after a rename leaves the outcome uncertain.
Reopen the database to establish what is visible before retrying.

With `--memory-mib`, checkpointing uses the committed WAL overlay and
streams the v5 base. Existing term IDs and dictionary prefix records
are preserved. New terms extend the dictionary, and the merged
predicate data and indexes are written in v5 format before publishing
the new generation.

## Backup, restore and verification

`triplebit backup live.tb backup.tb` verifies the source and exports a
single portable snapshot containing the committed WAL state.
`triplebit verify file.tb` checks the sequential snapshot, cross-checks
all disk index tables and checks the committed WAL.
`triplebit restore backup.tb new.tb` verifies the backup, assigns a new
live identity and publishes it to a new path. Backup and restore preserve
existing destination files. These commands currently load the graph into
memory.

Use the backup command for transfers. A v5 live snapshot and its complete
WAL can be relocated together while offline. Removing the entire sidecar
directory from a live database can make the base appear clean because
the committed head resides in that directory. A bare live snapshot cannot
be restored as a backup archive. This format assumes a local filesystem
with advisory locks, atomic rename and file and directory sync.

## Managed WAL is not a replication stream

A managed write may create multiple graph-specific WAL components. They
become visible as one transaction when the dataset's committed `HEAD`
references them together. A physical component, a per-graph sequence,
or the presence of a file does not establish a committed cross-graph batch.

[The installed recovery drill](../tests/backup_read_takeover.py) uses one
acknowledged update touching the default graph and a named graph. Each
graph gains one WAL component, but both changes are visible in the same
committed catalog. A checkpoint clears the WAL counts and changes the
catalog version while preserving the same exported RDF. Managed backups
materialize that view; backup and restore assign new archive/catalog IDs
and graph identities. A source version pin is rejected by the restored
catalog even though it preserves the expected RDF. Use the restore
receipt to verify that target's own version, not to resume source WAL.

A first logical replay experiment would need a separately ordered source
lineage and complete committed batches, not copied physical WAL. It
must bind to a verified baseline and reject gaps, wrong predecessors, or
unsupported graph/blank-node operations before mutation. A duplicate
must not apply again, and interruption recovery must not advance the
receiver's replay position without publishing the whole batch. If
required history is gone, require a fresh verified backup. This is an
acceptance boundary, not an available replication protocol.
