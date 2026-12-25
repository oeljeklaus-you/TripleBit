# Managed mixed HTTP pilot: address-space prewrite qualification failure

2026-12-25 UTC+08, exact product source
576cef6b1d060fb585fc1ff80b8dcf764ba14e8f, native
5bce0ed52876e76b49e1fd055b50fdcf6043b7b2, verified CLI SHA256
ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1.
Private synthetic fixture only. Original known 1,000,002-triple wide
checkpoint seed was copied, source file manifest verified before/after,
initial native sorted export independently matched known SHA256
811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d
in both trials. Seed original unchanged and private fixture cleaned.
No product source or production data changed.

Intended qualification: five HTTP workers (one coordinated fenced
recorded writer, four readers), queue2, 8 MiB native graph workspace,
disk scoped/reused default reads, bounded writes, authenticated local
service, 10s native timeout. Each of 120 unique IDs should atomically
add same marker to default + named event graph; exact receipt chain,
actual version-pinned Graph Store GET or explicit stale 409, unpinned
base point and complete cross-graph UNION prefix. Post-load controlled
queue0 held write and explicit busy, stale-fence refusal/absent receipt,
exact replay, final full independent RDF export. Setup/final CLI/sort
hard 128 MiB per-process address-space cap; service hard per-process
512 MiB then 768 MiB only after non-writing preflight failure, separate
sampled aggregate RSS guard512 MiB, private disk cap1.25 GiB, overall
240s monotonic budget. Synthetic role tokens not retained or printed.

## Initial trial (failed)

Sequential 512 MiB read-only cap smoke exact: graph metadata, actual
pinned empty named graph, large-base point, empty cross-graph UNION,
receipt usage. At the concurrent workload start, two read requests
disconnected; server logs show two Python executor
"RuntimeError: can't start new thread" under the hard 512 MiB process
address-space cap. Current aggregate sampled RSS peaks only 32.1 MiB
(smoke) and 25.6 MiB (mixed), not a whole-service hard memory cap.

The first tracked recorded POST was reported by server log as HTTP
204 empty. Harness incorrectly insisted on Content-Length even for
204; existing server reply intentionally omits that field. It aborted
before obtaining a verified receipt. Two observed reader cycles
returned an atomically consistent prefix1 cross-graph UNION, one pinned
initial empty graph, one explicit stale initial pin. These do **not**
establish the first receipt or final model. No further tracked writes,
no retry of that ID, no claim of commit chain or full data correctness.
Private clone deleted safely, original seed unchanged. Terminal exit1.

## Separate fresh trial (failed before tracked writes)

Corrected test-only 204 handling, new synthetic ID namespace, fresh
private verified clone. Sequential cap smoke exact. Added simultaneous
four reader smoke and one deliberately stale-fenced control ID using a
known prior catalog version (must refuse/no mutation).
The 512 MiB concurrent prewrite yielded four read/receipt transport
disconnects and four server "can't start new thread" traces; 512 stale
write returned 409 in server log. HEAD checked unchanged before
approved fallback to 768 MiB; once at 768 MiB, verified that earlier
512 stale-control receipt was absent.

512→768 MiB only before any tracked write, aggregate guard unchanged.
At 768 MiB sequential smoke exact again, but five-way prewrite failed
with three read RemoteDisconnected and three server thread-start
errors. Stale control itself explicitly returned 409/not_committed
with absent receipt. Sampled RSS peak ~43.7 MiB, five processes
observed, far below aggregate guard; private disk peak 506,094,962
bytes (~482.6 MiB) and free minimum 9,421,070,336 bytes. Source original
manifest verified and temporary clone cleaned. Terminal exit1.

No tracked writes, receipt chain, complete reader measurement,
controlled postload busy/replay or final model were attempted on this
fresh trial. Failing to create Python threads under hard per-process
virtual address-space cap despite small sampled RSS is **not proven
RDF corruption, not total RSS exhaustion**, nor a completed mixed
service pilot. Need independently diagnose server virtual address
mappings/thread stacks and allocator behavior, choose an explicit
operator resource envelope supported by further evidence, and repeat
only a new separately authorized synthetic qualification. Do not
silently lift limits or infer commitment from missing receipts.

Artifacts (all synthetic):
[initial harness](p3-managed-http-pilot-initial-harness.py.gz),
[initial raw events](p3-managed-http-pilot-initial.jsonl.gz),
[initial terminal failure](p3-managed-http-pilot-initial.log),
[initial server logs](p3-managed-http-pilot-initial-server.log.gz),
[fresh raw events](p3-managed-http-pilot-fresh.jsonl.gz),
[fresh terminal failure](p3-managed-http-pilot-fresh.log),
[fresh server logs](p3-managed-http-pilot-fresh-server.log.gz).
[Corrected pilot harness](../../tests/managed_http_pilot.py) is
standalone qualification work, not a default CI pass claim.
