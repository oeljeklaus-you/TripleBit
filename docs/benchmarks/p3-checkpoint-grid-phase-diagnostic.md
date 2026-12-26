# Reduced initial checkpoint grid: replay dominates before spill

A separate 10M synthetic grid with compact LOAD and mirror initialization
reached the 120s managed full checkpoint deadline and returned typed
prepublication refusal after 135.097s. This report does not repeat that
10M attempt or establish that its dominant phase was identical.

The same deterministic 1,000 objects per subject fictional grid is reduced
to 200 and 1,000 subjects (200,000 and 1,000,000 RDF triples), plus one
default and one named mirror marker added in a later transaction. The
LOAD uses a local explicit registered source; no user data/network. Three
native variants: exact public3142645 baseline SHA4194049aebe4ca42c89b22ceb2d9e2c9c2a69a746f79090cdd9b94464dd9467e,
stop-token fix31b929c SHA3ddd8c30e1e7c3985029bb9b936c9d6115734087f9beb273b57b3b7b21fc0591,
private instrumented stop-fix SHA00c30e1e6efe5de11ef455412ec0bc546c4f665c340acf3db2e1b4d4573252fa.
No product diagnostic code; the context-free patch is applied only to a private
copy (use `git apply --unidiff-zero`). All cloned identical source catalogs
complete actual bounded checkpoints at 64 MiB graph workspace, 120s timeout,
4 GiB AS and sampled process-tree RSS guards, 2 GiB private disk/headroom
guards, CPUs4–8, MALLOC_ARENA_MAX=2. The sorted export from every variant
matches the independently constructed exact RDF digest and full verification
passes; original pre-checkpoint catalog bytes unchanged. No measured
throughput or latency tail claim from single arms.

| Scale / arm | total (s) | graph open + replay (s) | encode (s) |
|---|---:|---:|---:|
|200k baseline|1.663|1.435|0.225|
|200k stop fix|1.975|1.725|0.248|
|200k diagnostic|1.673|1.463|0.208|
|1M baseline|8.533|6.908|1.615|
|1M stop fix|7.816|6.652|1.160|
|1M diagnostic|7.374|6.373|0.997|

Open + replay accounts for about 86% and 81% of the baseline at the respective
scales. At 1M, the base snapshot has zero rows/terms; live changes1,000,001,
new terms2,004; 64MiB workspace does not spill the change sort. Instrumented
encode: effect collection0.473s, SO/OS sort0.190s, outgoing/incoming sort0.212s,
matrix merge0.042s, lexical index0.046s. Raw values and complete phase marker
sets are retained. Timing variance means stop-token fix is correctness only,
not performance. Peak entire-run sampled child tree RSS 53,358,592B (200k)
and 190,820,352B (1M), mainly initial LOAD. Scratch logical peak64,723,396B /
386,196,625B. Smaller-scale results do not establish a 10M fix, hard deadline,
or performance under long sustained write contention. The first 200k attempt
aborted at sequential export because the harness lacked the mandatory exact
version pin; retain its output, no accepted measurements from the failed run.

## Exploratory checkpoint-only buffered canonical WAL mode, 256KiB threshold

Existing managed pinned readers use the same lexer with direct bounded
streambuf input for canonical WAL rather than per-byte istream sentries.
The same frame length, CRC, generation/sequence, triple grammar and
workspace checks apply. Legacy managed headers still fail; legacy standalone
input remains on its original path. The prior managed writer buffered
experiment did not show a reliable benefit for tiny recurring writes and was
discarded. This experiment changes only full bounded checkpoint input and
does not revisit writer or reader policies. Baseline exact integrated
stop-only feb6fa5 CLI SHA ea5ce847d298d8c5a10534aed190b830fcb5e340f291e7e5a63b284680907211;
candidate SHA057df19b4104a3d48b45f6cae952fdde5bcb672972757287dd21de24245c0abc.
A batch at least 256 KiB in the canonical format took the existing buffered
input/cache policy. Small batches fall back to stream, and all other
replay entry points kept their original modes. Candidate was not shipped.
Native old pin, bulk+small tail and full recovery passed; actual CLI escaped,
long, typed, Unicode and blank-node data with 525,502 B canonical batch
matched 8,198 rows. Both arms refused CRC damage and valid-CRC malformed
body, wrong generation/sequence/length and unsupported managed legacy header
without any catalog byte change.

Each scale has four same-source checkpoint arms in ABBA order, all cloned
from the same immutable pre-checkpoint catalog, exact independent full RDF
export and full verifier for each. Same guards and host as phase diagnosis.
Two observations per variant are not P50/P95 statistics.

| Scale | Pair | total base→candidate (s) | open/replay base→candidate (s) |
|---|---|---:|---:|
|1k (below threshold)|A|0.0210→0.0439 (+109.1%)|0.00786→0.00714 (−9.2%)|
|1k|B|0.0273→0.0161 (−40.9%)|0.00911→0.00697 (−23.5%)|
|200k|A|1.303→1.583 (+21.5%)|1.107→1.348 (+21.8%)|
|200k|B|1.370→1.064 (−22.3%)|1.093→0.870 (−20.4%)|
|1M|A|7.704→6.246 (−18.9%)|6.623→4.981 (−24.8%)|
|1M|B|8.116→7.388 (−9.0%)|6.899→6.251 (−9.4%)|

Strongest signal is the 63MB 1M canonical load. The 12.6MB 200k arms are
mixed; short control total-time observations are noisy. No unconditional
speedup or 10M resolution claim. On 1M the two checkpoint peak sampled RSS
pairs were37,933,056→37,945,344B and37,941,248→37,941,248B. Maximum entire
workload sampled RSS 190,889,984B, private logical disk peak386,196,613B,
minimum filesystem free4,816,580,608B. All 12 exact arm results and adverse
cases preserved. Scripts and raw compressed JSONL are adjacent.

## Conservative final candidate: checkpoint canonical physical batch ≥16 MiB

Narrow the new input mode to a physical canonical batch at least 16 MiB,
not a data-row-count threshold; it excludes the 12.6MB 200k fixture and
retains the 63MB 1M case. The threshold is a conservative scope choice,
not a proven universal performance crossover. Eligibility is specific to
full bounded checkpoints; small/legacy batches retain the stream parser.
The existing replay-local term cache can retain entries after a large batch;
other entry points' explicit input modes, per-term validation, WAL header,
frame/checksum, workspace, cancellation and publication paths are unchanged.

Same integrated stop-only baseline ea5ce847… and fresh candidate CLI SHA256
`36e659bc4b7b93db9ec450b40d5a85b02410bac679bd06b3f4ad19b7a4bf5a41`.
The actual native large-long-literal test uses 8,192 rows and a >16MiB
canonical physical batch, a small delete/insert tail, exact old pin and
new eager/disk reopening, full integrity and recovery suite on both arms.
The independent CLI escaped/typed/Unicode/blank and long-term check uses
19,227,838 B physical batch, matches 8,198 exact RDF rows and rejects all
six mutated controls identically without any file changes. Whole CLI fixture
16.481s, sampled process-tree RSS peak168,882,176B, 4GiB AS guard. The tests
are registered separately in CTest.

Fresh same-source ABBA on all three synthetic scales (all 12 arms pass exact
full RDF, integrity and immutable original-catalog checks under the same
guard). Times are actual checkpoint phase records; two observations per arm,
not P50/P95 or general workload performance.

| Scale | Pair | total base→candidate (s) | open/replay base→candidate (s) |
|---|---|---:|---:|
|1k fallback|A|0.0373→0.0254 (−31.7%)|0.0159→0.0101 (−36.2%)|
|1k fallback|B|0.0378→0.0382 (+1.0%)|0.0125→0.0144 (+15.1%)|
|200k fallback|A|1.370→1.829 (+33.4%)|1.154→1.561 (+35.3%)|
|200k fallback|B|1.863→1.563 (−16.1%)|1.481→1.328 (−10.3%)|
|1M selected|A|8.049→7.789 (−3.2%)|6.749→6.252 (−7.4%)|
|1M selected|B|7.902→7.474 (−5.4%)|6.672→6.223 (−6.7%)|

The final large selected path repeats the earlier improvement direction, but
observed total improvement is modest at 3–5%, not a 10M deadline resolution.
The 200k and tiny fallback paths did not enter the new input mode; substantial
paired variation measures environmental noise, not a deterministic regression
or improvement in their unchanged input selection. Preserve the observed
adverse results. 1M encode itself rose 17.8% and 1.5% in the two pairs;
optimization concerns replay only. Checkpoint sampled process-tree RSS:
37,801,984→37,904,384 B and 37,822,464→37,863,424 B, essentially unchanged
at this sample resolution. Entire fixture peak190,869,504 B RSS, logical disk
peak379,635,333 B, free minimum4,823,072,768 B. Raw evidence preserves
actual query-free immutable fixture, no large sustained-write claim.
