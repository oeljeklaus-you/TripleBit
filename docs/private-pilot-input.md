# Private application pilot input format v1 / 私有应用试点输入

This is the **offline input preflight only**, before any real representative application qualification. No application data has been supplied or used to create this tool. Existing fixed synthetic workloads remain synthetic. A passing preflight means that the declared input bundle is complete within the v1 envelope, local file hashes and counts agree, and required targets are explicitly supplied. It does **not** mean the application passed, the data is de-identified or the oracle independently correct, the native parser accepts every request, the target host matches the declaration, or the artifact/metric/recovery objective has been verified. This offline preflight does not run an engine, service, loader, database write or fault injection. A separately bounded [built-in synthetic execution smoke](benchmarks/p3-private-pilot-smoke.md) tests the input-to-disposable-catalog process, but deliberately accepts no arbitrary manifest or application data.

## Prepare a private bundle

Copy the [incomplete metadata template](../examples/private-pilot/input-template.json) into an owner-only directory outside the repository; it intentionally fails preflight with null/missing inputs. Do not commit private datasets, materialized queries or expected result files. Supply only fictional data or an explicitly approved, de-identified application slice and independent expected results. No credentials, production endpoint, actual personal data or confidential identifiers in the bundle. Keep all data local until the application owner expressly approves a distinct disposable-catalog test.

```sh
mkdir -m 700 "$HOME/triplebit-private-pilot"
cp examples/private-pilot/input-template.json "$HOME/triplebit-private-pilot/pilot.json"
# Fill all required fields with approved local inputs and explicit targets.
python3 tools/pilot_input.py "$HOME/triplebit-private-pilot/pilot.json"
```

Success exits 0 and prints a JSON summary with `status: "preflight_valid_only"`, manifest SHA, classification and resource/count summaries; failure exits 1 and prints a field-specific reason, not query bodies or data values. Python 3.10+ standard library on POSIX (descriptor-relative local reads). Unit test: `python3 tests/pilot_input_test.py` and `python3 -O tests/pilot_input_test.py`. Tests use tiny fabricated private files and do not run the database.

Use a canonical local directory path with no symbolic-link ancestor (for example, macOS may expose `/var` via `/private/var`). The private root must be owned by the caller and have no group/other access (0700 or stricter). The manifest and every referenced file must be regular, single-hard-link files; no symlink root/ancestor, parent component or final file, path traversal, absolute reference paths, shell expansions, URI references, self-reference or conflicting repeated file declarations. Relative path components are 1–128 ASCII letters/digits/period/underscore/hyphen, distinct from `.` and `..`; maximum relative length 512. The validator opens referenced components relative to a pinned directory descriptor with no symlink following, prechecks regular type, checks opened device/inode/type/link count/size, computes SHA from the same descriptor and checks size/timestamps again. This is not a filesystem confinement or concurrent attacker security proof. During validation no input is modified or executable launched. Recheck the bundle and exact artifact before a future test: preflight hashes identify bytes actually observed, not an immutable seal across later changes.

## Manifest objects (all keys required; no unknown fields)

The template is authoritative for the nested keys and the validator rejects duplicate JSON keys, bad UTF-8, unsupported types, booleans used as integers, nonfinite numbers and incompatible values.

| Field | Meaning |
|---|---|
| `format` | Exactly `triplebit-private-pilot-v1`. |
| `metadata` | Classification `synthetic` or `sanitized`; non-secret owner-reference label and dataset description including selection/cardinality/degree skew provenance; description of independent oracle generation and explicit `oracle_independent: true` attestation. A declaration does not establish user authorization, data privacy or reference correctness. |
| `artifact` | Exact lowercase 40-hex source revision, lowercase 64-hex native SHA-256, declared distribution source/archive/wheel/container. Artifact bytes are not opened or verified in preflight. |
| `host` | Target Linux/macOS and x86_64/arm64, CPU count, RAM and initial free disk MiB, filesystem label and actual intended interface http/python/java/javascript. These are target declarations, not system inspection. |
| `targets` | Every numeric goal explicit; no defaults, unknown targets or null values. Units and proposed measurement boundaries below. |
| `execution` | Worker count, queue slots, per-graph workspace MiB, response cap bytes, request timeout ms, maximum scheduled business operation count. Read concurrency must fit worker+queue capacity and repetition count. |
| `initial` | Complete default and named graph roster, including empty. Each nonempty graph references its independent sorted ground N-Triples file; each empty graph lists zero triples and null file. Full independent initial sorted ground N-Quads oracle with count/hash. |
| `epochs` | Fixed ordered state schedule. Optional single ground DATA write followed by concurrent read-only groups and a mandatory full expected N-Quads state and graph counts for that epoch. At least one read group and one write overall. |
| `recovery` | Backup after named epoch or literal `initial` (before first write); restore after final named epoch. At least one later write after backup, so recovery objectives are meaningful. |

A file reference has exactly `{"path":"relative/file.nt","bytes":123,"sha256":"<64 lowercase hex>"}`; 123 and placeholder hash are illustrative only. Compute actual length and digest locally (e.g. `wc -c` and `sha256sum` or `shasum -a 256`). Use fully materialized queries, not interpolation, executable hooks or network fetches. Referencing the same path repeatedly requires exactly the same declared digest, size and artifact role; it is read and verified on each reference. Unreferenced files are neither traversed nor read.

### Initial catalog and per-epoch state

Use graph `null` for the default graph and absolute IRIs for named graphs without angle brackets in JSON. Default appears exactly once. Graph names and empty roster persist throughout v1; graph creation/drop and blank-node identity are outside this preflight envelope. Per-graph counts must sum to expected full N-Quads row count, and the checked lexical N-Quads graph labels and per-graph record counts must match the roster. Each DATA insertion/deletion's declared exact inserted/deleted count must agree with the previous/next total and monotonic per-graph count direction. No-write/no-op epochs must have the same complete state digest/roster as their predecessor. Expected RDF files should be independently derived, not exported from a candidate under test.

N-Triples/N-Quads files are strict UTF-8 ground records: one complete LF-terminated record per line, canonical ASCII-space termination (` .\n`), sorted unique by byte order, absolute IRI subject/predicate and IRI or ordinary double-quoted literal object with optional lowercase language tag or datatype IRI, optional named graph IRI only in N-Quads. Empty full oracle is zero bytes. An empty graph is represented by the roster, not an RDF quad. The bounded lexical envelope verifies record count/ordering and obvious term forms, **not complete RDF grammar, lexical normalization, distinct semantic identity, exact input-to-initial-oracle equivalence or native import behavior**. The later disposable engine test must establish those invariants. Reject/prepare separately if blank nodes, complex syntax or unsupported imported formats are needed.

### Reads and writes

An epoch's write, if present, is a fully materialized **single** `INSERT DATA` or `DELETE DATA`, with unique logical label (not an actual write ID) and independent exact inserted/deleted receipt deltas. A future runner must allocate a fresh request ID, persist original body/fence and independently verify the committed receipt chain; never blindly resend. A write and its state oracle precede that epoch's reads. Read groups have unique IDs, `SELECT` or `ASK`, query file hash, expected SPARQL Results JSON file hash, warmup count, total measured repetitions and client concurrency. A future run must compare full exact typed bindings with multiplicities and unbound variables; `mode: "bag"` disregards sequence, `"ordered"` requires outer ORDER BY and retains sequences, `"boolean"` is only ASK. SELECT oracle declares exact row count; ASK uses null rows, `{"head":{},"boolean":true}` or false. Expected SELECT JSON is exactly head.vars plus results.bindings, variables distinct and binding keys a subset of columns; unbound cells omitted, URI terms absolute, literals retain exact lexical string and optional datatype or lowercase language tag, no projected blank nodes or unchecked unknown metadata. Ordering ties still need independent deterministic keys.

The lexical query envelope permits absolute IRI syntax and ordinary double-quoted literals; excludes comments, PREFIX/BASE prologues, single/triple quotes, obvious blank labels, non-SELECT/ASK reads, dataset clauses and network SERVICE/LOAD, multiple or variable DATA operations, and write shorthand lists/semicolon. This conservative check is intentionally not a general SPARQL parser or authorization barrier. Some malformed queries can pass lexical checks; some valid SPARQL outside this narrow v1 envelope is intentionally rejected. Syntax, actual terms, update scope, unsupported functions, blank-node effects and operation safety must be verified by the native engine in a newly isolated disposable catalog in a separate approved runner phase. There is no concurrent read/write overlap, remote endpoint, state-changing operation or actual execution here. Repetitions describe business calls (warmups, reads and planned writes), not future maintenance/receipt/metadata requests.

### Target units and intended future measurement

| Target key | Unit & proposed acceptance boundary |
|---|---|
| `read_p95_max_ms`, `write_p95_max_ms` | Milliseconds, measured successful business reads/writes on the selected installed interface, by group, with all refusal/error counts and sample size disclosed; exact mismatches never count as candidate success. |
| `unexpected_error_max_ppm` | Parts per million of attempted measured operations; 0 means no unexpected errors. This does not permit silent omission of unsuccessful calls. |
| `sampled_rss_max_mib` | MiB of sampled process-tree RSS, not a hard instantaneous service memory cap. |
| `private_disk_max_mib` | MiB of private fixture/catalog/scratch/backup observed usage. |
| `rpo_max_acknowledged_receipts_lost` | Maximum acknowledged receipts not present in restored chosen backup relative to the later cut; no invisible loss within the selected backup. |
| `rpo_max_age_ms` | Maximum elapsed milliseconds between chosen backup cut and later recovery cut. This planned backup age is not a measured physical disaster/power-loss guarantee. |
| `rto_max_ms` | Milliseconds from separate restore start to verified full RDF, receipt/graph roster checks and service ready on the restored catalog. |
| `wall_max_ms` | Maximum total end-to-end pilot wall time including setup, checks and recovery; not a query SLA. |

A future qualification must report all targets and actual observations on the selected system, including failed/unknown operations, maintenance, version and recovery evidence. Those checks and a representative simultaneous read/write or crash-load workload remain separate gates.

### Validation bounds

Manifest ≤1 MiB, materialized query/write files ≤64 KiB, RDF file ≤64 MiB and record ≤64 KiB, result oracle file ≤declared response cap (≤16 MiB); ≤1,024 distinct file paths and 2,048 total references, ≤256 MiB total referenced bytes including repeats, ≤64 graphs, ≤128 epochs, ≤32 read groups per epoch, ≤100,000 scheduled business operations. These are offline acceptance-input bounds, not native database size/throughput limits. Larger pilots, blank-node graph identity, complete grammar checking, updates beyond one ground DATA operation, concurrent write overlap, arbitrary service targets and recovery fault injection are deliberately not included. The preflight uses bounded file sizes rather than a whole-process RSS guarantee.

## Remaining step

The input validator remains offline-only. The separately reviewed restricted synthetic runner below reuses the existing bounded disposable-catalog helpers, independent typed result comparison and versioned receipt/backup verification; it accepts fictional data only, not arbitrary application inputs, and supplies no real application acceptance. The [separate fixed synthetic smoke](benchmarks/p3-private-pilot-smoke.md) verifies only the shared tiny fixture, exact receipt chain and selected-backup restore process.

中文：本工具仅离线校验私有试点输入（哈希、文件类型、明确目标、脱敏及独立预期结果声明、图清单和写入前后预期状态），不会启动数据库或连接网络，也不会执行查询、写入或恢复。模板空值故意无法通过，须由应用所有者明确填写。通过预检不代表实际数据正确、性能达标、RPO/RTO 达标或生产认证。实际业务数据未提供，不使用虚构业务结果冒充真实试点。

## Validator qualification

The offline synthetic unit suite is run in both ordinary and optimized
Python modes (so safety checks cannot be disabled with `-O`). Nine grouped
tests check strict schema and numeric targets, missing/duplicate fields,
nonfinite values, relative path and file-type constraints, bounded reference
counts, integrity failures, same-descriptor file changes, RDF/result
envelopes, request restrictions, receipt/state counts, and no subprocess,
network or input mutation. The intentionally incomplete template exits 1
without emitting a success summary. These checks are validation-tool
qualification only; they do not execute an application workload. The same
two bounded unit-test commands are included in the Linux/macOS CI source
matrix; local success does not mean a new hosted pipeline has passed.

## Opt-in source-checkout synthetic runner (restricted profile)

The experimental `tools/pilot_run.py` runner accepts a separately reviewed **fictional
synthetic** v1 bundle only. `classification: "synthetic"` is a caller assertion,
not automatic detection of customer data or authorization to use it. This is
not the representative application runner or production acceptance gate. Never
supply actual customer, company, production or personal data. It accepts no
existing catalog or endpoint, no credentials, no external HTTP traffic, and
no arbitrary shell or script. It generates private synthetic loopback credentials.

From the exact clean source checkout, prepare an owner-only scratch directory,
review the bundle and independently verify its manifest and native artifact
hashes/source identity. Do not take these pins solely from the manifest. Then,
**only after approval for this disposable synthetic execution**, invoke:

```sh
python3 tools/pilot_run.py --execute-synthetic \
  --manifest /private/approved-fictional-bundle/pilot.json \
  --expect-manifest-sha256 <reviewed-manifest-sha256> \
  --binary /private/approved-native/triplebit \
  --expect-binary-sha256 <reviewed-native-sha256> \
  --expect-source <exact-checked-out-source-revision> \
  --scratch /private/owner-only-scratch --run-name fresh-synthetic-run
```

This initial profile supports Linux x86-64/glibc source distributions and the
existing local authenticated HTTP profile (two workers, one queue slot,
8 MiB graph memory, 10-second requests). Reads are serial within groups;
no concurrent workload or P95 qualification is claimed. Caps are four graphs,
four epochs, 64 scheduled business calls, 64 input references, 8 MiB referenced
bytes, 1 MiB per referenced/export/result file and 10,000 RDF records per
expected state. Hard wall 120 s, sampled process-group RSS 512 MiB, private
logical size 64 MiB, CLI/server AS 128/512 MiB and per-file 16 MiB, with at least
5 GiB workspace and 2 GiB temporary free space; tighter declared wall/RSS/disk
limits apply. Sampling is not a hard instantaneous resource guarantee.

The runner checks the independent manifest and native pins, exact source and
private copied inputs before native dispatch. It accepts the existing conservative
SELECT/ASK envelope and only explicit ground, dot-terminated DATA triples in
the declared graph roster; it rejects unknown graphs, extra operations, variables
or shorthand in updates, and no network LOAD/SERVICE. Initial graph creation is
constructed from validated roster names and fixed private file aliases. The
native binary is byte-pinned but not independently rebuilt by this runner.

Each write is sent once with its original bytes and fenced request ID/version,
then compared to the exact durable receipt and full expected RDF/graph roster.
All reads match the independent typed boolean/bag/ordered result. At the declared
backup cut, archive identity and receipt inventory are verified; independent
restore checks the cut's exact RDF/empty graph roster, retained receipts, absent
later receipts, and final original catalog remains exact. Failure/unknown outcome
stops without automatic replay or retry. The private directory is retained for
review; no customer catalog is touched. Exact synthetic correctness is separate
from all latency and production targets (including P95/P99 and RPO/RTO); the
completion marker never declares application acceptance. Offline regression
entry: `python3 tests/pilot_run_test.py` (also with `-O`); actual synthetic execution
is a separate bounded gate. Offline validation/tests require no psutil; actual
guarded execution requires a locally available psutil and fails closed before
any native dispatch if it is unavailable. The original built-in fixture smoke is unchanged in
scope/defaults. See the [exact restricted synthetic runner
qualification](benchmarks/p3-synthetic-v1-pilot-runner-qualification.md) for the
three-epoch fictional run and its retained offline setup failure. The
independent [held-out fictional commercial workflow qualification](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md) exercises a different 96-order/four-graph model with
cross-graph decoys, exact typed bag/ordered/ASK results, two fenced writes and
selected-cut recovery on public `4950d16`. It is a second fictional correctness
example, not representative application acceptance or a performance result.

中文：新增受限、显式启动的**纯虚构合成** v1 试点执行工具；分类由调用方声明，并非系统识别隐私
数据。仅允许审核后的固定哈希输入、精确制品及源码，在全新私有目录运行，不接入已有库、真实数据、
外部网络或生产系统。逐阶段验证精确查询结果、图清单、全量 RDF、写入回执及原备份切点恢复；失败或
不确定结果立即停止，不自动重试。仅证明该合成任务的正确性，不代表真实应用、吞吐、P95/P99 或生产 SLA。
[独立虚构商业工作流验收](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md)在公开源码 `4950d16` 上独立核验96个虚构订单、四张图、跨图误导关系、
精确读取及写入回执与恢复；仍仅为虚构正确性，不能用于真实业务验收。
