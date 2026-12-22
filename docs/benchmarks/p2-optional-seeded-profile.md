# Reuse the seeded binding of a disk OPTIONAL match

For a single plain unfiltered triple pattern without correlation or
anonymous variables, the matched disk row already contains the entire
left binding. Reusing it avoids copying and merging a second map for
every successful OPTIONAL. The general path remains in use for filters,
anonymous variables, correlation and other algebra.

## Measured scope

A Linux/ext4 synthetic fixture with 294,912 triples, 2,048 exact CLI rows
and 1,024 matching / 1,024 unbound OPTIONAL results. Both binaries read
the same immutable snapshot with a 64 MiB workspace. The old engine is
the fixed-term OPTIONAL cache introduced at `ab2fc52`. Each arm has eight
fresh CLI processes, in reversed engine order (32 observations). All
rows, including unbound tags and duplicate multiplicity, matched exactly.
The snapshot SHA-256 is unchanged.

| Order | Old / new median wall ms | Old / new median child CPU ms | Old / new median OPTIONAL phase ms |
|---|---:|---:|---:|
| old, new | 412.296 / 271.361 | 411.355 / 261.527 | 2.656 / 0.636 |
| new, old | 260.833 / 255.007 | 254.227 / 251.201 | 1.195 / 0.717 |

The algebra workspace high-water mark was **1,015 → 708 bytes** in
every trial (30.2% lower for this query's measured allocations only).
Index operations did not change: 2,050 cursor opens, 3,072 candidate
rows, 1,026 disk reads, 330,745 decoded bytes. Both orders reduced the
instrumented OPTIONAL phase, but the overall timing magnitude varies.
The measurement is not process RSS, a tail latency result, or a general
throughput claim. See [per-sample measurements](p2-optional-seeded-profile.json).

Reproduce using the exact two binaries and an empty working directory:

```sh
python3 tests/benchmark_optional_seeded_profile.py /path/to/work \
  /path/to/old/triplebit /path/to/new/triplebit
```

The script records raw CLI profiles and child CPU deltas as JSON lines,
then verifies that the snapshot is unchanged.
