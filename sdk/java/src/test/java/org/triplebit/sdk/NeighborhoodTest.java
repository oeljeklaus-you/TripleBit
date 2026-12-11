package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class NeighborhoodTest {
    private static final String BODY = """
            {"root":"<urn:a>","version":"1-2","examined_edges":1,"truncated":false,
             "edges":[{"graph":null,"subject":"<urn:a>","predicate":"<urn:p>","object":"<urn:b>",
                       "neighbor":"<urn:b>","direction":"out","hop":1}]}
            """;

    private static NeighborhoodResult decode(String body) throws Exception {
        return Results.neighborhood(body.getBytes(StandardCharsets.UTF_8), "<urn:a>",
                new NeighborhoodOptions(null, false, List.of("urn:p"), NeighborhoodOptions.Direction.OUT, 2, 3, "1-2"));
    }

    @Test void readsImmutableOriginalWitnesses() throws Exception {
        var result = decode(BODY);
        assertEquals("1-2", result.version());
        assertEquals(new NeighborhoodResult.Edge(null, "<urn:a>", "<urn:p>", "<urn:b>", "<urn:b>",
                NeighborhoodOptions.Direction.OUT, 1), result.edges().get(0));
        assertThrows(UnsupportedOperationException.class, () -> result.edges().clear());
    }

    @Test void rejectsInconsistentScopeWitnessOrVersion() {
        for (String body : List.of("", "[]", BODY.replace("1-2", "3-4"),
                BODY.replace("\"graph\":null", "\"graph\":\"<urn:other>\""),
                BODY.replace("\"truncated\":false", "\"truncated\":true"),
                BODY.replace("\"examined_edges\":1", "\"examined_edges\":0"),
                BODY.replace("\"hop\":1", "\"hop\":2"), BODY.replace("\"hop\":1", "\"hop\":true"),
                BODY.replace("\"subject\":\"<urn:a>\"", "\"subject\":\"<urn:unseen>\""),
                BODY.replace("\"predicate\":\"<urn:p>\"", "\"predicate\":\"<urn:other>\""),
                BODY.replace("\"neighbor\":\"<urn:b>\"", "\"neighbor\":\"<urn:other>\""))) {
            var error = assertThrows(ServiceException.class, () -> decode(body), body);
            assertEquals(200, error.status());
            assertEquals("response_format", error.code());
        }
    }

    @Test void validatesRequestFiltersAndBounds() {
        var client = new TripleBitClient(URI.create("http://127.0.0.1:1"));
        assertThrows(IllegalArgumentException.class, () -> client.neighborhood("_:old"));
        assertThrows(IllegalArgumentException.class, () -> client.neighborhood("bad"));
        var out = NeighborhoodOptions.Direction.OUT;
        assertThrows(IllegalArgumentException.class, () -> new NeighborhoodOptions("urn:g", true, List.of(), out, 2, 10, null));
        assertThrows(IllegalArgumentException.class, () -> new NeighborhoodOptions(null, true, List.of(), out, 65, 10, null));
        assertThrows(IllegalArgumentException.class, () -> new NeighborhoodOptions(null, true, List.of(), out, 2, 1001, null));
        assertThrows(IllegalArgumentException.class, () -> new NeighborhoodOptions(null, true, List.of("urn:p", "<urn:p>"), out, 2, 10, null));
        assertThrows(IllegalArgumentException.class, () -> NeighborhoodOptions.defaults().withVersion("stale"));
    }

    @Test void rejectsOversizedChunkedResponse() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/neighborhood", exchange -> {
            try (exchange) {
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.getResponseHeaders().add("X-TripleBit-API-Version", "1");
                exchange.sendResponseHeaders(200, 0);
                byte[] chunk = new byte[8192];
                for (int i = 0; i <= 128; i++) exchange.getResponseBody().write(chunk);
            } catch (IOException expectedAfterClientCancels) {
                // The reader may stop before the sender has finished the response.
            }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                    Duration.ofSeconds(5));
            var error = assertThrows(ServiceException.class, () -> client.neighborhood("urn:a"));
            assertEquals(200, error.status());
            assertEquals("response_too_large", error.code());
        } finally {
            server.stop(0);
        }
    }
}
