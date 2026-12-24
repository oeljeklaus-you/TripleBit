# Portable slicing-by-eight for IEEE CRC-32

2026-12-24 UTC+08. Baseline `00a932f`. Replace the sequential
bytewise IEEE CRC-32 checksum update with eight portable table slices,
using the very same reflected polynomial, initial value, final
complement and streamed byte order. No host-endian or alignment
assumptions, new external dependency, accepted checksum format, or
durability policy change. Long reads and writes may process eight bytes
per step; tails retain the original one-byte recurrence.

## Full catalog verification and export

One immutable million-point synthetic seed plus 16 epoch triples,
same persisted bytes and same CLI build options, ABBA, three samples
per arm per operation. Every full `dataset-verify` succeeded.
Every `dataset-export ... nquads` returned 1,000,016 lines,
42,778,378 bytes and identical SHA-256
`882f72ccf8372e2c2ff17850188b3c6fff698e5d4aa13a1e4c026026275cb343`.
Wall time and process user+system CPU time medians (seconds):

| Arm | Verify wall / CPU | Export wall / CPU |
|---|---:|---:|
| baseline A | 11.922 / 11.891 | 10.553 / 10.479 |
| candidate A | 6.075 / 6.062 | 5.102 / 5.084 |
| candidate B | 8.021 / 7.987 | 6.518 / 6.415 |
| baseline B | 7.516 / 7.455 | 9.937 / 9.596 |

Export median is 51.7% and 34.4% lower in the two orders. Verification
improved in the first order but was 6.7% slower in the reversed
order. Substantial shared-host drift affects both CPU and wall time;
this is a repeatable improvement for the measured export, not proof
of a universal verification, query or write-speed increase.
This preliminary timing used the same checksum block in the isolated
candidate; the final source moves it to an internal header and adds
the direct regression. The checksum kernel test and cross-binary
format compatibility test distinguish computation from other stages.

[Raw export/verification timing](p3-portable-crc-slicing-export.jsonl).

## Independent checksum kernel and compatibility

The isolated kernel uses exactly the former scalar table recurrence and
the final product header, over the same unaligned 64 MiB per arm.
ABBA per chunk size; all 24 checksums are exactly 4,080,953,009.
Wall milliseconds (baseline A → candidate A, then candidate B ←
baseline B):

| Chunk bytes | Baseline A | Candidate A | Candidate B | Baseline B |
|---:|---:|---:|---:|---:|
| 8 | 252.30 | 118.84 | 68.37 | 254.36 |
| 32 | 318.38 | 49.96 | 47.97 | 264.24 |
| 512 | 305.41 | 65.98 | 49.06 | 355.00 |
| 4,096 | 614.57 | 60.64 | 46.38 | 236.59 |
| 65,536 | 311.39 | 71.24 | 52.30 | 326.62 |
| 1,048,576 | 292.86 | 44.00 | 48.66 | 322.86 |

All paired kernel arms improve (roughly 2.1–10.1x; large variance
in some scalar samples); these are checksum-only timings, not database
speedups. [Raw checksum kernel observations](p3-portable-crc-slicing-kernel.jsonl).
Reproduce with:
```sh
c++ -O2 -std=c++20 -Isrc tests/benchmark_crc32.cpp -o /tmp/benchmark_crc32
/tmp/benchmark_crc32
```

The final production executable reverified the million-point original
seed and reproduced its exact export SHA-256. Cross-version tests
created and wrote with the scalar binary, read and wrote with the
sliced binary, checkpointed using sliced and reopened/wrote using
scalar, and verified both reject a damaged active snapshot and a
damaged committed WAL checksum without mutating HEAD. Restoring each
component recovered the exact same result. Run:
```sh
python tests/storage_crc_compatibility.py OLD_TRIPLEBIT NEW_TRIPLEBIT
```
Native engine (including independent bit-at-a-time reference,
unaligned short inputs and 32 arbitrary 1 MiB split paths), 71 public
CLI commands, actual guarded HTTP/Python SDK and installed full HTTP
regressions passed. No on-disk change or relaxed corruption checks.
