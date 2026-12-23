# End-to-end rotation requalification after index read-ahead

2026-12-24 UTC+08, Linux. Same [million-quad real-write fixture](p3-receipt-rotation-1m.md),
1,024-slot quota, baseline native `5537e047…` and candidate `dd6448ca…`
from [full index verification optimization](p3-backup-index-verify-buffer.md).
One baseline run followed by one candidate run on the same host, without
overlapping their execution. Identical initial, full and final RDF hashes;
both confirmed all 1,024 cross-graph writes (16 deletes and 16 inserts each)
and 16 WAL-only checkpoints. Full quota refusal left HEAD and RDF unchanged.
Pinned enumeration, archival rotation, stale cursor refusal, fresh write,
all 1,024 old receipt lookups after reopen and sampled replay all passed.

| Phase (seconds) | Baseline | Candidate |
|---|---:|---:|
| Capacity refusal | 0.004 | 0.003 |
| Explicit refusal evidence (full RDF) | 5.218 | 3.911 |
| Backup | 8.595 | 6.903 |
| Verify backup | 5.993 | 3.859 |
| Stage segment | 5.775 | 4.500 |
| Verify candidate | 6.117 | 4.786 |
| Rotate | 5.659 | 4.731 |
| Confirm new write after rotation | 0.024 | 0.026 |
| Before refusal to new write | **37.384** | **28.719** |

This particular requalification observed an 8.665-second shorter interval
(23.18%). This is one run per binary, not an estimated distribution or
an isolated A/B speedup for every phase. The explicit evidence reads are
part of the measured interval, and the two independently constructed
catalogs have identical RDF, not identical physical files. The stronger
same-archive four-observation paired verification test establishes the
separate 19.54% median improvement. No production downtime guarantee,
concurrent traffic capacity, or power-loss proof is inferred. Full
verification remains required at every step.

Raw timing samples: [baseline](p3-receipt-rotation-buffer-baseline.json),
[candidate](p3-receipt-rotation-buffer-candidate.json).
