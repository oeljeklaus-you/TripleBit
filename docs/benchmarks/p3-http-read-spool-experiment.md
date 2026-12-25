# Bounded HTTP read-result spooling: measured, not retained

December 25, 2026. Baseline `12b5ade0fa81bd75f4a2e98c390e118b76c73c3c`.
Production server always stages a successful SPARQL protocol result in
a temporary file before writing headers; this preserves atomic response
behavior on native failure. The isolated experiment uses a 64 KiB
`SpooledTemporaryFile` only for SPARQL reads; large reads roll to disk,
writes and encoding conversions retain their existing file paths, and
the 16 MiB protocol/encoded limit is unchanged. A rollover can briefly
use more than the threshold because the worker writes in 64 KiB chunks.
The aim was fewer temporary filesystem objects for tiny read results,
not a result cache or change to query execution.

The same production native binary, frozen wide 65,536/1,000,000 graphs,
two separate Python server source trees, 64 MiB memory, persistent
managed default disk workers, one worker per loopback endpoint. Opposite
launch order, balanced paired request order, hot/rotating points.
120 measured small requests per case and arm per round, 20 large TSV
rollover controls; 20 small warmups excluded. All 5,920 measured
HTTP responses matched byte-for-byte, including result shapes and TSV/
JSON, exact 1,024-row large TSV, content length, and unchanged complete
file manifests. Nearest-rank p95, wall-clock loopback milliseconds,
not remote network latency nor multi-client throughput.

| Main predicate rows | Round | Query | Median ms | Change | p95 ms | Change |
|---|---:|---|---|---:|---|---:|
| 65,536 | 1 | point | 3.465 → 3.058 | -11.7% | 8.394 → 6.190 | -26.3% |
| 65,536 | 1 | three_constants | 3.133 → 3.026 | -3.4% | 10.328 → 8.837 | -14.4% |
| 65,536 | 1 | multi_pattern | 3.369 → 3.170 | -5.9% | 9.739 → 8.472 | -13.0% |
| 65,536 | 1 | absent | 3.188 → 3.007 | -5.7% | 9.293 → 10.746 | +15.6% |
| 65,536 | 1 | one_constant | 3.223 → 2.901 | -10.0% | 10.895 → 8.501 | -22.0% |
| 65,536 | 1 | point_json | 4.034 → 3.342 | -17.2% | 9.812 → 11.224 | +14.4% |
| 65,536 | 1 | large_tsv | 5.667 → 5.734 | +1.2% | 11.213 → 14.361 | +28.1% |
| 65,536 | 2 | point | 2.080 → 2.065 | -0.7% | 4.774 → 5.747 | +20.4% |
| 65,536 | 2 | three_constants | 2.066 → 2.123 | +2.8% | 4.331 → 5.902 | +36.3% |
| 65,536 | 2 | multi_pattern | 2.267 → 2.248 | -0.8% | 4.797 → 6.243 | +30.1% |
| 65,536 | 2 | absent | 1.929 → 1.931 | +0.1% | 6.179 → 5.523 | -10.6% |
| 65,536 | 2 | one_constant | 1.956 → 1.833 | -6.3% | 4.424 → 5.183 | +17.1% |
| 65,536 | 2 | point_json | 2.097 → 2.070 | -1.3% | 4.400 → 5.616 | +27.6% |
| 65,536 | 2 | large_tsv | 5.008 → 4.869 | -2.8% | 10.471 → 11.631 | +11.1% |
| 1,000,000 | 1 | point | 2.705 → 2.757 | +1.9% | 8.505 → 8.013 | -5.8% |
| 1,000,000 | 1 | three_constants | 2.883 → 2.700 | -6.4% | 10.072 → 9.070 | -10.0% |
| 1,000,000 | 1 | multi_pattern | 3.472 → 3.220 | -7.3% | 8.627 → 7.762 | -10.0% |
| 1,000,000 | 1 | absent | 2.944 → 2.611 | -11.3% | 7.243 → 7.729 | +6.7% |
| 1,000,000 | 1 | one_constant | 2.593 → 2.344 | -9.6% | 7.052 → 6.772 | -4.0% |
| 1,000,000 | 1 | point_json | 2.729 → 2.759 | +1.1% | 10.049 → 8.848 | -11.9% |
| 1,000,000 | 1 | large_tsv | 4.197 → 4.226 | +0.7% | 7.065 → 4.901 | -30.6% |
| 1,000,000 | 2 | point | 3.536 → 3.331 | -5.8% | 11.619 → 10.294 | -11.4% |
| 1,000,000 | 2 | three_constants | 3.845 → 3.698 | -3.8% | 15.142 → 12.641 | -16.5% |
| 1,000,000 | 2 | multi_pattern | 3.841 → 4.317 | +12.4% | 16.994 → 14.752 | -13.2% |
| 1,000,000 | 2 | absent | 3.207 → 3.157 | -1.6% | 10.374 → 10.538 | +1.6% |
| 1,000,000 | 2 | one_constant | 2.695 → 3.231 | +19.9% | 10.909 → 8.426 | -22.8% |
| 1,000,000 | 2 | point_json | 4.101 → 3.751 | -8.5% | 15.133 → 11.252 | -25.6% |
| 1,000,000 | 2 | large_tsv | 7.138 → 7.980 | +11.8% | 31.055 → 33.389 | +7.5% |

The actual candidate spool test confirms small TSV/JSON stay in memory,
large TSV rolls to a temporary file with exact rows, 406 not acceptable
and 400 invalid SPARQL are errors without binding output, result buffers
close, writes still use the original file buffer, and successful
independent writes remain visible in disposable data. The p95 readings
are inconsistent across the four runs, with some substantial increases,
including three of four large-result controls. Some tiny-query medians
improve, but we do not have a robust tail-latency improvement. **The
product change was reverted.** No new remote CI or full installed
qualification is claimed for the discarded candidate; native engine
and product source remain the previously qualified baseline.

## Reproduction

The compressed source patch in this directory reconstructs this
experiment on a separate checkout of `12b5ade`. Use source roots for
the two Python variants with the identical native binary:

```sh
python3 tests/benchmark_http_read_spool.py BASE/python CANDIDATE/python TRIPLEBIT \
  --seeds FROZEN_SEEDS --points 65536 --points 1000000 \
  --samples 120 --warmup 20 --rounds 2 --output spool.jsonl --request-logs logs
```

Run `tests/http_read_spool_reference.py` with the experiment's Python
source tree and native binary to exercise rollover/error/write handling.
This intentionally describes the experimental candidate and is not a
default product CTest. Adjacent compressed raw JSONL includes each
measured request, arm order and result size. No remote or user data
changed.
