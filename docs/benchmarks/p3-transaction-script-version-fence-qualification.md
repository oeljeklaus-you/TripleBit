# Reviewed catalog fences for ordinary transaction scripts

This unreleased source extends the local `dataset-transaction` CLI to
accept `--expect-version TOKEN` for ordinary `BEGIN` scripts. The
underlying native engine already has `DatasetStore::begin_at`, verified
for normal SPARQL transactions. The CLI formerly exposed that style of
precondition only for raw `BEGIN GRAPH EDITS` scripts.

For a reviewed multi-statement migration, inspect the catalog version
before opening the script:

```sh
triplebit dataset-list data/managed --json
triplebit dataset-transaction data/managed reviewed.txn --expect-version REVIEWED_TOKEN
```

A stale token fails at BEGIN before staged statements or query output.
The existing engine rechecks the exact catalog while holding its
publication lock at COMMIT, including no-op commits; concurrent changes
to unrelated named graphs also make the reviewed token stale. If the
token becomes stale after a staged QUERY has emitted output, the script
can still exit 4 at COMMIT with no publication. That prior output is a
preview, not a commit receipt. Validated final views retain the existing
SHACL validation and atomic publication path; ROLLBACK discards staged
changes, and malformed trailing statements prevent publication.

No engine, header, storage format, durable receipt API, HTTP/SDK
semantics or per-query deadline has been changed. The unversioned and
raw graph-edit script behavior is unchanged. `--with-receipt` and
`--graph-memory-mib` remain graph-edits-only; a normal BEGIN with those
options refuses before staging. See the [query language guide](../query-language.md#run-one-explicit-managed-transaction).

## Actual exact transactions

The [command-surface fixture](../../tests/command_surface.py) runs actual
native CLI processes against private synthetic data. A real fenced
recorded append changes the reviewed catalog. Both stale normal scripts
(COMMIT and ROLLBACK) containing a deliberately missing subsequent file
fail with exit 4 and empty stdout before processing that file; all
managed files and exact N-Quads remain unchanged. Malformed/repeated/missing
tokens and unsupported normal-script receipt/workspace options fail
without staging. Matching scripts stage two SPARQL updates, observe the
staged result through QUERY, and verify both rollback and malformed
trailing-script refusal. A current guarded COMMIT publishes the exact
derived RDF and repaired field. Current no-op COMMIT, with and without
SHACL, retains the catalog version and files. SHACL nonconformance
returns the exact existing code-3 report and unchanged model.

Two actual independent-process races are synchronized on the flushed
staged ASK result, not a sleep:

- A mutating script with final SHACL validation observes its private
  staged row. A separate writer commits an unrelated named-graph change
  before the script receives COMMIT and EOF. The script exits 4 without
  additional stdout; its staged row remains absent.
- A plain read-only staging/no-op script observes the current model.
  A second unrelated writer commits, then the script receives COMMIT and
  EOF. Its no-op commit also exits 4 instead of accepting the stale
  catalog through the ordinary no-write shortcut.

Both races assert exact winning HEAD and complete file/model equality
after the failed script, the original durable receipt identity and count,
and independent structural validation. The exact previous public
binary refused a matching normal BEGIN `--expect-version` with exit 1
(the graph-edits-only error), empty stdout and unchanged source files.
This expected negative demonstrates the previously missing CLI capability.

## Exact combined local functional gate

The transaction candidate source is
`ef0361f7a61fd8c7178339abe4941929f8835da1`, tree
`314dd750f2518d844ca3c6b04e2f29d7f0e98902`, on public source
`d61547fb485fa8baa2e4eb6fb7735757decd0385` (opt-in bulk TSV).
The exact predecessor binary is
`f80371fee895ed8e4c8f51ed97aa7be7ea368e41e1c4d183effade9581d4cb47`.

Only `src/cli/main.cpp` was freshly compiled; the other 29
objects match the qualified predecessor stock objects, their earlier
quota object hashes, all transitive source/dependency bytes and the
identical Makefile. The initial literal path-set comparison identified
four equivalent dependency paths spelled with `../`; after lexical
normalization the full dependency sets and their bytes matched exactly.
Every affected executable was relinked under the existing Make compiler
and link flags. The jobserver was set to pipe mode (no compiler flag
change). Reuse-manifest SHA-256
`24cc9a4e532e3bee89622d65193743e80631bfef99370dfd7cd6d64b5ec0a78a`,
one-TU dry-run command manifest
`d41398f3a0249bed1748a3552df6b4679e319afe8055cba67e891bfd99e4874c`.
Exact candidate native CLI SHA-256:

`81dbc951831f172c17c9df8a4c9d6a6c5ab88fdf3dfd2c61db14a47615f85c20`

Before the bulk fixture ran, the independently reviewed test-only
extension `f17bb9146a2f8df631dc3278565c09068e42801c` (one
`tests/bulk_tsv_export.py` change) was cherry-picked into
`893e9d50c8d84038d95f4b9108e1be4f06e6ff75`, tree
`c0a7f62714562c2b87856bff99ac7af8b1a963ef`. Product source and
the candidate CLI bytes remain identical. Earlier gates do not use the
extended fixture; its actual combined gate was run once after the
test-only integration.

The extended [bulk gate](../../tests/bulk_tsv_export.py) returned
48,000 exact rows / 37,824,039 bytes with a matching native CLI digest,
and verified an ordinary authenticated SELECT completing during a
deliberately slow bulk transfer. Ordinary TSV of 16,191,007 bytes
remained exact, whereas the independently calculated negotiated XML
representation of 17,556,158 bytes refused at the second spool under
the unchanged interactive 16 MiB cap. Prior bounded RDF format
assertions passed. These are functional controls, not performance
or throughput measurements.

Sequential functional gates checked at least 4 GiB free workspace
before each invocation and retained the established timeouts/caps.
No benchmark, timing comparison, threshold relaxation or retries were
performed.

| Actual gate | Exit | Raw local log SHA-256 |
|---|---:|---|
| `native` | 0 | `f6d06ced14314f83cc6aa803f00eed5947b5ea68c8be6a9fe7f930f4436958ac` |
| `baseline-negative` | 0 | `c9122b489e3daf4ea5f5e9fb8a5cb43e888fa148009b5b046b741deb2769fcb7` |
| `command-surface` | 0 | `352a7c21b7aab361f11c62e56a1744d34b31a99c2966f2c7640a97509ede9b98` |
| `dataset-cli` | 0 | `96877cf697279c03c623772a7fc8aacd86ad059df93fa1c0a9767c84829ead38` |
| `node-jena` | 0 | `34c1216467324ac3ae8fd51918bf3a6bd623a6735e8d04cfd968143a49cee483` |
| `disjoint-jena` | 0 | `7cb316a4c6a11469edfcfdaaf6f504595a27b4ccd95a87c4485c3971868f1553` |
| `qualified-jena` | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| `not-jena` | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| `and-xone-jena` | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| `or-jena` | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| `rdf` | 0 | `aa9244ddbbaec256f70e53f147a1e704f347befb136edca61271f75659f0d4f8` |
| `group-key` | 0 | `8f93ae9ad740a4bc3352277877196b2476ed221ca8266bb3c1e5001843914072` |
| `path` | 0 | `ed5f4165c99d22876f16ff564a409066fff7345fe65f2223e5a70102890f292d` |
| `bulk` | 0 | `4b99813d6b08cb3bac2d8bbb631bb0851fcaec8e9289ead18b6e80ad3f9b131d` |
| `bounded-formats` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `python-http` | 0 | `44267ebea8e3ee6bd62ecf709de19634754e8dbb25d7cbf7d5724a9c07e9b272` |
| `node` | 0 | `ffcf04bb3c8f192780d578fcb5498f3f74a64cb5369fd9430c6c9cd2875a0563` |

All 16 candidate functional gates exited 0. The extra predecessor-negative
verification harness exited 0 because the exact old binary's exit 1 and
unchanged file model were confirmed. The full CLI surface passed all 72
public commands and bilingual inventory. Prior SHACL Jena reference
fixtures passed; the sibling gate retains its documented typed-equivalent
reference limitation, not blanket reference parity. GROUP key retained
all 18 ordered direct/BIND cases in native eager/disk and Jena; zero-length
paths retained 28 exact cases across native and HTTP eager/disk.

The full Python HTTP/SDK and Node.js SDK suites passed with the exact
candidate CLI. Java SDK source and the native CLI paths invoked by its
existing tests were unchanged from the separately qualified bulk
predecessor; its previous package/actual gate is retained in the
[bulk qualification](bulk-tsv-functional-qualification.md). A redundant
Java package build was not run for this CLI-only transaction change.
No new hosted CI, platform package, release or production acceptance is
claimed.

## Installed recovery fixture correction

After merging the ordinary script fence, hosted source-install recovery
and the release-operations path still contained one historical fixture
assertion requiring an ordinary matching `BEGIN --expect-version` to
fail. The hosted
[Ubuntu recovery failure](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51939810138/job/160587547335)
on public source `81e09d04f339f8b4c73f2f92c37614a3214af24b`
was at `tests/managed_recovery.py:99`: it expected exit 1, but the new
valid matching no-op exited 0. The same old expectation affected the
installed recovery fixture shared by the other hosted jobs.

The test-only correction
`1053ad5fa3a97acafd0dca0df100f0bd6b94d86e`, tree
`e9d205d6161fa63236f68ad2ab593a5e36828028`, changes only the
installed fixture. It requires empty stdout, a successful zero-change
diagnostic, unchanged exact file fingerprints and the same version for
the matching ordinary no-op. The restored foreign token refuses before
opening a deliberately missing SPARQL file; an old token after a real
guarded graph-edit commit also refuses the ordinary no-op at BEGIN.
Both require exit 4, no stdout, no committed marker and unchanged
catalog/file fingerprints. All original graph-edit, receipt, recovery
and validated-preview assertions remain intact. A tracked-source search
found no other obsolete normal-script exclusion; receipt and workspace
exclusions for graph-edit scripts remain intended.

Independent review and local installed-path testing used the same exact
qualified CLI SHA-256
`81dbc951831f172c17c9df8a4c9d6a6c5ab88fdf3dfd2c61db14a47615f85c20`.
The original, uncorrected fixture was run once unchanged and reproduced
the old assertion failure: actual exit 0, empty stdout, zero-change
commit diagnostic. The corrected full `managed_recovery.py` and
`backup_read_takeover.py` both passed using a private installed-path
layout with byte-identical CLI, project LICENSE/NOTICE, and Unicode data
license. CMake was unavailable; this was not a fresh CMake install.
An exact current-source Python wheel was built and installed locally
with no index, dependencies or network access, and its LICENSE/NOTICE
bytes were verified. The actual
`release_operations.exercise_installed_receipt_restore` helper then
passed its restore, timeout, exact original-ID replay, restart and
receipt controls using that installed SDK and same CLI. This was not a
complete hosted release-asset/manifest build or release publication.

| Observed local gate | Exit | Raw local log SHA-256 |
|---|---:|---|
| Reproduce old fixture assertion | 1 (expected) | `a04b728f6c82791d2e9c7c54e2434c5716c66f6e4eaa98bc1bb9bfd0d3de0202` |
| Corrected full installed-path recovery | 0 | `c75a0f3836b0fd8d3bdbb8e1c84a79b99f438ef2651a1c70ab2d2a60c6bba971` |
| Full backup read takeover | 0 | `da9277feb84012ad5e7fce174618071e5d7f5481203fe5e40fe0b91cbd418b99` |
| Exact source local wheel build | 0 | `6c7444acee350d209497ecec8f096d0e6c5bf9d13df4359cb7e73f1c8ab0e586` |
| Local wheel install | 0 | `d69c8bb8e05c5623e6eea95c947f647a6d7bfea106cf3fe3c074c285b17a2346` |
| Actual installed receipt-restore helper | 0 | `5f827a30b078ec0f08c754c1bd2d40ca4cd8c14ee5a6288223f0657dbf508bce` |

Local wheel SHA-256
`129ac48cfe9803dcb53e063b4933668088e2b45b76cb408cc8d6d0a1d8f9c35f`.
Workspace and separate temporary filesystem retained at least 4 GiB
free before each gate, and all private process/temporary fixture state
was cleaned by the existing fixture scopes. No product source, binary,
package format, threshold or hosted workflow was changed by this
correction. New hosted CI must still confirm source-install and complete
release operations on the fixed commit.
