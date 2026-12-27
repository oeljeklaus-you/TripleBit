package org.triplebit.sdk;

import java.io.IOException;
import javax.net.ssl.SSLContext;
import java.math.BigInteger;
import java.net.ProxySelector;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.StringJoiner;
import java.util.regex.Pattern;

/** Thread-safe synchronous client for TripleBit HTTP API v1. Pass the service base URI. */
public final class TripleBitClient {
    private static final String QUERY = "application/sparql-query";
    private static final String RESULTS = "application/sparql-results+json";
    private static final String TRIPLES = "application/n-triples";
    private static final String TURTLE = "text/turtle";
    private static final int GRAPH_EXPORT_MAX_BYTES = 1024 * 1024;
    private static final int GRAPH_STORE_MAX_BYTES = 16 * 1024 * 1024;
    private static final String GRAPH_EXPECT_VERSION = "X-TripleBit-Expect-Version";
    private static final String GRAPH_RESPONSE_VERSION = "X-TripleBit-Dataset-Version";
    private static final Duration DEFAULT_TIMEOUT = Duration.ofSeconds(35);
    private static final Pattern LOCAL_ORIGIN = Pattern.compile("http://127[.]0[.]0[.]1:[1-9][0-9]{0,4}/?");
    private static final Pattern LOCAL_TLS_ORIGIN = Pattern.compile("https://127[.]0[.]0[.]1:[1-9][0-9]{0,4}/?");
    private static final Pattern TOKEN = Pattern.compile("[A-Za-z0-9_-]{43}");
    private static final String RECEIPTS = "write-receipts/";
    private static final Pattern WRITE_ID = Pattern.compile("[0-9a-f]{32}");
    private static final Pattern QUERY_ID = Pattern.compile("[A-Za-z0-9_-]{1,64}");
    private static final int RECEIPT_RESPONSE_LIMIT = 8192;
    private final URI base;
    private final Duration timeout;
    private final HttpClient http;
    private final String token;
    private final SSLContext tlsContext;
    private HttpClient localReadTransport;

    public TripleBitClient(URI service) {
        this(service, DEFAULT_TIMEOUT);
    }

    public TripleBitClient(URI service, Duration timeout) {
        this(service, timeout, null);
    }

    /** Connect to the authenticated loopback API without redirects or proxies. */
    public static TripleBitClient withToken(URI service, String token) {
        return withToken(service, DEFAULT_TIMEOUT, token);
    }

    /** Connect to the authenticated loopback API with a custom timeout. */
    public static TripleBitClient withToken(URI service, Duration timeout, String token) {
        if (token == null || !TOKEN.matcher(token).matches()) {
            throw new IllegalArgumentException("Expected a TripleBit API credential");
        }
        if (service == null || !LOCAL_ORIGIN.matcher(service.toString()).matches() || service.getPort() > 65535) {
            throw new IllegalArgumentException("Credentials require http://127.0.0.1 with an explicit port");
        }
        return new TripleBitClient(service, timeout, token);
    }

    /** Explicit verified numeric-loopback HTTPS using runtime default CA trust. */
    public static TripleBitClient withTlsToken(URI service, String token) throws IOException {
        return withTlsToken(service, DEFAULT_TIMEOUT, token, null);
    }

    /** Explicit verified numeric-loopback HTTPS with a PEM CA file. */
    public static TripleBitClient withTlsToken(URI service, String token, Path caFile) throws IOException {
        return withTlsToken(service, DEFAULT_TIMEOUT, token, caFile);
    }

    /**
     * Explicit authenticated HTTPS. A null CA path uses the runtime's default
     * trust store; an explicit path replaces it. Certificate chain and exact
     * loopback IP SAN verification cannot be disabled.
     */
    public static TripleBitClient withTlsToken(URI service, Duration timeout, String token, Path caFile)
            throws IOException {
        if (token == null || !TOKEN.matcher(token).matches())
            throw new IllegalArgumentException("Expected a TripleBit API credential");
        if (service == null || !LOCAL_TLS_ORIGIN.matcher(service.toString()).matches() || service.getPort() > 65535)
            throw new IllegalArgumentException("TLS requires https://127.0.0.1 with an explicit port");
        return new TripleBitClient(service, timeout, token, LocalTlsTrust.context(caFile));
    }

    private TripleBitClient(URI service, Duration timeout, String token) {
        this(service, timeout, token, null);
    }

    private TripleBitClient(URI service, Duration timeout, String token, SSLContext tlsContext) {
        if (!("http".equalsIgnoreCase(service.getScheme()) || "https".equalsIgnoreCase(service.getScheme()))
                || service.getHost() == null || service.getRawUserInfo() != null
                || service.getRawQuery() != null || service.getRawFragment() != null) {
            throw new IllegalArgumentException("Expected an HTTP(S) service base URI");
        }
        this.base = URI.create(service.toASCIIString().replaceAll("/+$", "") + "/v1/");
        this.timeout = Objects.requireNonNull(timeout);
        this.token = token;
        this.tlsContext = tlsContext;
        var builder = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(timeout);
        // Do not inherit the JVM's default proxy selector for authenticated requests.
        if (token != null) builder.proxy(ProxySelector.of(null)).followRedirects(HttpClient.Redirect.NEVER);
        if (tlsContext != null) builder.sslContext(tlsContext).sslParameters(LocalTlsTrust.parameters());
        this.http = builder.build();
    }

    public SelectResult select(String sparql) throws IOException, InterruptedException {
        return decode(post("sparql", QUERY, sparql, RESULTS), Results::select);
    }

    /** Run SELECT against an explicit managed read dataset. */
    public SelectResult select(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return decode(post(scopedQuery(dataset), QUERY, sparql, RESULTS), Results::select);
    }

    public boolean ask(String sparql) throws IOException, InterruptedException {
        return decode(post("sparql", QUERY, sparql, RESULTS), Results::ask);
    }

    /** Run ASK against an explicit managed read dataset. */
    public boolean ask(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return decode(post(scopedQuery(dataset), QUERY, sparql, RESULTS), Results::ask);
    }

    /** Submit a SELECT under a unique caller-supplied local query identifier. */
    public SelectResult selectWithId(String sparql, String queryId) throws IOException, InterruptedException {
        return decode(identifiedRead("sparql", sparql, queryId, RESULTS), Results::select);
    }

    public SelectResult selectWithId(String sparql, ReadDataset dataset, String queryId)
            throws IOException, InterruptedException {
        return decode(identifiedRead(scopedQuery(dataset), sparql, queryId, RESULTS), Results::select);
    }

    /** Submit an ASK under a unique caller-supplied local query identifier. */
    public boolean askWithId(String sparql, String queryId) throws IOException, InterruptedException {
        return decode(identifiedRead("sparql", sparql, queryId, RESULTS), Results::ask);
    }

    public boolean askWithId(String sparql, ReadDataset dataset, String queryId)
            throws IOException, InterruptedException {
        return decode(identifiedRead(scopedQuery(dataset), sparql, queryId, RESULTS), Results::ask);
    }

    private byte[] identifiedRead(String route, String sparql, String queryId, String accept)
            throws IOException, InterruptedException {
        if (queryId == null || !QUERY_ID.matcher(queryId).matches()) {
            throw new IllegalArgumentException("Expected 1–64 ASCII query identifier characters");
        }
        validateQueryControlOrigin();
        var req = request(route).header("Content-Type", QUERY).header("Accept", accept)
                .header("X-TripleBit-Query-ID",queryId)
                .POST(HttpRequest.BodyPublishers.ofString(sparql, StandardCharsets.UTF_8)).build();
        return send(req, info->new CatalogBody(info.statusCode(),"Identified query response",
                info.statusCode()==200 ? 16*1024*1024 : 8192),accept,localReadTransport(),true);
    }

    /** Run CONSTRUCT or DESCRIBE and return the UTF-8 N-Triples document. */
    public String graph(String sparql) throws IOException, InterruptedException {
        return new String(post("sparql", QUERY, sparql, TRIPLES), StandardCharsets.UTF_8);
    }

    /** Return CONSTRUCT or DESCRIBE as UTF-8 N-Triples from an explicit managed read dataset. */
    public String graph(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return new String(post(scopedQuery(dataset), QUERY, sparql, TRIPLES), StandardCharsets.UTF_8);
    }

    /** Run CONSTRUCT or DESCRIBE under a caller-supplied local query identifier. */
    public String graphWithId(String sparql, String queryId) throws IOException, InterruptedException {
        return decode(identifiedRead("sparql", sparql, queryId, TRIPLES), TripleBitClient::graphDocument);
    }

    /** Run an identified graph query against an explicit managed read dataset. */
    public String graphWithId(String sparql, ReadDataset dataset, String queryId)
            throws IOException, InterruptedException {
        return decode(identifiedRead(scopedQuery(dataset), sparql, queryId, TRIPLES), TripleBitClient::graphDocument);
    }

    private static String graphDocument(byte[] body) throws ServiceException {
        try {
            return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(body)).toString();
        } catch (CharacterCodingException invalid) {
            throw new ServiceException(200, "response_format", "Invalid UTF-8 graph query response");
        }
    }

    /** Read the entire default graph using the managed Graph Store Protocol, as N-Triples. */
    public String getDefaultGraph() throws IOException, InterruptedException {
        return readStoredGraph("data?default", null);
    }

    /** Read the default graph only at this reviewed catalog version. */
    public String getDefaultGraph(String version) throws IOException, InterruptedException {
        return readStoredGraph("data?default", checkedGraphVersion(version));
    }

    /**
     * Read one locally registered named graph as N-Triples. Pass the raw absolute
     * IRI, without angle brackets or query-parameter escaping. The IRI is a
     * selector, not a URL to fetch. Missing graphs return a typed service error.
     */
    public String getNamedGraph(String iri) throws IOException, InterruptedException {
        return readStoredGraph(namedGraphRoute(iri), null);
    }

    /**
     * Read the named graph only at this reviewed catalog version.
     * A stale catalog or missing version confirmation never falls back to a new read.
     */
    public String getNamedGraph(String iri, String version) throws IOException, InterruptedException {
        return readStoredGraph(namedGraphRoute(iri), checkedGraphVersion(version));
    }

    private static String checkedGraphVersion(String version) {
        if (!GraphCatalogCursor.validVersion(version))
            throw new IllegalArgumentException("Expected a valid dataset version");
        return version;
    }

    private static String namedGraphRoute(String iri) {
        try {
            if (iri == null || !URI.create(iri).isAbsolute())
                throw new IllegalArgumentException();
        } catch (IllegalArgumentException invalid) {
            throw new IllegalArgumentException("Expected a raw absolute named graph IRI");
        }
        return "data?graph=" + URLEncoder.encode(iri, StandardCharsets.UTF_8);
    }

    /** Create one new named graph from UTF-8 N-Triples, returning its assigned IRI. */
    public String createGraph(String rdf) throws IOException, InterruptedException {
        return createGraph(rdf, TRIPLES);
    }

    /**
     * Create one new managed named graph from one UTF-8 RDF document (up to
     * 1 MiB). The exact single-document media type may be application/n-triples,
     * text/turtle, application/rdf+xml or application/ld+json. The latter three
     * require the server RDF extra. Only the selected numeric-loopback transport is used.
     * An empty document can register an empty graph. The result is a raw IRI,
     * never fetched as a URL. This operation is non-idempotent; a missing or
     * unconfirmed acknowledgment raises GraphCreationOutcomeUnknownException
     * and must not be automatically repeated.
     */
    public String createGraph(String rdf, String contentType) throws IOException, InterruptedException {
        checkGraphCreationOrigin();
        return GraphCreationTransport.create(base.getPort(), timeout, token, contentType,
                GraphCreationTransport.body(rdf, contentType), tlsContext);
    }

    /** Create one new graph from UTF-8 N-Triples bytes. */
    public String createGraph(byte[] rdf) throws IOException, InterruptedException {
        return createGraph(rdf, TRIPLES);
    }

    /** Create one new graph from UTF-8 bytes; input is copied before transmission. */
    public String createGraph(byte[] rdf, String contentType) throws IOException, InterruptedException {
        checkGraphCreationOrigin();
        return GraphCreationTransport.create(base.getPort(), timeout, token, contentType,
                GraphCreationTransport.body(rdf, contentType), tlsContext);
    }

    /** Open an explicit staged transaction on the original authenticated local API. */
    public StagedTransaction beginStagedTransaction(StagedUpdatePlan plan) throws IOException {
        return beginStagedTransaction(plan, false);
    }

    /**
     * Reconcile an earlier uncertain commit using the original exact plan.
     * No automatic retry, refresh, rebase, or commit.
     */
    public StagedTransaction beginStagedTransaction(StagedUpdatePlan plan, boolean reconcile) throws IOException {
        if (token == null || !validLocalOrigin())
            throw new IllegalArgumentException("Staged transactions require the original authenticated local API");
        return StagedTransaction.begin(base.getPort(), timeout, token, tlsContext, plan, reconcile);
    }

    private boolean validLocalOrigin() {
        var pattern = tlsContext == null ? LOCAL_ORIGIN : LOCAL_TLS_ORIGIN;
        return pattern.matcher(base.resolve("/").toString()).matches()
                && base.getPort() <= 65535 && "/v1/".equals(base.getRawPath());
    }

    private void checkGraphCreationOrigin() {
        if (!validLocalOrigin())
            throw new IllegalArgumentException("Graph creation requires the selected numeric loopback origin with an explicit port");
    }

    /**
     * Append ground N-Triples to the graph bound by a dedicated append-only
     * local credential. The operator selects the graph, not this client.
     * A lost or unverified reply is not proof of rollback; inspect the graph
     * through the operator before retrying. This API never automatically retries.
     */
    public BigInteger appendBoundGraph(String rdf) throws IOException, InterruptedException {
        checkBoundAppendOrigin();
        return GraphCreationTransport.append(base.getPort(), timeout, token,
                GraphCreationTransport.appendBody(rdf), tlsContext);
    }

    /** Append a UTF-8 N-Triples batch of at most 64 KiB; bytes are copied. */
    public BigInteger appendBoundGraph(byte[] rdf) throws IOException, InterruptedException {
        checkBoundAppendOrigin();
        return GraphCreationTransport.append(base.getPort(), timeout, token,
                GraphCreationTransport.appendBody(rdf), tlsContext);
    }

    /**
     * Append a nonempty ground UTF-8 N-Triples batch to the bound graph, using
     * the original operator-reviewed catalog version and a durable request ID.
     * Persist the exact original bytes, ID and version before dispatch. This
     * API never retries or falls back; reconcile an unknown outcome only by
     * explicitly replaying those original inputs to the same bound scope.
     */
    public WriteReceipt appendBoundGraphRecordedAt(String rdf, String requestId, String expectedVersion)
            throws IOException, InterruptedException {
        checkBoundAppendOrigin();
        validateReceiptTarget(requestId);
        checkedGraphVersion(expectedVersion);
        return GraphCreationTransport.recordedAppend(base.getPort(), timeout, token,
                GraphCreationTransport.appendBody(rdf), requestId, expectedVersion, tlsContext);
    }

    /** Recorded append with an exact, defensively copied UTF-8 byte batch. */
    public WriteReceipt appendBoundGraphRecordedAt(byte[] rdf, String requestId, String expectedVersion)
            throws IOException, InterruptedException {
        checkBoundAppendOrigin();
        validateReceiptTarget(requestId);
        checkedGraphVersion(expectedVersion);
        return GraphCreationTransport.recordedAppend(base.getPort(), timeout, token,
                GraphCreationTransport.appendBody(rdf), requestId, expectedVersion, tlsContext);
    }

    private void checkBoundAppendOrigin() {
        if (token == null || !validLocalOrigin())
            throw new IllegalArgumentException("Bound graph append requires a local API credential");
    }

    /**
     * Read Turtle from the graph chosen by a dedicated loopback export-only
     * credential. The caller cannot select or override the graph.
     */
    public String exportBoundGraph() throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Bound graph export requires a local API credential");
        return readGraphDocument("export-graph", TURTLE, GRAPH_EXPORT_MAX_BYTES, null);
    }

    /**
     * Execute ASK under a dedicated version-4 graph-query credential. The
     * service chooses the sole default graph; no graph selector is accepted.
     */
    public boolean askBoundGraph(String sparql) throws IOException, InterruptedException {
        return "true".equals(boundGraphQuery(sparql, true));
    }

    /**
     * Execute SELECT under a dedicated version-4 graph-query credential.
     * Return exact UTF-8 TSV including RDF lexical forms, duplicate rows
     * and unbound cells, without JSON conversion or rewriting.
     */
    public String selectBoundGraphTsv(String sparql) throws IOException, InterruptedException {
        return boundGraphQuery(sparql, false);
    }

    /**
     * Export SELECT over the physical default graph at an exact catalog version.
     * The optional query ID uses the server's cancellable-read identifier syntax.
     * The returned result must be closed; no caller-selected file path is used.
     */
    public VerifiedBulkExport exportDefaultQueryTsv(String sparql, String expectedVersion, String queryId)
            throws IOException, InterruptedException {
        return exportQueryTsv(null, sparql, expectedVersion, queryId);
    }

    /** Export SELECT over one exact named graph IRI, treated as the default graph. */
    public VerifiedBulkExport exportNamedQueryTsv(String rawGraphIri, String sparql, String expectedVersion,
                                                  String queryId) throws IOException, InterruptedException {
        if (rawGraphIri == null) throw new IllegalArgumentException("Expected a named graph IRI");
        return exportQueryTsv(rawGraphIri, sparql, expectedVersion, queryId);
    }

    private VerifiedBulkExport exportQueryTsv(String graph, String sparql, String version, String queryId)
            throws IOException, InterruptedException {
        if (token == null || !validLocalOrigin())
            throw new IllegalArgumentException("Bulk export requires the authenticated local HTTP or HTTPS API");
        if (!GraphCatalogCursor.validVersion(version) || queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Expected a valid catalog version and optional query ID");
        return GraphCreationTransport.bulkExport(base.getPort(), timeout, token, graph, sparql, version, queryId, tlsContext);
    }

    private String boundGraphQuery(String sparql, boolean ask) throws IOException, InterruptedException {
        if (token == null || !validLocalOrigin())
            throw new IllegalArgumentException("Bound graph query requires the original authenticated local HTTP or HTTPS API");
        return GraphCreationTransport.boundQuery(base.getPort(), timeout, token, sparql, ask, tlsContext);
    }

    private String readStoredGraph(String route, String version) throws IOException, InterruptedException {
        return readGraphDocument(route, TRIPLES, GRAPH_STORE_MAX_BYTES, version);
    }

    private String readGraphDocument(String route, String accept, int maxBytes, String version)
            throws IOException, InterruptedException {
        var req = request(route).header("Accept", accept).GET();
        if (version != null) req.header(GRAPH_EXPECT_VERSION, version);
        byte[] body = send(req.build(), info -> new CatalogBody(info.statusCode(), "RDF document response", maxBytes),
                accept, http, false, version);
        return new String(body, StandardCharsets.UTF_8);
    }

    /** Execute one SPARQL Update request. A transport failure can occur after commit. */
    public void update(String sparql) throws IOException, InterruptedException {
        if (tlsContext != null)
            throw new IllegalArgumentException("TLS writes require a recorded update with a caller-owned request ID");
        post("sparql", "application/sparql-update", sparql, null);
    }

    /**
     * Submit one recorded update using a caller-owned, lower-case 32-hex ID.
     * Keep the ID before calling. If the outcome is uncertain or this thread is
     * interrupted, look up the same ID rather than submitting with a new ID.
     * A confirmed pre-publication rejection raises RecordedWriteConflictException;
     * this method never retries the update.
     */
    public void updateRecorded(String sparql, String requestId) throws IOException, InterruptedException {
        sendRecordedUpdate(sparql, requestId, null);
    }

    /**
     * Submit or replay a recorded update at its original catalog version.
     * Obtain the version from writeReceiptUsage before the first attempt.
     * Persist it with the ID and exact body. Never refresh the version or
     * fall back to updateRecorded because an earlier outcome is uncertain.
     * A verified stale_write_catalog rejects this attempt; it does not prove
     * whether the write committed before an earlier catalog was restored.
     */
    public void updateRecordedAt(String sparql, String requestId, String expectedVersion)
            throws IOException, InterruptedException {
        if (!GraphCatalogCursor.validVersion(expectedVersion)) {
            throw new IllegalArgumentException("Expected the original dataset catalog version");
        }
        sendRecordedUpdate(sparql, requestId, expectedVersion);
    }

    /** Submit exactly one guarded recorded update. Retain the original ID, body, version and scopes. */
    public GuardedWriteResult updateRecordedValidatedAt(String sparql, String requestId, String expectedVersion,
                                                        String dataGraph, String shapesGraph)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Guarded recorded write requires a write credential");
        validateReceiptTarget(requestId);
        checkedGraphVersion(expectedVersion);
        if ((!"DEFAULT".equals(dataGraph) && !CheckpointPlan.validGraph(dataGraph))
                || !CheckpointPlan.validGraph(shapesGraph) || Objects.equals(dataGraph, shapesGraph))
            throw new IllegalArgumentException("Expected distinct data and named shapes graphs");
        if (sparql == null || sparql.isBlank() || sparql.length() > 1024 * 1024
                || !StandardCharsets.UTF_8.newEncoder().canEncode(sparql))
            throw new IllegalArgumentException("Expected a nonempty valid UTF-8 update of at most 1 MiB");
        byte[] body = sparql.getBytes(StandardCharsets.UTF_8);
        if (body.length > 1024 * 1024) throw new IllegalArgumentException("Guarded update exceeds 1 MiB");
        // Use a single direct numeric-loopback socket, not HttpClient's
        // JVM-configurable retry behavior for non-idempotent POST requests.
        return GraphCreationTransport.guarded(base.getPort(), timeout, token, body, requestId,
                expectedVersion, dataGraph, shapesGraph, tlsContext);
    }

    private void sendRecordedUpdate(String sparql, String requestId, String expectedVersion)
            throws IOException, InterruptedException {
        validateReceiptTarget(requestId);
        if (sparql == null || sparql.length() > 1024 * 1024 ||
                !StandardCharsets.UTF_8.newEncoder().canEncode(sparql)) {
            throw new IllegalArgumentException("Recorded update must contain valid UTF-8");
        }
        byte[] payload = sparql.getBytes(StandardCharsets.UTF_8);
        if (payload.length == 0 || payload.length > 1024 * 1024) {
            throw new IllegalArgumentException("Recorded update must contain 1 to 1048576 UTF-8 bytes");
        }
        // Use the same one-shot numeric-loopback socket as other recorded
        // writers, not the JVM's configurable HttpClient POST retry policy.
        GraphCreationTransport.recordedUpdate(base.getPort(), timeout, token, payload,
                requestId, expectedVersion, tlsContext);
    }

    /**
     * Return the committed receipt, or empty if the service has not observed one.
     * An empty result is not a guarantee that the write failed or will not commit.
     */
    public Optional<WriteReceipt> writeReceipt(String requestId) throws IOException, InterruptedException {
        validateReceiptTarget(requestId);
        var req = request(RECEIPTS + requestId).header("Accept", "application/json")
                .header("Cache-Control", "no-cache").GET().build();
        try {
            return Optional.of(decode(receiptBody(req, 200), body -> Results.writeReceipt(body, requestId)));
        } catch (ServiceException error) {
            if (error.status() == 404 && "receipt_not_observed".equals(error.code())) return Optional.empty();
            throw error;
        }
    }

    /**
     * Read aggregate receipt usage from an authenticated local service.
     * A receipt-monitor credential is sufficient. Authorization and disabled
     * endpoints raise errors rather than returning empty capacity.
     */
    public WriteReceiptUsage writeReceiptUsage() throws IOException, InterruptedException {
        validateReceiptOrigin();
        var req = request("write-receipts").header("Accept", "application/json")
                .header("Cache-Control", "no-cache").GET().build();
        return decode(receiptBody(req, 200, 4096), Results::writeReceiptUsage);
    }

    /** First active receipt page, using the default limit of 50. Requires an operator token. */
    public ActiveReceiptPage activeReceipts() throws IOException, InterruptedException {
        return activeReceipts(50, null, null);
    }

    /**
     * Read only active receipts. Continue using nextAfter and usage.version from the prior page.
     * A stale catalog fails rather than transparently restarting; no rotation is performed.
     */
    public ActiveReceiptPage activeReceipts(int limit, String after, String version)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Active receipt listing requires an operator credential");
        validateReceiptOrigin();
        if (limit < 1 || limit > 100 || (version != null && !GraphCatalogCursor.validVersion(version))
                || (after != null && (version == null || !WRITE_ID.matcher(after).matches()))) {
            throw new IllegalArgumentException("Invalid active receipt page options");
        }
        String route = "maintenance/active-receipts?limit=" + limit;
        if (after != null) route += "&after=" + after;
        if (version != null) route += "&version=" + version;
        var req = request(route).header("Accept", "application/json")
                .header("Cache-Control", "no-cache").GET().build();
        return decode(receiptBody(req, 200, 65536), body -> Results.activeReceipts(body, limit, after, version));
    }

    private void validateReceiptTarget(String id) {
        if (id == null || !WRITE_ID.matcher(id).matches()) {
            throw new IllegalArgumentException("Write ID must be 32 lower-case hex digits");
        }
        validateReceiptOrigin();
    }

    private void validateReceiptOrigin() {
        if (!validLocalOrigin()) {
            throw new IllegalArgumentException("Write receipts require the selected numeric loopback origin with an explicit port");
        }
    }

    private byte[] receiptBody(HttpRequest req, int expectedStatus) throws IOException, InterruptedException {
        return receiptBody(req, expectedStatus, RECEIPT_RESPONSE_LIMIT);
    }

    private byte[] receiptBody(HttpRequest req, int expectedStatus, int maximum)
            throws IOException, InterruptedException {
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(req,
                    info -> new CatalogBody(info.statusCode(), "Write receipt response", maximum));
        } catch (IOException error) {
            for (Throwable cause = error; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            // A transport exception may contain untrusted response material.
            if (token != null) throw new IOException("Authenticated write receipt request failed");
            throw error;
        }
        int status = response.statusCode();
        var headers = response.headers();
        boolean api = "1".equals(headers.firstValue("X-TripleBit-API-Version").orElse(""));
        boolean json = "application/json".equalsIgnoreCase(
                headers.firstValue("Content-Type").orElse("").split(";", 2)[0].trim());
        if (status >= 300 && status < 400) {
            throw new ServiceException(status, "redirect_refused", "Write receipt requests cannot follow redirects");
        }
        if (status >= 400) {
            if (!api || !json) throw new ServiceException(status, "http_error", "HTTP " + status);
            throw protectedError(Results.httpError(status, response.body()));
        }
        if (!api || status != expectedStatus || (expectedStatus == 200 ? !json : response.body().length != 0)) {
            throw new ServiceException(status, "response_format", "Unexpected write receipt response");
        }
        return response.body();
    }

    /** Snapshot of active SPARQL reads, without query text or data. */
    public List<ActiveQuery> listQueries() throws IOException, InterruptedException {
        validateQueryControlOrigin();
        var req = request("queries").header("Accept", "application/json")
                .header("Cache-Control", "no-cache").GET().build();
        return decode(send(req, info -> new CatalogBody(info.statusCode(), "Active query list",
                info.statusCode() == 200 ? 1024 * 1024 : 8192), "application/json", localReadTransport(), true),
                Results::activeQueries);
    }

    /** Request cancellation of a single active read; a completed ID returns 404. */
    public void cancelQuery(String id) throws IOException, InterruptedException {
        if (id == null || !QUERY_ID.matcher(id).matches()) {
            throw new IllegalArgumentException("Expected 1–64 ASCII query identifier characters");
        }
        validateQueryControlOrigin();
        if (tlsContext != null) {
            GraphCreationTransport.cancelQuery(base.getPort(), timeout, token, id, tlsContext);
            return;
        }
        var req = request("queries/" + id).header("Accept", "application/json")
                .header("Cache-Control", "no-cache").DELETE().build();
        byte[] body = send(req, info -> new CatalogBody(info.statusCode(), "Query cancellation", 8192),
                null, localReadTransport(), true);
        if (body.length != 0) throw new ServiceException(204, "response_format", "Expected bodyless query cancellation");
    }

    private void validateQueryControlOrigin() {
        if (!validLocalOrigin()) {
            throw new IllegalArgumentException("Query control requires the selected numeric loopback origin with an explicit port");
        }
    }

    /** Return the estimated plan from a managed dataset. */
    public String explain(String sparql) throws IOException, InterruptedException {
        return new String(post("explain", QUERY, sparql, "text/plain"), StandardCharsets.UTF_8);
    }

    /** List the first page of a managed graph catalog, up to 50 entries. */
    public GraphCatalogPage listGraphs() throws IOException, InterruptedException {
        return listGraphs(50);
    }

    /** List the first page with an explicit limit from 1 to 100. */
    public GraphCatalogPage listGraphs(int limit) throws IOException, InterruptedException {
        return listGraphs(limit, null);
    }

    /**
     * Continue a managed graph listing on the same version, or start with a null cursor.
     * A stale cursor raises ServiceException with status 409 and code stale_dataset.
     * It does not pin the version of a separate SPARQL request.
     */
    public GraphCatalogPage listGraphs(int limit, GraphCatalogCursor cursor) throws IOException, InterruptedException {
        if (limit < 1 || limit > 100) {
            throw new IllegalArgumentException("Graph catalog limit must be in 1..100");
        }
        String route = "graphs?limit=" + limit;
        if (cursor != null) route += "&offset=" + cursor.offset() + "&version=" + cursor.version();
        return decode(boundedGet(route, "Graph catalog response"), body -> Results.graphCatalog(body, limit, cursor));
    }

    /** Probe the default graph only, using an operator credential. */
    public GraphReadiness graphHealth() throws IOException, InterruptedException {
        return graphHealth("DEFAULT", null);
    }

    /** Verify the full dataset at an exact reviewed version. */
    public DatasetVerification verifyDataset(String version) throws IOException, InterruptedException {
        return verifyDataset(version, null, null);
    }

    /** Verify the exact catalog or a raw named graph (DEFAULT for the default graph).
     * A caller-supplied query identifier may be cancelled using the operator API.
     * Requires the opt-in bounded Linux verification service.
     */
    public DatasetVerification verifyDataset(String version, String graph, String queryId)
            throws IOException, InterruptedException {
        return verifyDataset(version, graph, queryId, false);
    }

    /** Request an exact triple count from the same single-graph integrity proof. */
    public DatasetVerification verifyDataset(String version, String graph, String queryId, boolean withTripleCount)
            throws IOException, InterruptedException {
        if (withTripleCount && graph == null)
            throw new IllegalArgumentException("withTripleCount requires a single graph");
        if (token == null) throw new IllegalArgumentException("Verification requires an operator credential");
        validateQueryControlOrigin();
        checkedGraphVersion(version);
        if (graph != null && !"DEFAULT".equals(graph) && !CheckpointPlan.validGraph(graph))
            throw new IllegalArgumentException("Expected DEFAULT or a named graph IRI");
        if (queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid query identifier");
        String route = "maintenance/verify?version=" + version;
        if (graph != null) route += "&graph=" + URLEncoder.encode(graph, StandardCharsets.UTF_8);
        if (withTripleCount) route += "&with_triple_count=true";
        var request = request(route).header("Accept", "application/json").header("Cache-Control", "no-cache");
        if (queryId != null) request.header("X-TripleBit-Query-ID", queryId);
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(request.GET().build(),
                    info -> new CatalogBody(info.statusCode(), "Verification response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Authenticated verification request failed");
        }
        int status = response.statusCode();
        try {
            if (status >= 300 && status < 400)
                throw new ServiceException(status, "redirect_refused", "Verification cannot follow redirects");
            if (!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim()))
                throw new ServiceException(status, "response_format", "Invalid verification media or API version");
            if (status != 200) throw Results.verificationError(status, response.body());
            return Results.datasetVerification(response.body(), graph, version, withTripleCount);
        } catch (ServiceException error) { throw protectedError(error); }
    }

    /** Read-only receipt integrity inspection at an exact catalog; never authorizes rotation. */
    public ReceiptPreflight receiptPreflight(String version) throws IOException, InterruptedException {
        return receiptPreflight(version, null);
    }

    public ReceiptPreflight receiptPreflight(String version, String queryId)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Receipt preflight requires an operator credential");
        validateQueryControlOrigin();
        checkedGraphVersion(version);
        if (queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid query identifier");
        String route = "maintenance/receipt-preflight?version=" + version;
        var request = request(route).header("Accept", "application/json").header("Cache-Control", "no-cache");
        if (queryId != null) request.header("X-TripleBit-Query-ID", queryId);
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(request.GET().build(),
                    info -> new CatalogBody(info.statusCode(), "Receipt preflight response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Authenticated receipt preflight request failed");
        }
        int status = response.statusCode();
        try {
            if (status >= 300 && status < 400)
                throw new ServiceException(status, "redirect_refused", "Receipt preflight cannot follow redirects");
            if (!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim()))
                throw new ServiceException(status, "response_format", "Invalid receipt preflight media or API version");
            if (status != 200) throw Results.verificationError(status, response.body());
            return Results.receiptPreflight(response.body(), version);
        } catch (ServiceException error) { throw protectedError(error); }
    }

    /** Verified active and archived receipt capacity at an exact catalog; never rotates. */
    public ReceiptSegmentStatus receiptSegmentStatus(String version) throws IOException, InterruptedException {
        return receiptSegmentStatus(version, null);
    }

    public ReceiptSegmentStatus receiptSegmentStatus(String version, String queryId)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Receipt segment status requires an operator credential");
        validateQueryControlOrigin();
        checkedGraphVersion(version);
        if (queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid query identifier");
        String route = "maintenance/receipt-segment-status?version=" + version;
        var request = request(route).header("Accept", "application/json").header("Cache-Control", "no-cache");
        if (queryId != null) request.header("X-TripleBit-Query-ID", queryId);
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(request.GET().build(),
                    info -> new CatalogBody(info.statusCode(), "Receipt segment status response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Authenticated receipt segment status request failed");
        }
        int status = response.statusCode();
        try {
            if (status >= 300 && status < 400)
                throw new ServiceException(status, "redirect_refused", "Receipt segment status cannot follow redirects");
            if (!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim()))
                throw new ServiceException(status, "response_format", "Invalid receipt segment status media or API version");
            if (status != 200) throw Results.verificationError(status, response.body());
            return Results.receiptSegmentStatus(response.body(), version);
        } catch (ServiceException error) { throw protectedError(error); }
    }

    /** Count the default graph at an exact reviewed catalog version. */
    public GraphInfo graphInfo(String version) throws IOException, InterruptedException {
        return graphInfo("DEFAULT", version, null);
    }

    public GraphInfo graphInfo(String graph, String version) throws IOException, InterruptedException {
        return graphInfo(graph, version, null);
    }

    /** Count only one graph using an operator credential; never refresh the version automatically. */
    public GraphInfo graphInfo(String graph, String version, String queryId)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Graph info requires an operator credential");
        validateQueryControlOrigin();
        checkedGraphVersion(version);
        if (!"DEFAULT".equals(graph) && !CheckpointPlan.validGraph(graph))
            throw new IllegalArgumentException("Expected DEFAULT or a named graph IRI");
        if (queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid query identifier");
        String route = "maintenance/info?graph=" + URLEncoder.encode(graph, StandardCharsets.UTF_8) + "&version=" + version;
        var request = request(route).header("Accept", "application/json").header("Cache-Control", "no-cache");
        if (queryId != null) request.header("X-TripleBit-Query-ID", queryId);
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(request.GET().build(),
                    info -> new CatalogBody(info.statusCode(), "Graph info response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Authenticated graph info request failed");
        }
        int status = response.statusCode();
        try {
            if (status >= 300 && status < 400)
                throw new ServiceException(status, "redirect_refused", "Graph info cannot follow redirects");
            if (!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim()))
                throw new ServiceException(status, "response_format", "Invalid graph info media or API version");
            if (status != 200) throw Results.graphInfoError(status, response.body());
            return Results.graphInfo(response.body(), graph, version);
        } catch (ServiceException error) { throw protectedError(error); }
    }

    /** Explicit IRI subclass membership; operator credential and exact version required. */
    public SubclassMembership subclassMembership(String data, String schema, String version)
            throws IOException, InterruptedException {
        return subclassMembership(data, schema, version, null);
    }

    public SubclassMembership subclassMembership(String data, String schema, String version, String queryId)
            throws IOException, InterruptedException {
        return membership(data,schema,version,queryId,"subclass-membership",null);
    }

    public DomainRangeMembership domainRangeMembership(String data,String schema,String version)
            throws IOException, InterruptedException {
        return domainRangeMembership(data,schema,version,null);
    }

    public DomainRangeMembership domainRangeMembership(String data,String schema,String version,String queryId)
            throws IOException, InterruptedException {
        var result=membership(data,schema,version,queryId,"domain-range-membership","domain_range_subclass");
        return new DomainRangeMembership(result.version(),result.dataGraph(),result.schemaGraph(),result.pairs());
    }

    public SubpropertyMembership subpropertyMembership(String data,String schema,String version)
            throws IOException, InterruptedException {
        return subpropertyMembership(data,schema,version,null);
    }

    public SubpropertyMembership subpropertyMembership(String data,String schema,String version,String queryId)
            throws IOException, InterruptedException {
        var result=membership(data,schema,version,queryId,"subproperty-membership","subproperty_domain_range_subclass");
        return new SubpropertyMembership(result.version(),result.dataGraph(),result.schemaGraph(),result.pairs());
    }

    public EquivalentClassMembership equivalentClassMembership(String data,String schema,String version)
            throws IOException, InterruptedException {
        return equivalentClassMembership(data,schema,version,null);
    }

    public EquivalentClassMembership equivalentClassMembership(String data,String schema,String version,String queryId)
            throws IOException, InterruptedException {
        var result=membership(data,schema,version,queryId,"equivalent-class-membership","equivalent_class_subclass");
        return new EquivalentClassMembership(result.version(),result.dataGraph(),result.schemaGraph(),result.pairs());
    }

    private SubclassMembership membership(String data,String schema,String version,String queryId,String operation,String profile)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Subclass membership requires an operator credential");
        validateQueryControlOrigin();
        checkedGraphVersion(version);
        if (!CheckpointPlan.validGraph(data) || !CheckpointPlan.validGraph(schema) || data.equals(schema) ||
                data.getBytes(StandardCharsets.UTF_8).length>2046 || schema.getBytes(StandardCharsets.UTF_8).length>2046)
            throw new IllegalArgumentException("Expected distinct named graph IRIs");
        if (queryId != null && !QUERY_ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid query identifier");
        String route="maintenance/"+operation+"?data="+URLEncoder.encode(data,StandardCharsets.UTF_8)
                +"&schema="+URLEncoder.encode(schema,StandardCharsets.UTF_8)+"&version="+version;
        var req=request(route).header("Accept","application/json").header("Cache-Control","no-cache");
        if(queryId!=null) req.header("X-TripleBit-Query-ID",queryId);
        HttpResponse<byte[]> response;
        try {
            response=localReadTransport().send(req.GET().build(),
                    info->new CatalogBody(info.statusCode(),"Subclass membership response",
                            info.statusCode()==200 ? 1024*1024 : 8192));
        } catch(IOException failure) {
            for(Throwable cause=failure;cause!=null;cause=cause.getCause())
                if(cause instanceof ServiceException service) throw protectedError(service);
            throw new IOException("Authenticated subclass membership request failed");
        }
        int status=response.statusCode();
        try {
            if(status>=300 && status<400)
                throw new ServiceException(status,"redirect_refused","Subclass membership cannot follow redirects");
            if(!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";",2)[0].trim()))
                throw new ServiceException(status,"response_format","Invalid subclass membership media or API version");
            if(status!=200) throw Results.membershipError(status,response.body());
            return Results.subclassMembership(response.body(),data,schema,version,profile);
        } catch(ServiceException error) { throw protectedError(error); }
    }

    /** Probe managed dataset metadata, without replay or mutation. */
    public DatasetReadiness datasetReadiness() throws IOException, InterruptedException {
        validateQueryControlOrigin();
        var req = request("ready").header("Accept", "application/json").header("Cache-Control", "no-cache").GET().build();
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(req, info -> new CatalogBody(info.statusCode(), "Dataset readiness response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Dataset readiness request failed");
        }
        int status = response.statusCode();
        try {
            if (status != 200 && status != 503) throw localReadError(response);
            if (!response.headers().allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                    !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim())) {
                throw new ServiceException(status, "response_format", "Invalid dataset readiness media or API version");
            }
            return Results.datasetReadiness(status, response.body());
        } catch (ServiceException error) { throw protectedError(error); }
    }

    /**
     * Probe a single graph's metadata, without replay or maintenance. Use DEFAULT
     * or a raw named graph IRI and optionally pin a reviewed version. A valid
     * not-ready result (503) is distinct from stale version (409) or authorization.
     */
    public GraphReadiness graphHealth(String graph, String version) throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Graph health requires an operator credential");
        if (!"DEFAULT".equals(graph) && !CheckpointPlan.validGraph(graph))
            throw new IllegalArgumentException("Expected DEFAULT or a named graph IRI");
        if (version != null) checkedGraphVersion(version);
        String route = "maintenance/health?graph=" + URLEncoder.encode(graph, StandardCharsets.UTF_8);
        if (version != null) route += "&version=" + version;
        var req = request(route).header("Accept", "application/json").GET().build();
        HttpResponse<byte[]> response;
        try {
            response = localReadTransport().send(req,
                    info -> new CatalogBody(info.statusCode(), "Graph readiness response", 8192));
        } catch (IOException failure) {
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException service) throw protectedError(service);
            }
            throw new IOException("Authenticated graph readiness request failed");
        }
        int status = response.statusCode();
        try {
            if (status != 200 && status != 503) throw localReadError(response);
            if (!"1".equals(response.headers().firstValue("X-TripleBit-API-Version").orElse(""))
                    || !"application/json".equalsIgnoreCase(response.headers().firstValue("Content-Type")
                        .orElse("").split(";", 2)[0].trim())) {
                throw new ServiceException(status, "response_format", "Invalid graph readiness media or API version");
            }
            return Results.graphReadiness(status, response.body(), "DEFAULT".equals(graph) ? null : graph, version);
        } catch (ServiceException error) {
            throw protectedError(error);
        }
    }

    /** Validate a graph using a distinct named shapes graph at the current catalog. */
    public ShaclReport validateShacl(String dataGraph, String shapesGraph) throws IOException, InterruptedException {
        return validateShacl(dataGraph, shapesGraph, null);
    }

    /**
     * Read-only operator validation; DEFAULT selects the default data graph.
     * Nonconformance is a normal report. A stale expected version raises a 409.
     */
    public ShaclReport validateShacl(String dataGraph, String shapesGraph, String version)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("SHACL validation requires an operator credential");
        if ((!"DEFAULT".equals(dataGraph) && !CheckpointPlan.validGraph(dataGraph))
                || !CheckpointPlan.validGraph(shapesGraph) || Objects.equals(dataGraph, shapesGraph))
            throw new IllegalArgumentException("Expected distinct data and named shapes graphs");
        if (version != null) checkedGraphVersion(version);
        String route = "maintenance/validate?data=" + URLEncoder.encode(dataGraph, StandardCharsets.UTF_8)
                + "&shapes=" + URLEncoder.encode(shapesGraph, StandardCharsets.UTF_8);
        if (version != null) route += "&version=" + version;
        var req = request(route).header("Accept", "application/json").GET().build();
        byte[] body = send(req, info -> new CatalogBody(info.statusCode(), "SHACL validation response",
                info.statusCode() == 200 ? 8 * 1024 * 1024 : 8192), "application/json", localReadTransport(), true);
        return decode(body, data -> Results.shaclReport(data, "DEFAULT".equals(dataGraph) ? null : dataGraph,
                shapesGraph, version));
    }

    /** Preview a version-pinned update without publication or a write receipt. */
    public UpdatePreviewResult previewUpdate(String sparql, String version) throws IOException, InterruptedException {
        return previewUpdate(sparql, version, null, null);
    }

    /** Preview an update with optional paired data/shapes graphs, as an operator. */
    public UpdatePreviewResult previewUpdate(String sparql, String version, String dataGraph, String shapesGraph)
            throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Update preview requires an operator credential");
        checkedGraphVersion(version);
        if ((dataGraph == null) != (shapesGraph == null) || shapesGraph != null &&
                ((!"DEFAULT".equals(dataGraph) && !CheckpointPlan.validGraph(dataGraph))
                 || !CheckpointPlan.validGraph(shapesGraph) || Objects.equals(dataGraph, shapesGraph)))
            throw new IllegalArgumentException("Expected distinct data and named shapes graphs, or neither");
        if (sparql == null || sparql.isBlank()) throw new IllegalArgumentException("Expected a nonempty SPARQL update");
        byte[] payload = sparql.getBytes(StandardCharsets.UTF_8);
        if (payload.length > 1024 * 1024) throw new IllegalArgumentException("Update preview request exceeds 1 MiB");
        String route = "maintenance/update-preview?version=" + version;
        if (shapesGraph != null) route += "&data=" + URLEncoder.encode(dataGraph, StandardCharsets.UTF_8)
                + "&shapes=" + URLEncoder.encode(shapesGraph, StandardCharsets.UTF_8);
        var req = request(route).header("Accept", "application/json")
                .header("Content-Type", "application/sparql-update; charset=utf-8")
                .POST(HttpRequest.BodyPublishers.ofByteArray(payload)).build();
        byte[] body = send(req, info -> new CatalogBody(info.statusCode(), "Update preview response",
                info.statusCode() == 200 ? 8 * 1024 * 1024 : 8192), "application/json", localReadTransport(), true);
        return decode(body, data -> Results.updatePreview(data, version,
                "DEFAULT".equals(dataGraph) ? null : dataGraph, shapesGraph));
    }

    /** List the first operator WAL inventory page, up to 50 graphs. */
    public GraphWalPage walInventory() throws IOException, InterruptedException {
        return walInventory(50, null);
    }

    /** List the first operator WAL inventory page with an explicit limit. */
    public GraphWalPage walInventory(int limit) throws IOException, InterruptedException {
        return walInventory(limit, null);
    }

    /**
     * Read committed WAL segment counts and logical byte sizes, without reopening
     * graphs or running maintenance. Continue with nextCursor; a stale_dataset
     * error (409) invalidates all preceding pages.
     */
    public GraphWalPage walInventory(int limit, GraphCatalogCursor cursor) throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("WAL inventory requires an operator credential");
        if (limit < 1 || limit > 100) throw new IllegalArgumentException("Graph catalog limit must be in 1..100");
        String route = "maintenance/wal?limit=" + limit;
        if (cursor != null) route += "&offset=" + cursor.offset() + "&version=" + cursor.version();
        return decode(boundedGet(route, "WAL inventory response"),
                body -> Results.graphWalInventory(body, limit, cursor));
    }

    /** Preview a full checkpoint across the committed catalog without changing it. */
    public CheckpointPlan checkpointPlan() throws IOException, InterruptedException {
        return checkpointPlan(CheckpointPlan.Mode.FULL, null, null, null);
    }

    /**
     * Preview maintenance using an operator credential. Null graph selects all graphs;
     * pass DEFAULT for the default graph or a raw absolute IRI for a named graph.
     * A non-null version rejects a catalog that changed since it was reviewed.
     */
    public CheckpointPlan checkpointPlan(CheckpointPlan.Mode mode, Integer minWalSegments,
                                         String graph, String version) throws IOException, InterruptedException {
        if (token == null) throw new IllegalArgumentException("Checkpoint preview requires an operator credential");
        Objects.requireNonNull(mode, "mode");
        int floor = minWalSegments == null ? mode.floor() : minWalSegments;
        if (floor < mode.floor()) throw new IllegalArgumentException("Invalid minimum WAL segment count");
        if (graph != null && !"DEFAULT".equals(graph) && !CheckpointPlan.validGraph(graph))
            throw new IllegalArgumentException("Expected DEFAULT or a named graph IRI");
        if (version != null) checkedGraphVersion(version);
        StringJoiner params = new StringJoiner("&").add("mode=" + mode.wire());
        if (minWalSegments != null) params.add("min_wal_segments=" + floor);
        if (graph != null) params.add("graph=" + URLEncoder.encode(graph, StandardCharsets.UTF_8));
        if (version != null) params.add("version=" + version);
        return decode(boundedGet("maintenance/checkpoint?" + params, "Checkpoint plan response"),
                body -> Results.checkpointPlan(body, mode, floor, graph, version));
    }

    /** Discover neighboring resources with an eight-hop, 200-edge default budget. */
    public NeighborhoodResult neighborhood(String node) throws IOException, InterruptedException {
        return neighborhood(node, NeighborhoodOptions.defaults());
    }

    /**
     * Discover original witnesses from one committed catalog. Continue using its returned
     * version; stale_dataset is reported to the caller instead of retrying on new data.
     */
    public NeighborhoodResult neighborhood(String node, NeighborhoodOptions options)
            throws IOException, InterruptedException {
        Objects.requireNonNull(options, "options");
        String root = NeighborhoodOptions.root(node, options.version());
        var params = new StringJoiner("&");
        params.add("node=" + URLEncoder.encode(root, StandardCharsets.UTF_8));
        explorationFilters(params, options);
        if (params.length() > 8192) throw new IllegalArgumentException("Neighborhood parameters exceed 8192 bytes");
        return decode(boundedGet("neighborhood?" + params, "Neighborhood response"),
                body -> Results.neighborhood(body, root, options));
    }

    private static void explorationFilters(StringJoiner params, NeighborhoodOptions options) {
        params.add("direction=" + options.direction().wire())
                .add("max_hops=" + options.maxHops()).add("max_edges=" + options.maxEdges());
        if (options.graph() != null) params.add("graph=" + URLEncoder.encode(options.graph(), StandardCharsets.UTF_8));
        if (options.allGraphs()) params.add("scope=all");
        if (options.version() != null) params.add("version=" + options.version());
        for (String predicate : options.predicates()) {
            params.add("predicate=" + URLEncoder.encode(predicate, StandardCharsets.UTF_8));
        }
    }

    /** Read a bounded unweighted path using the default graph and outgoing edges. */
    public ShortestPathResult shortestPath(String source, String target) throws IOException, InterruptedException {
        return shortestPath(source, target, NeighborhoodOptions.defaults());
    }

    /**
     * Read original path witnesses from one committed catalog via numeric loopback.
     * Reuse the returned version for blank nodes. Stale data is reported without retrying.
     */
    public ShortestPathResult shortestPath(String source, String target, NeighborhoodOptions options)
            throws IOException, InterruptedException {
        if (!validLocalOrigin()) {
            throw new IllegalArgumentException("Shortest path requires the selected numeric loopback origin with an explicit port");
        }
        Objects.requireNonNull(options, "options");
        String start = NeighborhoodOptions.root(source, options.version());
        String end = NeighborhoodOptions.root(target, options.version());
        var params = new StringJoiner("&");
        params.add("source=" + URLEncoder.encode(start, StandardCharsets.UTF_8))
                .add("target=" + URLEncoder.encode(end, StandardCharsets.UTF_8));
        explorationFilters(params, options);
        if (params.length() > 8192) throw new IllegalArgumentException("Shortest path parameters exceed 8192 bytes");
        var req = request("shortest-path?" + params).header("Accept", "application/json").GET().build();
        byte[] body = send(req, info -> new CatalogBody(info.statusCode(), "Shortest path response",
                info.statusCode() == 200 ? 1024 * 1024 : 8192), "application/json", localReadTransport(), true);
        return decode(body, value -> Results.shortestPath(value, start, end, options));
    }

    /**
     * Read bounded personalized PageRank scores from one graph. Requires the
     * opt-in authenticated numeric-loopback HTTP or explicitly verified HTTPS
     * service; no partial ranks, automatic retry, remote transport or downgrade.
     */
    public PersonalizedRankResult personalizedRank(String seed, PersonalizedRankOptions options)
            throws IOException, InterruptedException {
        if (token == null || !validLocalOrigin())
            throw new IllegalArgumentException("Personalized rank requires the original authenticated local HTTP or HTTPS API");
        if (options == null) throw new IllegalArgumentException("Expected personalized rank options");
        return GraphCreationTransport.rank(base.getPort(), timeout, token,
                PersonalizedRankOptions.iri(seed), options, tlsContext);
    }

    /** Read ranked evidence via an explicitly enabled, unauthenticated numeric-loopback service. */
    public EvidenceResult retrieve(EvidenceQuery query) throws IOException, InterruptedException {
        Objects.requireNonNull(query, "query");
        if (token != null || !validLocalOrigin()) {
            throw new IllegalArgumentException("Evidence requires unauthenticated http://127.0.0.1 with an explicit port");
        }
        var request = request("retrieve")
                .header("Content-Type", "application/json")
                .header("Accept", "application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(EvidenceJson.request(query)))
                .build();
        byte[] body = send(request, info -> new CatalogBody(info.statusCode(), "Evidence response"),
                "application/json", localReadTransport());
        return EvidenceJson.read(body, query);
    }

    private synchronized HttpClient localReadTransport() {
        if (localReadTransport == null) {
            var builder = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(timeout)
                    .proxy(ProxySelector.of(null)).followRedirects(HttpClient.Redirect.NEVER);
            if (tlsContext != null) builder.sslContext(tlsContext).sslParameters(LocalTlsTrust.parameters());
            localReadTransport = builder.build();
        }
        return localReadTransport;
    }

    private byte[] boundedGet(String route, String description) throws IOException, InterruptedException {
        var request = request(route)
                .header("Accept", "application/json").GET().build();
        return send(request, info -> new CatalogBody(info.statusCode(), description), "application/json");
    }

    private HttpRequest.Builder request(String route) {
        URI uri = base.resolve(route);
        // Before attaching a secret, verify the resolved target and current API routes.
        if (token != null && (!base.getScheme().equals(uri.getScheme()) || !base.getRawAuthority().equals(uri.getRawAuthority())
                || uri.getRawFragment() != null || !isApiPath(uri.getRawPath()))) {
            throw new IllegalArgumentException("Credentials must stay on the original local API");
        }
        var builder = HttpRequest.newBuilder(uri).timeout(timeout);
        if (token != null) builder.header("Authorization", "Bearer " + token);
        return builder;
    }

    private static boolean isApiPath(String path) {
        if (path == null) return false;
        return switch (path) {
            case "/v1/ready", "/v1/sparql", "/v1/recorded-sparql", "/v1/data", "/v1/export-graph", "/v1/explain", "/v1/graphs", "/v1/neighborhood", "/v1/shortest-path",
                    "/v1/write-receipts", "/v1/queries", "/v1/maintenance/checkpoint", "/v1/maintenance/wal", "/v1/maintenance/health", "/v1/maintenance/validate", "/v1/maintenance/update-preview", "/v1/maintenance/verify", "/v1/maintenance/receipt-preflight", "/v1/maintenance/receipt-segment-status", "/v1/maintenance/active-receipts", "/v1/maintenance/info", "/v1/maintenance/subclass-membership", "/v1/maintenance/domain-range-membership", "/v1/maintenance/subproperty-membership", "/v1/maintenance/equivalent-class-membership" -> true;
            default -> (path.startsWith("/v1/" + RECEIPTS)
                    && WRITE_ID.matcher(path.substring(4 + RECEIPTS.length())).matches())
                    || (path.startsWith("/v1/queries/") && QUERY_ID.matcher(path.substring("/v1/queries/".length())).matches());
        };
    }

    private byte[] send(HttpRequest request, HttpResponse.BodyHandler<byte[]> handler, String accept)
            throws IOException, InterruptedException {
        return send(request, handler, accept, http);
    }

    private byte[] send(HttpRequest request, HttpResponse.BodyHandler<byte[]> handler, String accept,
                        HttpClient transport) throws IOException, InterruptedException {
        return send(request, handler, accept, transport, false);
    }

    private byte[] send(HttpRequest request, HttpResponse.BodyHandler<byte[]> handler, String accept,
                        HttpClient transport, boolean strictLocalRead) throws IOException, InterruptedException {
        return send(request, handler, accept, transport, strictLocalRead, null);
    }

    private byte[] send(HttpRequest request, HttpResponse.BodyHandler<byte[]> handler, String accept,
                        HttpClient transport, boolean strictLocalRead, String graphVersion)
            throws IOException, InterruptedException {
        HttpResponse<byte[]> response;
        try {
            response = transport.send(request, handler);
        } catch (IOException failure) {
            // Preserve typed errors from the bounded body subscriber.
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException serviceFailure) throw protectedError(serviceFailure);
            }
            // Malformed responses can appear in underlying exception messages.
            if (token != null) {
                if (failure instanceof HttpConnectTimeoutException) {
                    throw new HttpConnectTimeoutException("Authenticated API connection timed out");
                }
                if (failure instanceof HttpTimeoutException) {
                    throw new HttpTimeoutException("Authenticated API request timed out");
                }
                throw new IOException("Authenticated API request failed");
            }
            throw failure;
        }
        try {
            if (strictLocalRead && response.statusCode() >= 300) {
                if (request.headers().firstValue("X-TripleBit-Query-ID").isPresent()) {
                    throw identifiedQueryError(response);
                }
                if (token != null && "/v1/shortest-path".equals(request.uri().getRawPath())) {
                    throw authenticatedPathError(response);
                }
                throw localReadError(response);
            }
            var body = checkedBody(response, accept);
            if (graphVersion != null &&
                    !response.headers().allValues(GRAPH_RESPONSE_VERSION).equals(List.of(graphVersion))) {
                throw new ServiceException(response.statusCode(), "response_format", "Missing or mismatched graph dataset version");
            }
            return body;
        } catch (ServiceException error) {
            throw protectedError(error);
        }
    }

    @FunctionalInterface
    private interface Decoder<T> {
        T decode(byte[] body) throws ServiceException;
    }

    private <T> T decode(byte[] body, Decoder<T> decoder) throws ServiceException {
        try {
            return decoder.decode(body);
        } catch (ServiceException error) {
            throw protectedError(error);
        }
    }

    private ServiceException protectedError(ServiceException error) {
        if (token == null) return error;
        // Keep the status and public error code, but never retain untrusted exception causes.
        return new ServiceException(error.status(), error.code().replace(token, "[redacted]"),
                error.getMessage().replace(token, "[redacted]"), error.confirmedPrecommitRefusal());
    }

    private static String scopedQuery(ReadDataset dataset) {
        Objects.requireNonNull(dataset, "dataset");
        // Encode each raw IRI once. Keep the SPARQL text unchanged in the POST body.
        var route = new StringJoiner("&", "sparql?", "");
        for (String iri : dataset.defaultGraphUris()) {
            route.add("default-graph-uri=" + URLEncoder.encode(iri, StandardCharsets.UTF_8));
        }
        for (String iri : dataset.namedGraphUris()) {
            route.add("named-graph-uri=" + URLEncoder.encode(iri, StandardCharsets.UTF_8));
        }
        return route.toString();
    }

    private byte[] post(String route, String contentType, String sparql, String accept)
            throws IOException, InterruptedException {
        var request = request(route)
                .header("Content-Type", contentType)
                .POST(HttpRequest.BodyPublishers.ofString(sparql, StandardCharsets.UTF_8));
        if (accept != null) request.header("Accept", accept);
        return send(request.build(), HttpResponse.BodyHandlers.ofByteArray(), accept);
    }

    private static ServiceException identifiedQueryError(HttpResponse<byte[]> response) {
        int status = response.statusCode();
        if (status < 400) return new ServiceException(status, "redirect_refused", "Local query cannot follow redirects");
        var headers = response.headers();
        if (!headers.allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                !"application/json".equalsIgnoreCase(headers.firstValue("Content-Type").orElse("").split(";", 2)[0].trim())) {
            return new ServiceException(status, "http_error", "HTTP " + status);
        }
        return Results.identifiedQueryError(status, response.body());
    }

    private static ServiceException authenticatedPathError(HttpResponse<byte[]> response) {
        int status = response.statusCode();
        if (status < 400) return new ServiceException(status, "redirect_refused", "Local path reads cannot follow redirects");
        var headers = response.headers();
        if (!headers.allValues("X-TripleBit-API-Version").equals(List.of("1")) ||
                headers.allValues("Content-Type").size() != 1 ||
                !"application/json".equalsIgnoreCase(headers.firstValue("Content-Type").orElse("").split(";", 2)[0].trim())) {
            return new ServiceException(status, "response_format", "Invalid shortest path problem response");
        }
        return Results.shortestPathError(status, response.body());
    }

    private static ServiceException localReadError(HttpResponse<byte[]> response) {
        int status = response.statusCode();
        if (status < 400) return new ServiceException(status, "redirect_refused", "Local path reads cannot follow redirects");
        var headers = response.headers();
        if ("1".equals(headers.firstValue("X-TripleBit-API-Version").orElse(""))
                && "application/json".equalsIgnoreCase(
                        headers.firstValue("Content-Type").orElse("").split(";", 2)[0].trim())) {
            var error = Results.httpError(status, response.body());
            if ((status == 409) == "stale_dataset".equals(error.code())) return error;
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    private byte[] checkedBody(HttpResponse<byte[]> response, String accept) throws ServiceException {
        int status = response.statusCode();
        if (token != null && status >= 300 && status < 400) {
            throw new ServiceException(status, "redirect_refused", "Authenticated API requests cannot follow redirects");
        }
        if (status < 200 || status >= 300) throw Results.httpError(status, response.body());
        if (!"1".equals(response.headers().firstValue("X-TripleBit-API-Version").orElse(""))) {
            throw new ServiceException(status, "version_mismatch", "Expected TripleBit HTTP API v1");
        }
        if (status != (accept == null ? 204 : 200)) {
            throw new ServiceException(status, "response_format", "Unexpected HTTP success status " + status);
        }
        if (accept != null) {
            String media = response.headers().firstValue("Content-Type").orElse("").split(";", 2)[0].trim();
            if (!accept.equalsIgnoreCase(media)) {
                throw new ServiceException(status, "response_format", "Expected " + accept + ", received " + media);
            }
        }
        return response.body();
    }
}
