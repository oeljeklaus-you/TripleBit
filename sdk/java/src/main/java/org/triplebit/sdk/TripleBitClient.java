package org.triplebit.sdk;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Objects;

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

    public boolean ask(String sparql) throws IOException, InterruptedException {
        return Results.ask(post("sparql", QUERY, sparql, RESULTS));
    }

    /** Run CONSTRUCT or DESCRIBE and return the UTF-8 N-Triples document. */
    public String graph(String sparql) throws IOException, InterruptedException {
        return new String(post("sparql", QUERY, sparql, TRIPLES), StandardCharsets.UTF_8);
    }

    /** Execute one SPARQL Update request. A transport failure can occur after commit. */
    public void update(String sparql) throws IOException, InterruptedException {
        post("sparql", "application/sparql-update", sparql, null);
    }

    /** Return the estimated plan from a managed dataset. */
    public String explain(String sparql) throws IOException, InterruptedException {
        return new String(post("explain", QUERY, sparql, "text/plain"), StandardCharsets.UTF_8);
    }

    private byte[] post(String route, String contentType, String sparql, String accept)
            throws IOException, InterruptedException {
        var request = HttpRequest.newBuilder(base.resolve(route)).timeout(timeout)
                .header("Content-Type", contentType)
                .POST(HttpRequest.BodyPublishers.ofString(sparql, StandardCharsets.UTF_8));
        if (accept != null) request.header("Accept", accept);
        var response = http.send(request.build(), HttpResponse.BodyHandlers.ofByteArray());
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
