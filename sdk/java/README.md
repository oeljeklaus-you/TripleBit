# TripleBit Java SDK

A synchronous Java 17+ client for TripleBit HTTP API v1. The integration test runs against writable and read-only managed services.

## Install

Download `triplebit-client-0.14.0.jar`, `triplebit-client-0.14.0.pom` and
`SHA256SUMS` from the verified [v0.14.0 release](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0).
Use the exact matching service and SDK version; later main-only features
require a matching source build.
Compare the downloaded Java files against the two entries in `SHA256SUMS`
before installing them into your local Maven repository:

```sh
mvn org.apache.maven.plugins:maven-install-plugin:3.1.1:install-file \
  -Dfile=triplebit-client-0.14.0.jar -DpomFile=triplebit-client-0.14.0.pom
```

### Install from source

From the TripleBit repository root, run `mvn -f sdk/java/pom.xml install` with Maven 3.8+ and JDK 17+. This runs the parser tests, builds the JAR and installs it and its POM into your local Maven repository. Add this dependency to your application (use the installed POM version, e.g. `0.14.0` for the pinned download example):

```xml
<dependency>
  <groupId>org.triplebit</groupId>
  <artifactId>triplebit-client</artifactId>
  <version>0.14.0</version>
</dependency>
```

## Run a query

Start a fresh writable managed dataset from your checkout. The server binds to loopback. Use a new dataset directory for the example.

```sh
make -j4 all
build/triplebit dataset-create example-db
PYTHONPATH=python python3 -m triplebit_http.server example-db --dataset --allow-update --binary build/triplebit
```

In your application, reuse a single client across requests:

```java
import java.net.URI;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class Example {
    public static void main(String[] args) throws Exception {
        var db = new TripleBitClient(URI.create("http://127.0.0.1:7878"));
        try {
            db.update("INSERT DATA { GRAPH <urn:places> { <urn:beijing> <urn:name> \"北京\"@zh } }");
            var table = db.select("SELECT ?name { GRAPH <urn:places> { <urn:beijing> <urn:name> ?name } }");
            var name = table.rows().get(0).get("name");
            System.out.println(name.value() + "@" + name.language()); // 北京@zh
        } catch (ServiceException e) {
            System.err.println(e.status() + " " + e.code() + " " + e.getMessage());
            throw e;
        }
    }
}
```

| Method | Result |
| --- | --- |
| `select(sparql)` | Ordered columns and rows, with RDF term kind, lexical value, language and datatype. Unbound variables are absent from their row. |
| `ask(sparql)` | Java `boolean`. |
| `graph(sparql)` | N-Triples text from CONSTRUCT or DESCRIBE. |
| `update(sparql)` | Returns when the service acknowledges the update with HTTP 204. Requires a writable endpoint. |
| `explain(sparql)` | Estimated query plan as plain text. Requires a managed dataset. |

The default timeout is 35 seconds. Use `new TripleBitClient(uri, Duration.ofSeconds(60))` to change it. Structured service errors expose their HTTP status and code, such as `403/read_only`. I/O failures propagate as `IOException` and interruption as `InterruptedException`. After a lost update response, check the data before sending the write again. Each request checks the API version on success.

## Create a new named graph

A managed server supporting selector-free Graph Store POST can assign a
new graph IRI directly. Use the published v0.14.0 SDK and matching service:

```java
import java.net.URI;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.GraphCreationOutcomeUnknownException;
import org.triplebit.sdk.GraphCreationRejectedException;

var client = new TripleBitClient(URI.create("http://127.0.0.1:7878"));
try {
    String iri = client.createGraph("<urn:s> <urn:p> \"hello\" .");
    System.out.println(iri);
    System.out.println(client.getNamedGraph(iri));
} catch (GraphCreationRejectedException denied) {
    System.err.println(denied.status() + " " + denied.code());
} catch (GraphCreationOutcomeUnknownException unknown) {
    // The graph may already exist: inspect the graph catalog.
    // Do not automatically repeat the POST.
    throw unknown;
}
```

The `createGraph(String)` and `createGraph(byte[])` methods also accept
an optional exact media type: `application/n-triples` (default),
`text/turtle`, `application/rdf+xml`, or `application/ld+json`.
The latter three require the server's RDF extra. UTF-8 must be valid,
the source document is limited to 1 MiB, and an empty N-Triples
document registers an empty named graph. Multipart remains raw HTTP.

Creation requires a writable managed service at the exact numeric
loopback HTTP origin with an explicit port. Use `TripleBitClient.withToken`
with a broad write credential if needed. The operation uses one direct
socket and one POST, not a JVM-wide proxy, redirect or HTTP retry policy;
its complete exchange is bounded by the client timeout. The SDK validates
HTTP API v1, 201, a zero-length response and exactly one canonical UUIDv4
URN Location. The returned IRI is a graph selector, not a URL to fetch.

Confirmed pre-publication denials produce
`GraphCreationRejectedException` (`writeOutcome() == "not_committed"`).
An ambiguous network, timeout, interruption after starting, invalid
response, or 201 with missing/unusable Location produces
`GraphCreationOutcomeUnknownException` (`writeOutcome() == "unknown"`).
The exception's status preserves any observed HTTP 201, but the usable
identifier is unavailable; this is not a confirmed rejection. Neither
server-supplied message nor response headers are exposed in these errors.
There is no request receipt or idempotency key for this operation; a
catalog inspection is not a proof of absence of an unacknowledged write.

## Read a managed graph directly

Use the Graph Store Protocol to download a single graph as N-Triples,
without building a SPARQL query:

```java
String defaults = client.getDefaultGraph();
String catalog = client.getNamedGraph("urn:catalog");
```

Supply the exact registered, unescaped IRI (without angle brackets). The
default graph, an empty named graph and a missing graph are distinct:
empty graphs return an empty document and missing graphs return a
`ServiceException` with status 404 and code `graph_not_found`.
The SDK caps the buffered document at 16 MiB; the server may enforce
a smaller limit. To read at a single catalog version, use
`var page = client.listGraphs();` then `client.getNamedGraph("urn:catalog", page.version())`
or `client.getDefaultGraph(page.version())`. The SDK refuses stale versions
and successful responses that do not confirm the requested version.
Ordinary loopback read credentials still require server
permission to call Graph Store; the separate export-only profile does not
authorize this route.

For a dedicated graph-export-only credential, call
`TripleBitClient.withToken(loopbackUri, token).exportBoundGraph()` instead.
It issues the fixed loopback GET, lets the server choose the authorized
graph, and returns up to 1 MiB of Turtle. Neither an anonymous client nor
an ordinary read token grants access to that dedicated route.

## Authenticate to a local service

Use the matching v0.14.0 SDK and service. Start the service with the optional
[`--auth-config` profile](../../docs/http.md#local-api-credentials).

```java
var uri = URI.create("http://127.0.0.1:7878");
// Supply a secret from your private credential store.
var client = TripleBitClient.withToken(uri, token);
boolean found = client.ask("ASK { ?s ?p ?o }");
```

`withToken(uri, timeout, token)` sets a custom timeout. With a token, the
client accepts only `http://127.0.0.1` with an explicit port and no base
path. It sends the token in the Authorization header, bypasses the JVM
proxy selector and refuses redirects. Do not enable request-header
logging for this client. Missing credentials yield `401/unauthenticated`;
insufficient roles yield `403/forbidden`. A write also requires the server's
separate `--allow-update` flag. The existing constructors remain available
without credentials.

### Opt-in verified local HTTPS

Use the matching v0.14.0 SDK (or a matching later source build) and explicitly enable the server's
[local TLS profile](../../docs/http.md#optional-tls-for-the-authenticated-local-listener):

```java
import java.net.URI;
import java.nio.file.Path;
import java.time.Duration;

var client = TripleBitClient.withTlsToken(URI.create("https://127.0.0.1:7878"),
    Duration.ofSeconds(10), token, Path.of("trusted-ca.pem"));
boolean found = client.ask("ASK {}");
```

`withTlsToken(uri, token)` uses the runtime default CA trust instead.
The optional PEM CA file replaces runtime default trust. This profile
requires the exact numeric loopback IP and an explicit port; certificate
chain and IP SAN verification remain mandatory even when JVM-wide HTTP
hostname verification is disabled. TLS 1.2/1.3 only, no proxies,
redirects, public host selection, or insecure trust override.

Credentialed read operations use the verifying HTTP client, with the
same server role and data limits. The existing generated graph creation,
bound append, recorded append, ordinary/fenced recorded update and
guarded recorded update paths use a single nonblocking TLS socket, not
the JVM's configurable HTTP POST retry policy. The TLS wire has fixed
bounded buffers and uses the existing monotonic socket I/O deadline
for handshake, send and receive. It checks interruption and remaining
budget before and after delegated certificate-provider tasks; a JVM
provider's synchronous task is not forcibly preempted mid-call.

A missing acknowledgement remains an unknown write outcome. Never
automatically repeat graph creation; for recorded writes preserve the
original request ID, body and pinned catalog version and reconcile the
receipt. A well-formed API 503/busy is a refusal, not the same as a
connection loss before an authenticated API response.

This source profile rejects unrecorded `update()` (use a recorded update
instead) before dispatch, because that older HTTP method uses JVM-configurable
transport retry behavior. Authenticated operator `cancelQuery(id)` now uses
the verified single nonblocking TLS socket, separate from the JDK
HttpClient retry machinery. The original plaintext HTTP behavior and other
TLS role restrictions remain unchanged. No public deployment, mutual TLS or
complete TLS parity is claimed.

## Query one credential-bound graph

For the server's existing [version-4 query-only credential profile](../../docs/http.md#graph-query-only-credentials),
use only the dedicated token. The graph is chosen by the server and exposed
as its sole default graph. No graph selector, catalog, export or mutation
permission is added by the SDK.

```java
var reader = TripleBitClient.withToken(
    URI.create("http://127.0.0.1:7878"), graphQueryToken);
boolean exists = reader.askBoundGraph("ASK { ?s ?p ?o }");
String tsv = reader.selectBoundGraphTsv("SELECT ?s ?label WHERE { ?s <urn:label> ?label }");
```

For an explicitly enabled verified local HTTPS server, use
`TripleBitClient.withTlsToken(URI.create("https://127.0.0.1:7878"),
graphQueryToken, Path.of("trusted-ca.pem"))`; omitting the CA path uses
runtime-standard trust. Both methods use one direct numeric-loopback
socket with bounded handshake/I/O, no proxy, redirect, retry, TLS
downgrade or certificate bypass. They send only the fixed
`POST /v1/query-graph` route, with a 1–65536-byte UTF-8 read query.
The server accepts ASK/SELECT only; dataset clauses and writes are refused.

ASK verifies a JSON boolean with no SELECT bindings. SELECT returns exact
UTF-8 SPARQL TSV, including typed RDF lexical forms, blank/unbound cells,
duplicate rows and header. The client verifies the API/version, media,
framing, size (1 MiB) and UTF-8 but does not turn TSV into JSON, normalize
terms, or infer typed values. The server role and resource refusals raise
sanitized `ServiceException` instances. No graph or catalog version is
supplied or inferred. No v4 credential can be used as a broad read or v3
graph-export credential.

The [packaged Java fixture](../../tests/java_bound_query.py) tests exact
HTTP and verified HTTPS results with disjoint graph tokens, typed
projected EXISTS, missing graphs, size and malformed-wire refusal, and the
existing other-role boundaries.

**中文说明：** Java SDK 提供单图凭证专用的 ASK 和 SELECT TSV 方法。
实际图由服务端凭证绑定，而不是由调用者选择；保留完整 RDF 词法及未绑定
单元格，拒绝非预期格式、超限响应和越权操作。可显式启用经过证书验证的
本地 HTTPS，不会自动重试、转发凭证、降级为 HTTP 或扩大访问权限。

## Verified bulk SELECT TSV

For an authenticated local managed disk service explicitly configured with
`--dataset-bulk-export-mib` (1–64 MiB), use a broad read or operator
credential and an exact catalog version. The ordinary interactive query,
scoped credential, mutation APIs and server limits are unchanged.

```java
var client = TripleBitClient.withToken(URI.create("http://127.0.0.1:7878"), readToken);
try (var result = client.exportNamedQueryTsv(
        "urn:report", "SELECT ?s ?p ?o WHERE { ?s ?p ?o }", version, "report_1");
     var input = result.openStream()) {
    // Consume the verified RDF TSV bytes without converting to JSON.
    input.transferTo(destination);
}
```

Use `exportDefaultQueryTsv(query, version, queryId)` for the physical
default graph, not an inferred default union. A named graph must be one raw
absolute IRI; the SDK encodes it once. Query ID may be null. SELECT only,
one graph as default, at the exact version; the service rejects updates,
ASK and dataset/GRAPH clauses. No fallback or retry.

The SDK uses the existing one-shot numeric-loopback HTTP or verified TLS
transport (the same explicit CA/trust settings as other local APIs). It
requires exact API version, content type, no-store, positive content length
within 64 MiB, exact dataset version and lowercase SHA-256. Transfer/content
encoding, redirects, ambiguous headers, early EOF, mismatched digest,
invalid UTF-8, malformed TSV record framing and buffered trailing response bytes are rejected. It stages
the exact bytes in a private POSIX 0700 temporary directory and 0600 file;
unsupported permission enforcement fails closed. The returned result
exposes only verified bytes, byte count, version and digest, never the
temporary path. Use try-with-resources: close removes the spool and closes
its one optional stream. The overall I/O deadline spans the connection,
transfer and local verification (filesystem operations are checked at
bounded chunk boundaries). Cancellation/interruption throws without a
partial result. Abrupt process termination may leave a private orphan;
there is no global cleanup scan. Digest verifies byte consistency with the
response, not independent server authenticity; use trusted local TLS when
required. The SDK preserves TSV lexical bytes rather than parsing RDF rows.
The managed fixture also checks all 48,000 rows of a 37,008,007-byte
result against an independent byte oracle and confirms that the ordinary
query still rejects the same result at its interactive cap. See the
[local Java 17 qualification](../../docs/benchmarks/p1-java-bulk-export-qualification.md)
for the exact tested scope and limitations.

**中文说明：** 大批量 SELECT TSV 导出仅用于明确启用该接口的本地托管服务，
必须提供精确数据版本与授权 token，显式选择默认图或单个命名图。SDK 逐块写入
仅当前用户可访问的临时文件，完整校验长度、SHA-256、版本及 UTF-8 后才返回结果。
使用 try-with-resources 自动关闭并删除临时文件，不自动重试、不扩大服务权限。
不支持 POSIX 私有文件权限的环境会安全拒绝。

## Query with an explicit graph scope

Use these overloads with a managed service that supports
[HTTP dataset selection](../../docs/http.md#protocol-v1).

```java
import java.util.List;
import org.triplebit.sdk.ReadDataset;

// Merge these locally registered sources into the default graph.
var catalog = new ReadDataset(List.of("urn:catalog", "urn:archive"), List.of());
var rows = db.select("SELECT ?s ?label { ?s <urn:label> ?label }", catalog);

// Expose only this named graph, leaving the default graph empty.
var named = new ReadDataset(List.of(), List.of("urn:catalog"));
var exists = db.ask("ASK { GRAPH <urn:catalog> { ?s <urn:label> ?label } }", named);
```

`db.graph(sparql, scope)` also supports CONSTRUCT and DESCRIBE. The scope
replaces query-level FROM and FROM NAMED. Supply full IRIs without angle
brackets. A scope accepts up to 16 selectors in total. If graph selection finds
no matches, do not call the one-argument method as a fallback: it sends a
normal request without an explicit scope. A scope with two empty lists is
rejected; a scope selecting a registered graph with no triples is valid.
Updates and explain plans continue to use their existing methods.

## Discover registered graphs

`listGraphs()` lists up to 50 entries from a managed
service without reading graph data. Pass 1 to 100 for a different page size.
The returned names are raw IRIs suitable for `ReadDataset`, including empty
registered graphs. The default graph is represented by `null` and appears first.
Each page is immutable.

```java
var page = client.listGraphs(25);
if (page.nextCursor() != null) {
    var next = client.listGraphs(25, page.nextCursor());
    // Both pages describe the same committed catalog version.
}
```

If `ServiceException` returns status 409 and code `stale_dataset`, discard old
pages and start again without a cursor. The SDK does not silently restart the
listing. The cursor pins the catalog only; a later SPARQL call uses the version
current at the time of that call.

## Versioned shortest-path reads

Use `shortestPath(source, target, options)` for a bounded unweighted path on
the managed v1 reader. It supports default, named or all graphs (via
`NeighborhoodOptions`), predicate filters, traversal direction and hop/edge
budgets. The two-argument call defaults to the default graph, eight outgoing
hops and 200 examined edges. Exact original RDF edges retain their graph
(`null` for default), direction and term order.

```java
var options = new NeighborhoodOptions(null, true, List.of("urn:connects"),
        NeighborhoodOptions.Direction.BOTH, 8, 200, null);
var path = client.shortestPath("urn:a", "urn:b", options);
```

`FOUND` includes a zero-edge path from an existing node to itself. Distinguish
`UNREACHABLE`, `HOP_LIMIT` and `EDGE_LIMIT`; reaching a budget is not proof of
disconnection. This method checks the witness chain, not optimality outside
the reported search. Reuse `options.withVersion(path.version())` for blank-node
labels. A stale version gives `ServiceException(409, "stale_dataset", …)`
without silently reading a newer snapshot.

This source feature uses numeric `http://127.0.0.1` with an explicit port,
bypasses JVM proxies and follows no redirects. For a version 1 or 2
protected service, pass a broad read credential with `TripleBitClient.withToken`.
The server denies graph-bound credentials at this route. Typed authenticated
failure responses omit the peer's error text; version and witness checks
are unchanged.

## Multi-hop neighborhood discovery

The SDK includes `neighborhood(node, options)` for managed
services with `GET /v1/neighborhood`. The result carries each original RDF
edge, its hop, and the committed catalog version.

```java
var options = new NeighborhoodOptions(
        "urn:example:scene", false, List.of("urn:example:links"),
        NeighborhoodOptions.Direction.OUT, 3, 200, null);
var result = client.neighborhood("urn:example:start", options);
for (var edge : result.edges()) {
    System.out.printf("%d %s %s %s%n", edge.hop(), edge.subject(), edge.predicate(), edge.object());
}
```

With the same filters, pass `options.withVersion(result.version())` to
continue from a resource in that result. A blank-node label requires the
version. On HTTP 409 `stale_dataset`, clear the old result and restart
from an IRI; the client does not retry on a different version or switch
to the one-hop endpoint. Set `allGraphs=true` for explicit cross-graph
discovery.

## Read bounded personalized PageRank

Run the opt-in authenticated local rank service with managed disk reads
(see [rank model and HTTP limits](../../docs/personalized-rank.md#optional-authenticated-httppython-preview)).
Use a broad read or operator token and the original explicit numeric loopback
HTTP or verified HTTPS origin. For HTTPS use `TripleBitClient.withTlsToken`
with the existing certificate trust configuration. Anonymous, write-only and
graph-bound readers do not gain this feature.

```java
var db = TripleBitClient.withToken(URI.create("http://127.0.0.1:7878"), readToken);
var options = new PersonalizedRankOptions(
    List.of("urn:related"), null, 3, 512, 1000, 20, 20, null, "rank_1");
PersonalizedRankResult rank = db.personalizedRank("urn:seed", options);
if (rank.status().equals("complete")) {
    for (var node : rank.ranks()) {
        System.out.println(node.iri() + " " + node.score());
    }
}
```

Choose 1–8 distinct absolute predicate IRIs, an optional single named graph
(null selects default), 1–8 hops, 1–1024 nodes, 1–1000 examined edges,
1–32 iterations, and 1–32 returned ranks. The request's optional exact
catalog version pins the selected dataset; use a fresh query ID for a new
read. Counters, echoed scope and bounds, ranking order and mass, version,
and the 1 MiB response are checked before returning immutable records.
Noncomplete limit and unknown-seed results have no scores or partial mass.
Returned lexical RDF IRI tokens are data, not URLs to fetch. The query
uses one direct, deadline-bound HTTP or verified HTTPS GET, never redirects or retries
automatically, and typed errors retain documented status/code but no
untrusted response message. A stale version or duplicate/cancelled query
must be handled explicitly. Existing operator query cancellation can
cancel a caller-supplied active query ID. HTTPS uses the same strict numeric IP
SAN and chain verification as existing Java local TLS methods; no plaintext
fallback, proxy or remote binding. The native-backed HTTP and HTTPS fixtures
check exact parity, limits, scoped role refusals, and query control.

## Integration test

Run `python3 tests/java_sdk.py build/triplebit` with the CLI built, JDK 17+ and
Maven on PATH. One disposable managed dataset is shared by writable and
independent eager and disk-backed read-only services. The suite checks typed
results and errors, graph selection and the unchanged unscoped read and write
methods. The Java SDK workflow also packages the JAR and its Maven POM.

[HTTP protocol and Python SDK](../../docs/http.md)

## Read ranked evidence

An operator must [explicitly configure an evidence graph and its indexes](../../docs/http.md#read-only-evidence-retrieval).
Use an unauthenticated service at `http://127.0.0.1:<port>`; this SDK
method does not send a bearer token, use a proxy, or follow redirects.
Existing authenticated and remote SDK methods are unchanged.

```java
var client = new TripleBitClient(URI.create("http://127.0.0.1:7878"));
var request = new EvidenceQuery("urn:docs", "pump bearing", "published",
        "urn:related", 5, 8, 2, List.of(0.8, 0.6), 20, 0);
var evidence = client.retrieve(request);
for (var hit : evidence.hits()) {
    System.out.println(hit.resource() + " @ " + evidence.version());
    if (hit.source().state().equals("complete")) {
        System.out.println(hit.source().quote());
    }
}
```

Import `java.util.List` in the example. Without filtering or expansion, use
`EvidenceQuery.keyword(graph, text)`, `EvidenceQuery.vector(graph, vector)`,
or `EvidenceQuery.hybrid(graph, text, vector)`. Pass embeddings with the
registered index's dimensions. In the full constructor, specify the
candidate window (up to 128, no lower than the result limit) and the
vector budget (zero for exact search, up to 100,000 for bounded search).
The service applies the registered filter before ranking each modality.
A null graph selects the registered default graph. Pass raw IRIs without
angle brackets, and use registered aliases for filters.

A hit's text or vector rank is zero if it was absent from that modality's
candidate window; the corresponding witness, and cosine for an absent
vector match, are null. The response preserves the committed catalog
version, original RDF terms, path witnesses and the source state for each
hit. Source offsets count Unicode code points, not UTF-16 units.
Incomplete sources have no invented quote or offsets. On
`409/stale_evidence`, refresh both sidecars before requesting again; the SDK
does not silently retry or switch modes. It does not enable a remote
evidence endpoint or add permissions to authenticated clients.

### Append to one credential-bound graph

With a dedicated version-5 append-only credential, the server chooses
the registered named graph. The client cannot supply a graph name:

```java
var writer = TripleBitClient.withToken(URI.create("http://127.0.0.1:7878"), appendToken);
BigInteger inserted = writer.appendBoundGraph("<urn:part> <urn:state> \"ready\" .");
```

The method submits one UTF-8 ground N-Triples document (maximum 64 KiB)
over a single direct numeric-loopback socket. It returns the unsigned
insertion count as `BigInteger`. A verified pre-dispatch rejection raises
`GraphAppendRejectedException`; a lost, malformed, or ambiguous result
raises `GraphAppendOutcomeUnknownException`. Have the local operator
inspect the bound graph before retrying. This API neither retries nor
falls back to generic updates; it does not grant read permissions.

### Durable append to a credential-bound graph

On a managed service explicitly configured for **recorded-only bound append**
(`--dataset-recorded-append-address-space-mib`), persist the original UTF-8
N-Triples bytes, a unique lowercase 32-hex request ID and the operator-reviewed
catalog version before the first submission:

```java
try {
    WriteReceipt receipt = writer.appendBoundGraphRecordedAt(persistedRdf, persistedId, originalVersion);
    System.out.println(receipt.committedVersion() + " " + receipt.inserted());
} catch (RecordedGraphAppendOutcomeUnknownException error) {
    // Reconcile only by explicitly resubmitting the exact original bytes,
    // ID and version to the same bound scope. Never generate a new ID.
    throw error;
}
```

The one-shot `/v1/recorded-append-graph` route accepts 1–65536 UTF-8 bytes
and returns a strictly verified durable receipt (including exact
`BigInteger` counters) on commit or exact replay. A
`RecordedGraphAppendRejectedException` describes this attempt, not earlier
attempts whose response was lost. Both typed errors retain the original ID
and expected catalog version. Neither redirects, retries, downgrades to an
unrecorded append, nor grants access to global receipt inspection.

### Recorded writes and uncertain outcomes

On a managed loopback service explicitly started with `--dataset --allow-update
--dataset-coordinate-writes --dataset-write-receipts`, persist a fresh request ID
with the exact update before sending it. Both authenticated write clients and
unauthenticated loopback clients can use the API when permitted by the service.

```java
String id = java.util.UUID.randomUUID().toString().replace("-", "");
// Persist id and update before submitting; reuse this id only for this exact update.
try {
    client.updateRecorded(update, id);
} catch (org.triplebit.sdk.WriteOutcomeUnknownException e) {
    var receipt = client.writeReceipt(e.requestId());
    // A present receipt confirms commit; empty means not yet observed.
}
```

The SDK uses one direct numeric-loopback socket for each
recorded update and does not retry it, even when JVM-wide non-idempotent
method retries are enabled. Interruption still throws `InterruptedException`;
it can occur after commit. Check the original ID from an appropriate non-interrupted context. Do not use a new ID to
retry an uncertain write. An explicit replay with identical data and the same ID
does not commit twice; a changed payload returns `write_request_mismatch`.
Receipt slots are finite and never silently evicted. A generic conflict
without explicit precommit proof is not a confirmed refusal; inspect the
original request ID before deciding whether to replay.

For restore-safe retry, read the original catalog version before your
first attempt, then persist it with the ID and exact update. Use
`updateRecordedAt` rather than falling back to an unfenced write:

```java
String id = java.util.UUID.randomUUID().toString().replace("-", "");
String originalVersion = client.writeReceiptUsage().version();
// Persist id, originalVersion and update together before the POST.
client.updateRecordedAt(update, id, originalVersion);
```

On an uncertain outcome, inspect the original receipt; if replay is
appropriate, send the same body, ID and original version again. A retained
receipt can be replayed even if the catalog has advanced. A verified
`409/stale_write_catalog` rejects a fresh attempt against a different
catalog; it does not establish whether that ID committed before a restore.
Do not refresh the version or use a new ID just because a prior receipt
is absent. This helper uses the same one-shot local-only transport and typed
error handling; it does not change the server's persisted fence
policy or add automatic retries.



### Guarded recorded updates (Linux)

Enable the service's separate
[`--dataset-guarded-write-address-space-mib`](../../docs/http.md#opt-in-guarded-recorded-updates-linux)
option with a write credential. The original version, both graph
selectors, exact update and unique ID must be retained before dispatch.

```java
try {
    GuardedWriteResult result = client.updateRecordedValidatedAt(
        update, id, originalVersion, "DEFAULT", "urn:rules");
    if (result instanceof GuardedWriteCommitted committed) {
        System.out.println(committed.receipt().committedVersion());
    } else if (result instanceof GuardedWriteRejection rejected) {
        System.out.println(rejected.report().results());  // no commit receipt
    }
} catch (WriteOutcomeUnknownException e) {
    var receipt = client.writeReceipt(e.requestId());
    // Empty is not proof of non-commit. Preserve the original parameters.
}
```

The sealed result distinguishes committed receipts from SHACL rejections;
counts are exact `BigInteger` values. Like the ordinary source recorded
write helper, this guarded method uses one direct numeric-loopback
socket and one POST, bypassing JVM proxy/redirect/retry properties. An
interruption after dispatch, malformed reply, timeout or unverified
failure is an unknown outcome, not a confirmed rejected write. A
`ServiceException` describes an allowed prepublication refusal of this
attempt only. The client does not automatically retry or grant write
authority to an operator preview credential.

To monitor aggregate receipt capacity without write access, use a named
`receipt_monitor` credential with the authenticated loopback service:

```java
var monitor = TripleBitClient.withToken(URI.create("http://127.0.0.1:7878"), monitorToken);
WriteReceiptUsage usage = monitor.writeReceiptUsage();
System.out.printf("%s/%s used (%s remaining)%n", usage.used(), usage.limit(), usage.remaining());
```

The result also includes the committed catalog version. The remaining count
is zero if existing usage exceeds a reduced limit. Authorization failures and
disabled endpoints are errors, not zero-usage results.


### Operator WAL inventory

Use an operator credential on an authenticated managed service:

```java
var page = operator.walInventory(50);
for (var graph : page.graphs()) {
    System.out.println(graph.graph() + ": " + graph.walSegments()
        + " segments, " + graph.walLogicalBytes() + " logical bytes");
}
// If page.nextCursor() != null, use operator.walInventory(50, page.nextCursor()).
```

A null graph denotes the default graph. Counts and logical bytes are
`BigInteger` values (unsigned 64-bit wire integers); they are exact and
do not indicate allocated disk space or integrity. A stale cursor returns
`ServiceException` 409 (`stale_dataset`); discard earlier pages and restart.
This does not replay or modify data, schedule maintenance, or broaden credentials.


### Operator selected-graph health

```java
var health = operator.graphHealth("urn:catalog", reviewedVersion);
if (health.ready()) {
    System.out.println(health.version() + " " + health.walSegments());
} else {
    System.out.println(health.reason());
}
```

Pass DEFAULT for the default graph or a raw named IRI. Null version
checks the current committed catalog. A structured not-ready result (503)
has no successful version or WAL count; stale (409), authorization, and
invalid service responses remain exceptions. A successful probe concerns
only one graph's metadata, not full-dataset readiness or RDF integrity.

### Read-only SHACL validation

```java
var report = operator.validateShacl("DEFAULT", "urn:rules", reviewedVersion);
if (!report.conforms()) {
    for (var finding : report.results()) System.out.println(finding);
}
```

An operator may validate a named or default data graph against a distinct named
shapes graph using the supported SHACL subset. A complete nonconforming report
is a normal result. Stale versions, authorization errors and invalid reports
raise errors; nothing is written. Findings are typed and immutable.

### Version-pinned update preview

With the [opt-in Linux operator preview](../../docs/http.md#opt-in-operator-update-preview-linux):

```java
UpdatePreviewResult result = operator.previewUpdate(update, reviewedVersion,
        "DEFAULT", "urn:rules");
if (result instanceof UpdatePreviewRejection rejected) {
    System.out.println(rejected.report().results());
} else if (result instanceof UpdatePreview staged) {
    System.out.println(staged.stagedInserted());
}
```

The two-argument overload omits SHACL. Success has immutable registered and
removed graph lists, exact unsigned counts represented by `BigInteger`,
and `shaclConforms()` is null without validation. Nonconformance is a
separate immutable result containing the typed SHACL report, never success
counts. Review the version and input before a separate actual commit:
this operation never publishes or obtains a receipt. Authorization, stale
version and resource/deadline errors are exceptions; no retry is implied.

### Verified HTTPS query cancellation

Use an operator credential with `TripleBitClient.withTlsToken` and inspect
`listQueries()` before cancelling an exact active ID. Each call to
`cancelQuery(id)` sends one bodyless DELETE via the existing bounded,
verified direct TLS wire. Its API-v1 204 acknowledgement must have the
expected no-store and bodyless framing. A known authenticated refusal
(such as an inactive ID or forbidden role) returns a sanitized
`ServiceException`. A missing, malformed or unverified acknowledgement
raises `QueryCancellationOutcomeUnknownException` with the exact
original `queryId()`, HTTP status when observed, and safe `causeCode()`.
No automatic replay, proxy, redirect, TLS downgrade or trust override.
An interrupt preserves thread interruption and reports an unverified
outcome.

```java
try {
    operator.cancelQuery("read-1");
} catch (QueryCancellationOutcomeUnknownException uncertain) {
    // Do not blindly repeat DELETE. Inspect active state and explicitly
    // decide whether the same caller-owned query still needs cancellation.
    var active = operator.listQueries();
}
```

The authenticated server authorizes every operation. The native-backed
[packaged fixture](../../tests/java_cancellation_https.py) tests queued and
running queries, actual successful cancellation with a dropped reply,
one network attempt, role and scoped-token restriction, certificate
identity, malformed framing and timeout. This does not enable unrecorded
writes.

**中文说明：** Java 运维客户端的本地 HTTPS 取消查询走单次、安全验证的
TLS 连接，不受 JVM HTTP 自动重试配置影响。只有收到合法的 204 确认才
算成功；中断、超时或无确认时返回保留原查询 ID 的不确定异常，应该先
查看活动查询，再决定是否针对相同 ID 显式取消。不会放宽现有权限、
启用无回执写入，也不会自动重试。

## Inspect and cancel active reads

The operator role can use `listQueries()` to get an immutable list of
admitted SPARQL reads (ID, state and exact elapsed milliseconds as
`BigInteger`), without query text. `cancelQuery(id)` sends one
bodyless DELETE for the selected active identifier. Neither grants
write permissions. Both are restricted to the numeric loopback API.

A read can finish after it is listed; a subsequent cancellation then
returns 404 `unknown_query`. Use distinct query identifiers and never
reuse an old identifier for a newer query.


For a caller-chosen ID, the numeric-loopback client exposes
`selectWithId(sparql, id)`, `askWithId(sparql, id)` and
`graphWithId(sparql, id)`. All three have a
three-argument overload taking an explicit `ReadDataset` before the ID.

```java
var result = reader.selectWithId("SELECT * WHERE { ?s ?p ?o }", "client-request-42");
```

In the v0.14.0 SDK, `graphWithId` returns the UTF-8 N-Triples
document (including the empty string for an empty graph). The response
is capped at 16 MiB, as for the other identified reads. No result
is returned if the graph query is cancelled.

An operator may cancel that ID while the read is active. Identified reads
distinguish `duplicate_query`, `query_cancelled`, `busy` and `timeout`.
IDs are 1–64 ASCII letters, digits, underscores or hyphens. Always generate
a new ID; the active query ID is not a durable write receipt or replay key.

`operator.datasetReadiness()` probes whole-dataset metadata using the local
HTTP endpoint. A healthy result contains exact `BigInteger` graph and WAL
counts, plus an optional fixed-catalog version. A structured not-ready
result includes a reason; authentication and malformed responses are errors.
This is not a full graph consistency check or a maintenance operation.

For an opt-in bounded Linux operator service, verify full integrity at the
exact reviewed catalog version, as distinct from metadata readiness:

```java
var receipt = operator.verifyDataset(reviewedVersion, "urn:orders", "verify-orders-1", true);
System.out.println(receipt.triples()); // exact BigInteger count
var whole = operator.verifyDataset(reviewedVersion);
```

A `null` graph selector means the whole dataset; `DEFAULT` selects just the
default graph. The immutable receipt retains the version and scope, with
an exact `BigInteger` graph count for whole-dataset verification. The optional
fourth argument `true` requests an exact post-WAL triple count from the same
pinned integrity proof for a selected graph (including DEFAULT); zero is
valid. Without that option, `triples()` is null and the wire response is
unchanged. Stale
versions, cancellation, resource refusal, deadlines and verification
failure are service errors, not partial success. The optional identifier
can be cancelled using `cancelQuery`.


To inspect the exact committed triple and WAL segment counts of one graph,
use the authenticated operator graph-info route. Both graph and reviewed
catalog version are pinned, with no automatic refresh:

```java
GraphInfo info = operator.graphInfo("urn:orders", reviewedVersion, "count-orders-1");
System.out.println(info.triples());
GraphInfo defaultInfo = operator.graphInfo(reviewedVersion);
```

Both counts use `BigInteger`. An absent graph, stale catalog, corruption,
workspace refusal, deadline or cancellation is an error, not a partial
count. This is a selected-graph read, not full integrity verification.

### Active receipt ledger

An authenticated operator can page through the current active receipt ledger:

```java
var page = operator.activeReceipts(50, null, null);
if (page.nextAfter() != null) {
    var next = operator.activeReceipts(50, page.nextAfter(), page.usage().version());
}
```

The immutable receipt list uses exact `BigInteger` counts. The limit is
1–100 (default 50). A stale catalog raises HTTP 409 rather than implicitly
restarting. Archived receipts are not listed; use individual receipt lookup
with the appropriate credential. No write, rotation, request body or digest
is exposed by this method.

### Verified receipt segment status

With the bounded Linux operator verification route enabled, inspect active
and cold archive capacity at a reviewed version:

```java
var status = operator.receiptSegmentStatus(reviewedVersion, "segment-check");
System.out.println(status.archivedReceipts());
System.out.println(status.segmentsRemaining());
```

All counts are exact `BigInteger` values and the segment ID list is immutable.
This verifies the receipt inventory, not graph payloads, and does not authorize
or perform rotation. Corruption, stale version, cancellation, busy, and
time/memory limits are explicit errors rather than partial results.

### Receipt integrity preflight

With the opt-in bounded Linux verification service enabled, an operator can
inspect the receipt inventory at an exact catalog version:

```java
var preflight = operator.receiptPreflight(reviewedVersion, "receipt-check");
```

Counters use `BigInteger`. This is receipt-only inspection, not graph-data
verification, archive evidence, or authorization to rotate receipts
(`rotationAuthorized()` is always false).

### Scoped subclass membership

Use an authenticated operator and exact catalog version:
```java
var membership = operator.subclassMembership("urn:orders", "urn:classes", reviewedVersion);
for (var pair : membership.pairs()) {
    System.out.println(pair.entity() + " " + pair.classIri());
}
```
The immutable result identifies both selected named graphs and their version.
This is explicit subclass-only IRI type membership, not general inference;
the same bounded read-only HTTP profile also rejects stale versions and
invalid schemas and supports a caller-supplied query ID for cancellation.

For explicit property domain/range-derived types plus subclass closure, use
`operator.domainRangeMembership("urn:orders", "urn:classes", reviewedVersion)`.
This separate method returns `DomainRangeMembership` with profile
`domain_range_subclass`; the subclass-only method still rejects that broader
receipt.

For explicit subproperty inheritance, use
`operator.subpropertyMembership("urn:orders", "urn:classes", reviewedVersion)`.
The immutable `SubpropertyMembership` receipt has the distinct profile
`subproperty_domain_range_subclass`. It adds transitive subproperty
domain/range inheritance to subclass closure, without materialization or
full RDFS/OWL entailment.


`operator.equivalentClassMembership("urn:orders", "urn:classes", reviewedVersion)` returns an immutable `EquivalentClassMembership` with profile `equivalent_class_subclass`. Explicit named-IRI types, symmetric equivalentClass and directed subClassOf only; no general OWL inference or stored changes.

### Explicit staged transaction plans

With the matching authenticated local server's
[staged transaction feature](../../docs/http.md#java-sdk-explicit-staged-plans)
enabled, a write-role client can assemble a script before a single atomic,
version-fenced recorded commit. Keep the original ID, version and exact
fragments durably in your application **before** issuing any request.

```java
var plan = StagedUpdatePlan.fromStrings(requestId, originalVersion, List.of(
    "INSERT DATA { <urn:a> <urn:p> <urn:b> };\n",
    "INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:c> } }"));
var tx = client.beginStagedTransaction(plan);
tx.append(0);
tx.append(1);
StagedTransactionStatus status = tx.status();
tx.commit();
```

Use `fromBytes` to rebuild the plan directly from persisted UTF-8
fragments. Both factories make defensive copies; `fragments()` returns
fresh copies. The SDK inserts no separator or normalization. The original
catalog version, ID, whole-script hash and each prefix are verified.
Limits are 1–32 fragments, 64 KiB each, 1 MiB total. The handle exposes
no session credential or script in its diagnostic representation.

Each explicit action makes at most one direct socket request. Both
`withToken` and `withTlsToken` support this profile; anonymous and
non-local clients are rejected. Concurrent operations on a single
handle are rejected before a second dispatch. There is no automatic
retry, catalog refresh, auto-commit, context manager or downgrade to
plain HTTP. The same nonblocking, bounded TLS transport and certificate
provider deadline caveat apply as above.

* `StagedTransactionRejected` is a verified refusal of this attempt.
* `StagedTransactionStateUnknown` means an append/begin/status/rollback
  acknowledgement was unverified. Inspect or explicitly repeat the
  exact action.
* `StagedTransactionOutcomeUnknown` means commit may have published.
  Preserve the original plan; neither a later refusal nor rollback
  can prove whether an earlier commit happened.

For recovery after an unknown commit (including after process restart),
create a new authenticated client for the same service, set
`reconcile=true`, explicitly restage the original fragments and commit:

```java
var recovery = client.beginStagedTransaction(plan, true);
for (int i = 0; i < plan.fragmentCount(); i++) recovery.append(i);
recovery.commit();
```

Staging is volatile, not a durable transaction session. Status is
metadata, not a native receipt. No session-scoped reads or
read-your-writes are provided. Rollback only discards unsubmitted
staging and is blocked while a prior commit is unresolved. The
native-backed packaged fixture tests lost append/commit acknowledgements,
exact replay after service restart, role/owner isolation, malformed
replies and both approved local transports on Linux.
