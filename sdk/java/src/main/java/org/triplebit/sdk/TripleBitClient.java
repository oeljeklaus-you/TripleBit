package org.triplebit.sdk;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Objects;
import java.util.StringJoiner;

/** Thread-safe synchronous client for TripleBit HTTP API v1. Pass the service base URI. */
public final class TripleBitClient {
    private static final String QUERY = "application/sparql-query";
    private static final String RESULTS = "application/sparql-results+json";
    private static final String TRIPLES = "application/n-triples";
    private final URI base;
    private final Duration timeout;
    private final HttpClient http;

    public TripleBitClient(URI service) {
        this(service, Duration.ofSeconds(35));
    }

    public TripleBitClient(URI service, Duration timeout) {
        if (!("http".equalsIgnoreCase(service.getScheme()) || "https".equalsIgnoreCase(service.getScheme()))
                || service.getHost() == null || service.getRawUserInfo() != null
                || service.getRawQuery() != null || service.getRawFragment() != null) {
            throw new IllegalArgumentException("Expected an HTTP(S) service base URI");
        }
        this.base = URI.create(service.toASCIIString().replaceAll("/+$", "") + "/v1/");
        this.timeout = Objects.requireNonNull(timeout);
        this.http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(timeout).build();
    }

    public SelectResult select(String sparql) throws IOException, InterruptedException {
        return Results.select(post("sparql", QUERY, sparql, RESULTS));
    }

    /** Run SELECT against an explicit managed read dataset. */
    public SelectResult select(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return Results.select(post(scopedQuery(dataset), QUERY, sparql, RESULTS));
    }

    public boolean ask(String sparql) throws IOException, InterruptedException {
        return Results.ask(post("sparql", QUERY, sparql, RESULTS));
    }

    /** Run ASK against an explicit managed read dataset. */
    public boolean ask(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return Results.ask(post(scopedQuery(dataset), QUERY, sparql, RESULTS));
    }

    /** Run CONSTRUCT or DESCRIBE and return the UTF-8 N-Triples document. */
    public String graph(String sparql) throws IOException, InterruptedException {
        return new String(post("sparql", QUERY, sparql, TRIPLES), StandardCharsets.UTF_8);
    }

    /** Return CONSTRUCT or DESCRIBE as UTF-8 N-Triples from an explicit managed read dataset. */
    public String graph(String sparql, ReadDataset dataset) throws IOException, InterruptedException {
        return new String(post(scopedQuery(dataset), QUERY, sparql, TRIPLES), StandardCharsets.UTF_8);
    }

    /** Execute one SPARQL Update request. A transport failure can occur after commit. */
    public void update(String sparql) throws IOException, InterruptedException {
        post("sparql", "application/sparql-update", sparql, null);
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
        return Results.graphCatalog(boundedGet(route, "Graph catalog response"), limit, cursor);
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
        params.add("node=" + URLEncoder.encode(root, StandardCharsets.UTF_8))
                .add("direction=" + options.direction().wire())
                .add("max_hops=" + options.maxHops()).add("max_edges=" + options.maxEdges());
        if (options.graph() != null) params.add("graph=" + URLEncoder.encode(options.graph(), StandardCharsets.UTF_8));
        if (options.allGraphs()) params.add("scope=all");
        if (options.version() != null) params.add("version=" + options.version());
        for (String predicate : options.predicates()) {
            params.add("predicate=" + URLEncoder.encode(predicate, StandardCharsets.UTF_8));
        }
        if (params.length() > 8192) throw new IllegalArgumentException("Neighborhood parameters exceed 8192 bytes");
        return Results.neighborhood(boundedGet("neighborhood?" + params, "Neighborhood response"), root, options);
    }

    private byte[] boundedGet(String route, String description) throws IOException, InterruptedException {
        var request = HttpRequest.newBuilder(base.resolve(route)).timeout(timeout)
                .header("Accept", "application/json").GET().build();
        HttpResponse<byte[]> response;
        try {
            response = http.send(request, info -> new CatalogBody(info.statusCode(), description));
        } catch (IOException failure) {
            // HttpClient can wrap an exception raised by the body subscriber.
            for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
                if (cause instanceof ServiceException serviceFailure) throw serviceFailure;
            }
            throw failure;
        }
        return checkedBody(response, "application/json");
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
        var request = HttpRequest.newBuilder(base.resolve(route)).timeout(timeout)
                .header("Content-Type", contentType)
                .POST(HttpRequest.BodyPublishers.ofString(sparql, StandardCharsets.UTF_8));
        if (accept != null) request.header("Accept", accept);
        return checkedBody(http.send(request.build(), HttpResponse.BodyHandlers.ofByteArray()), accept);
    }

    private static byte[] checkedBody(HttpResponse<byte[]> response, String accept) throws ServiceException {
        int status = response.statusCode();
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
