# Selective HTTP read latency: architecture assessment

2026-12-25, source `f107f6e` (native `5bce0ed`).
[Observed HTTP stages](p2-http-phase-diagnostic.md) establish warm
persistent native worker reuse and cached snapshot pin; not a
per-request process startup or full database reopen. For point,
multi-property and three-hop, query/export is already small compared
with full HTTP wire time. The second executor's per-request overhead
was observed at roughly 5–10% of wire, and JSON conversion only
1–3% for these selective results. The [bounded Python JSON](p2-json-binding-cache.md)
and [native J](p2-native-json.md) experiments were not retained:
the latter significantly improved broad ASCII-result tails but
repeated fallback control regressions blocked acceptance.

Current HTTP server intentionally closes connections. The connection
semaphore and HTTP executor own a slot for the entire accepted
connection, and the header deadline reader is initialized once and
disarmed after the first complete header. Simply enabling HTTP/1.1
keepalive is therefore not safe: it can leave idle connections holding
slots, fail to rearm subsequent header deadlines, admit ambiguous
leftover request bodies, and delay cancellation or shutdown. Keeping
a connection might remove accept, handler scheduling and setup, not
the per-query engine executor, native pin, pipe or serialization
(and the actual savings are not measured).

A future **opt-in experimental** read-only standalone service could
permit one bounded reusable connection slot, an explicit keepalive
request on successful direct SPARQL reads only, short rearmed
absolute header/idle budget preserving the buffered input, and strict
request-count/connection-lifetime limits. Fresh request admission,
Host/Origin/auth/query-ID validation, exact GET/POST body framing,
close on errors/truncation/TE/EOF/shutdown, and fresh/cancellation
capacity must be retained. No persistent writes, managed/scoped
or authenticated prototype path, no default behavior change. Compare
the unchanged close path, opt-in build using close, and persistent
HTTP client on identical same-host data/queries, including periodic
reconnects, socket/child counts, cancellation, busy, slowloris and
shutdown checks. No performance claim before measured parity and
reproducible gain.

Decision: defer this architecture experiment and second-executor
rewrite. Prioritize directly measured concurrent service behavior
and operational soak/readiness; no HTTP, engine, API or default
configuration changes follow from this assessment.
