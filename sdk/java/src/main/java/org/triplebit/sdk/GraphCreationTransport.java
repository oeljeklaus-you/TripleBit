package org.triplebit.sdk;

import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import javax.net.ssl.SSLContext;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.math.BigInteger;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URLEncoder;
import java.net.StandardProtocolFamily;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.channels.SelectionKey;
import java.nio.channels.Selector;
import java.nio.channels.SocketChannel;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Single socket, single explicit mutation or control request. Deliberately not HttpClient,
 * whose retry behavior can be changed by JVM-wide properties. */
final class GraphCreationTransport {
    private static final int MAX_DOCUMENT = 1024 * 1024;
    private static final int MAX_HEADERS = 16 * 1024;
    private static final int MAX_ERROR = 8192;
    private static final Set<String> MEDIA = Set.of("application/n-triples", "text/turtle",
            "application/rdf+xml", "application/ld+json");
    private static final Pattern IRI = Pattern.compile("urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}");
    private static final Pattern STATUS = Pattern.compile("HTTP/1[.][01] ([1-5][0-9]{2})(?: [ -~]*)?");
    private static final Pattern FIELD = Pattern.compile("[!#$%&'*+.^_`|~0-9A-Za-z-]+");
    private static final ObjectMapper JSON = new ObjectMapper()
            .enable(JsonParser.Feature.STRICT_DUPLICATE_DETECTION)
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);
    private static final Set<String> REJECTIONS = Set.of(
            "400:invalid_rdf", "400:encoding", "400:truncated", "400:invalid_sparql",
            "400:graph_target", "400:graph_version", "401:unauthenticated", "403:forbidden",
            "403:read_only", "403:host", "403:origin", "404:not_found", "411:length_required",
            "413:request_too_large", "415:content_type", "415:rdf_dependency",
            "503:busy", "503:audit_unavailable", "504:write_admission_timeout");

    private static final int MAX_APPEND = 64 * 1024;
    private static final Set<String> APPEND_REJECTIONS = Set.of(
            "400:invalid_ground_batch", "400:encoding", "400:truncated",
            "401:unauthenticated", "403:forbidden", "403:host", "403:origin",
            "404:not_found", "411:length_required", "413:request_too_large",
            "415:content_type", "503:busy", "503:audit_unavailable", "504:timeout");

    private static final Set<String> RECORDED_APPEND_PRE_DISPATCH = Set.of(
            "400:write_request_id", "400:write_catalog_version", "401:unauthenticated",
            "403:forbidden", "403:host", "403:origin", "404:not_found", "503:audit_unavailable");
    private static final Set<String> RECORDED_APPEND_REFUSALS = Set.of(
            "400:invalid_ground_batch", "400:encoding", "400:truncated",
            "400:write_request_id", "400:write_catalog_version", "404:graph_unavailable",
            "409:write_request_conflict", "409:stale_write_catalog", "411:length_required",
            "413:request_too_large", "415:content_type", "503:busy", "503:storage_probe_unavailable",
            "504:timeout", "504:write_admission_timeout", "507:storage_reserve", "507:receipt_capacity");

    private static final Set<String> RECORDED_UPDATE_REJECTIONS = Set.of(
            "400:invalid_sparql", "400:encoding", "400:truncated", "400:write_receipts_disabled",
            "400:write_request_id", "400:fenced_write_target", "400:write_catalog_version",
            "400:unsupported_dataset", "401:unauthenticated", "403:forbidden", "403:read_only",
            "403:host", "403:origin", "404:not_found", "411:length_required", "413:request_too_large",
            "415:content_type", "422:memory_budget", "503:busy", "504:write_admission_timeout",
            "507:write_receipt_capacity", "409:write_request_mismatch");

    private static final Set<String> GUARDED_REJECTIONS = Set.of(
            "400:write_request_id","400:write_catalog_version","400:guarded_write_target",
            "400:guarded_write_parameters","400:shacl_parameters","400:encoding",
            "400:invalid_sparql","400:truncated","401:unauthenticated","403:forbidden",
            "403:host","403:origin","403:read_only","404:not_found","411:length_required",
            "413:request_too_large","415:content_type","503:busy","503:audit_unavailable",
            "504:timeout","504:write_admission_timeout");
    private record Guard(String id, String version, String dataGraph, String shapesGraph) {}
    private enum Mode {
        CREATE("/v1/data"), APPEND("/v1/append-graph"), GUARDED("/v1/guarded-recorded-sparql"),
        RECORDED_APPEND("/v1/recorded-append-graph"), RECORDED_UPDATE("/v1/sparql"),
        FENCED_UPDATE("/v1/recorded-sparql"), STAGED("/v1/transactions"), CANCEL("/v1/queries"), RANK("/v1/personalized-rank"), BOUND_QUERY("/v1/query-graph"), BULK_EXPORT("/v1/export-query");
        final String path;
        Mode(String path) { this.path = path; }
        boolean recordedUpdate() { return this == RECORDED_UPDATE || this == FENCED_UPDATE; }
        IOException unknown(int status, String cause, Guard guard) {
            return switch (this) {
                case CREATE -> new GraphCreationOutcomeUnknownException(status, cause);
                case APPEND -> new GraphAppendOutcomeUnknownException(status, cause);
                case RECORDED_APPEND -> new RecordedGraphAppendOutcomeUnknownException(
                        guard.id(), guard.version(), status, cause);
                case GUARDED -> new WriteOutcomeUnknownException(guard.id(),
                        new ServiceException(status, cause, "Guarded recorded write outcome unknown"));
                case STAGED -> new ServiceException(status, cause, "Unverified staged transport");
                case CANCEL -> new ServiceException(status, cause, "Unverified query cancellation transport");
                case RANK -> new ServiceException(status, cause, "Invalid or unavailable personalized rank response");
                case BULK_EXPORT -> new ServiceException(status, cause, "Invalid or unavailable bulk TSV response");
                case BOUND_QUERY -> new ServiceException(status, cause, "Invalid or unavailable bound graph query response");
                case RECORDED_UPDATE, FENCED_UPDATE -> new WriteOutcomeUnknownException(guard.id(),
                        new ServiceException(status, cause, "Recorded write outcome unknown"));
            };
        }
    }
    private record Reply(String location, BigInteger inserted, GuardedWriteResult guarded, WriteReceipt recorded) {}

    private GraphCreationTransport() {}

    private static void checkMedia(String media) {
        if (media == null || !MEDIA.contains(media))
            throw new IllegalArgumentException("Unsupported graph creation content type");
    }

    static byte[] body(String rdf, String media) {
        checkMedia(media);
        if (rdf == null) throw new IllegalArgumentException("Expected an RDF document");
        if (rdf.length() > MAX_DOCUMENT) throw new IllegalArgumentException("Graph creation document exceeds 1 MiB");
        try {
            var encoded = StandardCharsets.UTF_8.newEncoder()
                    .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                    .encode(CharBuffer.wrap(rdf));
            if (encoded.remaining() > MAX_DOCUMENT) throw new IllegalArgumentException("Graph creation document exceeds 1 MiB");
            byte[] copy = new byte[encoded.remaining()];
            encoded.get(copy);
            return copy;
        } catch (CharacterCodingException invalid) {
            throw new IllegalArgumentException("Expected valid UTF-8 RDF");
        }
    }

    static byte[] body(byte[] rdf, String media) {
        checkMedia(media);
        if (rdf == null) throw new IllegalArgumentException("Expected an RDF document");
        if (rdf.length > MAX_DOCUMENT) throw new IllegalArgumentException("Graph creation document exceeds 1 MiB");
        byte[] copy = rdf.clone();
        try {
            utf8(copy);
        } catch (CharacterCodingException invalid) {
            throw new IllegalArgumentException("Expected valid UTF-8 RDF");
        }
        return copy;
    }

    static byte[] appendBody(String rdf) {
        if (rdf == null || rdf.length() > MAX_APPEND)
            throw new IllegalArgumentException("Expected a graph append document of at most 64 KiB");
        byte[] bytes = body(rdf, "application/n-triples");
        if (bytes.length > MAX_APPEND)
            throw new IllegalArgumentException("Graph append document exceeds 64 KiB");
        return bytes;
    }

    static byte[] appendBody(byte[] rdf) {
        if (rdf == null || rdf.length > MAX_APPEND)
            throw new IllegalArgumentException("Expected a graph append document of at most 64 KiB");
        return body(rdf, "application/n-triples");
    }

    private static String utf8(byte[] bytes) throws CharacterCodingException {
        return StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(bytes)).toString();
    }

    static String create(int port, Duration timeout, String token, String media, byte[] body, SSLContext tls)
            throws IOException, InterruptedException {
        return exchange(port, timeout, token, media, body, Mode.CREATE, null, tls).location();
    }

    static BigInteger append(int port, Duration timeout, String token, byte[] body, SSLContext tls)
            throws IOException, InterruptedException {
        return exchange(port, timeout, token, "application/n-triples", body, Mode.APPEND, null, tls).inserted();
    }

    static WriteReceipt recordedAppend(int port, Duration timeout, String token, byte[] body,
                                       String requestId, String version, SSLContext tls)
            throws IOException, InterruptedException {
        if (body.length == 0) throw new IllegalArgumentException("Recorded append requires 1..65536 UTF-8 bytes");
        return exchange(port, timeout, token, "application/n-triples", body, Mode.RECORDED_APPEND,
                new Guard(requestId, version, null, null), tls).recorded();
    }

    static void recordedUpdate(int port, Duration timeout, String token, byte[] body, String id,
                               String version, SSLContext tls) throws IOException, InterruptedException {
        exchange(port, timeout, token, "application/sparql-update", body,
                version == null ? Mode.RECORDED_UPDATE : Mode.FENCED_UPDATE,
                new Guard(id, version, null, null), tls);
    }

    static GuardedWriteResult guarded(int port, Duration timeout, String token, byte[] body, String id,
                                     String version, String dataGraph, String shapesGraph, SSLContext tls)
            throws IOException, InterruptedException {
        return exchange(port, timeout, token, "application/sparql-update; charset=utf-8", body, Mode.GUARDED,
                new Guard(id, version, dataGraph, shapesGraph), tls).guarded();
    }

    private static Reply exchange(int port, Duration timeout, String token, String media, byte[] body, Mode mode, Guard guard, SSLContext tls)
            throws IOException, InterruptedException {
        if (Thread.currentThread().isInterrupted()) throw new InterruptedException("Graph write not started");
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Graph creation timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive graph creation timeout");
        Exchange exchange = null;
        // A new direct numeric-loopback socket per call. No proxy, automatic
        // redirect, reconnect, authentication negotiation, or JVM retry.
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, mode, guard);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) {
                while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            }
            if (tls != null) exchange.enableTls(tls, port);
            String path = mode.path;
            String guardedHeaders = "";
            if (guard != null) {
                if (mode == Mode.GUARDED) {
                    path += "?data=" + URLEncoder.encode(guard.dataGraph(), StandardCharsets.UTF_8)
                            + "&shapes=" + URLEncoder.encode(guard.shapesGraph(), StandardCharsets.UTF_8);
                }
                guardedHeaders = "X-TripleBit-Write-ID: " + guard.id() + "\r\n";
                if (guard.version() != null) {
                    guardedHeaders += "X-TripleBit-Write-Expect-Version: " + guard.version() + "\r\n";
                }
                guardedHeaders += "Accept: application/json\r\n";
            }
            String headers = "POST " + path + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nContent-Type: " + media + "\r\nContent-Length: " + body.length
                    + "\r\nConnection: close\r\n" + guardedHeaders
                    + (token == null ? "" : "Authorization: Bearer " + token + "\r\n") + "\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            exchange.send(ByteBuffer.wrap(body));
            return exchange.response();
        } catch (ServiceException | WriteOutcomeUnknownException known) {
            throw known;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            // Ordinary recorded writes have always exposed InterruptedException.
            // Its caller must still inspect the original ID before replay.
            if (mode.recordedUpdate()) throw interrupted;
            throw mode.unknown(exchange == null ? 0 : exchange.status, "interrupted", guard);
        } catch (IOException failed) {
            if (mode.recordedUpdate() && Thread.currentThread().isInterrupted())
                throw new InterruptedException("Recorded write interrupted; inspect the original ID");
            throw mode.unknown(exchange == null ? 0 : exchange.status,
                    exchange != null && exchange.expired() ? "timeout" : "transport_error", guard);
        }
    }

    // A separate fixed-route staged mode shares the same deadline-bound socket
    // and verified TLS wire, without changing any existing write parser.
    record ControlReply(int status, com.fasterxml.jackson.databind.JsonNode body, boolean retryAfterOne) {}

    static ControlReply staged(int port, Duration timeout, String bearer, String session,
                              StagedUpdatePlan plan, StagedTransactionException.Phase phase,
                              Integer sequence, SSLContext tls) throws IOException {
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Staged timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive staged timeout");
        Exchange exchange = null;
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, Mode.STAGED, null);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) {
                while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            }
            if (tls != null) exchange.enableTls(tls, port);
            String path = Mode.STAGED.path, method = "POST", media = "application/json";
            String extra = "";
            byte[] body = null;
            if (phase != StagedTransactionException.Phase.BEGIN) {
                path += "/" + plan.requestId();
                extra = "X-TripleBit-Transaction-Token: " + session + "\r\n";
            }
            switch (phase) {
                case BEGIN -> body = ("{\"request_id\":\"" + plan.requestId() + "\",\"expected_version\":\""
                        + plan.expectedVersion() + "\"}").getBytes(StandardCharsets.US_ASCII);
                case APPEND -> {
                    path += "/operations";
                    media = "application/sparql-update";
                    body = plan.fragment(sequence);
                    extra += "X-TripleBit-Transaction-Sequence: " + sequence + "\r\n";
                }
                case COMMIT -> {
                    path += "/commit";
                    body = ("{\"operations\":" + plan.fragmentCount() + ",\"script_sha256\":\""
                            + plan.scriptSha256() + "\"}").getBytes(StandardCharsets.US_ASCII);
                }
                case STATUS -> method = "GET";
                case ROLLBACK -> method = "DELETE";
            }
            String headers = method + " " + path + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nAccept: application/json\r\nConnection: close\r\nAuthorization: Bearer " + bearer + "\r\n"
                    + extra + (body == null ? "" : "Content-Type: " + media + "\r\nContent-Length: " + body.length + "\r\n") + "\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            if (body != null) exchange.send(ByteBuffer.wrap(body));
            return exchange.fixedControlResponse(switch (phase) {
                case BEGIN -> Set.of(200, 201);
                case APPEND, STATUS -> Set.of(200);
                case COMMIT, ROLLBACK -> Set.of(204);
            });
        } catch (ServiceException invalid) {
            throw invalid;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new ServiceException(exchange == null ? 0 : exchange.status, "interrupted", "Unverified staged transport");
        } catch (IOException failure) {
            throw new ServiceException(exchange == null ? 0 : exchange.status,
                    Thread.currentThread().isInterrupted() ? "interrupted"
                            : exchange != null && exchange.expired() ? "timeout" : "transport_error", "Unverified staged transport");
        }
    }

    private static final Set<String> RANK_REFUSALS = Set.of(
            "400:rank_parameters", "400:query_id", "401:unauthenticated",
            "403:forbidden", "403:host", "403:origin", "404:not_found", "404:graph_not_found",
            "409:stale_dataset", "409:query_cancelled", "409:duplicate_query", "413:result_too_large",
            "422:memory_budget", "500:engine_error", "503:busy", "503:audit_unavailable", "504:timeout");
    private static final Set<Integer> RANK_STATUSES = Set.of(200, 400, 401, 403, 404, 409, 413, 422, 500, 503, 504);

    /** One direct local HTTP or explicitly verified HTTPS GET; no retry, redirect, proxy or downgrade. */
    static PersonalizedRankResult rank(int port, Duration timeout, String bearer, String seed,
                                       PersonalizedRankOptions options, SSLContext tls) throws IOException, InterruptedException {
        // Construct and bound the encoded query before opening a socket.
        String query = options.query(seed);
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Rank timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive rank timeout");
        Exchange exchange = null;
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, Mode.RANK, null);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) {
                while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            }
            if (tls != null) exchange.enableTls(tls, port);
            String headers = "GET " + Mode.RANK.path + "?" + query + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nAccept: application/json\r\nCache-Control: no-cache\r\nConnection: close\r\nAuthorization: Bearer "
                    + bearer + "\r\n" + (options.queryId() == null ? "" :
                    "X-TripleBit-Query-ID: " + options.queryId() + "\r\n") + "\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            return PersonalizedRankJson.decode(exchange.rankResponse(), seed, options);
        } catch (ServiceException invalid) {
            throw invalid;
        } catch (IOException failure) {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedException("Rank interrupted");
            throw new ServiceException(exchange == null ? 0 : exchange.status,
                    exchange != null && exchange.expired() ? "timeout" : "transport_error",
                    "Personalized rank transport failed");
        }
    }

    private static final String BOUND_ASK_MEDIA = "application/sparql-results+json";
    private static final String BOUND_SELECT_MEDIA = "text/tab-separated-values";
    private static final Set<String> BOUND_QUERY_REFUSALS = Set.of(
            "400:scoped_query", "400:encoding", "400:truncated", "401:unauthenticated",
            "403:forbidden", "403:host", "403:origin", "404:not_found", "411:length_required",
            "413:request_too_large", "413:result_too_large", "415:content_type",
            "503:busy", "503:audit_unavailable", "503:graph_unavailable", "504:timeout");

    /** A fixed credential-selected graph query, one direct HTTP or verified TLS POST. */
    static String boundQuery(int port, Duration timeout, String bearer, String sparql, boolean ask, SSLContext tls)
            throws IOException, InterruptedException {
        if (port < 1 || port > 65535 || bearer == null || !bearer.matches("[A-Za-z0-9_-]{43}"))
            throw new IllegalArgumentException("Bound graph query requires authenticated numeric loopback");
        if (sparql == null || sparql.isEmpty() || sparql.length() > MAX_APPEND)
            throw new IllegalArgumentException("Expected a 1..65536-byte UTF-8 graph query");
        byte[] body;
        try {
            var encoded = StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(sparql));
            if (encoded.remaining() > MAX_APPEND) throw new IllegalArgumentException("Graph query exceeds 64 KiB");
            body = new byte[encoded.remaining()];
            encoded.get(body);
        } catch (CharacterCodingException invalid) {
            throw new IllegalArgumentException("Expected valid UTF-8 graph query");
        }
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Graph query timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive graph query timeout");
        Exchange exchange = null;
        String media = ask ? BOUND_ASK_MEDIA : BOUND_SELECT_MEDIA;
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, Mode.BOUND_QUERY, null);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) {
                while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            }
            if (tls != null) exchange.enableTls(tls, port);
            String headers = "POST " + Mode.BOUND_QUERY.path + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nAccept: " + media + "\r\nContent-Type: application/sparql-query\r\nContent-Length: " + body.length
                    + "\r\nCache-Control: no-cache\r\nConnection: close\r\nAuthorization: Bearer " + bearer + "\r\n\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            exchange.send(ByteBuffer.wrap(body));
            return exchange.boundQueryResponse(media, ask);
        } catch (ServiceException invalid) {
            throw invalid;
        } catch (IOException failure) {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedException("Bound graph query interrupted");
            throw new ServiceException(exchange == null ? 0 : exchange.status,
                    exchange != null && exchange.expired() ? "timeout" : "transport_error",
                    "Bound graph query transport failed");
        }
    }

    private static byte[] strictUtf8(String value, int limit) {
        if (value == null || value.isEmpty() || value.length() > limit)
            throw new IllegalArgumentException("Invalid bulk export input");
        try {
            var bytes = StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(value));
            if (bytes.remaining() > limit) throw new IllegalArgumentException("Bulk export input exceeds byte limit");
            byte[] copy = new byte[bytes.remaining()]; bytes.get(copy);
            return copy;
        } catch (CharacterCodingException invalid) { throw new IllegalArgumentException("Invalid bulk export UTF-8 input"); }
    }

    static VerifiedBulkExport bulkExport(int port, Duration timeout, String bearer, String graph,
            String sparql, String version, String id, SSLContext tls) throws IOException, InterruptedException {
        byte[] body = strictUtf8(sparql, MAX_APPEND);
        String path = Mode.BULK_EXPORT.path + "?default";
        if (graph != null) {
            strictUtf8(graph, 2048);
            if (!graph.matches("[A-Za-z][A-Za-z0-9+.-]*:.+")
                    || Pattern.compile("%(?![0-9A-Fa-f]{2})").matcher(graph).find()
                    || graph.codePoints().anyMatch(c -> c <= 32 || c >= 127 && c <= 159
                        || Character.isWhitespace(c) || Character.isSpaceChar(c) || "<>\"{}|^`\\".indexOf(c) >= 0))
                throw new IllegalArgumentException("Invalid named graph IRI");
            String selector = "graph=" + URLEncoder.encode(graph, StandardCharsets.UTF_8);
            if (selector.length() > 6144) throw new IllegalArgumentException("Named graph selector exceeds wire limit");
            path = Mode.BULK_EXPORT.path + "?" + selector;
        }
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Bulk export timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive bulk export timeout");
        if (Thread.currentThread().isInterrupted()) throw new InterruptedException("Bulk export interrupted");
        Exchange exchange = null;
        VerifiedBulkExport result = null;
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, Mode.BULK_EXPORT, null);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            if (tls != null) exchange.enableTls(tls, port);
            String headers = "POST " + path + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nAccept: " + BOUND_SELECT_MEDIA + "\r\nContent-Type: application/sparql-query\r\nContent-Length: " + body.length
                    + "\r\nX-TripleBit-Expect-Version: " + version
                    + (id == null ? "" : "\r\nX-TripleBit-Query-ID: " + id)
                    + "\r\nCache-Control: no-cache\r\nConnection: close\r\nAuthorization: Bearer " + bearer + "\r\n\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            exchange.send(ByteBuffer.wrap(body));
            result = exchange.bulkResponse(version);
        } catch (IOException | RuntimeException | InterruptedException failure) {
            if (result != null) try { result.close(); } catch (IOException cleanup) { failure.addSuppressed(cleanup); }
            if (failure instanceof InterruptedException || Thread.currentThread().isInterrupted()) {
                var interrupted = new InterruptedException("Bulk export interrupted");
                if (failure.getSuppressed().length > 0) interrupted.addSuppressed(new IOException("Bulk result cleanup failed"));
                throw interrupted;
            }
            var sanitized = failure instanceof ServiceException service
                    ? new ServiceException(service.status(), service.code(), service.getMessage())
                    : new ServiceException(exchange == null ? 0 : exchange.status,
                          exchange != null && exchange.expired() ? "timeout" : "transport_error", "Bulk export failed");
            if (failure.getSuppressed().length > 0) sanitized.addSuppressed(new IOException("Bulk result cleanup failed"));
            throw sanitized;
        }
        try { exchange.remaining(); }
        catch (IOException | InterruptedException lateStop) {
            try { result.close(); } catch (IOException cleanup) { lateStop.addSuppressed(cleanup); }
            throw lateStop;
        }
        return result;
    }

    private static final Set<String> CANCEL_REFUSALS = Set.of(
            "401:unauthenticated", "403:forbidden", "403:host", "403:origin",
            "404:not_found", "404:unknown_query", "503:busy", "503:audit_unavailable");

    static void cancelQuery(int port, Duration timeout, String bearer, String id, SSLContext tls)
            throws IOException {
        if (tls == null || bearer == null || !bearer.matches("[A-Za-z0-9_-]{43}")
                || id == null || !id.matches("[A-Za-z0-9_-]{1,64}") || port < 1 || port > 65535)
            throw new IllegalArgumentException("Expected authenticated local TLS query cancellation");
        long nanos;
        try { nanos = timeout.toNanos(); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Query cancellation timeout out of range"); }
        if (nanos <= 0) throw new IllegalArgumentException("Expected a positive query cancellation timeout");
        Exchange exchange = null;
        ControlReply reply;
        try (var selector = Selector.open(); var channel = SocketChannel.open(StandardProtocolFamily.INET)) {
            channel.configureBlocking(false);
            exchange = new Exchange(channel, selector, nanos, Mode.CANCEL, null);
            var address = new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
            if (!channel.connect(address)) {
                while (!channel.finishConnect()) exchange.await(SelectionKey.OP_CONNECT);
            }
            exchange.enableTls(tls, port);
            String headers = "DELETE " + Mode.CANCEL.path + "/" + id + " HTTP/1.1\r\nHost: 127.0.0.1:" + port
                    + "\r\nAccept: application/json\r\nCache-Control: no-cache\r\nConnection: close\r\nAuthorization: Bearer "
                    + bearer + "\r\n\r\n";
            exchange.send(ByteBuffer.wrap(headers.getBytes(StandardCharsets.US_ASCII)));
            reply = exchange.fixedControlResponse(Set.of(204));
        } catch (ServiceException invalid) {
            throw new QueryCancellationOutcomeUnknownException(id, invalid.status(), invalid.code());
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new QueryCancellationOutcomeUnknownException(id, exchange == null ? 0 : exchange.status, "interrupted");
        } catch (IOException failure) {
            throw new QueryCancellationOutcomeUnknownException(id, exchange == null ? 0 : exchange.status,
                    Thread.currentThread().isInterrupted() ? "interrupted"
                            : exchange != null && exchange.expired() ? "timeout" : "transport_error");
        }
        if (reply.status() == 204) return;
        var body = reply.body();
        if (body == null || body.size() != 2 || !body.path("code").isTextual() || !body.path("message").isTextual())
            throw new QueryCancellationOutcomeUnknownException(id, reply.status(), "response_format");
        String code = body.get("code").textValue(), key = reply.status() + ":" + code;
        if (CANCEL_REFUSALS.contains(key) && (!key.equals("503:busy") || reply.retryAfterOne()))
            throw new ServiceException(reply.status(), code, "Query cancellation attempt refused");
        throw new QueryCancellationOutcomeUnknownException(id, reply.status(), "unconfirmed_rejection");
    }

    private static final class Exchange implements LocalTlsWire.Raw {
        private final SocketChannel channel;
        private final Selector selector;
        private final SelectionKey key;
        private final long budget;
        private final Mode mode;
        private final Guard guard;
        private final long start = System.nanoTime();
        private final ByteBuffer input = ByteBuffer.allocate(4096);
        private int headerBytes = 0;
        private int status = 0;
        private LocalTlsWire tls;

        Exchange(SocketChannel channel, Selector selector, long budget, Mode mode, Guard guard) throws IOException {
            this.channel = channel;
            this.selector = selector;
            this.budget = budget;
            this.mode = mode;
            this.guard = guard;
            key = channel.register(selector, 0);
            input.limit(0);
        }

        boolean expired() { return System.nanoTime() - start >= budget; }

        private long remaining() throws IOException, InterruptedException {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedException();
            long left = budget - (System.nanoTime() - start);
            if (left <= 0) throw unknown("timeout");
            return left;
        }

        void await(int op) throws IOException, InterruptedException {
            key.interestOps(op);
            try {
                while (true) {
                    long left = remaining();
                    // Round up without overflow; select(0) would wait forever.
                    long millis = Math.max(1, left / 1_000_000 + (left % 1_000_000 == 0 ? 0 : 1));
                    selector.select(millis);
                    boolean ready = key.isValid() && selector.selectedKeys().contains(key)
                            && (key.readyOps() & op) != 0;
                    selector.selectedKeys().clear();
                    remaining();
                    if (ready) return;
                }
            } finally {
                if (key.isValid()) key.interestOps(0);
            }
        }

        void enableTls(SSLContext context, int port) throws IOException, InterruptedException {
            try { tls = new LocalTlsWire(context, port, this); }
            catch (RuntimeException failure) { throw new IOException("TLS initialization failed"); }
        }

        @Override public void checkDeadline() throws IOException, InterruptedException { remaining(); }

        void send(ByteBuffer bytes) throws IOException, InterruptedException {
            if (tls == null) sendRaw(bytes); else tls.send(bytes);
        }

        @Override public void sendRaw(ByteBuffer bytes) throws IOException, InterruptedException {
            while (bytes.hasRemaining()) {
                remaining();
                if (channel.write(bytes) == 0) await(SelectionKey.OP_WRITE);
            }
        }

        @Override public int receiveRaw(ByteBuffer bytes) throws IOException, InterruptedException {
            while (true) {
                remaining();
                int count = channel.read(bytes);
                if (count != 0) return count;
                await(SelectionKey.OP_READ);
            }
        }

        private boolean hasBufferedPlaintext() {
            return input.hasRemaining() || tls != null && tls.hasBufferedPlaintext();
        }

        private int nextByte() throws IOException, InterruptedException {
            remaining();
            while (!input.hasRemaining()) {
                input.clear();
                int n = tls == null ? channel.read(input) : tls.receive(input);
                input.flip();
                if (n < 0) throw unknown("response_format");
                if (n == 0) await(SelectionKey.OP_READ);
            }
            return input.get() & 255;
        }

        private int headerByte() throws IOException, InterruptedException {
            if (++headerBytes > MAX_HEADERS) throw unknown("response_format");
            return nextByte();
        }

        private String line() throws IOException, InterruptedException {
            var line = new ByteArrayOutputStream();
            while (true) {
                int b = headerByte();
                if (b == '\r') {
                    if (headerByte() != '\n') throw unknown("response_format");
                    return line.toString(StandardCharsets.ISO_8859_1);
                }
                // No bare LF, control characters or ambiguous line folding.
                if (b < 32 && b != '\t' || b == 127) throw unknown("response_format");
                line.write(b);
            }
        }

        private String only(Map<String, List<String>> headers, String name) {
            var entries = headers.get(name);
            return entries != null && entries.size() == 1 ? entries.get(0) : null;
        }

        private int bulkChunk(byte[] bytes, int maximum) throws IOException, InterruptedException {
            remaining();
            while (!input.hasRemaining()) {
                input.clear();
                int n = tls == null ? channel.read(input) : tls.receive(input);
                input.flip();
                if (n < 0) throw unknown("response_format");
                if (n == 0) await(SelectionKey.OP_READ);
            }
            int count = Math.min(input.remaining(), maximum);
            input.get(bytes, 0, count);
            return count;
        }

        private VerifiedBulkExport bulkResponse(String version) throws IOException, InterruptedException {
            var statusLine = STATUS.matcher(line());
            if (!statusLine.matches()) throw unknown("response_format");
            status = Integer.parseInt(statusLine.group(1));
            Map<String, List<String>> headers = new HashMap<>();
            while (true) {
                String line = line();
                if (line.isEmpty()) break;
                int colon = line.indexOf(':');
                if (colon <= 0 || !FIELD.matcher(line.substring(0, colon)).matches()) throw unknown("response_format");
                headers.computeIfAbsent(line.substring(0, colon).toLowerCase(Locale.ROOT), ignored -> new ArrayList<>())
                    .add(line.substring(colon + 1).replaceAll("^[ \t]+|[ \t]+$", ""));
            }
            if (!"1".equals(only(headers, "x-triplebit-api-version"))) throw unknown("version_mismatch");
            if (status >= 300 && status < 400) throw unknown("redirect_refused");
            if (headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding")
                    || headers.containsKey("location") || headers.containsKey("content-range")) throw unknown("response_format");
            String length = only(headers, "content-length");
            if (length == null || !length.matches("[1-9][0-9]{0,9}")) throw unknown("response_format");
            long declared = Long.parseLong(length);
            if (status != 200) {
                if (status < 400 || declared > MAX_ERROR || !"application/json".equals(only(headers, "content-type"))
                        || headers.containsKey("x-triplebit-dataset-version") || headers.containsKey("x-triplebit-result-sha256"))
                    throw unknown("http_status");
                byte[] error = new byte[(int)declared];
                for (int i = 0; i < error.length; i++) error[i] = (byte)nextByte();
                if (hasBufferedPlaintext()) throw unknown("response_format");
                com.fasterxml.jackson.databind.JsonNode json;
                try { json = JSON.readTree(utf8(error)); }
                catch (IOException | RuntimeException invalid) { throw unknown("response_format"); }
                if (json == null || !json.isObject() || json.size() != 2
                        || !json.path("code").isTextual() || !json.path("message").isTextual()) throw unknown("response_format");
                String code = json.path("code").textValue();
                boolean busy = status == 503 && "busy".equals(code) && "1".equals(only(headers, "retry-after"));
                if (!"no-store".equals(only(headers, "cache-control")) && !(busy && !headers.containsKey("cache-control")))
                    throw unknown("response_format");
                if (Set.of("400:invalid_sparql","400:encoding","400:truncated","400:graph_target","400:export_parameters",
                        "400:dataset_version","400:query_id","401:unauthenticated","403:forbidden","403:host","403:origin",
                        "404:not_found","404:graph_not_found","406:accept","409:stale_dataset","409:duplicate_query","409:query_cancelled",
                        "411:length_required","413:request_too_large","413:result_too_large","415:content_type",
                        "422:memory_budget","500:engine_error","503:busy","503:audit_unavailable","504:timeout","507:export_storage")
                        .contains(status + ":" + code) && (!"busy".equals(code) || busy))
                    throw new ServiceException(status, code, "Bulk export refused: " + code);
                throw unknown("http_status");
            }
            String digest = only(headers, "x-triplebit-result-sha256");
            if (!version.equals(only(headers, "x-triplebit-dataset-version"))) throw unknown("version_mismatch");
            if (!"no-store".equals(only(headers, "cache-control"))
                    || !(BOUND_SELECT_MEDIA + "; charset=utf-8").equals(only(headers, "content-type"))
                    || digest == null || !digest.matches("[0-9a-f]{64}")) throw unknown("response_format");
            if (declared > 64L * 1024 * 1024) throw unknown("response_too_large");
            java.security.MessageDigest sha;
            try { sha = java.security.MessageDigest.getInstance("SHA-256"); }
            catch (java.security.NoSuchAlgorithmException impossible) { throw unknown("digest_unavailable"); }
            remaining();
            VerifiedBulkExport spool;
            try { spool = VerifiedBulkExport.allocate(version, declared, digest); }
            catch (IOException | UnsupportedOperationException | SecurityException unavailable) { throw unknown("export_storage"); }
            try {
                try (var output = spool.createOutput()) {
                    byte[] bytes = new byte[4096];
                    long left = declared;
                    while (left > 0) {
                        int n = bulkChunk(bytes, (int)Math.min(left, bytes.length));
                        output.write(bytes, 0, n);
                        sha.update(bytes, 0, n);
                        left -= n;
                        remaining();
                    }
                }
                if (hasBufferedPlaintext()) throw unknown("response_format");
                if (!digest.equals(java.util.HexFormat.of().formatHex(sha.digest()))) throw unknown("digest_mismatch");
                verifyBulkTsv(spool);
                remaining();
                return spool;
            } catch (IOException | RuntimeException | InterruptedException failure) {
                try { spool.close(); } catch (IOException cleanup) { failure.addSuppressed(cleanup); }
                throw failure;
            }
        }

        /** Check wire record framing and strict UTF-8, never interpret RDF cells. */
        private void verifyBulkTsv(VerifiedBulkExport spool) throws IOException, InterruptedException {
            var header = new StringBuilder();
            int columns = -1, tabs = 0;
            boolean nonempty = false, newline = false;
            try (var reader = new java.io.InputStreamReader(spool.verificationStream(),
                    StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT))) {
                char[] chars = new char[4096];
                for (int size; (size = reader.read(chars)) != -1;) {
                    for (int i = 0; i < size; i++) {
                        char c = chars[i];
                        if (c == '\r' || c == '\0') throw unknown("response_format");
                        newline = c == '\n';
                        if (columns < 0) {
                            if (!newline) {
                                if (header.length() >= MAX_APPEND) throw unknown("response_format");
                                header.append(c);
                            } else {
                                String[] vars = header.length() == 0 ? new String[0] : header.toString().split("\t", -1);
                                var names = new java.util.HashSet<String>();
                                for (String var : vars)
                                    if (!var.startsWith("?") || var.length() == 1 || !names.add(var)
                                            || var.codePoints().anyMatch(x -> Character.isWhitespace(x) || Character.isISOControl(x)))
                                        throw unknown("response_format");
                                columns = vars.length;
                            }
                        } else if (newline) {
                            if (columns == 0 ? nonempty : tabs != columns - 1) throw unknown("response_format");
                            tabs = 0; nonempty = false;
                        } else {
                            nonempty = true;
                            if (c == '\t' && ++tabs >= columns) throw unknown("response_format");
                        }
                    }
                    remaining();
                }
                if (columns < 0 || !newline) throw unknown("response_format");
            } catch (CharacterCodingException invalid) { throw unknown("response_format"); }
        }

        private String boundQueryResponse(String media, boolean ask) throws IOException, InterruptedException {
            var statusLine = STATUS.matcher(line());
            if (!statusLine.matches()) throw unknown("response_format");
            status = Integer.parseInt(statusLine.group(1));
            Map<String, List<String>> headers = new HashMap<>();
            while (true) {
                String line = line();
                if (line.isEmpty()) break;
                int colon = line.indexOf(':');
                if (colon <= 0 || !FIELD.matcher(line.substring(0, colon)).matches()) throw unknown("response_format");
                String name = line.substring(0, colon).toLowerCase(Locale.ROOT);
                String value = line.substring(colon + 1).replaceAll("^[ \\t]+|[ \\t]+$", "");
                headers.computeIfAbsent(name, ignored -> new ArrayList<>()).add(value);
            }
            if (!"1".equals(only(headers, "x-triplebit-api-version"))) throw unknown("version_mismatch");
            if (status >= 300 && status < 400) throw unknown("redirect_refused");
            if (status != 200 && status < 400) throw unknown("http_status");
            if (headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding")
                    || headers.containsKey("location") || headers.containsKey("x-triplebit-dataset-version"))
                throw unknown("response_format");
            String type = only(headers, "content-type"), length = only(headers, "content-length");
            if (!(status == 200 ? (media + "; charset=utf-8").equals(type) : "application/json".equals(type))
                    || length == null || !length.matches("[1-9][0-9]{0,9}"))
                throw unknown("response_format");
            long declared = Long.parseLong(length);
            if (declared > (status == 200 ? MAX_DOCUMENT : MAX_ERROR)) throw unknown("response_too_large");
            boolean noStore = "no-store".equals(only(headers, "cache-control"));
            boolean possibleBusy = status == 503 && !headers.containsKey("cache-control")
                    && "1".equals(only(headers, "retry-after"));
            if (!noStore && !possibleBusy) throw unknown("response_format");
            byte[] bytes = new byte[(int)declared];
            for (int i = 0; i < bytes.length; i++) bytes[i] = (byte)nextByte();
            if (hasBufferedPlaintext()) throw unknown("response_format");
            String text;
            try { text = utf8(bytes); }
            catch (CharacterCodingException invalid) { throw unknown("response_format"); }
            if (status == 200 && !ask) {
                // Do not normalize RDF lexical forms or split/convert cells in
                // the returned document. Check only TSV record framing.
                if (!text.endsWith("\n") || text.indexOf('\r') >= 0 || text.indexOf('\0') >= 0)
                    throw unknown("response_format");
                String[] rows = text.substring(0, text.length() - 1).split("\n", -1);
                String[] columns = rows[0].isEmpty() ? new String[0] : rows[0].split("\t", -1);
                var names = new java.util.HashSet<String>();
                for (String column : columns) {
                    if (!column.startsWith("?") || column.length() == 1 || !names.add(column)
                            || column.codePoints().anyMatch(c -> Character.isWhitespace(c) || Character.isISOControl(c)))
                        throw unknown("response_format");
                }
                for (int i = 1; i < rows.length; i++) {
                    if (columns.length == 0 ? !rows[i].isEmpty() : rows[i].split("\t", -1).length != columns.length)
                        throw unknown("response_format");
                }
                return text;
            }
            com.fasterxml.jackson.databind.JsonNode json;
            try { json = JSON.readTree(text); }
            catch (IOException | RuntimeException invalid) { throw unknown("response_format"); }
            if (json == null || !json.isObject()) throw unknown("response_format");
            if (status == 200) {
                if (json.size() != 2 || !json.path("head").isObject() || json.path("head").size() != 0
                        || !json.path("boolean").isBoolean()) throw unknown("response_format");
                return json.get("boolean").booleanValue() ? "true" : "false";
            }
            if (json.size() != 2 || !json.path("code").isTextual() || !json.path("message").isTextual())
                throw unknown("response_format");
            String code = json.get("code").textValue();
            if (!noStore && !(possibleBusy && "busy".equals(code)
                    && "service queue is full".equals(json.path("message").textValue()))) throw unknown("response_format");
            if (BOUND_QUERY_REFUSALS.contains(status + ":" + code) &&
                    (!(status == 503 && "busy".equals(code)) || "1".equals(only(headers,"retry-after"))))
                throw new ServiceException(status, code, "Bound graph query failed: " + code);
            throw unknown("http_status");
        }

        com.fasterxml.jackson.databind.JsonNode rankResponse() throws IOException, InterruptedException {
            var statusLine = STATUS.matcher(line());
            if (!statusLine.matches()) throw unknown("response_format");
            status = Integer.parseInt(statusLine.group(1));
            Map<String, List<String>> headers = new HashMap<>();
            while (true) {
                String line = line();
                if (line.isEmpty()) break;
                int colon = line.indexOf(':');
                if (colon <= 0 || !FIELD.matcher(line.substring(0, colon)).matches()) throw unknown("response_format");
                String name = line.substring(0, colon).toLowerCase(Locale.ROOT);
                String value = line.substring(colon + 1).replaceAll("^[ \\t]+|[ \\t]+$", "");
                headers.computeIfAbsent(name, ignored -> new ArrayList<>()).add(value);
            }
            if (!"1".equals(only(headers, "x-triplebit-api-version"))) throw unknown("version_mismatch");
            if (!RANK_STATUSES.contains(status)) throw unknown("http_status");
            if (headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding")
                    || headers.containsKey("location") || !"application/json".equals(only(headers, "content-type")))
                throw unknown("response_format");
            String length = only(headers, "content-length");
            if (length == null || !length.matches("[1-9][0-9]{0,9}")) throw unknown("response_format");
            long declared = Long.parseLong(length);
            if (declared > (status == 200 ? MAX_DOCUMENT : MAX_ERROR)) throw unknown("response_too_large");
            boolean noStore = "no-store".equals(only(headers, "cache-control"));
            boolean possibleBusy = status == 503 && !headers.containsKey("cache-control")
                    && "1".equals(only(headers, "retry-after"));
            if (!noStore && !possibleBusy) throw unknown("response_format");
            byte[] bytes = new byte[(int) declared];
            for (int i = 0; i < bytes.length; i++) bytes[i] = (byte) nextByte();
            if (hasBufferedPlaintext()) throw unknown("response_format");
            com.fasterxml.jackson.databind.JsonNode json;
            try {
                json = JSON.readTree(utf8(bytes)); // strict UTF-8, duplicate and trailing JSON rejected
            } catch (IOException | RuntimeException invalid) {
                throw unknown("response_format");
            }
            if (json == null || !json.isObject()) throw unknown("response_format");
            if (status == 200) return json;
            if (json.size() != 2 || !json.path("code").isTextual() || !json.path("message").isTextual())
                throw unknown("response_format");
            String code = json.get("code").textValue();
            if (!noStore && !(possibleBusy && "busy".equals(code) &&
                    "service queue is full".equals(json.get("message").textValue())))
                throw unknown("response_format");
            // Never expose an untrusted peer message or unknown code to the caller.
            if (RANK_REFUSALS.contains(status + ":" + code))
                throw new ServiceException(status, code, "Personalized rank failed: " + code);
            throw unknown("http_status");
        }

        ControlReply fixedControlResponse(Set<Integer> successStatuses) throws IOException, InterruptedException {
            var statusLine = STATUS.matcher(line());
            if (!statusLine.matches()) throw unknown("response_format");
            status = Integer.parseInt(statusLine.group(1));
            Map<String, List<String>> headers = new HashMap<>();
            while (true) {
                String line = line();
                if (line.isEmpty()) break;
                int colon = line.indexOf(':');
                if (colon <= 0 || !FIELD.matcher(line.substring(0, colon)).matches()) throw unknown("response_format");
                String name = line.substring(0, colon).toLowerCase(Locale.ROOT);
                String value = line.substring(colon + 1).replaceAll("^[ \\t]+|[ \\t]+$", "");
                headers.computeIfAbsent(name, ignored -> new ArrayList<>()).add(value);
            }
            if (!"1".equals(only(headers, "x-triplebit-api-version"))) throw unknown("version_mismatch");
            if (status >= 300 && status < 400) throw unknown("redirect_refused");
            if (headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding")
                    || headers.containsKey("location")) throw unknown("response_format");
            boolean expected = successStatuses.contains(status);
            String length = only(headers, "content-length");
            boolean noStore = "no-store".equals(only(headers, "cache-control"));
            boolean retryOne = "1".equals(only(headers, "retry-after"));
            if (status == 204 && expected) {
                if (!noStore || headers.containsKey("content-type")
                        || headers.containsKey("content-length") && !"0".equals(length)
                        || hasBufferedPlaintext()) throw unknown("response_format");
                return new ControlReply(status, null, retryOne);
            }
            if (!expected && status < 400) throw unknown("unexpected_status");
            if (length == null || !length.matches("[1-9][0-9]{0,3}")
                    || Integer.parseInt(length) > MAX_ERROR
                    || !"application/json".equals(only(headers, "content-type"))) throw unknown("response_format");
            byte[] bytes = new byte[Integer.parseInt(length)];
            for (int i = 0; i < bytes.length; i++) bytes[i] = (byte) nextByte();
            if (hasBufferedPlaintext()) throw unknown("response_format");
            com.fasterxml.jackson.databind.JsonNode json;
            try {
                String encoded = utf8(bytes);
                // The wire manifest uses canonical unsigned integer tokens only.
                // Inspect the lexical token before Jackson can normalize -0.
                try (var parser = JSON.getFactory().createParser(encoded)) {
                    for (var token = parser.nextToken(); token != null; token = parser.nextToken()) {
                        if (token == com.fasterxml.jackson.core.JsonToken.VALUE_NUMBER_FLOAT
                                || token == com.fasterxml.jackson.core.JsonToken.VALUE_NUMBER_INT
                                && !parser.getText().matches("0|[1-9][0-9]*"))
                            throw unknown("response_format");
                    }
                }
                json = JSON.readTree(encoded);
            } catch (IOException | RuntimeException invalid) { throw unknown("response_format"); }
            if (json == null || !json.isObject()) throw unknown("response_format");
            // Admission-level busy has no Cache-Control; accept only the exact body.
            if (!noStore && !(status == 503 && !headers.containsKey("cache-control") && retryOne
                    && json.size() == 2 && json.path("code").isTextual() && "busy".equals(json.path("code").textValue())
                    && json.path("message").isTextual() && "service queue is full".equals(json.path("message").textValue())))
                throw unknown("response_format");
            return new ControlReply(status, json, retryOne);
        }

        Reply response() throws IOException, InterruptedException {
            var statusLine = STATUS.matcher(line());
            if (!statusLine.matches()) throw unknown("response_format");
            status = Integer.parseInt(statusLine.group(1));
            Map<String, List<String>> headers = new HashMap<>();
            while (true) {
                String line = line();
                if (line.isEmpty()) break;
                int colon = line.indexOf(':');
                if (colon <= 0 || !FIELD.matcher(line.substring(0, colon)).matches()) throw unknown("response_format");
                String key = line.substring(0, colon).toLowerCase(Locale.ROOT);
                // HTTP optional whitespace surrounds a field value.
                String value = line.substring(colon + 1).replaceAll("^[ \\t]+|[ \\t]+$", "");
                headers.computeIfAbsent(key, ignored -> new ArrayList<>()).add(value);
            }
            if (!"1".equals(only(headers, "x-triplebit-api-version"))) throw unknown("version_mismatch");
            if (status >= 300 && status < 400) throw unknown("redirect_refused");
            if (headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding"))
                throw unknown("response_format");
            String length = only(headers, "content-length");
            String location = only(headers, "location");
            if (mode == Mode.CREATE && status == 201) {
                if (!"0".equals(length) || location == null || !IRI.matcher(location).matches()
                        || hasBufferedPlaintext()) throw unknown("response_format");
                // Content-Length frames the response. Never use this socket again.
                return new Reply(location, null, null, null);
            }
            if (mode.recordedUpdate() && status == 204) {
                // HTTP 204 is bodyless; the service may omit Content-Length.
                if (headers.containsKey("location") ||
                        (headers.containsKey("content-length") && !"0".equals(length)) ||
                        hasBufferedPlaintext()) throw unknown("response_format");
                return new Reply(null, null, null, null);
            }
            if (status < 400 && !((mode == Mode.APPEND || mode == Mode.GUARDED || mode == Mode.RECORDED_APPEND) && status == 200)) throw unknown("unexpected_status");
            String media = only(headers, "content-type");
            if (headers.containsKey("location") || length == null || !length.matches("[0-9]{1,10}")
                    || Long.parseLong(length) > (mode == Mode.GUARDED && status == 200 ? 8 * 1024 * 1024 : MAX_ERROR) || media == null
                    || !"application/json".equalsIgnoreCase(media.split(";", 2)[0].trim()))
                throw unknown("response_format");
            byte[] error = new byte[Integer.parseInt(length)];
            for (int i = 0; i < error.length; i++) error[i] = (byte) nextByte();
            if (hasBufferedPlaintext()) throw unknown("response_format");
            if (mode == Mode.APPEND && status == 200) {
                try {
                    var node = JSON.readTree(utf8(error));
                    if (node == null || !node.isObject() || node.size() != 1
                            || !node.path("inserted").isIntegralNumber()) throw unknown("response_format");
                    BigInteger count = node.get("inserted").bigIntegerValue();
                    if (count.signum() < 0 || count.bitLength() > 64) throw unknown("response_format");
                    return new Reply(null, count, null, null);
                } catch (IOException | RuntimeException invalid) {
                    throw unknown("response_format");
                }
            }
            if (mode == Mode.GUARDED && status == 200) {
                try {
                    utf8(error); // strict UTF-8, not a guessed JSON encoding
                    return new Reply(null, null, Results.guardedWriteResult(error, guard.id(), guard.version(),
                            "DEFAULT".equals(guard.dataGraph()) ? null : guard.dataGraph(), guard.shapesGraph()), null);
                } catch (IOException | RuntimeException invalid) {
                    throw unknown("response_format");
                }
            }
            if (mode == Mode.RECORDED_APPEND && status == 200) {
                try {
                    var node = JSON.readTree(utf8(error));
                    if (node == null || !node.isObject() || node.size() != 6) throw unknown("response_format");
                    for (String field : Set.of("status", "request_id", "previous_version",
                                               "committed_version", "inserted", "deleted"))
                        if (!node.has(field)) throw unknown("response_format");
                    var receipt = Results.writeReceipt(error, guard.id());
                    if (!guard.version().equals(receipt.previousVersion()) ||
                            receipt.deleted().signum() != 0 ||
                            receipt.inserted().compareTo(BigInteger.valueOf(MAX_APPEND)) > 0)
                        throw unknown("response_format");
                    return new Reply(null, null, null, receipt);
                } catch (IOException | RuntimeException invalid) {
                    throw unknown("response_format");
                }
            }
            String code, outcome;
            try {
                var node = JSON.readTree(utf8(error));
                if (node == null || !node.isObject() || !node.path("code").isTextual()
                        || !node.path("message").isTextual()) throw unknown("response_format");
                var names = node.fieldNames();
                while (names.hasNext())
                    if (!Set.of("code", "message", "write_outcome").contains(names.next())) throw unknown("response_format");
                var result = node.get("write_outcome");
                if (result != null && !result.isNull() && !result.isTextual()) throw unknown("response_format");
                code = node.get("code").textValue();
                outcome = result == null || result.isNull() ? null : result.textValue();
            } catch (IOException | RuntimeException invalid) {
                throw unknown("response_format");
            }
            if (mode.recordedUpdate()) {
                String key = status + ":" + code;
                boolean proved = "not_committed".equals(outcome);
                if (status == 409 && "conflict".equals(code) && proved)
                    throw new RecordedWriteConflictException(guard.id(), "Recorded write attempt rejected by the service");
                if (RECORDED_UPDATE_REJECTIONS.contains(key) && (outcome == null || proved)
                        || proved && (status == 409 && Set.of("stale_write_catalog", "fenced_receipts_required").contains(code)
                        || status == 507 && "storage_reserve".equals(code)
                        || status == 503 && "storage_probe_unavailable".equals(code))) {
                    throw new ServiceException(status, code, "Recorded write attempt rejected by the service", proved);
                }
                // Preserve the legacy generic (unconfirmed) conflict signal.
                // It never becomes a RecordedWriteConflictException without proof.
                if (status == 409 && "conflict".equals(code) && outcome == null)
                    throw new ServiceException(status, code, "Unconfirmed recorded write conflict");
                throw unknown(status >= 500 ? "server_error" : "unconfirmed_rejection");
            }
            if (mode == Mode.GUARDED) {
                if (GUARDED_REJECTIONS.contains(status + ":" + code)
                        && (outcome == null || "not_committed".equals(outcome))
                        || "not_committed".equals(outcome) && (
                        status == 409 && "stale_write_catalog".equals(code)
                        || status == 507 && "storage_reserve".equals(code)
                        || status == 503 && "storage_probe_unavailable".equals(code)))
                    throw new ServiceException(status, code, "Guarded recorded attempt rejected by the service", true);
                throw unknown(Set.of("guarded_write_timeout","guarded_write_unknown").contains(code) ? code : "unconfirmed_rejection");
            }
            if (mode == Mode.RECORDED_APPEND) {
                String key = status + ":" + code;
                if (RECORDED_APPEND_REFUSALS.contains(key) && "not_committed".equals(outcome)
                        || RECORDED_APPEND_PRE_DISPATCH.contains(key)
                        && (outcome == null || "not_committed".equals(outcome)))
                    throw new RecordedGraphAppendRejectedException(guard.id(), guard.version(), status, code);
                if ((status == 503 || status == 504) && "recorded_append_outcome_unknown".equals(code))
                    throw unknown("recorded_append_outcome_unknown");
                throw unknown(status >= 500 ? "server_error" : "unconfirmed_rejection");
            }
            if (mode == Mode.APPEND) {
                if (APPEND_REJECTIONS.contains(status + ":" + code)
                        && (outcome == null || "not_committed".equals(outcome)))
                    throw new GraphAppendRejectedException(status, code);
                if (status == 503 && "append_outcome_unknown".equals(code))
                    throw unknown("append_outcome_unknown");
                throw unknown(status >= 500 ? "server_error" : "unconfirmed_rejection");
            }
            if (REJECTIONS.contains(status + ":" + code) && (outcome == null || "not_committed".equals(outcome))
                    || status == 409 && Set.of("graph_exists", "conflict").contains(code)
                    && "not_committed".equals(outcome)) {
                throw new GraphCreationRejectedException(status, code);
            }
            throw unknown(status >= 500 ? "server_error" : "unconfirmed_rejection");
        }

        IOException unknown(String cause) {
            return mode.unknown(status, cause, guard);
        }
    }
}
