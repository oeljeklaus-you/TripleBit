# Installed backup/restore under a bounded file-size fault

This is a synthetic, Linux-only recovery qualification, not physical disk-full,
power-loss, or production workload evidence. No product source or configuration
changes. The exact standard installed v0.14.0 candidate was built from
`0b95865`; native SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`,
archive SHA-256 `2e1aaf846142a27679dfe89651db0cde0780b9fe08f780ab35124c1fff97f4ea`,
wheel SHA-256 `061b8f5b0ca31c3cbcbf58e36b78fa1027ac797cd3a98d37a5f1f9b2a1e6ec29`.
Debian x86-64, glibc 2.41, installed Python wheel, `MALLOC_ARENA_MAX=2`.
The product native and service source are unchanged at `4db76b1`.

## Independent scenario

- Generate 1,100 deterministic synthetic named-graph triples, one default
  triple and one registered empty named graph. Largest snapshot 1,342,389
  bytes. Use an authenticated installed service and require fenced receipts.
- One accepted two-graph write produces active WAL and a durable receipt.
  Start a native backup with that exact catalog version. The test-only
  interposer, scoped to this single child, forwards the actual backup
  `started` progress record after the reader pin/version/receipt checks,
  then waits on a private pipe. This is not a timing sleep or a production
  hook; see `write_dataset_copy` in [snapshot.cpp](../../src/storage/snapshot.cpp).
- While the backup is pinned, accept three more fenced two-graph transactions,
  verify every original receipt and the version advance, then release it.
  The child alone has process-level `RLIMIT_FSIZE=524288` bytes (SIGXFSZ
  ignored to observe the kernel EFBIG error). No filling or mounting the
  host disk. The small graphs copy; the larger snapshot fails.
- Require exit 1 and explicit `File too large`, no success receipt or
  publishing/complete phase, no published destination or owned staging
  survivor. Reopen the actual installed service, verify all four receipts
  and all expected RDF. Make an uncapped version-pinned backup, verify its
  archive identity, then exercise the same per-file cap on restore.
- Failed restore must leave the archive byte-identical and no published
  target or staging survivor. Uncapped restore has a new catalog identity
  and preserves the three graph names, exact 1,109 quads and four receipts.
  An exact replay of a prior request returns the same receipt without a
  new commit; a fresh ID with stale pin returns typed 409
  `stale_write_catalog` and that ID is independently absent.

## Results

Two fresh executions of the final reproducer both passed. In **each**,
three transactions committed while the older backup was pinned, and both
faulted operations failed exactly after copying two of three graphs. All
four accepted receipts and 1,109 quads were verified on reopen and
restore; both exact RDF digests matched
`7ff1160894969d1b49d2a20f2d813f19c05a6ec6732357328e5a52d3f40212e6`.
Final disposable fixture sizes were 5,213,350 and 5,213,341 bytes; these
are observed sizes, not a hard aggregate allocation limit or an RSS cap.
The helper limits each faulted output file and runs under a 90-second
external timeout, with at least 1 GiB free in a private temporary directory.
It does not simulate physical ENOSPC, concurrent write saturation, storage
device failure, or measure RPO/RTO for a real application.

[Raw JSONL (gzip)](p3-installed-backup-fsize.jsonl.gz):
gzip SHA-256 `feb4b6bf849ae5123f79c1ce9b9f6c61632263506e8a87d1bfde8f68911d37b0`;
decoded SHA-256 `fbcc59add34013ae81f1c3431a411145a565a4585806a4833917ea9f7b3214fe`.

Reproduce only with an installed candidate wheel in a fresh environment,
the matching installed executable and launcher, a compiler, and an
existing scratch directory reserved for disposable test data:

```sh
timeout 90s env MALLOC_ARENA_MAX=2 "$INSTALLED_PYTHON" \
  tests/installed_backup_fsize.py "$NATIVE" "$LAUNCHER" \
  --expected-sha "$NATIVE_SHA256" --scratch "$DISPOSABLE_SCRATCH"
```

The [harness](../../tests/installed_backup_fsize.py),
[gate](../../tests/installed_backup_fsize_gate.c) and
[process limit shim](../../tests/installed_backup_fsize_exec.py) are opt-in
test helpers only, not a product fault-control endpoint. This complements
the existing [isolated real ENOSPC](../../tests/managed_enospc.py)
and [recorded HTTP ENOSPC](../../tests/installed_http_enospc.py) drills.
