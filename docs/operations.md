# Linux release operations

The Linux x86-64 release ships a native CLI, a universal Python wheel, a
source revision and build dependency versions in `manifest.json`. The native
CLI links the distribution's C++ runtime, OpenSSL libcrypto and PCRE2-8.
Use a runtime compatible with the Ubuntu 24.04 build or rebuild the same
revision on the target Linux distribution. For the separately published v0.14.0 arm64 Mac archive, see the
[macOS install guide](macos-package.md#install-the-published-v0140-macos-arm64-package). The wheel requires Python 3.10 or newer. The Ubuntu-built
native candidate has been checked with a C++ runtime providing
`GLIBCXX_3.4.32`; that symbol is not present in the standard Debian 12
runtime. On older Linux distributions, use a compatible environment
or rebuild the same revision with that distribution's toolchain.
Changing or reinstalling the Python wheel does not change the CLI's
native library requirements.

The ordinary Linux archive and standalone Python wheel do not install a
memory-exploration worker. The [separate resident preview](#install-the-separate-linux-resident-preview)
includes a matching worker for Linux x86-64, and must be enabled explicitly.

## Qualify a single-node deployment

Use this checklist before a self-managed application pilot, rather than
treating a successful install or benchmark as production acceptance.
The earlier single-node assessment was pinned to
[`5bce0ed`](https://github.com/oeljeklaus-you/TripleBit/tree/5bce0ed52876e76b49e1fd055b50fdcf6043b7b2).
The prior checklist incorporated source evidence through
[`fd1f560`](https://github.com/oeljeklaus-you/TripleBit/tree/fd1f5601a428d6aed5b1f2350ee480b843568136).
The historical updates below began with source qualification through
[`d88db11`](https://github.com/oeljeklaus-you/TripleBit/tree/d88db118b085bfdc11f6aadf1c602a37d1805873).
Each linked report retains its own tested revision and operating envelope;
individual feature qualification does not certify a new combined hosted CI.
Neither earlier source reports nor the published distribution certify a
representative production deployment. The [published v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
assets are verified; post-release main features require a matching build. See the
[full capability evidence](capability-evidence.md). Record the exact
artifact SHA-256, host OS/architecture, CPU/RAM, filesystem, dependency
versions, service flags, dataset version and application workload for
each pilot. Run on sanitized representative data and a disposable catalog
first; do not perform fault injection against live data.

| Acceptance area | Supported scope and test evidence | What the pilot must demonstrate |
| --- | --- | --- |
| Installation | Compatible Linux x86-64 release; [published macOS arm64 archive](macos-package.md#install-the-published-v0140-macos-arm64-package), qualified on actual macOS 26.7.3 with linker minimum 26.7, not Developer ID signed or notarized. Python 3.10+, Java 17+ client; [Node.js 24 source preview](../sdk/javascript/README.md), not an npm release. No Windows support claim. | Verify all artifact hashes, start and reopen the exact installed version outside the source tree; test the language and platform actually deployed. |
| Query and data model | Default/named RDF graphs, supported SPARQL Query/Update, bounded graph exploration and scoped SHACL; consult the [query language](query-language.md) and [conformance inventory](sparql-conformance.md). | Import real workload sizes and formats, including blank nodes and empty named graphs where relevant; verify exact result terms, multiplicity, graph scope and expected errors against an independent reference or expected results. |
| Local HTTP and writes | Read-only loopback by default; opt-in [local credentials](http.md#local-api-credentials) and [graph export/query/append profiles](http.md#graph-export-only-credentials). Broad roles are database-wide, and scoped profiles do not grant general SPARQL permissions. After the historical assessment, `2e978b7` added [optional authenticated loopback TLS](http.md#optional-tls-for-the-authenticated-local-listener), with Linux [native-backed TLS tests](../tests/http_tls.py); `94d6320` added [qualified SDK HTTPS paths](../tests/sdk_https.py). | Use a dedicated service account and least-privilege credentials; test read, denied write, graph escape, stale version and cancellation where supported using the application's actual SDK. For TLS, verify the numeric loopback IP identity, certificate trust and expiry, key permissions, and that no plaintext fallback occurs. Enable writes only as needed. TLS does not add public binding, remote or multi-tenant authorization, or a production security perimeter. |
| Atomicity and recovery | Managed WAL, [recorded writes and fences](http.md#optional-recorded-writes-fenced-to-the-original-catalog), exact archive identity and [restore verification](#verify-the-restored-catalog-from-its-receipt). A [prior installed soak](benchmarks/p3-installed-mixed-crash-soak.md) recovered all 240 acknowledged and reconciled 3 unanswered writes across 3 deliberate process kills. Source `905bb4e` added [post-publication fsync failure tests](../tests/post_publish_fsync.py); `5bce0ed` added bounded portable active-WAL backup regression. Source `118aff5` adds [opt-in staged SPARQL Update](http.md#staged-sparql-update-sessions-opt-in-loopback) with bounded volatile fragments and one fenced native recorded commit, covered by [native-backed staged HTTP tests](../tests/staged_transactions_http.py) and [TLS commit/restart replay](../tests/http_tls.py). | Persist exact request ID/body and original pin where supported, rehearse unknown replies and explicit receipt reconciliation without blindly resending non-idempotent writes. For staged writes, verify manifest hash, expiry, owner/token boundaries, restart and exact replay; unsubmitted staging is discardable but attempted native submission is not evidence of rollback. Take verified backups under normal writes, restore independently, verify exact content, receipts and graph roster, then restart. Measure observed data loss relative to selected backup and time to restore service against the application's recovery objectives. |
| Resource limits | Eligible bounded execution and streaming v5 backup/restore, including a 1,000,003-triple active-WAL synthetic copy/restore qualification under a 128 MiB Linux virtual-address-space cap ([reproducer](../tests/benchmark_static_copy.py)). The later [mixed managed HTTP qualification](benchmarks/p3-managed-http-pilot-qualified.md) at service source `576cef6` verified 121 accepted fenced receipts (including the controlled post-load write), 419 exact reader cycles and a complete 1,000,244-triple final export against its independent model. This distinct successful run used explicit Linux/glibc `MALLOC_ARENA_MAX=2` and 512 MiB **per-process** address-space cap following documented [default allocator failures](benchmarks/p3-managed-http-pilot-cap-failure.md); sampled aggregate RSS was about 82 MiB during mixed load, not a hard whole-service limit. Compatibility paths may require more memory; cooperative deadlines do not interrupt blocking I/O. | Measure peak RSS independently of workspace/address-space limits, free disk and scratch growth, WAL backlog, checkpoint/backup duration and receipt capacity. Exercise budget exhaustion and failed verification; require explicit errors, no partial success or mutation on pre-publication failure. |
| Performance | [Three-arm warm serial HTTP comparison](benchmarks/p2-reference-three-arm-905bb4e.md) at 999,999 triples: tested source `905bb4e` numeric join median 2.23–3.10× faster than Oxigraph 0.5.4 for two queries; point, multiple-property and three-hop medians were slower. All 4,200 measured results matched independent oracles across both scales. The subsequent [exact eager COUNT qualification](benchmarks/eager-metadata-counts.md), integrated by `fd1f560`, uses immutable eager index metadata for eligible simple aggregates; six eligible cases decoded zero triple rows and matched ordered analytical results. This is warm native eager COUNT, not general SPARQL, disk HTTP, or write acceleration. | Measure representative concurrent reads/writes, realistic selectivity, result sizes, warm and cold runs, failure/timeout counts and p50/p95 (p99 only with sufficient samples) under maintenance; compare against agreed application targets on the target filesystem. The three-arm HTTP comparison used tmpfs, not physical-disk throughput or an SLA. |

Additional current-source qualification and operational gates:

- Use the matching [staged Python, Node.js or Java plan API](http.md#staged-sparql-update-sessions-opt-in-loopback)
  only for bounded volatile staging and one explicit recorded commit.
  Rehearse the original ID/version/hash recovery on the actual selected
  transport. There is no staged read-your-writes or durable session.
- Test the opted-in [personalized rank](http.md#optional-authenticated-personalized-rank)
  using the qualified authenticated numeric-loopback HTTP or explicitly
  verified HTTPS SDK (Python, Node.js or Java), selected predicates,
  exact version, cancellation and node/edge bounds. Its scoped result is
  not general graph analytics; limits expose no scores. Verify date/time
  business rules against the [bounded SHACL calendar profile](shacl.md#numeric-and-calendar-ranges).
  For [correlated EXISTS/NOT EXISTS](query-language.md#minus-and-assignments),
  test exact boolean bags, active graph, BIND update graph fences and unbound
  cases, plus non-grouped, non-aggregate SELECT projections and direct ORDER BY
  expressions, including named-active subqueries and deterministic tie keys.
  For post-release main grouped/aggregate SELECT HAVING EXISTS, test exact
  group-key correlation, aggregate thresholds, active graph and unbound keys.
  For the post-release restricted grouped projection and ORDER BY profiles,
  verify plain triple/GRAPH witnesses using group keys, visible SELECT aliases
  or constants, explicit graph scopes and distinct/slice ordering. General
  grouped projection and ordering witnesses, other aggregate-argument witnesses
  and general graph-bearing GROUP BY expressions remain unsupported. For one
  direct aliased GROUP BY EXISTS/NOT EXISTS key, verify exact pre-group boolean
  keys, duplicate/UNDEF rows, explicit fixed IRI GRAPH scope, and spill. For conditional
  COUNT/SUM IF witnesses, verify complete input-row correlation, bound/error
  semantics, disk grouping spill and companion COUNT(DISTINCT *) exactness.
  None of these grouped features
  is in the v0.14.0 download.
- After readiness, [POSIX SIGTERM](http.md#graceful-service-stop-posix)
  closes admission and drains existing work. Verify the supervisor grace
  and explicit replay after an unanswered write. No hard stop deadline.
  If using [bounded audit rollover](http.md#optional-bounded-rollover),
  exercise closed-segment verification, total-cap exhaustion, failure
  and restart with a fresh base name, preserving every prior segment.
  No automatic deletion or cryptographic tamper-proof claim.
- The [later fixed synthetic mixed run](benchmarks/p3-business-mixed-constant-range.md)
  (`ce92873`, based on the recorded native and service revisions)
  validated all 4,800 measured reads, 480 accepted fenced transactions
  and four final 159,105-triple exports against its independent model.
  The adverse first candidate arm had materially higher read/write tails;
  the second pair was mixed. No reproducible concurrent speedup was found.
  Preserve every arm; these results are not production workload or SLA evidence.
- The public v0.14.0 distribution at `4b7f88d` has verified downloads on the
  [release page](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0).
  Features added on main after that tag (including the opt-in recorded-write
  execution deadline and Node.js HTTPS generated graph creation) require a
  matching source build. Qualify target-host installation and upgrades,
  verify artifact checksums/manifest and matching SDK behavior. Test on a
  separate disposable catalog and retain original release/backup.

The mixed-load and query reports above use synthetic fixtures and fixed query
shapes. The next gate is a sanitized, representative application dataset and
query/write mix, including actual predicate/cardinality skew, selective and
broad results, graph scopes and maintenance overlap where applicable. Record
exact result bags against an independent oracle, real frequency/size distributions,
resource observations and all failures; do not substitute a synthetic point or
COUNT benchmark for this gate.

Prepare the [private pilot input manifest and offline preflight](private-pilot-input.md)
to collect hashed sanitized input, independent exact oracles, workload and
explicit target declarations. Passing that offline check is not application
acceptance and does not execute the engine. No representative inputs are
included with the incomplete template. The [separate built-in synthetic smoke](benchmarks/p3-private-pilot-smoke.md)
verifies that fixed tiny fixture from preflight through disposable local
recorded write and selected backup/restore. It is not an executor for private
application bundles or a representative application RPO/RTO measurement.

A pilot passes only when the application owner has set acceptable latency,
error-rate, resource and recovery targets, and recorded the actual results.
Retain sanitized input/query hashes, command/configuration, backup and
restore receipts and resource reports; document every untested case.
[Rehearse an upgrade](#managed-dataset-upgrade) into a separate restored
catalog before cutover. Keep the old installation and original data until
acceptance; a restore of an earlier backup cannot include later writes.

Do not extrapolate these checks to public network exposure, distributed
transactions, replication or automatic failover, arbitrary SPARQL/SHACL
conformance, storage-device/power-loss recovery or a production SLA.
Those require separate validation. The current objective is a bounded
trusted-local single-node pilot, not production certification.

## Install and start

For the verified stable CLI-only route, start with the [no-compiler, no-Python quickstart](../README.md#quickstart). This section adds the optional service.

Download the archive, wheel and SHA256SUMS from the published
[v0.14.0 release](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0). This Linux example pins the exact verified
release assets. For macOS arm64 use the [separate archive/checksum instructions](macos-package.md#install-the-published-v0140-macos-arm64-package).
From the Linux download directory run this block together; a failed check
must stop installation:

```sh
test -f TripleBit-0.14.0-linux-x86_64.tar.gz &&
test -f triplebit_http-0.14.0-py3-none-any.whl &&
sha256sum --strict --ignore-missing -c SHA256SUMS &&
mkdir triplebit-0.14.0 &&
tar xzf TripleBit-0.14.0-linux-x86_64.tar.gz -C triplebit-0.14.0 &&
cd triplebit-0.14.0 &&
python3 -m venv env &&
env/bin/python -m pip install --no-index --no-deps ./triplebit_http-0.14.0-py3-none-any.whl &&
mkdir -p data &&
printf '<urn:a> <urn:label> "ready" .\n' | bin/triplebit build - data/graph.tb &&
env/bin/triplebit-serve data/graph.tb --binary bin/triplebit --port 7878
```

The base wheel has no RDFLib dependency. It can serve native N-Triples
over Graph Store without an index connection at install time. For
RDF/XML and JSON-LD Graph Store support, install the same wheel with the
`rdf` extra into a separate environment or enable it before deployment:

```sh
env/bin/python -m pip install './triplebit_http-0.14.0-py3-none-any.whl[rdf]'
```

Prefer a local, vetted wheelhouse with `--no-index --find-links PATH`
if the deployment is offline. With the bare wheel, these graph-format
PUTs return `415 rdf_dependency` and strict GET negotiation returns
`406 not_acceptable`; a rejected import does not modify the graph.
RDF/XML here is a graph format, separate from SPARQL Results XML.
Release CI exercises both installed profiles in clean environments
outside the source tree, including named graph round trips after reopen.
The release archive embeds a source SHA; different candidates may
have the same wheel filename, so also compare the file SHA256.

Use the service account that owns the data directory. Keep the executable
and wheel in the versioned deployment directory. Keep snapshots, their WAL
directories and backups on a durable filesystem. A service manager can
restart the foreground process with the same working directory and paths.
The default endpoint is read-only. Enable writes explicitly with
`--allow-update`. An authenticated application on the same host can call
the loopback endpoint. Restrict local access to trusted processes.

Use `curl -H 'Content-Type: application/sparql-query' --data-binary 'ASK { ?s ?p ?o }' http://127.0.0.1:7878/v1/sparql`
for a read probe. Scrape `/v1/metrics` for request latency, volume, errors,
memory, spill and WAL. Configure a scratch directory through `TMPDIR` and
provision temporary disk capacity for large sorts and checkpoints.

Run `bin/triplebit checkpoint data/graph.tb --timing` to diagnose a standalone
snapshot checkpoint. On success, stdout contains one JSON record with
monotonic nanosecond durations. `lock_wait_ns` includes opening and acquiring
the directory lock; `journal_read_ns` is WAL discovery, not replay.
`prepare_ns` includes graph or overlay preparation; log replay may also
be part of bounded encoding. `snapshot_sync_ns` covers the staged file's
flush/sync/close, and `publish_ns` covers rename and directory sync.
`wal_cleanup_ns` also includes checks needed before recovery cleanup.
A checkpoint with no changes reports `wrote_snapshot: false`. With no
discarded attempt, it reports zero encoding and publication time.
`optimistic_retries` and `exclusive_retries` are each 0 or 1; the other
timings include any discarded work. The flag does not change checkpoint behavior. Without it a successful
standalone checkpoint remains silent.

For a v5 snapshot with committed WAL, a shared lock captures an immutable
view. Encoding and file sync then run without the directory lock. Before
rename, an exclusive lock rechecks base identity and committed WAL head.
If a writer changed either, the old staged image is discarded. The first
retry holds a shared lock through encoding and sync. Fresh readers can
still open; writers wait. Before publication, it converts to an exclusive
lock and validates the base and WAL again, because lock conversion can let
a writer enter. A second conflict triggers the original fully exclusive
fallback; legacy and no-op recovery cleanup also take the conservative
path. File and directory sync and WAL cleanup retain their original
ordering.

For Docker-based single-node evaluation, use the [source container preview](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/container.md). It does not change the release archive or host access policies.

### Verify a Linux candidate before publishing

The [optional doctor preflight](doctor.md) is available only in a package built from a product ref containing the tool and its guide; it does not change existing v0.14.0 assets or replace installed verification. The [exact d01f18f Linux CI archive and installed doctor qualification](benchmarks/p3-linux-package-d01f18f-qualification.md) passed the scoped local checks; this is an unreleased CI artifact, not production acceptance or new Mac evidence.

```sh
python3 tools/candidate_rehearsal.py --ref HEAD --output /tmp/triplebit-candidate --jobs 4
```

This pins one Git revision, makes two independent standard Linux builds,
compares artifact bytes, and tests the installed CLI and Python SDK
including backup and restore. The destination must not already exist.
The finished directory contains the packages and
`candidate-verification.json`, with the revision and artifact hashes.
A missing report means verification or delivery did not finish.
It creates no tag, changes no version, and uploads no release. The
report is evidence for one build host, not a substitute for cross-platform CI.

### Install the separate Linux resident preview

Download `TripleBit-0.14.0-linux-x86_64-resident-preview.tar.gz` and
`SHA256SUMS` from the [same release](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0).
The archive contains its matching CLI, Python wheel and private worker.
In the download directory, verify the archive and unpack it into a fresh prefix:

```sh
archive=TripleBit-0.14.0-linux-x86_64-resident-preview.tar.gz
test -f "$archive"
grep -F "  $archive" SHA256SUMS | sha256sum --strict -c -
prefix="$(mktemp -d)"
tar -xzf "$archive" -C "$prefix"
python3 -m venv "$prefix/venv"
"$prefix/venv/bin/python" -m pip install --no-deps --no-index "$prefix"/triplebit_http-*.whl
"$prefix/venv/bin/triplebit-serve" /absolute/path/to/managed-catalog \
  --dataset --binary "$prefix/bin/triplebit" --port 7878 \
  --memory-explorer "$prefix/libexec/triplebit/memory_worker" \
  --memory-explorer-predicate urn:knows --memory-explorer-mib 256
```

Without the `--memory-explorer*` flags, the service still uses disk.
The ordinary release archive, standalone wheel and container still omit
the worker. Use a fresh output directory for each build rather than mixing
archives or components.

For a versioned release, the publisher verifies the exact regular
archive, separate resident archive, Python wheel, Java JAR and POM
against one SHA256SUMS file before selecting any uploads. Ordinary CI
does not upload the resident archive. Validating the staged inventory
does not publish a release or enable the helper.

The package CI verifies restore from the published Linux v0.6.0 CLI and
wheel into a separate preview installation and catalog. Existing WAL
and named graph paths survive the restore; the preview can accept writes,
then restart on disk without losing those writes. The old installation
and original catalog stay separate and unchanged. This demonstrates
rollback before cutover, not transfer of new preview writes back into the
old catalog or an in-place downgrade.

### Build the separate Linux resident preview

To reproduce the Linux archives from one Git revision, build into separate
fresh directories:

```sh
python3 tools/release.py --ref v0.14.0 --output dist/base \
  --resident-preview-output dist/resident-preview
(cd dist/resident-preview && sha256sum -c SHA256SUMS)
```

Confirm the installed CLI, wheel and helper are from that archive; do not
mix files from different versions or Git revisions.

### Optional resident helper from source

On Linux or macOS, use one exact checkout for the native CLI, Python service
and worker. Build the installable preview into a separate prefix:

```sh
native="$(pwd)/build/resident-native"
cmake -S . -B build/resident -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=ON
cmake --build build/resident --parallel
cmake --install build/resident --prefix "$native"
PYTHONPATH=python python3 -m triplebit_http.server /absolute/path/to/managed-catalog \
  --dataset --binary "$native/bin/triplebit" --port 7878 \
  --memory-explorer "$native/libexec/triplebit/memory_worker" \
  --memory-explorer-predicate urn:knows --memory-explorer-mib 256
```

The helper is private to the service, not on PATH, and neither installation
nor setting an install prefix activates it. The default install and ordinary release
archive still omit it. Do not mix a worker and service from different
revisions; the helper protocol is not an HTTP API or independently versioned.
Keep binaries separate from the durable catalog. A configured resident service
can still use disk for cold, ineligible or unsupported requests.

To disable the preview, stop the service normally. Restart the same service
with the same catalog, without any `--memory-explorer*` flags. Committed
catalog data and WAL stay in place; the index is disposable. Do not delete
catalog files to disable or reinstall the helper. For a binary-version
upgrade, retain the old source install and a verified backup separately;
this source-install check is not cross-version rollback acceptance.

#### Diagnose resident fallback without touching the catalog

Inspect `curl -fsS http://127.0.0.1:7878/v1/metrics` and the
`X-TripleBit-Exploration-Backend` response header for a known, eligible
shortest-path query. The [metric names](http.md#experimental-resident-explorer-metrics)
distinguish events from current state:

| Observation | Operator action |
| --- | --- |
| `building` after a version change; `version_changed` increases | Expect disk while the new helper warms. A nonzero retired gauge means an earlier query may still hold a lease. Check that it drops after the admitted query finishes; do not kill that process merely to reclaim the index. |
| `budget_rejected` increases | The index arrays exceed the configured cap. Use a smaller predicate set or graph, or measure memory headroom before raising the cap. The cap is per helper and is not a total RSS budget. |
| `helper_exited` or failed build increases | The supervisor retries with backoff. Compare eligible disk results through recovery. If failures persist, check executable compatibility and restart without the optional flags; keep the catalog and WAL. |
| Requests stay on disk while `ready` | Check graph and exact predicate set, then engine busy or decline counters. A helper timeout still returns the deadline error; it does not start a second query on disk. |

No private catalog, predicate or version identifiers appear in the series.
New process starts reset counters; a single nonzero counter is not a live fault.

## Backup and restore

```sh
bin/triplebit backup data/graph.tb backup-001.tb
bin/triplebit verify backup-001.tb
bin/triplebit restore backup-001.tb data/restored.tb
bin/triplebit verify data/restored.tb
printf 'SELECT ?s ?p ?o { ?s ?p ?o } ORDER BY ?s ?p ?o' | bin/triplebit query data/restored.tb -
```

Use a fresh path for each backup and for the restore target. The backup
captures a committed generation including visible WAL edits. A restored
database can be verified and queried independently while the original
database continues to change. Record application-level expected counts or
result digests at the backup generation. For cutover, stop accepting writes,
verify the intended recovery point, and start the service on the restored
path. A checkpoint merges committed WAL into the base snapshot; monitor
`triplebit_wal_segments` (standalone) or `triplebit_managed_wal_segments` when
`triplebit_managed_metadata_observed=1` (managed catalog), plus free disk space
when scheduling checkpoints.

### Managed datasets

Create a new managed dataset with `bin/triplebit dataset-create data/managed`.
The destination must not exist. Initial graph snapshots, coordination files
and HEAD are synced in an owner-only sibling staging directory, then the
complete directory is published without replacing another creator's target.
This requires the same atomic no-replace directory rename supported by
backup and restore; creation fails rather than use a clobbering fallback.
An interruption before directory publication leaves the destination free for
a retry; a crash can leave an unbound `.triplebit-create-*` sibling. Such a
directory is not an authoritative dataset. Do not reuse or delete another
operator's staging directory while a creator may still be active. If a
failure occurs after rename, verify the final target before deciding whether
a retry is appropriate; creation never replaces an existing target.

Use `bin/triplebit dataset-health data/managed` for a read-only metadata
probe. Success exits 0 and returns a single JSON `ready` record with the
graph, named graph, and committed WAL segment counts. A failed probe
returns `not_ready` on stdout, diagnostics on stderr, and exits 1.
It pins one published catalog and checks graph file identity, index
headers and footers, and committed WAL headers, without loading graph
payloads or replaying transactions. A healthy probe is not an integrity
or recovery guarantee: use `dataset-verify` to validate full contents.
Cost grows with the number of referenced components, not triple count.
For a service launched with `--dataset`, use [`GET /v1/ready`](http.md#liveness-and-managed-readiness)
for metadata readiness and `GET /v1/live` for listener liveness.

Use `dataset-health data/managed --with-version` to include the exact probed
catalog token, or pass `--expect-version TOKEN` to check a reviewed
generation. A stale token exits 4 with no JSON before component checks.
A metadata failure still returns `not_ready`, without a success token.
The unversioned JSON used by the ordinary service remains unchanged.
Append `--timeout-ms N` (positive milliseconds) to either scope to bound
the cooperative metadata probe, including reader-lock waits and WAL header
checks. Timeout exits 1 with `not_ready` and `reason: "timeout"`, without
a success token; it does not establish corruption. A successful catalog
probe using this option reports the exact catalog version. A stale version
still exits 4 without a receipt.

For a targeted diagnostic, use `dataset-health data/managed --graph DEFAULT`
or `--graph '<urn:graph>'`. It verifies the selected graph's file identity,
index layout and WAL headers under one catalog pin without opening another
graph's files. The JSON success adds `scope: "single_graph"`, the catalog
`version`, raw graph IRI (or JSON null) and that graph's `wal_segments`.
Optionally pass `--expect-version <token>`; a stale token exits 4 with no
JSON, before checking graph components. A selected graph that cannot be
checked exits 1 with `not_ready`, the scope and the requested graph, but
no successfully probed version. Use `dataset-verify --graph` for full
integrity. A successful scoped probe does not establish that the rest of
the dataset is ready; service readiness remains a full metadata probe.

```sh
bin/triplebit dataset-backup data/managed backup-001
bin/triplebit dataset-backup-verify backup-001
bin/triplebit dataset-restore backup-001 data/restored-dataset
bin/triplebit dataset-verify data/restored-dataset
bin/triplebit dataset-list data/restored-dataset
```

#### Back up an inspected catalog version

For an upgrade or recovery drill, start with a full integrity report:

```sh
bin/triplebit dataset-verify data/managed --with-version
# Set version to the token in this verification receipt.
bin/triplebit dataset-backup data/managed backup-001 --expect-version "$version"
```

The whole-dataset check opens one committed catalog and verifies every
referenced snapshot, index and WAL one graph at a time. On success the JSON
contains `status: "verified"`, `scope: "dataset"`, the verified `version`,
and `graphs` including empty and default graphs. To require that an already
recorded token is still current, use `dataset-verify --expect-version TOKEN`
instead of `--with-version`. A stale token exits 4 before reading graph
payloads. Corruption or other errors exit 1. Neither emits a success report
or changes the dataset; the bare command still prints the legacy text count.
A matching JSON receipt is an integrity result for one version, not a
guarantee that no new writes have happened since. Full live and archive
verification also checks recorded-write metadata: both historical catalog
identities must be valid and distinct, including for no-op recorded writes.
Malformed receipt versions are integrity errors, not absent receipts or safe
retry signals. Existing valid inline, paged and cold receipts retain their
original identities across backup and restore.

The command compares the token while pinning the committed catalog, before
reading graph payloads. If the source has already changed, it exits 4 with
no receipt and does not publish a backup. If a concurrent write or checkpoint
advances the source *after* the pin, the backup still contains exactly the
accepted version, including its committed WAL edits. It does not pause writers.

The optional `--with-version` takes the current committed catalog without
an expectation. Either flag prints one JSON receipt after publication and
parent-directory sync: `status: "backed_up"`, the exact `source_version`,
and `graphs` including the default graph and empty named graphs. Save the
receipt separately if source provenance is needed. This is not the archive's
identifier, a historical lookup, or a change to the backup format.
Run `dataset-backup-verify` and restore into a separate path as usual. Without
either flag, `dataset-backup` still succeeds silently, and it never replaces
an existing destination.

#### Pair a receipt with its backup archive

When creating a backup, add `--with-archive-id` (alone or after a source
version pin) to return both the captured `source_version` and the exact
`archive_id` once the new archive is published and synced. Save the receipt
separately. Use its archive ID, not the live catalog version, at restore time:

```sh
bin/triplebit dataset-backup data/managed backup-001 --expect-version "$source_version" --with-archive-id
# Save the archive_id from the receipt above as archive_id.
bin/triplebit dataset-backup-verify backup-001 --expect-archive-id "$archive_id"
bin/triplebit dataset-restore backup-001 data/restored-dataset --expect-archive-id "$archive_id" --with-receipt
```

A mismatch exits 4 without a success receipt or a new restored directory.
Matching the ID still requires full validation of the backup's referenced
snapshots and indexes. The ID stays the same if the archive is moved or
copied intact; two separate backup runs get different IDs even if they
capture the same source version. It is an opaque catalog identifier, not
a hash, signature, or ordering rule. Keep backups immutable while checking
or restoring them, and use receipts from a trusted source.

On an existing backup, `dataset-backup-verify --with-archive-id` can report
its ID after full validation, but cannot recover its original source
version. The flags do not change the backup format or legacy command
output. Bare commands still work, including when no receipt was retained.

#### Interrupted backup or restore: inspect before reclaiming space

Backup and restore build a private sibling directory in the destination's
parent before renaming it to the requested, previously absent path. A hard
process termination before that rename can leave a private
`.triplebit-copy-*` directory with copied payloads even though the requested
destination is absent. Its name does **not** identify its source, intended
target, completeness, or whether another copy is still using it. A successful
reported copy publishes the requested path and syncs the parent directory.

After an interrupted or lost-response operation:

- Inspect the **requested final path** and the original operation's outcome.
  If it exists, leave it intact and verify the published archive or restored
  live catalog using the appropriate version/ID verification and independent
  data/receipt checks. Do not assume a transport failure means it was not
  published. The original source-version provenance of a backup still
  requires its saved receipt, as described above.
- If the final path is absent and the prior operation is confirmed stopped,
  an ordinary retry to that path is possible; account for the space already
  consumed by private stages. Reuse a reviewed source version/archive ID
  expectation if still applicable. Do not promote a private stage to a
  backup or restore by renaming it yourself.
- Quiesce copy/create jobs sharing the parent and establish ownership and
  abandoned status from the actual operations before even considering
  separately authorized manual cleanup. Retain uncertain entries. Do not
  sweep by filename, age, size, or apparent contents, and do not remove
  published archives, live datasets, or unrelated directories. There is no
  automatic orphan-copy reclaimer. Dataset vacuum operates on obsolete
  components inside a live dataset, not these sibling directories.

The private-stage inventory in the synthetic managed recovery fixture is
measured only within a test-owned temporary parent. Its logical byte count
is not an estimate of filesystem allocated space or a bound for real backup
residue. A process SIGKILL rehearsal is not a filesystem power-loss claim.

#### Check receipt capacity before restoring

Use the opt-in read-only report to see how many write receipts would be
retained without creating a destination. It still verifies the archive
and its graph components before printing anything:

```sh
bin/triplebit dataset-backup-verify backup-001 --with-receipt-usage --expect-archive-id "$archive_id"
```

The JSON includes `archive_id`, `graphs`, and
`receipt_usage_after_restore: {"used":1070,"limit":1024,"remaining":0}` in
an example where the archive contains more receipts than the restore
default admits. Existing receipts are retained, and remaining is clamped
to zero. Without an explicit limit, the report uses this binary's restore default,
not the quota that was configured on the source. A receipt-free archive reports zero used.
Bare verification and the existing archive-ID output are unchanged.

To make that preflight a pass/fail check, use
`dataset-backup-verify backup-001 --expect-archive-id "$archive_id" --require-receipt-headroom 100`.
It verifies the complete archive, includes the capacity report and the
required minimum on success, and exits 1 without success JSON if there
are too few slots. It never creates a destination. Use the same archive
ID, minimum and optional `--restore-receipt-limit` when restoring so the
copy checks the requirement again.

#### Rehearse an upgrade and pre-cutover rollback

From the source checkout, use the extracted binary from a checked release
archive and the candidate CLI you built from source:

```sh
python3 tests/candidate_upgrade_rollback.py \
  --released /path/to/released/bin/triplebit \
  --candidate build/triplebit
```

The script creates its own temporary catalogs. It checks the old binary's
checkpoint and WAL with the candidate, queries and checks capacity on the
old backup, and verifies the restored fixture's complete graph inventory
and RDF term sets before previewing and committing a new candidate write.
An independent negative control changes one named-graph term without
changing the counts: count comparison still passes but the pinned RDF
check fails and pin reuse is rejected. A separately restored catalog opened by the old binary
must match the original backup, without either the later old-source write
or the candidate write. This rehearses a rollback **before cutover**.
The pinned Linux rehearsal also runs the published v0.13.0 Python wheel
and Java SDK jar in separate client processes. Each queries its own
restored catalog, writes one ordinary HTTP update through the candidate,
and checks the result after checkpoint and reopen. Neither old client
uses the new receipt APIs. The rehearsal
does not authorize switching production, opening candidate-written files
with the old binary or discarding new writes in a production rollback.

The drill also tests a separate, **receipt-free** interchange case: the
candidate backs up its checked catalog after a write; the old binary
verifies that archive, restores it into a new directory, and resumes
writes there. The candidate and archive stay untouched. A separate recorded-write fixture verifies
that v0.13.0 refuses to verify or restore an archive that contains a durable
write receipt, without publishing a destination. The candidate restores that
same archive and replays the recorded operation without another write. Keep a
matching candidate binary when recovering from such archives; do not substitute
the previous binary. This exercises
the fixture's RDF and empty named graphs, not compatibility with paged
write receipts, expanded receipt quotas, other new on-disk features, or
a live post-cutover downgrade. On the pinned v0.13.0 Linux build, add
`--check-v0130-expanded-quota` to exercise the negative case: the candidate
reads its restored 4,096-slot catalog, but v0.13.0 refuses even a read-only
count. The test never attempts to open the candidate's live files for
writing with the older CLI.

#### Require free receipt slots during restore

If a restored dataset must accept at least a certain number of new recorded
writes immediately, add a minimum at restore time:

```sh
bin/triplebit dataset-restore backup-001 data/restored-dataset \
  --expect-archive-id "$archive_id" --require-receipt-headroom 100 --with-receipt
```

The guard uses the same archive catalog as the copy, not a separate precheck.
If the restored catalog would have fewer free slots than requested, the
command reports the available and required counts, publishes no destination,
and emits no success receipt. An exact match passes. A zero minimum or an
omitted flag keeps the original restore behavior; archived receipts are
never dropped to satisfy the minimum.

#### Restore directly with a larger receipt limit

To choose the existing 4,096 limit during restoration, use
`--restore-receipt-limit 4096` on both the capacity check and the restore:

```sh
bin/triplebit dataset-backup-verify backup-001 --with-receipt-usage \
  --expect-archive-id "$archive_id" --restore-receipt-limit 4096
bin/triplebit dataset-restore backup-001 data/restored-dataset \
  --expect-archive-id "$archive_id" --restore-receipt-limit 4096 \
  --require-receipt-headroom 3026 --with-receipt
```

The restore checks that selected limit and saves it in the first published
catalog. The forecast doesn't alter the backup. Valid limits are 1,024 and
4,096. Omitting the option keeps 1,024, even if the source used 4,096.

A 4,096 restore publishes the explicit-quota catalog format even if it has
no receipts yet. Before serving it, stop any older writers and use matching
binaries for every process that opens the destination. Lowering a quota does
not remove retained receipts and is not a way to downgrade the binaries.
See [receipt index compatibility](receipt-index-experiment.md).

#### Distinguish checkpoint conflicts from lost write replies

A write staged against an old catalog can be refused with an explicit
transaction conflict after a checkpoint, even if the checkpoint changed
only the physical files. This is a pre-publication refusal, not a lost
acknowledged write. The recorded-write recovery fixture confirms that no
receipt or RDF is published for that refused attempt. A fresh transaction
using the same logical request ID and bytes then commits once; subsequent
replay returns the original receipt without another change.

Do not infer this outcome from a timeout, connection failure, or missing
receipt. For an ambiguous request, inspect the same ID and follow the
[write-result lookup procedure](http.md#experimental-write-result-lookup)
before deciding what to do.

#### Check receipt capacity before serving writes

After a restore, a recorded-write service can require free receipt slots
before it opens its loopback listener:

```sh
triplebit-serve data/restored-dataset --dataset --allow-update \
  --dataset-coordinate-writes --dataset-write-receipts --require-receipt-headroom 100
```

If the catalog cannot be checked or has fewer than 100 free slots, the launcher
exits without listening. An exact match starts normally. This check is opt-in,
read-only, and runs only at startup. It does not reserve slots or prevent
another process from using them. Add `--expect-startup-version "$restored_version"`
to require the version returned by the restore receipt. When both flags are
present, the launcher checks the version and headroom from one native catalog
read before opening the listener. The startup pin does not lock out other
writers and is not checked against ongoing requests; the service can advance
the catalog normally. Runtime receipt limits still apply. The ordinary launcher
without the headroom flag can replay old IDs, but it also accepts
new IDs while space remains. To look up an old ID without starting a writer,
run `triplebit dataset-write-receipt data/restored-dataset <request-id>`.

For a runtime free-space admission guard on **recorded** SPARQL updates,
add e.g. `--recorded-min-free-bytes 1073741824` to the recorded-write
launcher. This samples service-account capacity at the managed dataset
path only for new IDs after replay and version/fence checks. The guard
does not reserve blocks and cannot prevent subsequent ENOSPC. Below
the threshold an exact existing ID remains replayable; fresh requests
are refused before application with 507 `storage_reserve` and
`write_outcome: not_committed`; a failed capacity probe returns 503
`storage_probe_unavailable` with the same proof for this attempt.
Unrecorded routes and maintenance are outside this guard. Monitor
filesystem availability independently; resume only after freeing space
or explicitly lowering the threshold.

For a new or upgraded deployment that explicitly opts into strict receipt
admission, inspect `dataset-write-receipt-policy data`, then enable it using
the current version reported by that command:

```sh
triplebit dataset-write-receipt-policy data --require-fenced --expect-version TOKEN
```

This one-way change preserves existing receipts and data but updates the catalog
format; older binaries cannot open the protected catalog or protected backups.
Upgrade every writer and reader first. Unknown recorded IDs must now use the
original catalog version, even if they enter the engine through the old
native transaction API. Known identical receipts remain replayable; normal
writes without receipts are unchanged. Protected archives retain the policy after
restore, but the archive still receives a fresh catalog version. For a legacy
archive, restore **into an isolated directory**, inspect the policy and explicitly
enable it before bringing that database into service if strict admission is
required. This operation neither rotates nor discards any receipts.

For an integrity check before planning receipt rotation, pass the committed catalog
version from `dataset-write-receipts` to:

```sh
triplebit dataset-write-receipt-preflight data/restored-dataset --expect-version TOKEN
```

It verifies all active receipt pages or the inline rows on one reader-pinned
catalog and reports used slots and verified page/inline counts. A stale version
or unreadable page fails without a partial report. Concurrent commits are not
blocked for the scan; the output describes only the pinned version. The command
does not change HEAD or delete receipts. `rotation_authorized: false` is explicit:
this does not verify an archive or establish that old retries can be rejected safely.

For a protected live dataset and a retained protected backup, inspect an
individual archived receipt without restoring the graph data:

```sh
triplebit dataset-backup-write-receipt backup-001 REQUEST_ID --expect-archive-id ARCHIVE_ID
triplebit dataset-write-receipt-archive-preflight data backup-001 --expect-version TOKEN --expect-archive-id ARCHIVE_ID
```

The lookup reads the archive catalog only; it returns the stored request digest,
commit versions and changes if present. `not_observed` means absent in that
archive, not proof that the request never committed. The second command reads
one pinned live catalog, compares every receipt ID and all stored fields
(including the digest), and verifies each archived graph component. Both
catalogs must have the persistent fenced-receipt policy. Different counts,
different content, invalid graph components or stale expected IDs fail without
a success report. Use an immutable, operator-controlled backup directory.

If the backup creation reply was lost, recover the archive ID using full
verification. A subsequent exact receipt-set comparison can establish coverage
at the pinned live version; it cannot reconstruct the original backup source
version, or prove equality of RDF content. A plain graph update can change the
live version without changing receipt rows. A writer can publish a newer catalog
during or after the scan; the returned version names only the pinned catalog.
This operation never publishes a new HEAD, rotates a receipt, or grants
permission to do so. The returned `rotation_authorized` remains false.

**Cold-segment candidate preparation (not receipt rotation):** the native
receipt archive component now stages a bounded sorted set (up to 4,096 receipts)
into immutable content-addressed leaves; a manifest SHA-256 binds the source
version, total row count, non-overlapping ID ranges, and every leaf digest.
Files are synced before publication and an interrupted stage may leave
unreferenced leaves. Repeating the same stage verifies and reuses those leaves.
No name is overwritten; missing, substituted, truncated or invalid objects
fail verification. The exact-match check compares each ID, payload digest,
previous/committed version and change counts. Point reads verify the requested
manifest and candidate leaf, whereas full admission verification checks every
leaf and detects duplicate IDs across an explicitly bounded set of segments.
An unreferenced segment, even a valid one, does not establish commit authority.
The native regression covers 4,096 rows per segment, disjoint and conflicting
generations, corrupted components, and interruption before manifest publication.

With a verified protected backup and a protected live dataset, an operator can
prepare a separate candidate (new private directory, or reuse a private
candidate directory from an earlier interrupted stage):

```sh
triplebit dataset-write-receipt-segment-stage data backup-001 candidate-001 --expect-version TOKEN --expect-archive-id ARCHIVE_ID
triplebit dataset-write-receipt-segment-verify data backup-001 candidate-001 --expect-version TOKEN --expect-archive-id ARCHIVE_ID --expect-segment-id SEGMENT_SHA256
```

The stage operation compares all rows and verifies all backup graph components
before creating a candidate. It requires nonempty receipt rows. Both operations
pin the exact live catalog and check that its version still matches before
and after candidate processing. A concurrent write may invalidate the returned
version immediately after this final check; no publication or admission
decision may rely on the report without reacquiring the version under lock.
A stale operation may leave an unreferenced candidate, but emits no success
report. The candidate must be outside and not contain either input directory;
it must be private and operator-owned, and only contain recognized immutable
cold-segment objects or inert interrupted-stage temporary files. It cannot
overwrite a pre-existing conflicting object. Verification never creates a
missing candidate. The JSON result has `scope: "unbound_segment_candidate"`
and `rotation_authorized: false`, so the checksum identifies only a candidate,
not an authoritative receipt or published commit.

The opt-in POSIX qualification `tests/receipt_candidate_race.py` stops a
real staging process after candidate leaves appear but before its manifest,
commits an ordinary graph write, resumes staging, and requires a stale
exit with no success JSON, unchanged active capacity, and retained graph
commits. The 4,096 receipt rows are synthetic format test data.

The experimental managed catalog reader recognizes `TBDSET08` and portable
backup `TBDBAK06`, which bind at most 64 immutable segment checksums in the
protected catalog (no external receipt path). The existing active quota counts
only active receipts. Lookup validates each referenced manifest and any leaf
whose range covers the request ID; full verify, backup, restore, archive
preflight and vacuum validate every referenced leaf and reject duplicate
bindings across active and cold storage. Backups and restores reproduce the
exact segment identities and copy their files into the new root. By default
vacuum retains cold files, including unreferenced ones. The explicit opt-in
described below can reclaim verified unreferenced objects. Archive
preflight additionally requires identical cold references; its
`matched_receipts` field counts the active rows only.

An explicit rotation may be performed only with a verified protected backup,
a verified isolated candidate, and the exact current catalog version:

```sh
triplebit dataset-write-receipt-rotate data backup-001 candidate-001 --expect-version TOKEN --expect-archive-id ARCHIVE_ID --expect-segment-id SEGMENT_SHA256
triplebit dataset-write-receipt-segment-status data
```

Rotation reproduces the candidate from pinned active rows within the managed
root, syncs the immutable files, then reacquires the exclusive publication
lock and rejects a changed catalog. It atomically publishes one new HEAD
binding the exact segment and resetting only the active receipt count. Prior
receipt IDs remain authoritative: replay of the same digest succeeds without
a second write, different content is rejected. Physical active-page files are
not removed by rotation. The status command fully validates the pinned receipt
set and lists bound segment IDs, including after a lost response. Its additive `cold_usage` object reports verified
`archived_receipts`, `segments_used`, `segments_limit`,
`segments_remaining`, and `entries_per_segment_limit` independently of active
`receipt_usage`. Small rotations can exhaust segment slots well before the
maximum theoretical archived row count. A stale retry with the original token
refuses; inspect status rather than invent a new token. As with any fsync failure after rename, an error at publication may
leave an uncertain outcome, so independently verify status. The active quota
stays 1,024/4,096 and cold segments are capped at 64; no automatic retirement,
no segment eviction, no deletion of cold files during rotation. Never manually edit catalogs.
The installed CLI and wheel tests include both synthetic malformed-format
fixtures and real HTTP writes rotated through the public command.

### Plan a rotation window before exhausting active slots

With authenticated coordinated recorded writes and an operator credential,
start the service with `--recorded-receipt-warning-slots N` (1–4096) to
expose an advisory threshold in the existing operator-only Prometheus
scrape. It does not introduce another native probe or change the admission
limit, reject any fresh writes, or automatically authorize/perform rotation.

Choose `N = ceil(peak_new_receipts_per_second × lead_seconds)`, including
scrape/alert latency, human response, measured time to drain writers,
and the reviewed backup/stage/verify/rotate window, with a safety margin.
Use measured workload-specific peak rates, not the synthetic benchmark
rate. For example, 10 new receipts/s and a 60-second lead require at least
600 free slots before the warning threshold is crossed. If the required
reserve approaches or exceeds the configured 1,024/4,096 capacity, no
percentage warning alone can provide enough time: plan admission pauses,
earlier maintenance and capacity policy explicitly. WAL compaction does
not free receipt slots. Exact retries of already committed IDs do not
consume another slot.

A scrape reports `triplebit_recorded_receipt_warning_slots` whenever this
threshold is enabled and `triplebit_recorded_receipt_warning` only when
the receipt usage probe succeeds. A flag of 1 means remaining slots are
at or below the threshold. A missing flag or zero
`triplebit_recorded_receipt_capacity_observed` means **unknown**, not
healthy. Distinguish a lost scrape (Prometheus `up == 0`) from an observed
full ledger. Example alert conditions for a dedicated target (choose
appropriate scrape and alert timings):

```promql
triplebit_recorded_receipt_warning == 1
triplebit_recorded_receipt_capacity_exhausted == 1
triplebit_recorded_receipt_capacity_enabled == 1
  and triplebit_recorded_receipt_capacity_observed == 0
```

On warning, review free slots and peak ingress; explicitly coordinate
writers at a maintenance freeze, verify the current version and cold
segment headroom, then create/verify the pinned backup and candidate and
perform the ordinary explicit rotation. Since a new recorded write can
invalidate a staged catalog, a warning is not permission to rotate a
stale candidate. Verify the published binding and active quota before
resuming admission. If a rotation response is lost, inspect the verified
status instead of retrying an uncertain mutation with a new version.
The [million-quad rehearsal](benchmarks/p3-receipt-rotation-1m.md) and
[repeat after index read-ahead](benchmarks/p3-receipt-rotation-buffer.md)
and the [four-cycle rehearsal](benchmarks/p3-receipt-rotation-multicycle.md)
illustrate why the complete operation needs a measured window, but
none provides a production outage bound.

### Monitor remaining cold segment references

For the same authenticated recorded-write profile, optionally configure
`--recorded-cold-warning-segments N` (1–64). The existing throttled
operator metrics probe reports the cold segment references in the same
catalog version as active receipt usage. No extra native subprocess or
full cold leaf verification is introduced. The warning is advisory, not
a new write refusal, compaction or automatic rotation.

The native read-only equivalent is:

```sh
triplebit dataset-health data --with-receipt-headroom
```

It reports `receipt_usage` plus `cold_headroom` with `segments_used`,
`segments_limit`, `segments_remaining`, and `verified: false`.
The existing `--with-receipt-usage` result is unchanged.
`--expect-version TOKEN` and the trailing `--timeout-ms N` still apply.
The result deliberately counts catalog references even if a cold leaf
is missing. It contains no archived counts or IDs and must not be treated
as evidence of archive integrity or permission to rotate; use
`dataset-write-receipt-segment-status` for the full verification.

A configured threshold is always reported. The flag is 1 when observed
remaining references are at or below N; an omitted flag or
`triplebit_recorded_cold_segment_metadata_observed == 0` means unknown.
For an alert, choose enough remaining references for the planned maintenance
window and workload; count peak *rotations*, not write receipts. At zero
remaining references, plan maintenance from a verified status before the
active ledger fills. Full cold generations may not be mergeable; never
discard history simply to recover slots.

Small cold generations increase lookup cost because every referenced manifest
is verified even when the requested ID is absent. An explicit compaction
operation combines compatible generations (up to 4,096 records per segment):

```sh
triplebit dataset-write-receipt-segments-compact data --expect-version TOKEN
```

It checks all old components and disjoint IDs, packs smallest groups first,
reproduces verified immutable segments, then rechecks the exact pinned catalog
and row equality under the publication lock before replacing its references.
Every receipt's digest, original versions and counts survive; the active
receipt count and quota remain unchanged. When no group fits, the command
returns `unchanged` without publishing another version. Old files are not
deleted by compaction (including unreferenced failed-stage files); this feature
reduces manifest lookups and frees segment slots, not disk bytes. Refresh the backup
after compaction before another rotation: preflight intentionally requires
the current cold identities, even if an older backup is independently valid.
As with rotation, inspect status after an uncertain publication response.

#### Explicit cold-object reclamation

After rotation or compaction, obsolete content-addressed cold objects can
remain on disk. The default vacuum behavior does not remove them. To reclaim
only verified unreferenced cold objects along with normal obsolete managed
components, use an exact current version and opt in:

```sh
triplebit dataset-vacuum data --expect-version TOKEN --reclaim-cold --dry-run
triplebit dataset-vacuum data --expect-version TOKEN --reclaim-cold
```

The protected managed catalog and all live graph, WAL, active receipt and
cold receipt references are verified. Cold candidates are recognized only
by exact reserved content-addressed filenames, regular-file identity, valid
bounded structure and matching digest; an orphan manifest's own bytes are
verified independently of its unreferenced leaves. Shared leaves referenced
by any current segment cannot be reclaimed. Symlinks, malformed names,
unvalidated/corrupt unreferenced objects and interrupted temporary files are
retained. In particular this is not a filesystem cleaner for external backup
directories. Both standard and verify-before-exclusive policies use the
catalog version, directory identity, reader pin and exclusive writer/reader
locks. A busy reader (including an in-progress backup/rotation) causes refusal
or deferral; a stale token cannot authorize cleanup. The current HEAD is
synced before each cleanup pass. Crash after a partial unlink leaves the live
catalog intact; retry at its current version to finish.

The opt-in preview adds `reclaimable_cold_files`,
`reclaimable_cold_logical_bytes` (file lengths, not physical disk blocks)
and `unverified_cold_files` (unreferenced reserved-looking files retained
because they cannot be validated). These cold counts are included in the
normal total candidate counts. Existing preview fields and default behavior
are unchanged. Like existing managed maintenance, this assumes cooperating
operators and immutable managed files; arbitrary concurrent external filesystem
edits are unsupported.

A local native regression pauses a pre-compaction backup before copying
its cold segments, publishes compaction, requires vacuum to defer while the
old catalog is pinned, then lets the backup finish. After source cleanup the
independent old archive still restores its original two cold segment
identities and all 64 historical receipt fields. A second vacuum is a no-op.

A local qualification copied the 4,096-real-receipt benchmark's 64-to-1
compacted catalog. After ordinary vacuum it held 193 cold files. The opt-in
preview predicted 64 obsolete cold objects and 24,813 logical bytes, exactly
matching the removal: 129 bound files remained (one manifest, 128 shared
leaves). All 4,096 receipt fields and RDF were compared again after cleanup.
This is a catalog-specific logical-byte result, not a physical-disk saving
guarantee or a universal cleanup rate. Reproduce on scratch copies with
`tests/cold_vacuum_qualification.py <unused-output-dir> <new-cli> <bench-large-after-dir>`.

To enumerate the bounded **active** receipt ledger for reconciliation:

```sh
triplebit dataset-write-receipt-list data --limit 50
triplebit dataset-write-receipt-list data --limit 50 --after REQUEST_ID --expect-version TOKEN
```

Each JSON page reports active `receipt_usage`, committed request IDs in
lexical order, previous/committed catalog versions and effect counts.
`next_after` is an exclusive cursor (null at the end); use the reported
catalog version for the next request. A stale token fails with exit code 4;
no partial page is printed. Limits are 1–100; `--timeout-ms` bounds the
operation. No request body or digest is disclosed. Pages validate the
referenced immutable leaves they traverse, including the lookahead needed
to determine whether another page exists. This is not full integrity
verification, not a time-ordered change history, and excludes cold
segments; the ordinary exact-ID lookup still resolves archived receipts.
Use the existing rotation/segment status and verified archive procedures
for cold-ledger reconciliation. This local operator command never changes
catalog state.

Run `triplebit dataset-write-receipts data/restored-dataset` to inspect capacity
separately.

#### Verify the restored catalog from its receipt

With `--with-receipt`, a successful restore prints one JSON object with
`status: "restored"`, the verified input `archive_id`, the exact new
`restored_version`, and `graphs`, including empty and default graphs.
It is emitted only after publication and parent-directory sync. Use the
returned version to check the new catalog before serving it:

```sh
bin/triplebit dataset-verify data/restored-dataset --expect-version "$restored_version"
```

Add `--with-receipt-usage` alongside `--with-receipt` to include
`receipt_usage_after_restore` with `used`, `limit`, and `remaining` in the
success receipt. These counts describe `restored_version` at publication,
not the result of reopening a possibly changed destination. Remaining is
zero when the restored catalog already has at least as many receipts as
its limit. Without the extra flag, the receipt fields are unchanged.

The restored token is neither the original source version nor the archive
ID; a later write can make it stale. Bare restore remains silent on success.
A missing receipt does **not** prove that the destination was not created:
an interruption or failed output after publication can lose the receipt.
Inspect and verify the destination separately instead of retrying blindly.
A known wrong archive ID still fails before publishing a destination.

#### Rehearse a backup-only read takeover

A verified backup is a recovery point, not a live replica. Keep the
`source_version` and `archive_id` [receipt](#pair-a-receipt-with-its-backup-archive) for the corresponding
backup. After the primary stops, verify the selected backup, restore it into a **new** catalog
directory, and verify that catalog before starting its loopback read-only
service. Keep the previous good backup and any prior restored catalog;
`dataset-restore` refuses an existing destination. A successful backup
integrity check does not establish how recently a write was captured.

The [single-host drill](../tests/backup_read_takeover.py) stops a synthetic
write-enabled service, then reads from two separately restored catalogs.
The first backup includes committed WAL edits; the second includes a newer
acknowledged write and is captured after a checkpoint. An acknowledged
write after the second backup is absent from both restores. The drill also
checks that a damaged candidate or an attempt to overwrite a restored
catalog leaves the earlier read service usable. It does not transfer
unbacked writes, promote a writer, automate client cutover, test separate
machines, or establish a recovery time or data-loss guarantee.

The installed-CLI fixture also runs an explicitly writable test against a
different restored copy on loopback. A new recorded write is accepted,
its receipt survives service restart, and an exact replay does not add
another triple or consume another receipt slot. The offline original,
both backups, and the read-only restore are left unchanged. This is a
single-host recovery drill, not automatic promotion or replay of writes
acknowledged after the chosen backup.

#### Rehearse net edits between two backups

The [small local test](../tests/managed_recovery.py) verifies two selected
archives, restores them into separate catalogs, and compares the version-pinned
exports of each graph. For its fixtures, both catalogs have the same graph
names and no blank nodes. It applies just the added and removed ground triples
to the restored older catalog in one version-guarded write, then compares the
exact RDF with the newer restore. It rejects a mismatched archive, a changed
target, different graph names, and a fixture containing a blank node. The live
source and both archives are unchanged.

This is a test of the net difference between two known snapshots, not a tool
for arbitrary backups. It neither establishes source lineage nor preserves
individual commits between snapshots. No production diff, replication feed,
persistent receiving cursor, or failover is provided.

#### Rehearse an application-owned receiving marker

A second [local fixture](../tests/managed_recovery.py) uses an ordinary named
graph owned by the test to record its stream, last sequence and batch label.
It reads the marker at a verified local catalog version and commits its
replacement with default and named data in the same guarded transaction.
Staging failure leaves the data and marker unchanged. When the commit
succeeds but its output pipe is gone, reading that marker after reopening
identifies the most recent synthetic batch without applying it again. A
checkpoint preserves both, even though the local catalog version changes.

The fixture rejects a wrong backup baseline, unexpected sequence or
predecessor, conflicting label, and changed local catalog. This is not a
reserved graph, system cursor, retained receipt history, or replication
protocol. It uses app-supplied labels for trusted test batches, not digests,
authenticated lineage, or a guarantee of exactly-once delivery. Recovery
beyond the most recent marker is not covered.

#### Verify one managed graph

To isolate a problem in one managed graph without opening unrelated payloads,
use the same full snapshot, index and WAL verification for just that graph:

```sh
bin/triplebit dataset-verify data/managed --graph '<urn:orders>'
bin/triplebit dataset-verify data/managed --graph DEFAULT
```

Scoped success reports `status: verified`, `scope: single_graph`, the checked
catalog `version` and the raw graph IRI (or `null` for the default graph).
To check the same version you got from `dataset-list --json`, append
`--expect-version <token>`. A changed catalog exits 4 before opening graph
payloads, even if only an unrelated graph changed. With the version pin, append
`--with-triple-count` to include the exact post-WAL count from that same check;
this is not a second read of a later HEAD. Missing or invalid selected
data exits 1; failures write no success record. The whole-dataset command
with no flags keeps its original text output. A successful single-graph
check is not a healthy dataset or verified backup; keep the whole-dataset
check for restore and cutover.

Either verification scope accepts a positive trailing `--timeout-ms N`.
It includes waiting for the reader pin, reading the catalog, full receipt
checks (whole dataset only), snapshot/index verification and WAL replay.
A cancelled verification exits 1 with no success receipt; it changes no
business data. Retry at a current catalog version after contention clears.
The previous no-timeout and plain-text output behavior is unchanged.

```sh
bin/triplebit dataset-verify data/managed --expect-version "$version" --timeout-ms 30000
bin/triplebit dataset-verify data/managed --graph '<urn:orders>' --expect-version "$version" --timeout-ms 30000
```

Full verification checks one graph at a time. For a v5 managed graph
or a v5 portable archive graph, the verifier streams the sequential snapshot,
checks every index record and checksum against it, and compares both Triple
Matrix directions and every posting exactly using bounded sort/bitmap
workspace. Wide predicates can spill to anonymous scratch files; insufficient
scratch space fails the check. For a managed graph with live WAL, the verifier
then checks each committed generation, sequence, batch and checksum and applies
exact set insert/delete effects to the verified base, with a 32 MiB charged
replay workspace. Redundant inserts and absent deletes preserve their existing
set semantics. A genuinely exhausted replay workspace, legacy snapshot or
exceptionally large base lexical value uses the eager compatibility path;
corruption and cancellation never trigger a successful fallback. Eligible
verified v5 backups and restores use the [bounded copy paths](#bounded-backup-and-restore-for-verified-v5-graphs).
Materialized archive graph queries and eager copy compatibility paths can
still use substantially more memory than the encoded file size. Verification
does not modify data.
On Linux, a separate optional trailing `--address-space-mib N` limits the
**whole CLI process's virtual address space** with `RLIMIT_AS`, not its RSS
or query workspace. It never raises an inherited limit. It can be combined
with a version pin and `--timeout-ms`, in either resource-option order:

```sh
bin/triplebit dataset-verify data/managed --expect-version "$version" --address-space-mib 512 --timeout-ms 30000
bin/triplebit dataset-verify data/managed --graph '<urn:orders>' --address-space-mib 512
```

The limit includes the executable, libraries, stacks and allocations; it does
not estimate how much memory a graph needs. Too small a limit can cause an
allocation or thread-creation failure, with no success receipt. Retry with
a reviewed higher cap or verify an individual graph. A cap does not make a
partial check successful or replace storage/device integrity tests. Other
platforms explicitly refuse this option rather than silently ignoring it.
No limit is added by default, and the HTTP readiness route remains a metadata
probe, not a full graph verification.

To refresh the query planner's estimates for a graph after changing its data,
without opening other graphs, run:

```sh
bin/triplebit dataset-analyze data/managed --graph '<urn:orders>'
bin/triplebit dataset-analyze data/managed --graph DEFAULT --expect-version '<catalog token>'
```

Scoped success returns JSON with `status: analyzed`, `scope: single_graph`,
`version`, the raw `graph` IRI (or null), and the number of `predicates`.
A stale expected version exits 4 before any sidecar changes; a failed analysis
returns no success record. This replaces only the chosen graph's advisory
planner statistics, not RDF data or the committed catalog. It waits for data
writers and blocks new data writes for the duration, just like the legacy
whole-dataset command. Budget working memory for the selected graph; this
is not a bounded-memory inspection or an integrity check.

For a scoped graph, append `--yield-to-writes` to prepare and sync
statistics under a reader pin without holding the publication lock.

```sh
bin/triplebit dataset-analyze data/managed --graph '<urn:orders>' --expect-version "$version" --yield-to-writes
```

Publication tries the shared lock without waiting and rechecks the exact
catalog version before replacing the sidecar. A busy lock exits 75, and
a changed catalog exits 4; neither returns a success receipt or replaces
the previous statistics. Retry using the new catalog version when ready.
Initial reader admission can still wait during exclusive vacuum.
The legacy blocking mode and whole-dataset analyze remain unchanged unless
a scoped analysis additionally specifies a positive trailing
`--timeout-ms N`. This applies to both scoped modes and covers lock
admission, reading the pinned catalog, graph/WAL recovery, statistics
collection and preparation before atomic replacement. Cancellation exits
1 without a success receipt or a replacement sidecar. A completed rename
still finishes its directory sync rather than reporting false cancellation.
The whole-catalog analyze command does not accept this timeout because
it can publish multiple independent sidecars.

```sh
bin/triplebit dataset-analyze data/managed --graph '<urn:orders>' --expect-version "$version" --yield-to-writes --timeout-ms 30000
```

The yielding analysis also accepts `--memory-mib N` (before the optional
timeout). For compacted graphs it streams two ordered disk indexes. With
live WAL it replays within the selected graph workspace, sorts final WAL tags
into two private spilling indexes and folds them into both base directions
without a random base probe for each changed triple. When the remaining
workspace cannot hold the two small initial index maps, it retains the
net-change probe path to avoid charging cancelled changes. It spools
fixed-size statistics records to learn the live predicate count.
It does not checkpoint, change RDF, or materialize the entire graph. The
statistics sidecar format and publication checks are unchanged. Insufficient
workspace or scratch space fails before replacing the previous sidecar.
The workspace limits graph work, not total process RSS or catalog metadata.
This is not an integrity verification of the complete snapshot or its unrelated
indexes.

```sh
bin/triplebit dataset-analyze data/managed --graph '<urn:orders>' --expect-version "$version" --yield-to-writes --memory-mib 1 --timeout-ms 30000
```

To inspect only one graph's committed triple and WAL segment counts:

```sh
bin/triplebit dataset-info data/managed --graph '<urn:orders>' --expect-version "$version"
bin/triplebit dataset-info data/managed --graph DEFAULT
```

Use `version` from `dataset-list --json` as the optional expected token.
The JSON includes that catalog version, the selected graph name (null for
the default), and counts after replaying only its committed WAL. Changes
to any graph invalidate an older token (exit 4 before opening the graph);
an unknown graph or read failure exits 1. Neither error emits a JSON
result. The read can use memory proportional to the selected graph.
It does not verify every graph, refresh statistics, or modify data.
Without `--graph` and any other flags, `dataset-info` still prints the
original dataset TSV. With flags it emits a versioned JSON report. Use a
positive trailing `--timeout-ms N` for either scope, including when using
`--graph-memory-mib N`; the deadline covers reader admission, catalog
validation, loading and replay of the selected graphs. A cancellation exits 1
without partial counts or modifications. Counts do not rebuild query posting
indexes or read advisory planner statistics.

```sh
bin/triplebit dataset-info data/managed --expect-version "$version" --timeout-ms 30000
bin/triplebit dataset-info data/managed --graph '<urn:orders>' --graph-memory-mib 8 --timeout-ms 10000
```

Preflight verification requires a managed backup, not a live catalog. It
validates the backup catalog and each referenced snapshot and index, including
empty graphs. It reports the graph count without creating a staging or destination
directory. It reads graphs one at a time, but is not a fixed-memory check.
Keep the backup immutable; restore verifies it again before publication and
requires a new destination. Compare the restored graph names and application
content or digests before cutover.

The [managed recovery drill](../tests/managed_recovery.py) runs on the
CMake-installed CLI on Linux and macOS and on the packaged Linux binary.
It backs up a dataset with committed WAL, then restores after changing and
checkpointing the source. It checks every restored quad, the empty named
graph, and a shared blank node across graphs after reopening. A truncated
backup is rejected. A process-local file size limit (the kernel returns
`EFBIG`) interrupts staging writes without publishing a destination or
changing the source. This is a write-limit test; the separate drill
below exercises kernel `ENOSPC`.

### Full-volume recovery drill (Linux)

```sh
sh tests/run_enospc.sh build/triplebit
```

The runner creates a private mount namespace and an empty 8 MiB tmpfs.
It rejects any other volume and verifies that a filler write returns
kernel `ENOSPC`. Managed updates, checkpoints, backup and restore, and
standalone updates and checkpoints must fail without publishing an
incomplete generation or destination. After removing the filler, the
same operations succeed and the complete data and graph names are
rechecked from new CLI processes. It never fills the workspace disk.

The installed HTTP service has a separate real full-volume check:

```sh
sh tests/run_http_enospc.sh /path/to/bin/triplebit \
  /path/to/venv/bin/python /path/to/venv/bin/triplebit-serve
```

This creates two fresh, private 8 MiB tmpfs instances in turn, with zero
and one available pages at the start of the fault. A recorded update and
explicit named Graph Store create, replace and delete requests must return
an error and leave the committed HEAD, RDF, registered graph names and
receipt usage unchanged. A previously committed request ID remains
replayable. Removing the filler allows the same service to accept the
previously failed recorded request exactly once, followed by successful
Graph Store operations. A restart verifies the full RDF, graph roster and
both receipts. The 2026-12-22 isolated Linux run passed both cases using the
installed bare wheel and native Graph Store transaction-status implementation.
The API reports an operating-system ENOSPC as HTTP 507, code
`storage_full`. For a write, `write_outcome` is `unknown`: operators should
inspect recorded receipts and reconcile the exact write ID and body rather
than infer a precommit outcome from a transport or storage error.

The native transaction has a separate late-boundary recovery drill:

```sh
cmake --build build --target triplebit_late_enospc
sh tests/run_late_enospc.sh build/triplebit_late_enospc
```

On a fresh, private 8 MiB tmpfs, the in-process test waits until two
new graph WAL components and a paged receipt have been installed and
synced, before the engine writes its replacement HEAD. It fills the
volume to zero available pages and independently observes the real
kernel ENOSPC. The engine must report ENOSPC, with the prior HEAD,
catalog version, both old quads, and all 40 existing write receipts
unchanged. The new receipt is absent. Freeing space and retrying the
same request ID and digest commits exactly two additional quads sharing
a blank node across the default and named graph. Repeating the request
does not publish again, and a changed digest is rejected. Vacuum removes
the failed attempt's unreachable components. Backup/restore is checked
for the four exact quads and all 41 receipts. This case passed the
isolated Linux run on 2026-12-22. It complements the before/after HEAD
crash recovery tests; it does not establish rollback after every
possible storage failure or loss of power. No external fault API is
introduced.

Local Linux requires user mount namespaces. The test also runs on
GitHub-hosted Linux push builds: elevated privileges are used only to
create the private mount, then the test and database run as the normal
runner user. This checks the real kernel capacity error on tmpfs; it
does not reproduce power loss or every storage filesystem's behavior.

To run it with a locally installed CLI:

```sh
cmake --install build --prefix /tmp/triplebit-ops
python3 tests/managed_recovery.py /tmp/triplebit-ops/bin/triplebit
```

### Standalone checkpoint preparation

With optional `checkpoint --pin-inputs`, a v5 snapshot with a committed WAL
opens the base and up to 64 immutable segments under a shared lock, then
releases the lock before replay. A competing checkpoint can replace the base
and unlink those segments without invalidating the open inputs. At publication
the writer lock still protects revalidation. A same-base append of at most
256 segments and 1 MiB can be [handed off to the new WAL lineage](benchmarks/l3-standalone-checkpoint-handoff.md)
without rebuilding the whole snapshot. An incompatible base, a larger tail,
or unavailable pins keep the conservative retry behavior. The default command
does not opt in and the v5 snapshot and WAL formats are unchanged.

### Read deadlines while opening managed views

For managed HTTP reads, the existing `--timeout-ms` budget covers both
opening the committed view and executing the query. This applies to the
default eager profile and to `--dataset-disk-reads`, whether or not the
request supplies graph selectors. Waiting for the reader pin (for example,
during vacuum), traversing the catalog and replaying WAL check the deadline.
A timed-out read returns HTTP 504 with code `timeout` and does not change
the catalog or return a partial result. Later requests can reuse the worker.
This is cooperative cancellation: it does not interrupt an individual
filesystem call, and it does not count HTTP queue time or cap write or
maintenance duration.

Managed CLI `dataset-query` and `dataset-profile` use one
`--timeout-ms` budget for acquiring the reader pin, opening the catalog,
and executing the query. This applies to eager and disk access, including
explicitly selected graphs. An admission timeout emits no result and
does not replace an existing output file. Disk replay checks the budget
during supported operations. Eager loading checks it at dictionary and block
decoding boundaries and between graphs. Both readers also check the deadline
when refilling a WAL payload buffer, so one large batch can stop during
replay. Neither mode can interrupt an already-blocking operating-system
call or guarantee a hard deadline inside every index or WAL operation.

### HTTP write backpressure

Managed SPARQL HTTP updates use `--timeout-ms` to bound waiting at the
native write admission gate. If a guarded WAL compactor still owns the gate
at that deadline, the write returns HTTP 504 with code
`write_admission_timeout` before opening or modifying the transaction.
This is not an end-to-end write deadline: it does not cap queue time, a wait
for a different lock, or commit after a write has been admitted. A client
timeout or a lost response alone still does not establish the update outcome.

Writable standalone and managed services with at least two engine workers
reserve one writer worker and keep the rest for reads. See the
[HTTP admission limits and retry contract](http.md) for the
queue and storage-lock limits.

### Managed checkpoint progress

```sh
bin/triplebit dataset-checkpoint data/managed --memory-mib 64 --progress
```

The optional flag writes JSON lines to stderr and leaves the normal
`checkpointed\tN graphs` summary on stdout. It reports
`waiting_for_lock`, `started`, one `graph_staged` event per changed graph,
`waiting_to_publish`, `publishing`, and `complete`. Each event has `staged_graphs` and
`total_graphs`; the total is not known during lock wait. A graph event's
`graph` is null for the default graph and otherwise the lexical graph IRI.
The first attempt holds a reader pin while it replays and writes snapshots,
not the writer lock. Readers and transactions can proceed; vacuum refuses to
run while the checkpoint pins its inputs. The writer lock is taken for
validation and publication only. Unrelated committed graph changes stay in
the new catalog. If the only changes to the compacted graphs are appends
to their unchanged WAL chains, the checkpoint can retain up to 256 appended
segments and 1 MiB of source WAL across those graphs. It installs the staged
snapshots and rewrites that suffix for the new base generations, preserving
operation order. Above 32 input segments, it groups the retained batches into
one WAL file per affected graph. The next checkpoint can compact these
retained segments.
If a compatible append-only suffix exceeds either limit, `restaging`
starts one fresh attempt that again builds outside the writer lock. This keeps
writers moving through a burst without raising the amount of WAL copied under
the lock. If the second attempt cannot publish, or the initial attempt finds a
structural conflict (such as a changed base, identity, or blank mapping),
`retrying` starts one final rebuild under the writer lock. That final attempt
guarantees progress but can still delay writers. Each restart emits its own
`waiting_for_lock` and `started` events. Staged does not mean visible:
publication is atomic across graphs. A no-op reports zero graphs and skips
publication.

Run with stderr drained while the command is active. Use the exit code
and the final `complete` event to distinguish success from incomplete
progress; a failed command may append a non-JSON diagnostic and does not
emit `complete`. The flag neither changes the lock scope nor reclaims old
graph files.

### Defer a full checkpoint rather than rebuild under the writer lock

```sh
bin/triplebit dataset-checkpoint data/managed --memory-mib 64 --no-locked-rebuild --progress --timing
```

Use this opt-in mode when a maintenance job may wait for a quieter window.
It still stages normally and may restage once for an oversized append-only
suffix. If the checkpoint cannot publish without rebuilding under the
writer lock, it discards the staged snapshots and exits with temporary
failure status **75**. It does not publish a new catalog or remove committed
WAL. With `--progress` the final phase is `deferred`, not `complete`. The
opt-in timing JSON has a `deferred` boolean, including on a normal no-op.
I/O and data errors are still hard failures.

Retry after writes quiet down, or use the default command during a maintenance
window if progress is required. Deferral can recur under sustained load.
The mode does not set a deadline or make normal publication lock acquisition
nonblocking, and it is not used together with `--wal-only`.

### Progress output is best effort

Checkpoint, vacuum, managed backup and restore `--progress` report JSON lines on stderr. If stderr
is a pipe that cannot accept an entire progress line, the CLI skips the
line rather than waiting while it holds maintenance locks. The command's
exit status and stdout result remain authoritative; do not treat a missing
progress event as a failure or a successful publication.

Backup and restore emit `started`, one `graph_copied` per privately staged graph,
`publishing`, and `complete` only after the destination rename and parent
directory sync. Events carry graph counts, not RDF data. The input version
guards and receipt output on stdout do not change.

### Bounded backup and restore for verified v5 graphs

For a WAL-free v5 graph that passes the complete bounded static proof,
backup and restore stream its physical snapshot rather than materialize the
whole graph. Each copy receives a fresh identity and sequential checksum;
dictionary, index offsets, physical blank labels and receipt bindings are
preserved. A verified v5 graph with committed WAL can instead replay exact
set changes and merge a new WAL-free backup snapshot in the private staging
directory. This uses the existing 32 MiB bounded replay/checkpoint workspace
and temporary disk scratch; the source checkpoint and WAL remain unchanged.
The eager compatibility path remains for unsupported snapshots, lexical
terms outside the static proof's limit and explicit replay/checkpoint capacity
misses. Integrity failures, I/O errors and general allocation failures do
not trigger successful fallback. A newly appended oversized lexical term
may also place the resulting archive outside the bounded static proof's
limit. This is not a whole-process memory cap for every archive: catalog
metadata, receipts, verification workspace and compatibility paths still
need memory. Checkpoint very large WAL overlays before a low-memory copy.

The optional Linux resource qualification clones a supplied synthetic
managed dataset into a new scratch directory and runs verification,
backup and restore under one explicit virtual address-space cap. If backup
fails, an uncapped reference archive is generated solely to exercise the
independent capped restore, not counted as a bounded backup success.
Successful copies compare exact sorted N-Quads under the same cap. To
qualify a small active WAL without modifying a supplied nonempty,
single-default-graph checkpoint seed with a ground IRI-subject row, add
`--seed-small-wal`; the two bounded edit commits in the private clone are
fixture setup only.

```sh
python3 tests/benchmark_static_copy.py build/triplebit data/synthetic /tmp/copy-check --cap-mib 128
```

A separate opt-in [bounded live-backup soak](benchmarks/p3-bounded-live-backup-soak.md)
uses the same 128 MiB address-space limit, a known synthetic one-million
checkpoint, recorded writes, cold/active receipts, a pinned backup with
a concurrent writer/checkpoint/vacuum, exact full RDF models and
cancellation/corruption refusals. It is not part of default CI.

For managed backup and restore, `--timeout-ms N` sets a cooperative
pre-publication budget. Expiry before the directory rename exits 1 and
cleans up private staging without publishing a destination. Blocking file
operations and a single in-progress graph encoding cannot be interrupted.
Once publication starts, the command reports its actual rename and sync
outcome, not a late cancellation; there is no total latency guarantee.

Place `--timeout-ms N` at the end of `dataset-backup-verify` to bound whole-archive
or selected-graph verification. It covers catalog, snapshot and index checks.
A timeout exits 1 without emitting a successful verification result; it never
writes to the archive. Like copy deadlines, it is cooperative, not a hard
wall-clock limit. On Linux, add the same optional process-wide
`--address-space-mib N` limit described for live verification. It applies
to whole-archive and graph-scoped checks, including receipt usage and count
reports, and can follow or precede the timeout option. It refuses oversized
or unsupported checks rather than returning a partial success.

```sh
bin/triplebit dataset-backup-verify backup-001 --expect-archive-id "$archive_id" --address-space-mib 512 --timeout-ms 30000
```

For full managed checkpoints, `dataset-checkpoint ... --timeout-ms N` lets
the caller cancel before the catalog is published. This covers admission
and lock waiting, graph opening, cooperative checks within bounded
snapshot encoding (with a nonzero graph workspace), and boundaries around
sync and installation. An individual sort, unbounded graph encoding, or
blocking I/O call can exceed the budget. A timeout leaves the previous
catalog active and emits no success result. Once the catalog publication begins, the command reports
the real publication result. Do not combine a timeout with `--dry-run`.

### Rehearse two online backups under sustained writes

With a local build and its Python source, this drill uses only synthetic data
in disposable directories:

```sh
PYTHONPATH=python python3 tests/benchmark_managed_online_backup.py build/triplebit --seconds 180
```

It offers 12 reads and 2 write batches per second through the loopback HTTP
service and starts two CLI backups during that window. The long drill requires
successful read and write requests to overlap each backup. It restores both
archives independently, reopens all three catalogs, and compares exact N-Quads
against the corresponding prefixes of acknowledged writes. The workload's RDF
markers are distinct from the service's request-ID receipt storage.

The JSON report distinguishes offered, completed, conflicted and unattempted
requests, and also reports how many later commits were absent from each
restored archive. Check `all_offered_completed` separately from the restore
checks: a verified backup is not evidence that the service completed every
offered request. Use `--smoke` for a small correctness check; it does not require
overlap and is not performance evidence. This is a single-host drill, not a
production availability or replication test. The default uses 65,536 static
points; pass `--items 500000` for the larger synthetic workload and budget
additional time for setup, verification and restore outside the measured
window. To rehearse an installation, run with its extracted CLI and an
isolated Python environment containing its wheel, without setting
`PYTHONPATH=python`.

### Rehearse a process crash after an acknowledged write

Run with an installed native CLI and an isolated Python wheel. This drill
creates its own disposable catalog and loopback service.

```sh
/path/to/venv/bin/python -I tests/installed_http_crash_receipts.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve 64
```

Use 500000 instead of 64 for the larger synthetic graph. Each of three
rounds sends SIGKILL to the service process group immediately after consuming
the last successful HTTP update response. The test checks exact N-Quads
and every acknowledged request receipt after restart. Repeating the last
request must leave the version unchanged; the same ID with a different
request body must be rejected. This is not a power-loss or storage-device
failure test, and it does not interrupt an unacknowledged update.

### Rehearse mixed reads, maintenance and unanswered writes across service crashes

Run the installed binary and wheel against a disposable synthetic catalog:

```sh
/path/to/venv/bin/python -I tests/installed_mixed_crash_soak.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 32768 --seconds 40 --rounds 3 --rate 2
```

Each round runs two independent readers that check a stable point and two
epoch witnesses in a single query, a serial recorded bounded-DATA writer,
and an enabled yielding WAL-only maintenance controller. An additional
update is sent but its response is intentionally left unread before killing
the service process group. After restart, check its original receipt and
resubmit the same key and exact body, regardless of whether the first
request committed. This resolves the uncertain outcome before advancing
the ledger. A previous acknowledged receipt is replayed as well. Reader
transport losses after the intentional crash are counted separately.

Every round verifies the reopened graph roster, exact sorted N-Quads and
pinned catalog integrity. The final backup is restored and every receipt
and RDF triple is checked again. JSON records report confirmed reads,
acknowledged writes, confirmed precommit conflicts, whether unanswered
updates committed before the crash, maintenance outcomes and latency
where there are enough samples. The workload does not promise an exact
offered rate; it sends one update at a time. A crash after sending a
request is not proof that the engine reached a particular internal phase.
`--smoke` uses a small short check rather than performance evidence.
This is a single-host process failure test, not a power-loss, device
failure, replication or production SLA test.
See [one measured installed soak](benchmarks/p3-installed-mixed-crash-soak.md) for exact outcomes and limitations.

### Let managed writes take priority over full checkpoint publication

```sh
bin/triplebit dataset-checkpoint data/managed --yield-to-writes --memory-mib 64
```

This uses the same managed write-admission gate as WAL-only compaction.
The checkpoint stages outside the publication lock. If the publication
lock or managed write-admission gate is busy, it returns **75** without
waiting for that lock or changing the committed catalog or WAL. Retry later
with backoff. This policy never falls back to rebuilding under the
exclusive publication lock; the unflagged command remains unchanged.

Use `--graph` to limit the checkpoint to one graph or `--expect-version`
to reject a stale catalog with exit **4** before publication. A busy
publication lock can return **75** before the final version check, even
for a version-pinned no-op. All writers must honor the catalog's `WRITERS` lock. A new writer can still wait for
a publication already admitted, and unrelated writers can still conflict
with each other. This is not a request latency guarantee.

### Checkpoint only graphs with a deep WAL

A writable managed HTTP service with coordinated writes can also opt into the
[background WAL-only controller](http.md) with
`--dataset-auto-wal-compact-segments N`. It is off by default, polls a per-graph
threshold, yields to writers, and is not a replacement for backup, explicit
full checkpoints or vacuum.

```sh
bin/triplebit dataset-checkpoint data/managed --min-wal-segments 128 --yield-to-writes --memory-mib 64
```

A full checkpoint can take a positive per-graph WAL segment floor. It
compacts only graphs at or above that floor in the captured catalog. A
shallower graph keeps its current snapshot and WAL; a graph that crosses the
floor after capture is a candidate for a later run. This is a count of
segments, not bytes or elapsed time, and does not set up a scheduler.
Combine it with `--graph` to check just one graph, or with `--expect-version`
to reject a stale version even when there is no eligible graph. With no
eligible graph, the command returns zero without publishing. It does not
replace `dataset-verify`. WAL-only compaction has its own minimum of two.

Preview the same selection without touching the graph components:

```sh
bin/triplebit dataset-checkpoint data/managed --dry-run --min-wal-segments 128
```

The JSON gives the captured `version`, `min_wal_segments`, `eligible_graphs`
with committed segment counts, and `skipped_graphs` within the requested
scope. The default threshold is one. Pass the preview version as
`--expect-version` on the real checkpoint to reject a later catalog. The
preview takes a reader pin but neither acquires the publication lock nor
stages or validates graph files. It does not accept execution options such
as `--yield-to-writes` or `--memory-mib`; use those on the real command.

### Restrict a full checkpoint to one catalog version

Use an inspected catalog version when maintenance must not publish against
a later database state:

```sh
bin/triplebit dataset-verify data/managed --with-version
bin/triplebit dataset-checkpoint data/managed --expect-version "$version" --memory-mib 64
```

Set `version` to the version from the verification output. The full checkpoint
checks it before staging and again under its publication lock. A newer catalog
causes exit status **4**, with no success output or replacement catalog.
This mode does not merge in a newer WAL tail or retry against a newer version.
A matching no-op leaves the catalog unchanged; a matching checkpoint that
compacts WAL publishes a fresh version without changing RDF. Omit the option
for the usual concurrent checkpoint behavior. It is not accepted with
`--wal-only`.

### Export many managed graphs with fewer open files

```sh
bin/triplebit dataset-export data/managed trig --expect-version "$reviewed_version" \
  --graph-memory-mib 64 --sequential-graphs --output /outside/data/managed.trig
```

For a dataset with many graphs, `--sequential-graphs` scans one graph's
disk snapshot and committed WAL at a time. It requires N-Quads or TriG,
an exact version, a graph workspace and an output file. It holds a shared
reader pin for the entire export, which can defer reclamation of retired
files. The workspace is per graph, not a bound on process RSS or the
catalog's memory. TriG keeps registered empty graphs; both formats keep
shared blank node labels. Stale versions, unreadable graphs and failed
writes leave any previous export file unchanged.
For scheduled exports, `--timeout-ms 30000` applies a cooperative deadline
to the sequential operation, including waiting for the reader pin. A timeout
does not publish a partial output. It cannot interrupt an in-flight filesystem
call and does not roll back publication after the final rename begins.


### Find graphs in a backup without restoring it

```sh
bin/triplebit dataset-backup-list backup-001 --limit 50
bin/triplebit dataset-backup-list backup-001 --offset "$next_offset" --expect-archive-id "$archive_id"
```

The `catalog_only` JSON result lists graph names, with `null` for the default
graph, and the archive ID to use on later pages. If the path is switched to
another archive, that ID prevents pagination from silently mixing the two
backups. This does not open the listed graph snapshots and cannot confirm
recoverability. Use `dataset-backup-verify` before relying on the backup.

To diagnose one graph without opening unrelated snapshots, use the archive ID
from the listing:

~~~sh
bin/triplebit dataset-backup-verify backup-001 --graph '<urn:orders>' --expect-archive-id "$archive_id"
~~~

Use DEFAULT for the default graph. The JSON result has scope "single_graph"
and certifies only that graph's snapshot and index. A stale archive ID exits
with code 4 before opening the selected snapshot. This is not a restore
preflight for the whole archive; run the unscoped verification for that.

Both the live catalog and backup archive require a structurally valid persisted
identity, even when the metadata CRC is correct. An invalid identity is an
integrity error (exit 1), not a stale, otherwise valid pin (exit 4). Do not
reuse a catalog or archive that fails validation; restore from a verified copy.
CRC and format checks detect corruption, not cryptographic authenticity.

### Inventory every graph in a verified archive

Use `dataset-backup-verify backup-001 --expect-archive-id "$archive_id" --with-graph-counts`
for one JSON report with the exact verified count of each archived graph,
including the default and registered empty graphs. It verifies and counts
all archived snapshots before emitting the report. Add a restore receipt
headroom requirement if the same preflight should check capacity too. No
dataset is restored and no partial inventory is emitted on verification
failure. Use `dataset-backup-list` when only names are needed.

### Check restored graph names and counts against a backup

```sh
bin/triplebit dataset-backup-compare-counts backup-001 data/restored \
  --expect-archive-id "$archive_id" --expect-version "$restored_version"
```

Both pins are required. The command reads the verified archive and one
committed dataset view, including its WAL. JSON identifies both inputs
and lists differing graphs. A `null` count means the graph is missing on
that side; zero means it exists but is empty. A mismatch exits 1 with the
difference report; a stale ID or version exits 4 without one. Add
`--graph-memory-mib 64` to use per-graph disk indexes on the dataset side.
Add `--graph DEFAULT` or `--graph '<absolute-iri>'` to open only the
selected graph in each input. In that mode both catalogs must contain
the graph; the report marks `scope: "single_graph"` and does not validate
the other graphs. This is a name-and-count check, not a proof that RDF
terms or receipts match. It does not alter either input.

### Compare one graph's exact RDF terms after restore

```sh
bin/triplebit dataset-backup-compare-graph backup-001 data/restored \
  --expect-archive-id "$archive_id" --expect-version "$restored_version" --graph DEFAULT
```

Use `--graph '<absolute-iri>'` for a named graph or add
`--graph-memory-mib 64` for the restored graph's disk workspace. Both graph
versions must exist. The command compares sets of RDF terms, independent
of insertion order, not numeric value equivalence, and reports the count
of triples found only on each side. It omits RDF terms by default. Use
`--sample-limit 5` to include up to five sorted difference examples per
side, as JSON arrays of three RDF term tokens. The limit must be 1–20.
Each side also stops sampling before 16 KiB of combined term text; an
oversized first difference may therefore produce an empty sample.
`truncated` flags omitted differences while the counts remain exact.
Opt in only when the output may contain the original RDF data.
Match exits 0, mismatch exits 1 with a JSON report, and a stale pin exits
4 without a report. Blank nodes are not supported; the command also
rejects inputs over 100,000 triples or 16 MiB of term text per graph.
These are comparison limits, not total process memory limits. It does
not check other graphs, receipts, or archive components.

### Count a verified archived graph

Add `--with-triple-count` after a scoped archive ID check, for example:
`dataset-backup-verify backup-001 --graph '<urn:orders>' --expect-archive-id "$archive_id" --with-triple-count`.
The JSON includes `triples`, including zero for a registered empty graph.
The command verifies and opens that one snapshot in memory before counting.
It does not verify unrelated graphs, restore the archive, or create output files.

### Extract a single graph from a backup as Turtle

~~~sh
bin/triplebit dataset-backup-export backup-001 --graph '<urn:orders>' --expect-archive-id "$archive_id" --output orders.ttl
~~~
To check a reviewed backup without exporting RDF or restoring it, run
`bin/triplebit dataset-backup-query backup-001 check.rq --graph '<urn:orders>' --expect-archive-id "$archive_id"`.
The selected graph is verified and opened in memory as the SPARQL default
graph; other archived graphs are not opened. Use plain triple patterns to
read it. Result formats match the local query command. A mismatched archive
ID exits 4 without results. With `--timeout-ms`, the cooperative deadline
includes opening the archive catalog, decoding the selected snapshot,
checking its index and running the query. It cannot preempt a blocking file
operation or an indivisible in-memory step. This is not a whole-archive
verification.


Use `DEFAULT` for the default graph. The command checks only the selected
snapshot and index, then emits standalone Turtle; the graph name is not
embedded, and a present empty graph produces an empty Turtle document.
Other snapshots need not be available. This does not restore a managed
dataset or copy write receipts. With `--output` only a successful export
replaces the external destination. Omit it to stream RDF to stdout.
A stale archive ID exits 4 before opening the selected snapshot.

### Count committed triples in a reviewed catalog

`dataset-info data/managed --with-version` reports a JSON list of all graphs
with their committed triple and WAL segment counts. Use
`--expect-version "$version"` to require one reviewed version. It rejects
a stale version before reading graph files and emits no partial report if
a graph cannot be opened or its WAL cannot be replayed. This is not full
integrity verification. It reads each graph including its WAL; use
`--graph-memory-mib 64` to produce the same JSON by opening one disk-backed
graph at a time. That workspace is per graph and is not a total memory
limit for the process or the operating system. Use `dataset-list` for a
lighter catalog-only inventory or `dataset-info --graph` to count only one graph.
For that single-graph form, append `--graph-memory-mib 64` after the optional
`--expect-version` to use its disk index without reading other graphs. The
same per-graph workspace rules apply.

### Export the complete dataset from a reviewed catalog

```sh
bin/triplebit dataset-export data/managed nquads --expect-version "$version" --output transfer.nq
bin/triplebit dataset-export data/managed trig --graph-memory-mib 64 --expect-version "$version" --output transfer.trig
```

The version from a catalog receipt can pin either whole-dataset format.
The CLI acquires all graph views under one catalog pin before emitting RDF.
An already stale version exits 4 with empty stdout, before opening graph
components. This preserves a single generation even if writes occur
after acquisition. Use `--output` for a regular file outside the dataset
directory. The CLI writes privately beside it and replaces the destination
only after a successful flush and close. A stale export, missing snapshot,
or write failure leaves an existing file untouched. Do not redirect stdout
over a previous export: the shell truncates it before TripleBit runs.
This is atomic replacement, not a power-loss durability guarantee.

### Inspect WAL backlog by graph

Use `dataset-list data/managed --json --with-wal` to see the committed WAL
segment count per graph without opening graph or WAL files. The optional
`wal_segments` array lines up with the `graphs` array, including the default
graph as `null`; a graph with no committed segments has count zero. Each
page describes its returned catalog version. Pass that version with
`--expect-version` and the page's `next_offset` as `--offset` on later pages.
A stale version fails instead of mixing counts. These counts guide which
graph to compact; they do not measure reclaimed bytes or verify integrity.

Use `dataset-list data/managed --json --with-wal-bytes` to add
`wal_logical_bytes` alongside the counts. This stats only the active regular WAL
files referenced by the selected page under the same catalog pin. It never
reads their payloads or counts superseded files awaiting vacuum. A missing or
nonregular active file in that page fails without a partial result. This is
logical file length, not allocated disk blocks, reclaimable space or a
payload integrity check. Leave the option off for the catalog-only view.

Append `--timeout-ms N` (positive milliseconds) to the text listing or any
JSON inventory scope. This bounds the cooperative catalog probe including
reader admission, traversal and active WAL stat loops. Timeout exits 1
without emitting a partial list or page; a stale version still exits 4.

### Compact managed WAL without rewriting base snapshots

```sh
bin/triplebit dataset-checkpoint data/managed --wal-only --memory-mib 64
```

This optional mode replaces the accumulated WAL of each graph with its net
edits relative to the existing base. It skips graphs with fewer than two
segments by default; set `--min-wal-segments N` (N ≥ 2) to select only deeper
chains from the captured catalog. It drops changes that canceled out and
publishes all eligible graphs
in one catalog switch. It does not change the base snapshot or its indexes;
use a full checkpoint to fold the surviving edits into the base. Superseded
WAL files remain available until vacuum can reclaim them safely.

It stages from a reader-pinned catalog outside the writer lock. At
publication, it preserves unrelated graph changes and compatible appends
to the exact staged WAL prefixes. Appends are grouped in order after the
net edits. The graph identity, base, blank namespace, and captured WAL prefix
must still match. A changed prefix or an over-limit append is rejected
without publishing any replacement. Retry during a quieter window if writers
prevent publication. Limits are 32 eligible graphs, up to 256 concurrent
source segments, 1 MiB in aggregate for net payloads plus concurrent source
bytes, and the selected workspace (64 MiB per graph by default). Use a full
checkpoint to handle an oversized net result. This mode does not accept the
full-checkpoint `--progress` or `--timing` options.

For audit and automation, add `--with-receipt` to an executing WAL-only
compaction. The JSON contains the catalog captured for staging, the previous
catalog under the publication lock, the newly committed catalog, and the count
of concurrent tail segments preserved. An unpinned compaction can legitimately
report different captured and previous versions. A no-op reports the captured
version and `null` for the publication versions. Yield exit 75 and errors do
not emit a success receipt. Without the flag the text output is unchanged.

Add `--timeout-ms N` to budget WAL-only staging and lock waiting. Expiry
before catalog publication exits 1, emits no success result, and leaves the
previous catalog active. File calls are cooperative cancellation boundaries,
not hard wall-clock deadlines. Once catalog publication starts, the command
reports its real rename/sync outcome. The timeout is not accepted for a dry run.

Use `--wal-only --dry-run` to see the candidates without opening graph or
WAL payloads. It returns a `wal_compaction_plan` with the captured `version`,
WAL depth floor, eligible graphs and depths, and the count of skipped graphs
inside the requested scope. `eligible_graph_limit` and
`graph_limit_exceeded` identify when too many graphs are selected. Restrict
the scope or increase the floor, then pass the new preview version as
`--expect-version` when running the actual compaction. This is a catalog
preview, not an estimate of bytes or a guarantee that payload validation,
workspace limits, or concurrent publication will succeed.

For a running service, opt in to deferring publication when a managed write
transaction is active:

```sh
bin/triplebit dataset-checkpoint data/managed --wal-only --yield-to-writes --memory-mib 64
```

Exit **75** means this command did not publish. With this policy, it does
not queue for the publication lock or the write-admission gate. Retry later
with backoff; deferral can recur during sustained writes. Read-only requests
do not hold the write-admission gate. This is not a total latency bound:
staging still reads and validates graph data, and a new writer can wait for
an already admitted publication to finish. The feature requires all
writers to use a version that honors the dataset's `WRITERS` lock. Upgrade
writers before opting in, and never remove the lock file while the dataset
is in use. The legacy WAL-only behavior remains the default.

Add `--expect-version TOKEN` when compacting WAL for a reviewed catalog.
The command compares the token before opening graph data and again under
the publication lock, including for a no-op. A stale token returns exit 4
without publishing or rebasing onto intervening writes. The optional
`--yield-to-writes` policy can return 75 if the final publication lock or
write-admission gate is busy, instead of waiting for the final version check.
This does not change normal writer-versus-writer conflicts.

For a large dataset whose other graphs do not need compaction, select just
one graph with `--wal-only --graph '<urn:orders>'` or
`--wal-only --graph DEFAULT`. The command opens only that graph's base and
WAL for compaction; the other graph chains are not rewritten. The 32-graph
limit applies to a single run, so maintenance can proceed graph by graph.
Version and write-admission options work with either scope. A graph-scoped
run is not a verification of the rest of the dataset.

### Rebuild only one graph's snapshot

Use `dataset-checkpoint data/managed --graph '<urn:orders>'` or
`--graph DEFAULT` to fold committed WAL into just that graph's base
snapshot, without opening or rewriting other graph components.
A missing name is an error; a graph with no committed WAL is a no-op.
The normal workspace, progress, timing, version and no-locked-rebuild
options apply. The selected graph gets a new base while other graphs keep
their existing bases and WAL. This is separate from `--wal-only`, which
keeps the selected graph's base unchanged.

### Managed checkpoint timing

```sh
bin/triplebit dataset-checkpoint data/managed --memory-mib 64 --timing
```

With `--timing`, stdout is one JSON object instead of the plain graph
count. It has `compacted_graphs`, `total_ns` and one to three `attempts`.
Only the final attempt can have `locked_rebuild` set; an optimistic restage
does not. `--progress` can still write separate JSON lines to stderr.

Each attempt includes time to pin and read the catalog (`catalog_pin_ns`),
open snapshots and replay WAL (`graph_open_replay_ns`), encode the snapshots
and indexes (`encode_ns`), flush/sync/close the snapshot files
(`snapshot_sync_ns`), open/acquire the writer lock (`writer_wait_ns`),
reread and validate the catalog (`revalidate_ns`), install the snapshot
files and any rebound WAL, and sync their directory (`install_ns`), and encode, sync and publish
the catalog (`catalog_publish_ns`). These are elapsed times, not pure CPU
times. `writer_hold_ns` spans the period under the writer lock (including
applicable phases and synchronous observers); do not add it to phase sums.
`total_ns` also includes unclassified overhead. No-op checkpoints perform
no staging or publication. A discarded attempt has zero install and
catalog publication time; a failure emits no completed timing object.

When an explicit `--timing --timeout-ms N` managed checkpoint is refused
before publication, stdout remains empty and exit 1 still carries the typed
`checkpoint timed out before publication` error. An additional advisory,
bounded JSON line on stderr has `event: "checkpoint_timeout_phase"`, the
last entered `phase`, `partial_wall_ns`, cumulative `phase_wall_ns` for
coarse stages (including bounded checksum, changes, sort/merge and index
output), attempts, fully staged graphs, completed replay operations,
examined/effective changes and spill graph counts. These are accumulated
across attempts; the last phase can include exception unwinding/cleanup
and they are not CPU-time measurements. No graph names, terms, paths or
completed-success inference are reported. The line can be dropped if its
diagnostic sink is closed/full. A FIFO whose atomic write size cannot fit
the full record (for example a 512-byte Darwin pipe) receives one compact
record with `detail_truncated: true`: all counters remain present, but
`phase_wall_ns` contains only the last entered phase and `other_phases`
(total remaining wall, not an individually measured stage). The two
values sum to `partial_wall_ns`; do not infer timings of omitted stages.
Regular files and sufficiently large pipes retain the full existing schema.
If even the compact record cannot fit, the whole advisory line is dropped.
There is no partial record or blocking retry. Normal success timing/progress
output, untimed refusals, non-deadline errors and publication semantics are
unchanged.

### Managed vacuum progress

```sh
bin/triplebit dataset-vacuum data/managed --progress
```

The normal `removed\tN files` summary stays on stdout. Progress on
stderr starts with `waiting_for_writer` and `checking_readers`. A pinned
reader or backup makes the latter step fail without removing files.
After `verifying`, `graph_verified` counts each live graph. Only then
does `reclaiming` start. `files_unlinked` reports every 64 obsolete
components, and the final `complete` reports the durable removal count.
The JSON fields are `phase`, `verified_graphs`, `total_graphs`, and
`removed_files`. A graph event includes its `graph` name (null for
default). A failed or
interrupted vacuum may have removed some obsolete files; do not treat
an intermediate event as a durable final count. Live graphs, catalog
publication, and restart checks are unchanged.

For an explicitly prepared run:

```sh
bin/triplebit dataset-vacuum data/managed --verify-before-exclusive --progress
```

The extra option performs the same full live-graph verification under a
shared reader pin. Reads and commits can proceed while verification is
running; the pin keeps those verified files from being reclaimed. Prepare
does not remove files. It then releases the shared pin, tries the writer and
reader locks in the normal order, and confirms the catalog version and live
component identities again before deleting anything. File identity includes
device, inode, type, size and modification/change times rather than just
names or sizes. This assumes cooperating processes use supported dataset
operations on a local filesystem; direct edits to a data directory while
open are not supported.

The progress sequence adds `prepared` before acquiring the exclusive locks;
`deferred` and exit status 75 mean the attempt deleted nothing. A changed
catalog or component or a busy final lock does not trigger an automatic retry
or a full verification under exclusive locks. Corrupt data or I/O errors
still fail. Scanning/removing obsolete files and their final sync still
require the exclusive locks; plan for a maintenance window if there may
be many files. Both vacuum modes and dry-run use the same exact bounded-workspace v5
checkpoint and active-WAL validation as `dataset-verify`, with the same
eager compatibility fallback for unsupported or oversized inputs. This is
not a hard process memory cap: a fallback may need more memory; vacuum
does not become a background job. The normal lock and reclamation sequence
is unchanged.

To reclaim only after reviewing a specific catalog, pass the token from
`dataset-verify --with-version` to either vacuum mode:

```sh
bin/triplebit dataset-vacuum data/managed --verify-before-exclusive --expect-version "$version"
```

A token that is already stale when vacuum opens the catalog returns exit
status 4 before graph verification or deletion. If a prepared attempt loses
its locks or its verified generation changes after capture, it still
defers with status 75 and deletes nothing. Inspect a fresh version before
retrying; vacuum never substitutes a newer one. Successful reclamation
does not change the catalog token.

Use `--dry-run` to preview the files that would be removed. It verifies the
live catalog and uses the same locks and candidate rules as vacuum, without
unlinking anything. Its JSON summary includes the verified catalog version,
the candidate count and the sum of logical file lengths (not actual disk
space that would be freed). Obsolete graph-owner metadata is reported
separately and is not included in the counts. `--progress` reports
`previewing` and `preview_complete` instead of removal phases.
A prepared dry run can still defer with exit 75 and emits no summary. Pass
its returned token to a later real vacuum to reject a different catalog;
the token does not freeze the set of obsolete files between runs.

```sh
bin/triplebit dataset-vacuum data/managed --dry-run --verify-before-exclusive
```

## Upgrade and roll back

Quiesce writers, take a verified backup and retain the previous distribution.
Use the new CLI to run `bin/triplebit pack data/graph.tb data/upgraded.tb`.
Pack reads the committed source, including WAL, and writes a separate v5
snapshot. Run `verify` and compare application queries against the original
before pointing the new service at the upgraded path. To roll back before
accepting new writes, restart the previous service on its original snapshot.
After new writes, reconcile or replay them before switching the write target.
See [snapshot compatibility](snapshot-format.md) and [SDK compatibility](http.md#protocol-v1).

### Managed dataset upgrade

Do not point a new writer at the old managed directory during the
rehearsal. Quiesce writes, use the **previous** CLI to create a portable
backup, and use the **new** CLI to verify and restore it to a separate
directory:

```sh
old/bin/triplebit dataset-backup data/live data/upgrade-backup
new/bin/triplebit dataset-backup-verify data/upgrade-backup
new/bin/triplebit dataset-restore data/upgrade-backup data/upgraded
new/bin/triplebit dataset-verify data/upgraded
new/bin/triplebit dataset-list data/upgraded
```

Check representative queries, named graph identities and shared blank
nodes before moving traffic. Keep the old directory and distribution
unchanged. Before the new target accepts writes you can roll back to
the original path; afterwards reconcile new writes first. This is a
backup-and-restore upgrade, not an in-place downgrade guarantee.

The cross-version rehearsal takes two verified release directories
containing their archives, wheels and checksums, plus each expected
source commit. Archive versions can be the same while source and wheel
digests differ. The report records both packages' source/binary/wheel
digests, preservation after restore and rollback, and reopen after a new
write and checkpoint. The old v0.1.0 executable populates and backs up
the managed fixture; a current executable only initializes the empty
catalog because v0.1.0 did not ship a managed-dataset create command.

```sh
python3 tests/cross_version_managed_upgrade.py old-dist new-dist \
  --baseline-source "$OLD_COMMIT" --candidate-source "$NEW_COMMIT"
```

### Rehearse v0.4.0 with the optional resident helper

The [resident upgrade check](../experiments/memory/resident_upgrade_test.py)
uses the checksum-pinned v0.4.0 Linux CLI and Python wheel. The macOS CI check
builds the old CLI from its exact release source and installs the same wheel.
The candidate uses a separate source-built CLI, service and helper. The test
starts the old service while two committed transactions are still in the WAL,
takes and verifies a backup, and restores it into a separate catalog. It
checks default-path parity across versions, ordered mixed-predicate paths in a
named graph on disk and in memory, and a new WAL write after cutover.
Restarting the candidate **without** the helper preserves that write.

Keep the old CLI, wheel, original catalog and backup untouched. Switching
back to those files gives the **pre-cutover state**, not a downgrade of the
new catalog. After writes on the new target, stop writes and reconcile or
replay those changes before switching traffic. This rehearsal does not test
cross-version helper mixing, an in-place downgrade, or production cutover.

## macOS source installation

The published native archive targets Linux x86-64. On macOS, use a
C++20 toolchain (Xcode Command Line Tools), CMake, PCRE2 and Python 3.10+
with pip. From the intended checkout, build and install the native CLI in
a separate prefix, then build a wheel for that checkout:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
cmake --install build --prefix "$PWD/build/native"
python3 -m pip wheel --no-deps --wheel-dir build/wheels ./python
python3 -m venv build/service
build/service/bin/python -m pip install --no-index --no-deps build/wheels/triplebit_http-*.whl
build/native/bin/triplebit dataset-create build/local-data
build/service/bin/triplebit-serve build/local-data --binary build/native/bin/triplebit --dataset --port 7878
```

The default is a read-only loopback service. Open
`http://127.0.0.1:7878/workbench` to explore a managed dataset. Use
the same [upgrade and rollback procedures](#upgrade-and-roll-back)
on macOS source installations. Mac CI tests a separate CLI prefix and
an offline wheel install, not a downloadable macOS native archive. The
Linux release job runs the same operator workflow using the built archive.
A separate [macOS native package qualification candidate](macos-package.md)
can be built for a native Mac; it is not part of the Linux release publisher
and requires its own exact extracted-runtime acceptance.

## L4 acceptance evidence

[Exact standalone installation and upgrade CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/47586503736)
passed on commit `398de05080494512de5fffe023e899c2e7b8807a`.
The [Ubuntu 24.04 x86-64 package job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/47586503736/job/145882653968)
tested the native archive with an independently installed wheel, both
bare and with optional RDF, and the published v0.1.0 SDK against the
candidate. It demonstrated an old-executable managed backup, a new
restore and pre-cutover rollback, unchanged old data and backup, and a
new commit surviving checkpoint and reopen. The [macOS arm64 job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/47586503736/job/145882653933#step:7:1)
installed the CLI from source and a separate wheel, exercising the same
operator workflow: load, query, diagnose, roll back, export, restore
and use a read-only service.

This accepts the documented single-node install and upgrade paths, not
a new publication, native artifacts for macOS or Debian 12, or
production remote service support.

## Reproduce and validate

Install a C++20 compiler, GNU Make, pkg-config, PCRE2 and OpenSSL development
headers, Python, pip, setuptools and wheel. From a checkout run:

```sh
rev=$(git rev-parse HEAD)
python3 tools/release.py --ref "$rev" --output /tmp/triplebit-dist-1
python3 tools/release.py --ref "$rev" --output /tmp/triplebit-dist-2
diff -r /tmp/triplebit-dist-1 /tmp/triplebit-dist-2
python3 tests/release_operations.py /tmp/triplebit-dist-1 "$rev"
```

The release job builds the same Git revision twice in separate clean source
and build directories on one toolchain, compares every output byte, and
runs the installation, SDK and operations drill against the archive. The
drill migrates a v3 database with pending WAL, captures a live backup, edits
and checkpoints the source, then compares every restored triple. The release
job publishes the validated archive, wheel and checksums after the build
and sanitizer jobs pass.

## Disk-indexed reads for managed datasets

```sh
triplebit dataset-query data/managed query.rq --graph-memory-mib 64
triplebit dataset-profile data/managed query.rq --graph-memory-mib 64
```

Use the same option with `dataset-explain`, or call
`DatasetStore::open_disk(directory, graph_workspace)` from C++ with a
budget in bytes. A read captures one catalog and opens the referenced
graph indexes before yielding the view. The opened view still answers
from that generation if a later checkpoint or vacuum removes old files.
Blank-node identities are translated consistently across graphs. CLI and
HTTP result conventions are unchanged.

The budget is per graph, not a process memory cap. Large committed WAL
overlays can exceed the workspace; checkpoint or increase the budget.
The catalog and file descriptor count still grow with the graph count.
See [the HTTP option](http.md) for managed services. Exports and SPARQL
transaction updates are unchanged.

## Concurrent managed graph edits

Use `dataset-transaction` with an explicit raw-edit script to prepare changes
to existing graphs without treating unrelated graph changes as conflicts:

```text
BEGIN GRAPH EDITS
INSERT DEFAULT incoming.nt
DELETE <urn:archive> obsolete triples.nt
INSERT <urn:archive> replacement.nt
COMMIT
```

Use one statement per line, and replace `COMMIT` with `ROLLBACK` to discard the
batch. Use local N-Triples files relative to the command's working directory
(paths may contain spaces); blank-node labels are graph-local. Create named
graphs separately before starting. `QUERY`, SPARQL, and graph creation or
deletion are not allowed in this mode. In C++, call
`DatasetStore::begin_graph_edits` and use `apply` with a separate transaction
per writer. Use normal `BEGIN` for query-dependent and SPARQL transactions.

To require an exact **local** starting catalog, obtain its `version` from
`triplebit dataset-list data --json --limit 1` and run
`triplebit dataset-transaction data edits.txn --expect-version TOKEN`.
The list reads catalog metadata, not graph contents. If the edits are based
on data you already read, use the version of that read; a freshly sampled
version does not make an older decision current. After restoring a backup,
use `dataset-verify --with-version` or verify the restore receipt's token
with `dataset-verify --expect-version TOKEN` to check graph integrity.
This option is only for `BEGIN GRAPH EDITS`. A mismatch stops the transaction
with exit status 4 before any edit file is opened. The commit checks the
same version again under the writer lock: a concurrent commit to another
graph or a checkpoint can also cause exit 4, even for an empty batch. No
part of the rejected batch is published. Inspect the new version before
deciding whether to retry. In C++, use `DatasetStore::begin_graph_edits_at`.
Tokens belong to the local catalog: do not substitute a source catalog's
token after restoring its backup. This is not a replication cursor.

Add `--with-receipt` to that guarded command to receive one JSON object on
stdout after a successful `COMMIT`. It contains `status: "committed"`,
`previous_version`, `committed_version`, `inserted`, and `deleted`. The versions
come from the transaction under the writer lock, not from a later read of
the catalog. A matching no-op returns the same version in both fields and
zero counts. Counts are the existing transaction edit counts, not a diff.
A rollback or rejected transaction has no success receipt. In C++, call
`commit_with_receipt()` on the version-guarded transaction.

The receipt is not stored. A process interruption or output failure after
publication can leave a committed edit with no delivered receipt. Inspect
the current catalog before deciding whether to retry; do not blindly
resubmit with a newly sampled version.

For large graphs, pass `--graph-memory-mib 64` to `dataset-transaction` for
this script form, or pass a nonzero byte budget to `begin_graph_edits`.
Each touched graph uses its disk index rather than materializing the base.
The configured workspace is **per touched graph**, not a process RSS cap.
The graph catalog, scratch files and OS caches are separate. Large pending
WAL overlays or oversized terms may exhaust the workspace and abort the
whole transaction; checkpoint first or allocate more workspace. The default
without this option and the HTTP/SPARQL update paths are unchanged.
See the [1M and 10M checked edit examples](benchmarks/l3-managed-graph-edits.md).

Disjoint writers can prepare and sync their WAL files at the same time. The
transaction keeps its reader pin, so vacuum cannot remove a staged file.
Under the dataset writer lock, each commit revalidates every touched graph,
even if an edit matched nothing, then installs its already-synced WAL files
and publishes one durable catalog while preserving unrelated commits. A process
interrupted before catalog publication leaves unreferenced files that
vacuum can reclaim. If a touched
graph was updated, replaced, dropped, or compacted, the complete transaction
fails with a conflict; restart it with fresh input. Readers keep their pinned
snapshot. It is not a same-graph merge, parallel durability barrier, or a
throughput guarantee; existing HTTP/SPARQL write behavior is unchanged.

### Experimental embedded write-status receipts

A recorded managed transaction binds a caller-generated 128-bit request ID to a
caller-supplied SHA-256 digest of its full request. The native caller must
compute the digest from the exact request semantics; it is not supplied by an
untrusted remote peer. The record and graph changes have one HEAD publication.
A recorded no-op still publishes a catalog version. A successful lookup returns
the original commit versions and counters. Absence is not a negative receipt:
a request can still be queued or in flight. A repeated ID with the same digest
returns the old record; the same ID with a changed digest is rejected.

New IDs are admitted up to the dataset's configured limit (1,024 by default,
or an explicit 4,096). Lowering the limit or restoring under a lower limit does
not remove existing receipts; new IDs are rejected while at or above capacity.
The system never ages out IDs or silently replays them.
It adds no RDF triples and is disabled unless explicitly enabled. The embedded
API itself has no authorization or network retry contract. Checkpoint, vacuum and
backup retain the receipts; restore retains historical commit-version strings
from the source, not versions of the new restored catalog. The first recorded
commit writes a new catalog format that older tools cannot open. Do not use it as
an in-place rollback path. These bounds are a prototype and not a deployment
recommendation.
