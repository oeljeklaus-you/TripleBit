# Restricted DISTINCT conditional COUNT/SUM witnesses

This unreleased source extends only the existing pre-group conditional
aggregate profile: `COUNT(DISTINCT IF(EXISTS/NOT EXISTS, term, term))` and
`SUM(DISTINCT IF(EXISTS/NOT EXISTS, term, term))`. The witness is evaluated
once on the complete original input solution and active graph, not during
deduplication/replay. The original narrow triple/GRAPH witness and term-only
branch restrictions remain; general aggregate witness shapes, other
aggregate kinds, graph/security scope and packed-aggregate eligibility are
unchanged.

Both ordinary expression values and pre-evaluated conditional values now
share the existing lexical RDF-term DISTINCT key path. Eager execution
uses the ordinary per-aggregate set; bounded execution uses the existing
aggregate-index-prefixed external sort and ordinal replay. No numeric-value
canonicalization is used for DISTINCT: lexical `02` and `2` integer terms
are distinct and together sum to 4. SUM input errors poison its result
before or during replay, COUNT skips unbound/error inputs, and the unused
IF branch is not evaluated. Genuine empty implicit groups produce zero;
explicit empty groups produce no rows. COUNT(DISTINCT *) still compares the
original solution domain rather than synthetic witness values.

## Exact source and build

Public transaction/bulk base `81e09d04f339f8b4c73f2f92c37614a3214af24b`,
tree `5044bc0a7d7a45edc05ef9fc42560d645d0b53e5`. Tested candidate
`b6c49afda0c7421ecc762c6880134b5c38d4f198`, tree
`9e162e0c7185dbb4fb3a5a5cb451dca4f11c5a51`. Candidate native CLI SHA256
`73da88c946a0fa49417775e71fe1fecd842afb2fb2f46cc20d4258f910261e2e`.
Stock CLI and independently relinked stock SHA256 both
`81dbc951831f172c17c9df8a4c9d6a6c5ab88fdf3dfd2c61db14a47615f85c20`.
Exact Make flags and transitive source/dependency bytes matched for 27
read-only reused objects. `src/query/algebra.cpp`, `src/sparql/syntax.cpp`
and `tests/engine.cpp` were freshly compiled with the same flags; all nine
native executables were relinked. Object/dependency/link provenance
SHA256 `c6eaea27185dfc02dbb0ead6581136b167065ddc44922e1ddf7df05a1da28eb3`;
Make recipe manifest SHA256
`74dac5c991af1ad76fef80db10326942634a7c7446bb815f7e329e50e489bfcf`.

All nine actual native Make-equivalent invocations passed on the first run.
Native fixed 256 KiB workspace fixtures assert observable grouping,
aggregate DISTINCT and SUM replay spills, exact counts, old/late SUM
poison, lexical RDF keys and earliest-ordinal floating replay. The tests
also require exact touched storage checksum diagnostic, untouched-CRC
control, cooperative pre-cancellation/after-output cancellation and
programmatic rejection of excluded witness shapes. The workspace profile
is not a whole-process RSS guarantee. No timing benchmark was run.

## Independent oracle and complete regression

The stock binary refuses the new direct DISTINCT witness syntax with exit
1 and empty stdout. The candidate returns the exact two integer-one
aggregates. [Independent new query fixture](../../tests/conditional_distinct_aggregate_exists_semantics.py)
contains 18 exact ordered typed cases, all matching native eager, bounded
disk and Apache Jena TDB2 5.4.0. The three-hop named shipment witness
with duplicate witness paths and input rows, UNDEF and anti-witness has
COUNT DISTINCT 2, SUM DISTINCT 6, ordinary count 3, ordinary sum 10,
COUNT(*) 5, COUNT(DISTINCT *) 4. Explicit BIND rewrite, separate original
solution-domain, lexical-form, selected/unused error, empty-group,
implicit/named active graph, graph-local blank and optional controls are
included. Earlier non-DISTINCT conditional witness reference retains its
one explicitly documented Jena GROUP alias shorthand difference (24/25
exact, one pinned divergence); explicit BIND control and other cases
match. Earlier SUM errors match all 31 references. Earlier aliased GROUP
BY witness reference matches its 18 direct/BIND cases. No blanket
SPARQL or Jena conformance claim.

The full native and 19 subsequent sequential functional gates all exited
0. The raw local logs are retained; hashes of the original logs are
listed below. The [sanitized gate excerpts](p1-conditional-distinct-aggregate-gates.log)
record exact output and exit statuses, not timing data. Every functional
gate preflight required at least 4 GiB workspace free. The extended bulk
fixture still verifies 48,000 rows / 37,824,039 bytes and exact CLI digest,
admission, cancellation and fault controls; bounded formats, transaction
command surface, SHACL and RDF regressions pass. Full Python HTTP and
Node SDK pass, including explicit named-graph selection/refusal and
stale fences for the new conditional DISTINCT query. The existing
optional multipart RDF parser control reports that the parser is
unavailable. Java package rebuild was not run (no Java source changes);
this is functional source qualification, not a release package gate.

| Actual gate | Exit | Raw local log SHA256 |
|---|---:|---|
| native | 0 | `abe77adae36fd8469fe98e7f60832444c0b2d5791b321bd51cd6171fa78418d0` |
| baseline-negative | 0 | `6113d80575db44c1a11afd9c2445a0b1a5d8cf39b7b8e168deda842cc0736593` |
| jena | 0 | `fe9aa3d7cb58fe70a9fdb32a080f5b92e96b89ef875e5a17875b249a951440aa` |
| command-surface | 0 | `352a7c21b7aab361f11c62e56a1744d34b31a99c2966f2c7640a97509ede9b98` |
| dataset-cli | 0 | `96877cf697279c03c623772a7fc8aacd86ad059df93fa1c0a9767c84829ead38` |
| node-jena | 0 | `34c1216467324ac3ae8fd51918bf3a6bd623a6735e8d04cfd968143a49cee483` |
| disjoint-jena | 0 | `7cb316a4c6a11469edfcfdaaf6f504595a27b4ccd95a87c4485c3971868f1553` |
| qualified-jena | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| not-jena | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| and-xone-jena | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| or-jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| rdf | 0 | `54ce758f73bf652f4d2ca5548c7fc859a8ff4eca6528faef8780b9c831acec34` |
| group-key | 0 | `8f93ae9ad740a4bc3352277877196b2476ed221ca8266bb3c1e5001843914072` |
| prior-aggregate-jena | 0 | `0c8eef70594b445120c50d263dfba56ca46dad1b4b289ff7013773df5930599e` |
| prior-sum-jena | 0 | `85b763ade4c9ec45ed77d99f7f40761168875f87dcf24c0f18572f0211025bb4` |
| path | 0 | `5ff297c91ba1a53d75af6df35614fe364820c6d2788255d0615962507bb17f7f` |
| bulk | 0 | `b5f966401caf6f2f8f2de20869978d66220cf779d381a260b8ba4a7158987eaf` |
| bounded-formats | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| python-http | 0 | `5a02c34975fec855286864da65db026727879e49d1c5cafaf5bccf63d033596c` |
| node | 0 | `65ff3c99fb8fc31908c633c3a6faebb142fb9eaa9b2dc695d5d984c4e5400646` |

Sequential 19-gate status log SHA256
`7a93694ebc2b34ee03e7cc2fdb4f326bf061b3757937fee7f0a9f49e276cc9b0`.

## Final test-only successor integration and corrected installed-path gate

The public corrective recovery fixture successor is
`114b430739fda29ab806dd33a21e0bb6349f12d6`, tree
`6f6269785a188bb00e8ab1fde4ebc5ecc726093c`. The two conditional DISTINCT
commits rebase cleanly to `924ebfbfebdcf2c3b285d723dc54e0e4affb8f22`,
tree `a9f7daa2fd22e58751071aebb289240ec422b582`. The complete diff from
the tested `b6c49af` is exactly the corrected `tests/managed_recovery.py`
and prior transaction-fence qualification documentation. Every
`src`, `include`, `python`, `sdk`, `Makefile`, `CMakeLists.txt` and all
other previous gate files are byte-identical to the tested candidate.
No product recompilation was needed or performed.

Both actual corrected installed-path `managed_recovery.py` and
`backup_read_takeover.py` passed sequentially with a temporary copy of the
already-qualified CLI (same SHA256 before and after each gate), exact
candidate Python source and independent ≥4 GiB workspace and `/tmp`
preflights. The temporary fixture and binary layout were automatically
cleaned. Corrected normal transaction commit/fence expectation and stale
foreign-token refusal, guarded receipts, prepared vacuum, backup/restore
and independent HTTP read takeover were verified. This is a byte-verified
installed-path functional test, not a rebuilt wheel, receipt helper,
release archive, or Maven qualification. The prior public corrective
successor separately records its installed wheel/receipt helper evidence;
that is not attributed to this candidate. Actual extra gate log hashes:

| Actual installed-path gate | Exit | Raw local log SHA256 |
|---|---:|---|
| managed-recovery | 0 | `c75a0f3836b0fd8d3bdbb8e1c84a79b99f438ef2651a1c70ab2d2a60c6bba971` |
| backup-read-takeover | 0 | `6617ed12cbbe938f8fcee840b7e40e5eadf4ea888c65fa4600e6d2f28ccc9eb2` |
| corrected-gate | 0 | `f0284b343f4424ae06c20967b59227a380690ba5986f0169c743f1586d9f6ae2` |

No performance, release, broader aggregate-argument or production SLA claim.
