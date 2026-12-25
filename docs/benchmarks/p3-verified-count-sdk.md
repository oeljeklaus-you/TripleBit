# Pinned selected-graph integrity counts over HTTP and SDKs

December 25, 2026. Native engine unchanged from
`12b5ade0fa81bd75f4a2e98c390e118b76c73c3c`; source baseline
`18566243b620d85a971171986842de79959203e6`.

The opt-in Linux operator verification route now exposes the existing
native full-proof selected-graph count. The flag is deliberately not
allowed for whole-dataset verification or receipt maintenance. Existing
requests keep their exact four-field wire response. Count requests
return five fields, including unsigned 64-bit triples, and check the
same pinned graph/version under the existing cancellation, admission,
authentication and address-space bounds. Zero is valid and not unknown.
No repair, write, new privilege, or query acceleration is implied.

Actual fixtures: a selected named graph with 65,536 snapshot facts and
one committed WAL fact yields 65,537; the default graph is empty.
Damaging the selected WAL fails the counted proof and leaves independent
default graph verification available. The old 64 MiB SDK refusal fixture
now passes due to the bounded native verifier; a separate 12 MiB literal
with 32 MiB process address-space cap preserves a genuine typed refusal
for the selected graph, with independent default graph count still zero.
All data files are compared before and after the disposable fixtures.
Malformed count receipts (missing/extra/duplicate keys, boolean, negative,
fraction, overflow), stale version and unauthorized requests are refused.
The Node and Java mock fixtures preserve the full 64-bit maximum exactly.

## Local validation

Linux x86_64, existing native Release binary, Python 3.12, Node 24,
OpenJDK 21. All executed source HTTP regressions, the full Node SDK suite, and the focused SDK
fixtures passed. The offline-built Python wheel
`a604c2108e28315a56b1102b0a313686ea144a558835088212daccc983c78692`
passed the isolated installed operator workflow and real Python and Node
counted verification fixtures. Strict TypeScript 5.9.3 declarations
passed the repository CI fixture with the pinned compiler archive digest.
Java sources and tests were compiled as source/target 17 using JDK 21's
compiler module, packaged with its jar module and tested with the declared
Jackson 2.17.2 dependencies and JUnit Platform Console 6.0.3: 61 tests
passed, eight skipped, zero failed. The packaged Java client also passed
the same real operator fixtures. This environment had no Maven executable
or Java 17 release signature archive; this is a JDK 21 local test, not a
Maven or Java 17 runtime claim.

Reproduce with the source HTTP suite (`python3 tests/http_service.py
/path/to/triplebit`), Node SDK suite (`python3 tests/javascript_sdk.py
/path/to/triplebit python`), the Java `DatasetVerificationTest` and
`InstalledVerification.java` shared live fixtures, and the existing
isolated wheel installation/strict TypeScript commands in CI. Both SDK
live runners exercise `tests/operator_verification_sdk.py`. No other
graph or protocol conformance claim is implied.
