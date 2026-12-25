# Synchronize SPARQL observability fixture on actual admission cleanup

The [hosted macOS 0b95865 CI job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51804909094/job/160156393772) passed all 50 CTest cases, then failed the HTTP/SDK fixture at tests/sparql_observability.py line 95: an immediate update got HTTP 503 busy after successful GET/form POST queries. Linux and other core CI jobs passed. A successful response can become visible before the outer handler finally releases its admission and connection slots. This is legitimate bounded service behavior; the strictly sequential fixture did not wait for it. It is not evidence of a mutation or RDF correctness defect.

The test-only proof consumes two real 200 replies, explicitly holds their post-reply cleanup while the single worker and one queue admission slots are occupied, submits a different INSERT once and requires a 503 busy refusal, releases the two handlers and waits for their actual completion, then submits the original positive update exactly once. An independent native ASK after closing HTTP verifies the refused marker is absent. All existing admitted-operation metric totals, slow threshold, held query, queued cancellation, explicit busy, native timeout, authorization/transport refusals and privacy assertions remain. Sequential test requests use exact handler completion conditions, not added sleep/retry or a different queue/product policy.

Fixed independent functional proof order B1-C1-B2-C2-B3-C3, **six exits 0**, with baseline native SHA-256 `7433052ac5cd32750c8f8b9583d0ec29d243caa14a5256298e238cb5d04e5001` and current native `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75` and identical service source. Final targeted current run also passed the explicit rejected-marker metrics privacy assertion. Linux local functional evidence, not a macOS hosted rerun or performance result.

```sh
PYTHONPATH=python:tests python3 tests/sparql_observability.py /path/to/triplebit
```

[Six targeted proofs and final focus log](p1-sparql-observability-fixture-sync.log.gz), deterministic gzip. 7 machine-local checkout path prefixes replaced (if any), result/error text retained. Published decoded SHA-256 `09a52fb2e88694523cc91a602c2d407f46bcdda39220e5417bc7dcd6b208124e`; gzip 1013 bytes SHA-256 `539623279c20c42a7d59b1945323a843008da852bd583611bfcf1139dc7076db`. Original retained separately. Synthetic local requests only; no credentials. Full HTTP regression and hosted macOS rerun are separately qualified.
