package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class GraphCatalogTest {
    @Test void decodesAnImmutablePageWithRawNames() throws Exception {
        String name = "https://example.test/catalog%2F+&name#北京";
        var page = decode("""
                {"version":"1-2","graphs":[null,"%s"],"next_offset":2}
                """.formatted(name), null);
        assertEquals(Arrays.asList(null, name), page.graphs());
        assertEquals(new GraphCatalogCursor("1-2", 2), page.nextCursor());
        assertThrows(UnsupportedOperationException.class, () -> page.graphs().set(1, "urn:other"));
        var end = decode("{\"version\":\"1-2\",\"graphs\":[],\"next_offset\":null}", page.nextCursor());
        assertEquals(List.of(), end.graphs());
        assertNull(end.nextCursor());
    }

    @Test void rejectsMalformedPagesAndUnexpectedVersions() {
        for (String body : List.of("", "[]", "{}",
                "{\"version\":\"1-2\",\"graphs\":[null]}",
                "{\"version\":\"bad\",\"graphs\":[null],\"next_offset\":null}",
                "{\"version\":\"1-2\",\"graphs\":[\"urn:name\"],\"next_offset\":null}",
                "{\"version\":\"1-2\",\"graphs\":[null,null],\"next_offset\":2}",
                "{\"version\":\"1-2\",\"graphs\":[null,\"relative\"],\"next_offset\":2}",
                "{\"version\":\"1-2\",\"graphs\":[null,\"urn:a\",\"urn:b\"],\"next_offset\":null}",
                "{\"version\":\"1-2\",\"graphs\":[null],\"next_offset\":1}",
                "{\"version\":\"1-2\",\"graphs\":[null,\"urn:name\"],\"next_offset\":2.0}",
                "{\"version\":\"1-2\",\"graphs\":[null,\"urn:name\"],\"next_offset\":3}")) {
            assertInvalid(body, null);
        }
        assertInvalid("{\"version\":\"1-3\",\"graphs\":[\"urn:name\"],\"next_offset\":null}",
                new GraphCatalogCursor("1-2", 3));
        assertInvalid("{\"version\":\"1-2\",\"graphs\":[null],\"next_offset\":null}",
                new GraphCatalogCursor("1-2", 3));
        assertInvalid("{\"version\":\"1-2\",\"graphs\":[\"urn:a\",\"urn:b\"],\"next_offset\":9223372036854775808}",
                new GraphCatalogCursor("1-2", Long.MAX_VALUE - 1));
    }

    @Test void rejectsBadInputsBeforeMakingARequest() {
        var client = new TripleBitClient(URI.create("http://127.0.0.1:1"));
        assertThrows(IllegalArgumentException.class, () -> client.listGraphs(0));
        assertThrows(IllegalArgumentException.class, () -> client.listGraphs(101));
        for (String invalid : List.of("", "relative", "<urn:test>", "urn:bad%zz")) {
            assertThrows(IllegalArgumentException.class, () -> client.getNamedGraph(invalid), invalid);
        }
        assertThrows(IllegalArgumentException.class, () -> new GraphCatalogCursor("1/2", 5));
        assertThrows(IllegalArgumentException.class, () -> new GraphCatalogCursor("1-2", 0));
    }

    @Test void rejectsOversizedChunkedResponse() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/graphs", exchange -> {
            try (exchange) {
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.getResponseHeaders().add("X-TripleBit-API-Version", "1");
                exchange.sendResponseHeaders(200, 0);
                byte[] chunk = new byte[8192];
                for (int i = 0; i <= 128; i++) exchange.getResponseBody().write(chunk);
            } catch (IOException expectedAfterClientCancels) {
                // Either the whole response reached the socket or the subscriber cancelled early.
            }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                    Duration.ofSeconds(5));
            var error = assertThrows(ServiceException.class, client::listGraphs);
            assertEquals(200, error.status());
            assertEquals("response_too_large", error.code());
        } finally {
            server.stop(0);
        }
    }

    @Test void rejectsOversizedChunkedGraphDocument() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/data", exchange -> {
            try (exchange) {
                exchange.getResponseHeaders().add("Content-Type", "application/n-triples");
                exchange.getResponseHeaders().add("X-TripleBit-API-Version", "1");
                exchange.sendResponseHeaders(200, 0);
                byte[] chunk = new byte[64 * 1024];
                for (int i = 0; i <= 256; i++) exchange.getResponseBody().write(chunk);
            } catch (IOException expectedAfterClientCancels) {
                // The body subscriber can cancel as soon as the size limit is exceeded.
            }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                    Duration.ofSeconds(5));
            var error = assertThrows(ServiceException.class, client::getDefaultGraph);
            assertEquals("response_too_large", error.code());
        } finally {
            server.stop(0);
        }
    }

    @Test void requiresOneExactGraphVersionEcho() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var requests = new java.util.concurrent.atomic.AtomicInteger();
        server.createContext("/v1/data", exchange -> {
            try (exchange) {
                requests.incrementAndGet();
                var query = exchange.getRequestURI().getRawQuery();
                var header = exchange.getRequestHeaders().getFirst("X-TripleBit-Expect-Version");
                var metadata = exchange.getResponseHeaders();
                metadata.add("X-TripleBit-API-Version", "1");
                metadata.add("Content-Type", "application/n-triples");
                if ("1-2".equals(header)) {
                    if (query.equals("default") || query.endsWith("repeat")) metadata.add("X-TripleBit-Dataset-Version", header);
                    if (query.endsWith("repeat")) metadata.add("X-TripleBit-Dataset-Version", header);
                    if (query.endsWith("mismatch")) metadata.add("X-TripleBit-Dataset-Version", "1-3");
                }
                byte[] body = "<urn:a> <urn:p> <urn:o> .\n".getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:" + server.getAddress().getPort()));
            assertEquals("<urn:a> <urn:p> <urn:o> .\n", client.getDefaultGraph("1-2"));
            for (String name : List.of("urn:legacy", "urn:mismatch", "urn:repeat")) {
                var error = assertThrows(ServiceException.class, () -> client.getNamedGraph(name, "1-2"));
                assertEquals(200, error.status());
                assertEquals("response_format", error.code());
            }
            assertThrows(IllegalArgumentException.class, () -> client.getNamedGraph("urn:one", "1-2\nInjected: x"));
            assertThrows(IllegalArgumentException.class, () -> client.getDefaultGraph(null));
            assertEquals(4, requests.get());
        } finally {
            server.stop(0);
        }
    }

    private static GraphCatalogPage decode(String body, GraphCatalogCursor cursor) throws Exception {
        return Results.graphCatalog(body.getBytes(StandardCharsets.UTF_8), 2, cursor);
    }

    private static void assertInvalid(String body, GraphCatalogCursor cursor) {
        var error = assertThrows(ServiceException.class, () -> decode(body, cursor), body);
        assertEquals(200, error.status());
        assertEquals("response_format", error.code());
    }
}
