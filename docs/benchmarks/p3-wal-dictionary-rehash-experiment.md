# WAL dictionary rehash experiment (not retained)

The candidate rebuilt the private scratch hash table before replacing the old
one. The first two growth steps used a fixed 512-ID table (2 KiB), and old
term metadata was read in chunks of 64 records at all growth sizes. Larger
tables retained the checked file-backed probes. Combined fixed stack scratch
was 3,584 bytes, within the existing 4 KiB scratch I/O bound. No durable
format, acknowledgement, graph layout or charged overlay limit changed.

Native paired experiment: the [same 65,536-point workload](p3-wal-dictionary-packed-experiment.md)
with checkpoint16 and accumulating arms in ABBA order, identical initial
and final data, 128 recorded writes and exact reads per arm. All 1,024
receipts, 1,024 reads and final 65,672 quads matched exactly. Whole native
round-trip p50/p95 in milliseconds:

| Mode | Arm | Write | Read |
|---|---|---:|---:|
| checkpoint16 | Base 1 | 2.127/3.364 | 1.379/3.217 |
| checkpoint16 | Candidate 1 | 2.244/4.513 | 1.403/2.742 |
| checkpoint16 | Candidate 2 | 2.136/5.162 | 1.375/3.785 |
| checkpoint16 | Base 2 | 2.110/3.680 | 1.240/1.983 |
| accumulating | Base 1 | 8.652/21.438 | 6.640/16.653 |
| accumulating | Candidate 1 | 8.365/18.025 | 6.752/16.848 |
| accumulating | Candidate 2 | 8.586/19.982 | 7.035/15.076 |
| accumulating | Base 2 | 9.640/19.137 | 8.467/18.448 |

The accumulating write medians improved, but shallow write tails worsened
and accumulating tails were mixed. To test actual service behavior, run the
same binaries with an identical installed HTTP wheel, CPU affinity 4–7,
65,536 static points, 20 offered recorded writes/s and two readers each 8/s,
60 seconds per arm, WAL threshold32, receipt quota4096. ABBA, common seed.
Due-to-completion p50/p95 milliseconds:

| Trial | Arm | Writes | Reads | Write | Read | Final WAL depth |
|---|---|---:|---:|---:|---:|---:|
| 0 | Base | 969/1200 | 960/960 | 53.959/138.688 | 52.391/120.657 | 583 |
| 0 | Candidate | 988/1200 | 958/960 | 38.864/129.310 | 48.719/112.838 | 602 |
| 1 | Candidate | 1094/1200 | 960/960 | 37.312/111.032 | 41.959/85.535 | 42 |
| 1 | Base | 1126/1200 | 960/960 | 34.713/104.267 | 36.458/75.840 | 86 |

All 4,177 acknowledged writes and 3,838 completed reads were verified, with
exact reopened RDF for each set of completed slots. Both pairs have unequal
work and RDF digests; they are not matched latency comparisons. The first
candidate arm completed 19 more writes but two fewer reads; the second
completed 32 fewer writes and had worse write and read tails. The experiment
does not justify a performance change. **Product changes were reverted.**
The candidate passed engine, 71 CLI and installed HTTP regression. Retain
the independent bounded collision, exact 75%-growth-boundary, pinned prefix,
term spelling and absent-lookup regression, including larger file-backed
tables.

[Native observations](p3-wal-dictionary-rehash-native.jsonl) and
[HTTP observations](p3-wal-dictionary-rehash-http.jsonl).
