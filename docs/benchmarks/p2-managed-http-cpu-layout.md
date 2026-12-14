# P2: CPU placement during managed HTTP reads and writes

This Linux-only loopback probe asks whether reader tail latency changes when
one durable writer shares the reader CPU versus running on a different CPU.
It uses the same single Endpoint, binary, Python release wheel, worker counts,
and fixed request schedule in both cases. It does not add a server setting or
change commit, fsync, or backpressure.

## Reproduce

Use the native binary and Python wheel from the same release. Verify the
downloads against the release checksums and install that wheel in a dedicated
virtual environment. Choose three available logical CPUs that Linux reports
on different cores: reader, isolated writer, and HTTP/client control. The
preflight also needs the first two CPUs to sustain work simultaneously.
On a VM those are guest core IDs, not proof of independent physical cores.
Set `TMPDIR` to a directory on the local filesystem you want to measure.
For example, with CPUs 0, 1 and 2:

```sh
TMPDIR=/path/to/local-scratch /path/to/venv/bin/python \
  tests/benchmark_managed_http_cpu_layout.py /path/to/triplebit \
  --wheel /path/to/triplebit_http-0.13.0-py3-none-any.whl --cpus 0 1 2 > cpu-layout.json
```

`--binary-sha256` optionally checks the extracted native executable against a
recorded digest. The probe reports hashes of both inputs and checks that the
imported package sources match the supplied wheel. `--smoke` uses a much
smaller fixture and one short order for correctness only.

The probe creates a disposable seed with the same fixture helper as the
[matched WAL load](p2-managed-http-mix.md#equal-offered-load):
16,384 points and 512 durable WAL segments on one named graph, with a default
and registered empty graph. Each profile copies the same initial bytes.
Three readers offer two witness queries per second each. The mixed profiles
add one bounded durable DATA write per second and one RDF receipt for every
acknowledged write. The 30-second profiles run in forward order
idle/shared/split, then reverse order. There is no automatic retry or
checkpoint during a window. The third CPU is reserved for the benchmark
controller and HTTP layer; the Endpoint execution thread and native child
are pinned together in both profiles. The harness checks the actual native
worker affinity and rejects a worker change during a measured window.

Every case reopens and verifies graph names, WAL depth, all RDF points,
last witnessed version, and acknowledged receipts. Compare the latency
distributions only when `matched_load` is true. Missed slots, busy
responses or other incomplete work make it false; an unknown write outcome
aborts rather than guessing whether it persisted. Read p95 is based on the
180 completed queries in each full window, not just a subset that finished
quickly. With 30 mixed writes per window, median and maximum are descriptive;
there is no write p95 or p99 claim. The JSON includes measured worker queue
and service time separately; service includes more than on-CPU execution.

## Representative v0.13.0 sample

The original local diagnostic used AMD EPYC 7763 guest CPUs and ext4, copying
the same equivalent prebuilt synthetic seed between arms. It is a prior
sample, not output claimed for every run of this packaged command. All six
windows completed all 180 reads. Both orders' mixed profiles each confirmed
all 30 writes with no refusals, missed slots or unknown outcomes. Reopen
matched 16,392 quads at 512 WAL segments idle and 16,422 quads at 542 WAL
segments mixed, with every acknowledged receipt.

| Order | Placement | Read p95 from due time (ms) | Read worker service p95 (ms) | Read worker queue p95 (ms) | Write median from due time (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Forward | Idle | 17.216 | 14.907 | 0.274 | — |
| Forward | Shared | 32.593 | 26.623 | 0.389 | 140.033 |
| Forward | Split | 19.803 | 16.515 | 0.327 | 130.290 |
| Reverse | Split | 18.874 | 15.850 | 0.356 | 127.169 |
| Reverse | Shared | 31.133 | 28.108 | 0.404 | 140.773 |
| Reverse | Idle | 24.410 | 21.033 | 0.339 | — |

Separating the writer lowered mixed read p95 by about 39% in both orders.
The measured change was larger in worker service than in the small internal
queue. The idle p95 also varied, so the result does not imply that mixed
traffic is faster than idle. This experiment gives the split workers an
additional execution CPU; it does not isolate all memory or filesystem
effects, establish a throughput limit, or recommend a production layout.

## Checkpoint timing with split workers

Two follow-up diagnostics used the released v0.13.0 native executable and
Python wheel on the same kind of local Linux/ext4 synthetic fixture. The
reader and writer stayed on separate guest CPUs throughout. The commands
above do not run these two diagnostics.

- **Checkpoint before measuring:** Both cases started with the same RDF.
  One retained 512 WAL segments; a normal checkpoint compacted the other
  to zero before any timed traffic. In two opposite orders, each 30-second
  window completed all 180 reads and all 30 durable writes. Reopen verified
  the same 16,426 quads and all acknowledged writes. Read p95 fell from
  21.925 to 6.772 ms and from 21.305 to 6.460 ms. The checkpoint also rewrote
  the base, and its own cost is outside these numbers.
- **Checkpoint during traffic:** Both cases started with 512 WAL segments,
  and all 360 reads completed in each 60-second window. Each control
  confirmed all 60 writes. In both orders, the checkpoint crossed one write
  request, which returned HTTP 409 `conflict`; 59 writes were confirmed and
  all 59 survived reopen. The checkpoints took 177 and 210 ms of CLI wall
  time. Only one successful read crossed each checkpoint, too few for an
  overlap p95. Because the cases confirmed different numbers of writes,
  their latency distributions are not an equal-completion comparison.

The [timed checkpoint probe](p2-managed-http-mix.md#one-timed-checkpoint-amidst-fixed-http-traffic)
documents how the harness accounts for conflict and recovery. These local
samples do not establish a production maintenance schedule.

## What the write-side sync calls explain

A separate traced run repeated the checkpoint-before-measuring setup on the
same v0.13.0 Linux/ext4 fixture. The two opposite-order pairs held the read,
write and control CPU assignments fixed. Each 30-second window completed
180 reads and 30 acknowledged durable writes. Reopen matched all receipts,
three graphs (including the empty graph), and 16,426 quads in every window.
The retained and compacted cases finished at 542 and 30 WAL segments.

| Order | HTTP write median, retained / compacted (ms) | Median sum of sync calls per write, retained / compacted (ms) |
| --- | ---: | ---: |
| Retained first | 127.574 / 12.793 | 7.088 / 6.963 |
| Compacted first | 123.798 / 14.191 | 6.804 / 7.537 |

A local call tracer around the released native worker's libc `fsync` and
`flock` calls recorded one successful exclusive lock call followed by four
sync calls (two files, two directory syncs) for each of the 120 writes.
Median exclusive lock call time was below 0.002 ms in every window. The
four measured sync calls and the exclusive lock call do not account for the
observed HTTP median difference in this single-writer fixture. Do not
subtract medians to assign the remainder to catalog validation or WAL
replay: neither was measured directly here.

The tracer forwarded the same calls in both arms and can add overhead.
This is separate from the [embedded phase probe](p2-managed-write-phases.md)
and is not run by the command above. A checkpoint changes both base layout
and WAL depth; these measurements do not isolate either effect or predict
results on a different filesystem or with contested writers.
