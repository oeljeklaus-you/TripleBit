# TripleBit snapshot v4

All fixed-width integers are unsigned little-endian. Byte counts exclude
padding. The sequential section contains the following records. In v4 an
indexed section follows its checksum.

| Record | Fields |
| --- | --- |
| Header | Nine ASCII bytes `TRIPLEBIT`, one version byte `4`, dictionary term count (`u32`), predicate count (`u32`) |
| Prefix table | Prefix count (`u32`), then a variable-length byte count and the IRI prefix bytes for each entry in ID order starting at 1 |
| Dictionary | In ID order starting at 1, a variable-length prefix ID (0 for no prefix), variable-length suffix byte count, then the suffix bytes |
| Predicate bucket | Predicate ID (`u32`) and distinct triple count (`u64`), then all SO chunks followed by all OS chunks. Buckets have strictly increasing predicate IDs. |
| Chunk | Payload byte length (`u32`) followed by the encoded pairs. Each order contains the bucket's full triple count. Every non-final chunk in each order contains 1,024 rows. |
| Trailer | CRC-32/ISO-HDLC (`u32`) over every preceding byte |

IRI prefixes contain the opening angle bracket through the last slash.
Concatenate the prefix and suffix to reconstruct the original lexical term.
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

## V4 disk index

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

## Compatibility

| Snapshot version | Dictionary on disk | Triple orderings on disk | Current reader |
| --- | --- | --- | --- |
| v1 | Full lexical terms with `u64` lengths | SO | Reads SO and reconstructs OS |
| v2 | Full lexical terms with `u64` lengths | SO and OS | Reads and validates both orders |
| v3 | IRI prefix table and lexical suffixes | SO and OS | Reads and validates both orders |
| v4 | Same as v3 plus an indexed dictionary | SO and OS | Supports eager and bounded disk reads |

The eager reader also accepts the original seven-byte signature `TRIPBIT`
on v1–v3 snapshots. Builds, saves and checkpoints write v4. An edit can
log changes over an older base format. Use `triplebit pack old.tb new.tb`
to export the committed graph as a standalone v4 file.

## Publication and recovery

Each effective commit publishes one immutable segment under
`graph.tb.wal/`. It writes the segment to a private temporary file, syncs
it, atomically renames it to its sequence name and syncs the WAL directory
before returning success. The base snapshot is untouched. Recovery replays
published segments in increasing sequence order. It ignores unpublished
temporary files and rejects corrupted segments or sequence gaps.

The segment format is eight ASCII bytes `TBWAL001`, a little-endian
`u64` sequence and a `u64` batch count. Each batch contains a `u8`
operation (1 for insert, 2 for delete), a `u64` byte length and the
effective lexical triples in N-Triples form. A little-endian `u32`
CRC-32 covers the segment up to the checksum. Each base generation starts
at sequence 1. The segment name identifies the base by filesystem device,
inode, byte size and nanosecond modification timestamp.

Readers take a shared directory lock while capturing their snapshot plus
committed segments. Existing readers retain that view. Writers and
checkpoints take an exclusive lock. An explicit write transaction checks
that its base generation and last committed sequence still match at
commit. A conflict aborts the transaction.

`checkpoint` writes and syncs the recovered graph as a new v4 snapshot,
renames it over the base and syncs the parent directory. It then removes
the checkpointed segments. If the process stops before replacement,
recovery finds the previous base and its WAL. If it stops after replacement
and before cleanup, the new base generation ignores the old segments.
A directory sync error after a rename leaves the outcome uncertain.
Reopen the database to establish what is visible before retrying.

Use `pack` for a portable copy, or take the database offline and
checkpoint before copying the base. The live base and its WAL must remain
together. This format assumes a local filesystem with advisory locks,
atomic rename and file and directory sync.
