# Managed write receipt pages

Recorded writes on datasets with a permanent reader lock use a paged
catalog (`TBDSET05`). Pure graph writes to a dataset that has never used
recorded writes do not opt into this format. Existing `TBDSET04` inline
catalogs remain readable; their next successful new recorded write converts
them if a permanent reader lock is available. A duplicate does not change
the catalog version or format.

Each leaf contains at most 32 sorted, unique IDs in at most 8 KiB. The
committed catalog stores inclusive leaf ranges, expected checksums, and
an aggregate count. A new write changes only its destination leaf or splits
it into two. Leaf files are immutable and synced before the atomic graph
and receipt catalog publication. An interruption before the catalog switch
can leave obsolete files, never a visible committed receipt.

Receipt lookups select a leaf from the pinned catalog. A missing or corrupt
referenced leaf is an error, not a receipt miss. Graph-only reads and aggregate
usage can use catalog metadata without reading all leaves. Full verification,
backup, and vacuum validate the referenced leaves. Vacuum reclaims only
unreferenced owned files under the existing exclusive writer and reader locks.

Backup selects the self-contained format from the number of **retained**
receipts: `TBDBAK03` for 1–1,024 and `TBDBAK04` for 1,025–4,096. A
receipt-free backup is unaffected. Restore of a larger archive stages its
pages and syncs their directory before publishing the new live catalog.
A restored historical snapshot cannot prove that an absent request never
committed; SDKs must not automatically retry a miss.

Admission for new recorded writes defaults to 1,024 per dataset. The operator
can explicitly raise it to 4,096 or restore the default:

```sh
triplebit dataset-write-receipt-limit /path/to/dataset 4096
triplebit dataset-write-receipts /path/to/dataset
triplebit dataset-write-receipt-limit /path/to/dataset 1024
```

Unreleased source also supports an explicit reviewed catalog fence:

```sh
triplebit dataset-write-receipts /path/to/dataset
# Inspect the returned version, used and limit before deciding.
triplebit dataset-write-receipt-limit /path/to/dataset 4096 --expect-version REVIEWED_TOKEN
```

The version is checked under the catalog publication lock, before quota
changes or accepting a no-op. A changed catalog exits 4 without a quota
result or file mutation, even if the desired limit now matches. Refresh and
review the current usage before making another decision. A matching
same-limit request keeps the existing version. Omitting the flag retains
the legacy unconditional behavior; the quota values, receipt retention,
and restore defaults remain unchanged. This is a local operator CLI/C++
API fence, not an HTTP mutation endpoint. See the
[exact local qualification](benchmarks/p3-receipt-quota-fence-qualification.md).

The selection is published with the same catalog lock used by recorded writes
and applies to all services opening that dataset; it does not enable the
optional recorded-write protocol. Expanded mode uses `TBDSET06`, so older
readers reject it even before any receipt is committed. Returning to 1,024
keeps all prior receipts; if the stored count is above the limit the remaining
capacity is zero. Existing IDs can be confirmed again without rewriting graph
data, a mismatched payload still conflicts, and ordinary unrecorded graph
writes are unaffected. Rebackup uses the retained count, not the admission
limit. Restore never carries over an expanded quota: explicitly select it
again if desired. There is no eviction, expiry, or ID recycling.

Older readers can verify and restore compatible inline archives through
1,024 receipts, but do not support the new large archive or a larger live
catalog. Use a compatible reader for larger archives; do not overwrite a
live catalog or discard receipts to downgrade.

Run `make test` and `python3 tests/http_service.py build/triplebit` for
storage and HTTP regression coverage. The separate qualification uses the
candidate executable and the earlier paged-receipt executable (through
1,024, before large archive support; for example commit 43b4bbd):

```sh
python3 tests/receipt_capacity_qualification.py /path/to/candidate /path/to/baseline
```

It checks the default, operator quota changes observed by two live services,
the 1,024/1,025 archive boundary, restore/rebackup at 4,096, and unchanged graph
rows on duplicate replay.
