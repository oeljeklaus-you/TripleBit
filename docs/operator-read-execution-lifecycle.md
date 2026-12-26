# Operator read execution lease: terminal response regression

## Failure and diagnosis

The GitHub-hosted Ubuntu CI run
[51922990427, Node SDK step](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51922990427/job/160534452224)
at source `1f9360563291ed99e443cb70e62e2ada85fe180d` failed in the
first healthy operator verification scenario. Two HTTP 200 responses were
followed by HTTP 503; the SDK surfaced `TripleBitReadError` with
`code: busy` and `status: 503`. The preceding Node guarded write tests
had passed. This was not a SHACL negation result mismatch.

The verification and graph-info handlers held the general execution
admission slot and single inspection lock through their terminal socket
send, releasing them only in finally. A following read could receive a
real pre-dispatch busy refusal even though the previous native execution
and receipt were complete. The earlier native product was used to
reproduce this scheduling window deterministically, not by repeating a
probabilistic request sequence or increasing a timeout.

## Narrow change

The candidate releases both execution leases after native child cleanup
and materialization of the bounded successful receipt or typed error,
before sending the terminal response. This covers graph-info and the
verification handler's dataset verification, receipt preflight and
receipt segment status variants. Outstanding socket sends remain subject
to the existing connection cap; active inspection/native work still
owns both execution leases. Finally releases only still-held leases on
other exceptions. Cancellation, error payload/status, authorization,
catalog pinning, SDK no-retry behavior and write/preview handlers are
unchanged. Other routes and general HTTP concurrency are not addressed.

## Evidence

Qualified candidate `8a568cb43fb0128353413fcc704351e562548f00`, tree
`7f70f50b22039a0231b21490265a0adf17aace4e`, based on the exact failed
public source. No native source, headers, Makefile or CMakeLists changes:
recursive Git blob listings of those paths match the previously qualified
Linux build at `385db6d1cc3ed2ff8e45bd5ec54dc46565b3a7d9`. Linux
borrowed CLI SHA-256:
`74ff88421e4ec36a49b79a9c5556f5f7753f464cfc01265bedd290163f8c6432`.
The candidate ran with Python 3.12.16 and Node v24.24.0 on Linux x86-64.
The separate Mac control used arm64 macOS 26.3.1 and the previously
qualified native CLI from `c43fa05` (SHA-256
`36e02ac1b04a334f2f4450151369841a99fe84eea43d5e1d0b1b3915e0c2f10b`);
Linux-only full verification was not attempted on macOS.

- **Negative control:** a real Mac graph-info response received 200
  before a deliberately held cleanup; the next request returned
  503/Retry-After 1, and after releasing cleanup an exact 200 followed.
  The new deterministic test also failed on the old server with the
  terminal-response send deliberately paused. The exact old Linux
  verification handler reproduced the same 503/Retry-After 1 and
  `another verification is active` error; expected negative test exit 1.
- **Mac candidate:** real graph-info success and stale-409 cases passed
  a single-worker, zero-queue test. The initial held execution lease
  refused a concurrent request with 503/Retry-After 1. After execution
  finished, the still-paused terminal send no longer prevented a second
  independent exact 200.
- **Linux candidate:** eight deterministic cases passed with one worker
  and zero queue: graph-info to graph-info, verification to graph-info,
  graph-info to verification, and verification to verification, each
  with initial 200 or stale 409. Each observed genuine held-lease busy
  refusal, next exact 200 while the first terminal send was paused,
  original exact result or typed error, read-role 403, no-store/API
  headers and byte-identical complete catalog contents.
- **Full suites:** `tests/javascript_sdk.py` and
  `tests/http_service.py` both exited 0 against that exact CLI. The
  original Node verification scenarios passed disabled, healthy,
  damaged, cancel, healthy after cancel, 64 MiB healthy, memory
  refusal and timeout. Full HTTP repeated the eight cases and retained
  the existing preview cleanup busy-refusal control. The optional RDF
  parser was absent; its multipart Graph Store test was not qualified in
  this run.

Local raw logs retained the observed results; these are their SHA-256
identifiers (raw logs are not included in the source tree):

| Log | SHA-256 |
| --- | --- |
| Old Linux verification deterministic negative | `052aef7ef2884b6026087b4c4ed7a767818cadaab7a3246a2a44b5318a1da690` |
| Linux targeted eight-case control | `f8769b34ee7fc5566b59fea8903632d1c90a8eb599ecbcc2b1b6689ac4c38e20` |
| Linux full Node SDK | `5932fcfcec631336b0c419dac0e8f547fdc95954fe57f04bcd1e03f102bd54c5` |
| Linux full Python HTTP | `30c0f2dbac1d31ca72dde2ed100911056f61c29d8601ced379c8593b60bb4225` |

These are synthetic-fixture correctness and lifecycle gates. They do not
establish a throughput or latency improvement, wider concurrency guarantee,
production readiness, or a newly completed hosted CI run.
