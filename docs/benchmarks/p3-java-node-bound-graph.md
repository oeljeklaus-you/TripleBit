# Java and Node credential-bound graph query parity

The same v4 query-only service credential selects the one registered named
graph. These two SDK changes complete direct authenticated verified HTTPS
support without modifying the native engine, service or permissions.

- Java `askBoundGraph` and `selectBoundGraphTsv` expose the fixed route
  on the original authenticated numeric loopback HTTP/TLS connection, use
  bounded strict framing and error decoding, and preserve exact TSV
  multiplicity, escaped lexical terms and unbound cells.
- Node's existing `TripleBitGraphReader` now accepts explicitly verified
  TLS+CA configuration and uses the fixed verified-document transport.
  Existing HTTP behavior is unchanged. Both use one request, no graph
  selectors, retries, redirects, proxy or plaintext fallback.

Both independent candidates were tested using the exact unchanged native
executable from `0b95865` at source baseline `dd36230`, SHA-256
`bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`.

## Verified locally

| SDK | Evidence |
| --- | --- |
| Java | JDK 21 compiled for Java 17, packaged JAR SHA-256 `f1fb4976e57121a4ee1f5faf264e1f8d3ccc431b0c29255560ab488f84c9f5b5`. 15 actual focused invocations, disjoint/empty/missing/oversized graphs, typed EXISTS/unbound/duplicates exact TSV, permission profile separation, malformed wire, wrong trust/SAN, redirect/proxy and immutable data. Previous Java rank HTTP/TLS, staged HTTP/TLS, cancel TLS and full prior TLS regression all passed. This is not an actual hosted JDK17/Maven qualification. |
| Node | Actual exact native/HTTP/HTTPS ASK and Unicode TSV, scope/permission refusals, immutable data, wrong SAN/untrusted/proxy trap and encrypted malformed/redirect/timeout/oversize/lost reply behavior. Strict TypeScript and full exact-native SDK regression exit 0; previous HTTP/TLS/write/receipt/rank gates preserved. Node remains a source preview. |

[Java focused test](../../tests/java_bound_query.py) and
[Node focused test](../../tests/javascript_bound_reader_https.py)
include independent native-backed and malformed-wire scenarios. The
[focused comparison log](p3-java-node-bound-graph.log.gz) (one machine
checkout prefix redacted from a Python syntax warning) has gzip SHA-256
`ccf297cd5abb03f56b1299bf3c8d9cc5ef2358ccdaa6220a952c42184b64c033`, decoded SHA-256
`c4bb4f23b42cb1145488ec99f9fb0f1a5b1ca2f5b0e08234fdd43094486ef2cf`. The complete local regression log
digests are Java `c0465d85967eeaf4e135f1ff791de3cfec4ac4f600a0624bb1d8e558fc68c2c6`
and Node `ba90616006a3a993c80848a5cbb5f783ddac36c7c98a587bea5a0de64da46ca0`.

Together with the [Python qualification](p3-python-bound-graph.md),
this is SDK parity for the existing scoped loopback profile, not public
server authorization, a new native capability, or a new published package.
