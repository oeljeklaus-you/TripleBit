# TripleBit snapshot v3

All fixed-width integers are unsigned little-endian. Byte counts exclude
padding. A snapshot contains exactly the following records.

| Record | Fields |
| --- | --- |
| Header | Nine ASCII bytes `TRIPLEBIT`, one version byte `3`, dictionary term count (`u32`), predicate count (`u32`) |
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

On open, the reader checks the signature, format version, count and length
bounds, valid ID ranges, strictly sorted unique pairs, exact chunk consumption,
agreement between the two orders and the checksum. It rebuilds chunk boundaries,
the fitted ID–Chunk index, lookup offsets and auxiliary predicate indexes. The
checksum detects accidental corruption. The format provides no authentication.

## Compatibility

| Snapshot version | Dictionary on disk | Triple orderings on disk | Current reader |
| --- | --- | --- | --- |
| v1 | Full lexical terms with `u64` lengths | SO | Reads SO and reconstructs OS |
| v2 | Full lexical terms with `u64` lengths | SO and OS | Reads and validates both orders |
| v3 | IRI prefix table and lexical suffixes | SO and OS | Reads and validates both orders |

The reader also accepts the original seven-byte signature `TRIPBIT` on v1,
v2 and v3 snapshots. Every save and effective edit writes v3 with the
`TRIPLEBIT` signature. Opening a snapshot and applying a batch that changes
no triples both preserve its bytes. Files written with the new signature
require the renamed library or CLI.

## Publication and recovery

Publishing writes a private temporary file in the destination directory,
flushes the stream, syncs the file, closes it, atomically renames it over the
destination, then syncs the directory. Readers opening concurrently with a
successful rename see a complete old or new file. A previously opened Store
retains its in-memory graph. Cooperating writers use an advisory lock on the
directory. An edit holds the lock from opening the current version through
publication of the replacement.

Input errors and I/O errors before rename leave the destination unchanged.
A directory sync error occurs after publication and is reported even when the
destination already names the replacement. If that happens, reopen the
destination to establish its visible state before retrying. The format
detects corrupt input on open, with no automatic repair of damaged snapshots.
