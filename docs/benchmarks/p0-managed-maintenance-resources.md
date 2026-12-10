# Managed maintenance resource probe (P0)

Compare the optional WAL-only compaction with a full checkpoint on the same
managed dataset, using a 4 MiB workspace **per graph**. This is an operator
trade-off and a capacity probe, not a process-memory limit or a storage SLA.

## Run it

The probe uses Linux procfs, wait4, Python 3.11+ and GNU sort. It writes only into
a private temporary directory and does not touch an existing dataset.

```sh
make -j4
for edges in 50000 500000; do
  for trial in 1 2 3; do
    python3 tests/p0_managed_maintenance_resources.py build/triplebit \
      --edges-per-graph "$edges" > "maintenance-$edges-$trial.json"
  done
done
```

Each seed has identical deterministic triples in the default graph and one
named graph, plus a separate empty named graph. Thirty-two acknowledged
transactions first remove 64 base rows per graph, then replace a batch of 64
language-tagged values per graph. Both variants start from a copy of the exact
same seed and its 64 WAL segments. Neither runs alongside competing writers.

After reopening and again after vacuum, each variant passes the database
verifier and matches an independently generated sorted N-Quads SHA-256. Graph
names are checked independently because N-Quads does not list empty graphs.
WAL-only additionally checks that every base file is byte-for-byte unchanged.

## How to read the numbers

- **Wall time** includes subprocess launch and polling, not fixture creation,
  validation, or vacuum.
- **wait4 RSS** includes the entire child process lifetime and may include
  inherited pre-exec memory. **Sampled CLI VmHWM** starts after the CLI exec;
  it can miss the final maximum, especially for very short commands.
- **Additional file storage** is the maximum sampled allocation above the
  starting dataset, covering the dataset directory and private TMPDIR.
  Linux st_blocks excludes filesystem metadata; live descriptors under those
  roots are scanned as well to include open unlinked files. Samples are at
  least 5 ms apart and can miss short spikes. This reports file allocation,
  not block-device write volume, cache usage or whole-process scratch memory.
  Retired files stay on disk until a separate vacuum; raw data includes the
  post-vacuum allocation. Some CI workers deny child descriptors or process
  status. The result then labels the unavailable sources in
  `procfs_permission_limited`, still measures named files and wait4 RSS, and
  still checks all reopened RDF. Restricted descriptor sampling can miss
  open unlinked files; a missing CLI VmHWM is reported as `null`, not zero.
- The fixed net edit set is intentionally small. Larger net edits may exceed
  the WAL compaction staging limit. Full checkpoints have a different capacity
  envelope and remove the live WAL; this probe neither establishes a universal
  recommendation nor bounds other datasets, graph counts or concurrent loads.

## Recorded runs

Three successive trials per scale, same Linux VM (AMD EPYC 9V74, 9 visible
vCPUs), GCC 14.2 release build from `a803ffa`. Measurements used tmpfs; disk
latency and power-loss behavior are not represented. Time is median;
the memory and allocation columns are maxima of the recorded trials.
The recorded trials predate the permission flags, so their file samples
should not be read as complete coverage of open unlinked files.

| Total triples | Mode | Wall (ms) | wait4 RSS (MiB) | Sampled CLI VmHWM (MiB) | Extra allocated files | Live WAL after |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 100,000 | wal-only | 37.5 | 12.23 | 4.74 | 20 KiB | 2 |
| 100,000 | full | 131.6 | 12.36 | 4.77 | 12.74 MiB | 0 |
| 1,000,000 | wal-only | 42.5 | 12.25 | 4.67 | 20 KiB | 2 |
| 1,000,000 | full | 887.6 | 12.37 | 4.81 | 120.11 MiB | 0 |

In this workload WAL-only retained two small live segments and avoided rewriting
the bases; full checkpoint removed the live WAL. Both modes returned identical
RDF and graph inventory before and after vacuum.

[Raw samples](p0/managed-maintenance-resources.json).
