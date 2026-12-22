package org.triplebit.sdk;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.ServerSocket;
import java.net.SocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.HashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class GeneratedGraphCreationTest {
    private static final String IRI = "urn:uuid:11111111-2222-4333-8444-555555555555";
    private static final String TOKEN = "m".repeat(43);
    private static final String RDF = "<urn:s> <urn:p> \"private Ω\" .\n";
    private static final String VERSION = "X-TripleBit-API-Version: 1\r\n";
    private static final String EMPTY = "Content-Length: 0\r\n";
    private static final String GOOD = VERSION + EMPTY + "Location: " + IRI + "\r\n";

    private record Visit(String line, Map<String, String> headers, byte[] body) {}

    /** A one-connection-per-request literal wire fixture. Duplicate HTTP
     * fields and malformed framing are never normalized by a server library. */
    private static final class Wire implements AutoCloseable {
        private final ServerSocket server = new ServerSocket(0, 32, InetAddress.getByAddress(new byte[]{127, 0, 0, 1}));
        private final AtomicReference<byte[]> reply = new AtomicReference<>();
        private final AtomicReference<Throwable> failed = new AtomicReference<>();
        private final List<Visit> visits = java.util.Collections.synchronizedList(new ArrayList<>());
        private final Thread thread;
        private volatile boolean stall;

        Wire() throws IOException {
            thread = new Thread(() -> {
                while (!server.isClosed()) {
                    try (var socket = server.accept()) {
                        socket.setSoTimeout(3000);
                        var input = new BufferedInputStream(socket.getInputStream());
                        String first = line(input);
                        Map<String, String> fields = new HashMap<>();
                        for (String header = line(input); !header.isEmpty(); header = line(input)) {
                            int colon = header.indexOf(':');
                            fields.put(header.substring(0, colon).toLowerCase(Locale.ROOT), header.substring(colon + 1).trim());
                        }
                        int length = Integer.parseInt(fields.get("content-length"));
                        byte[] body = input.readNBytes(length);
                        if (body.length != length) throw new IOException("truncated request");
                        visits.add(new Visit(first, fields, body));
                        if (stall) {
                            try { Thread.sleep(1500); }
                            catch (InterruptedException done) { return; }
                        } else if (reply.get() != null) {
                            socket.getOutputStream().write(reply.get());
                            socket.getOutputStream().flush();
                        }
                    } catch (Exception error) {
                        if (!server.isClosed()) {
                            failed.compareAndSet(null, error);
                            return;
                        }
                    }
                }
            }, "graph-creation-wire-fixture");
            thread.setDaemon(true);
            thread.start();
        }

        private static String line(BufferedInputStream input) throws IOException {
            var line = new ByteArrayOutputStream();
            for (int b; (b = input.read()) >= 0;) {
                if (b == '\r') {
                    if (input.read() != '\n') throw new IOException("invalid framing");
                    return line.toString(StandardCharsets.ISO_8859_1);
                }
                line.write(b);
            }
            throw new IOException("missing request line");
        }

        URI url() { return URI.create("http://127.0.0.1:" + server.getLocalPort()); }
        int count() { return visits.size(); }

        void reply(int status, String headers, String body) {
            reply.set(("HTTP/1.1 " + status + " Test\r\nConnection: close\r\n" + headers + "\r\n" + body)
                    .getBytes(StandardCharsets.UTF_8));
        }

        void assertOne(int before, String token, byte[] expected) {
            assertNull(failed.get());
            assertEquals(before + 1, count());
            Visit visit = visits.get(before);
            assertEquals("POST /v1/data HTTP/1.1", visit.line());
            assertArrayEquals(expected, visit.body());
            assertEquals("application/n-triples", visit.headers().get("content-type"));
            assertEquals(token == null ? null : "Bearer " + token, visit.headers().get("authorization"));
        }

        @Override public void close() throws IOException, InterruptedException {
            server.close();
            thread.interrupt();
            thread.join(4000);
            assertFalse(thread.isAlive());
            assertNull(failed.get());
        }
    }

    private static void unknown(Wire wire, TripleBitClient client, int status, String fields, String body, String cause)
            throws Exception {
        wire.reply(status, fields, body);
        int before = wire.count();
        var error = assertThrows(GraphCreationOutcomeUnknownException.class, () -> client.createGraph(RDF));
        assertEquals("unknown", error.writeOutcome());
        assertEquals(status, error.status());
        assertEquals(cause, error.causeCode());
        assertFalse(error.getMessage().contains(TOKEN));
        assertFalse(error.getMessage().contains(RDF));
        wire.assertOne(before, TOKEN, RDF.getBytes(StandardCharsets.UTF_8));
    }

    @Test void exactSinglePostAndStrictAcknowledgment() throws Exception {
        try (var wire = new Wire()) {
            var client = TripleBitClient.withToken(wire.url(), TOKEN);
            var plain = new TripleBitClient(wire.url());
            // The direct socket does not consult a JVM proxy or HttpClient retries.
            var previous = ProxySelector.getDefault();
            var proxyLookups = new AtomicInteger();
            ProxySelector.setDefault(new ProxySelector() {
                @Override public List<Proxy> select(URI uri) {
                    proxyLookups.incrementAndGet();
                    return List.of(new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", 1)));
                }
                @Override public void connectFailed(URI uri, SocketAddress address, IOException error) {}
            });
            try {
                wire.reply(201, GOOD, "");
                int before = wire.count();
                assertEquals(IRI, client.createGraph(RDF));
                wire.assertOne(before, TOKEN, RDF.getBytes(StandardCharsets.UTF_8));
                before = wire.count();
                assertEquals(IRI, plain.createGraph(new byte[0]));
                wire.assertOne(before, null, new byte[0]);
            } finally {
                ProxySelector.setDefault(previous);
            }
            assertEquals(0, proxyLookups.get());
            for (int status : new int[]{301, 302, 303, 307, 308})
                unknown(wire, client, status, VERSION + EMPTY + "Location: " + wire.url() + "/trap\r\n", "", "redirect_refused");
            // A 201 is a success indication, but without a usable identifier
            // the result is still unknown rather than a confirmed no-write.
            unknown(wire, client, 201, VERSION + EMPTY, "", "response_format");
            unknown(wire, client, 201, GOOD + "Location: " + IRI + "\r\n", "", "response_format");
            unknown(wire, client, 201, GOOD + VERSION, "", "version_mismatch");
            unknown(wire, client, 201, EMPTY + "Location: " + IRI + "\r\n", "", "version_mismatch");
            unknown(wire, client, 201, GOOD + EMPTY, "", "response_format");
            unknown(wire, client, 201, VERSION + "Location: " + IRI + "\r\n", "", "response_format");
            unknown(wire, client, 201, GOOD + "Content-Encoding: gzip\r\n", "", "response_format");
            unknown(wire, client, 201, GOOD + "Transfer-Encoding: chunked\r\n", "", "response_format");
            unknown(wire, client, 201, VERSION + "Content-Length: 1\r\nLocation: " + IRI + "\r\n", "x", "response_format");
            for (String invalid : List.of("https://external.invalid/", "/relative", IRI.toUpperCase(Locale.ROOT),
                    IRI.replace("-4333-", "-1333-"), IRI.replace("-8444-", "-7444-"), IRI + "?x=y", ""))
                unknown(wire, client, 201, VERSION + EMPTY + "Location: " + invalid + "\r\n", "", "response_format");
            unknown(wire, client, 200, GOOD, "", "unexpected_status");
            unknown(wire, client, 204, GOOD, "", "unexpected_status");
            int before = wire.count();
            wire.reply.set(null);
            assertThrows(GraphCreationOutcomeUnknownException.class, () -> client.createGraph(RDF));
            wire.assertOne(before, TOKEN, RDF.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static String problemFields(String body) {
        return VERSION + "Content-Type: application/json\r\nContent-Length: "
                + body.getBytes(StandardCharsets.UTF_8).length + "\r\n";
    }

    @Test void onlyConfirmedRejectionsAreTypedAndMessagesAreSanitized() throws Exception {
        try (var wire = new Wire()) {
            var client = TripleBitClient.withToken(wire.url(), TOKEN);
            var cases = Map.of(400, "invalid_rdf", 401, "unauthenticated", 403, "forbidden", 404, "not_found",
                    413, "request_too_large", 415, "rdf_dependency", 503, "busy", 504, "write_admission_timeout",
                    409, "graph_exists");
            for (var entry : cases.entrySet()) {
                String problem = "{\"code\":\"" + entry.getValue() + "\",\"message\":\"" + TOKEN
                        + "\",\"write_outcome\":\"not_committed\"}";
                wire.reply(entry.getKey(), problemFields(problem), problem);
                int before = wire.count();
                var error = assertThrows(GraphCreationRejectedException.class, () -> client.createGraph(RDF));
                assertEquals(entry.getKey().intValue(), error.status());
                assertEquals(entry.getValue(), error.code());
                assertEquals("not_committed", error.writeOutcome());
                assertFalse(error.getMessage().contains(TOKEN));
                wire.assertOne(before, TOKEN, RDF.getBytes(StandardCharsets.UTF_8));
            }
            String unconfirmed = "{\"code\":\"graph_exists\",\"message\":\"conflict\"}";
            unknown(wire, client, 409, problemFields(unconfirmed), unconfirmed, "unconfirmed_rejection");
            String engine = "{\"code\":\"engine_error\",\"message\":\"" + TOKEN + "\"}";
            unknown(wire, client, 500, problemFields(engine), engine, "server_error");
            String ambiguous = "{\"code\":\"invalid_rdf\",\"code\":\"truncated\",\"message\":\"x\"}";
            for (String invalid : List.of(ambiguous,
                    "{\"code\":\"invalid_rdf\",\"c\\u006fde\":\"truncated\",\"message\":\"x\"}",
                    "{\"code\":\"invalid_rdf\",\"message\":\"x\"} {}",
                    "{\"code\":\"invalid_rdf\",\"message\":{}}", "not json", "x".repeat(8193)))
                unknown(wire, client, 400, problemFields(invalid), invalid, "response_format");
        }
    }

    @Test void interruptedAfterSendIsUnknownAndRetainsInterruptStatus() throws Exception {
        try (var wire = new Wire()) {
            var client = new TripleBitClient(wire.url(), Duration.ofSeconds(3));
            Thread.currentThread().interrupt();
            try {
                assertThrows(InterruptedException.class, () -> client.createGraph(RDF));
                assertEquals(0, wire.count());
            } finally {
                Thread.interrupted();
            }
            wire.stall = true;
            var failure = new AtomicReference<Throwable>();
            var interrupted = new AtomicReference<>(false);
            var caller = new Thread(() -> {
                try {
                    client.createGraph(RDF);
                } catch (Throwable error) {
                    failure.set(error);
                    interrupted.set(Thread.currentThread().isInterrupted());
                }
            });
            caller.start();
            long until = System.nanoTime() + Duration.ofSeconds(2).toNanos();
            while (wire.count() == 0 && System.nanoTime() < until) Thread.sleep(5);
            assertEquals(1, wire.count());
            caller.interrupt();
            caller.join(3000);
            assertFalse(caller.isAlive());
            assertTrue(interrupted.get());
            assertInstanceOf(GraphCreationOutcomeUnknownException.class, failure.get());
            assertEquals("unknown", ((GraphCreationOutcomeUnknownException) failure.get()).writeOutcome());
            wire.assertOne(0, null, RDF.getBytes(StandardCharsets.UTF_8));
        }
    }

    @Test void invalidInputNeverConnectsAndTimeoutIsUnknown() throws Exception {
        try (var wire = new Wire()) {
            var client = new TripleBitClient(wire.url());
            assertThrows(IllegalArgumentException.class, () -> client.createGraph("\uD800"));
            assertThrows(IllegalArgumentException.class, () -> client.createGraph(new byte[]{(byte)255}));
            assertThrows(IllegalArgumentException.class, () -> client.createGraph("é".repeat(524289)));
            assertThrows(IllegalArgumentException.class, () -> client.createGraph(new byte[1024 * 1024 + 1]));
            assertThrows(IllegalArgumentException.class, () -> client.createGraph("", "multipart/form-data"));
            assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(URI.create("http://localhost:1")).createGraph(""));
            assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(URI.create("https://127.0.0.1:1")).createGraph(""));
            assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(URI.create(wire.url() + "/path")).createGraph(""));
            assertEquals(0, wire.count());

            wire.stall = true;
            var slow = new TripleBitClient(wire.url(), Duration.ofMillis(250));
            var error = assertThrows(GraphCreationOutcomeUnknownException.class, () -> slow.createGraph(RDF));
            assertEquals("timeout", error.causeCode());
            wire.assertOne(0, null, RDF.getBytes(StandardCharsets.UTF_8));
        }
    }
}
