# Deterministic sequential preview fixture cleanup

Test-only change against source `c7719ec5884c851defae8fcc9f91bfe304ba9eb5`. The full integrated HTTP suite previously failed at the immediate SDK preview following a successful guarded preview. The original complete log remains preserved (SHA-256 `afbb24661ba5082adae43a1a8dd47b8b09fc5b9ce931d226f4bb31366a85cdc2`); its final sequence was 200 then 503, with `ServiceError: another bounded inspection is active` at `tests/update_preview_http.py:137`.

Cause: the real handler acquires the nonblocking inspection lock, sends a response with Content-Length, writes the response body, then releases admission and inspection in its finally block. A client may finish reading the complete Content-Length body before finally executes. Its immediate follow-up can therefore correctly receive 503. The fixture erroneously assumed that a consumed 200 equaled handler cleanup. No production behavior or busy semantics changed.

The deterministic real-service proof pauses only the first handler's test-wrapped inspection release, after response body has been sent. It proves first client consumes 200 while that handler still owns the inspection lock, second request legitimately returns 503 / no-store / busy, explicit event releases first, actual handler completion signaled, and a new third request returns 200. No artificial sleep, retry or timeout relaxation. Each of six independent runs executes this proof, all original opt-in, auth, malformed-result, request size, version, SHACL, no-publication and actual held-reader timeout assertions.

The sequential smoke block arms a specific completion event for each actual request. Only its test endpoint claims that event on the actual connection; it signals after normal `Endpoint._handle_connection` returns, including all handler, admission, inspection and connection cleanup. Raw HTTP, oversized request and real SDK transport calls use the boundary. Mocked SDK wire-format tests do not make requests and do not consume events. The sequential arm allows one claimed connection per event and fails on an unexpected connection or missing handler completion. Existing explicit busy and timeout tests remain unsynchronized with this wrapper.

## Exact evidence

Same source Python/harness, fixed independent B1-C1-B2-C2-B3-C3 qualification, six exits 0. BIND baseline binary SHA-256 `7433052ac5cd32750c8f8b9583d0ec29d243caa14a5256298e238cb5d04e5001`; SELECT projection candidate SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. All six explicit proof sequences observed 200→503→cleanup→200, as well as original held-reader 504 and exact unchanged dataset file bytes. This is fixture synchronization, not a product bug fix or performance measurement. Full integrated HTTP rerun remains a separate gate.

Run the fixed fixture against either exact binary:

```sh
PYTHONPATH=python:tests python3 tests/update_preview_http.py /path/to/triplebit
```

[Six targeted fixture logs](p1-update-preview-fixture-sync.log.gz), deterministic gzip. One machine-local checkout path prefix was replaced with `<checkout>/` for publication, preserving all result and error text. Published log: 15519 bytes SHA-256 `dcc2a171d567def9c7e6e0281a22d2bc372e7c76683374d301a9500d1050dbb2`; gzip 783 bytes SHA-256 `62dac8fc533b3bdcffe29940b9bb0cd0ddee01ec62176294d09e232183b409e7`. Original retained separately. No credentials in synthetic loopback logs.
