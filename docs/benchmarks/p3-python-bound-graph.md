# Python credential-bound graph querying over authenticated HTTP and HTTPS

The existing v4 service already confines a credential to a single registered
named graph as its sole default graph. This candidate adds Python
`Client.ask_bound_graph(sparql)` and `Client.select_bound_graph_tsv(sparql)`
without changing the service, graph permission policy, datastore or native
query engine. The direct request is always a single POST to
`/v1/query-graph` on the original authenticated numeric loopback origin.
There is no selector, network proxy, redirect, automatic retry, remote
hostname override or plaintext fallback. TLS uses the existing verifying
context and numeric loopback identity. The SDK bounds requests at 64 KiB
of UTF-8 and responses at 1 MiB, parses ASK as a boolean, returns exact raw
TSV with structural validation, and never exposes peer-controlled problem
messages.

## Acceptance

- Native executable from source `0b95865`, unchanged at baseline
  `dd36230`, SHA-256
  `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`.
- Actual native-backed HTTP and verified HTTPS, independent graph
  credentials, explicit named/default graph isolation, exact
  `SELECT` TSV compared with native bytes, typed correlated EXISTS,
  duplicates, escaped language literals and unbound cells, zero-column
  solution, denied FROM/FROM NAMED, CONSTRUCT and UPDATE, wrong credential,
  missing graph, denied generic query/export/catalog routes. HEAD and
  all RDF bytes unchanged.
- Thirty-eight malformed and typed HTTP/HTTPS peer cases, including
  ambiguous framing, wrong API version, oversized and truncated body,
  invalid UTF-8 and ASK/TSV, unknown typed problem and sanitized known
  error. Verified trust failure, mismatched numeric SAN, proxy trap and
  redirect trap; no extra request or credential disclosure.
- New offline pure Python wheel SHA-256
  `42ff103f672690dc64247f35dcf88959710d485edff0a4470087e18da5c1b1ac`
  (42 wheel members). Fresh isolated wheel installation and actual
  [installed operator workflow](../../tests/installed_operator_workflow.py)
  function passed, including the new credential-bound SDK requests
  and authorization audit redaction. This is not a complete new
  platform artifact qualification or a released distribution.
- Full native-backed HTTP and SDK regression including the new Linux test completed with exit 0.

The [focused reproducer](../../tests/python_bound_graph_query.py) is
also invoked by the Linux full HTTP regression. The
[focused and installed logs](p3-python-bound-graph.log.gz)
(gzip SHA-256 `73d36a2c365f6cb8747e35e01628a9f0e763dd597f8b6bc0036e7bf36dba8426`,
decoded SHA-256 `17be8cf483c4d1c0e8d37a962820c45cbdeb4a0c865c80f92fd4172af1408247`)
contain synthetic test output only. See the
[credential-bound query contract](../http.md#graph-query-only-credentials).
No new distributed/shared-tenancy or general graph ACL claim.
