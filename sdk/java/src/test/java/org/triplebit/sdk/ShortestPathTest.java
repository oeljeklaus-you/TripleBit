package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.SocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ShortestPathTest {
    private static final String EDGE = """
            {"graph":null,"subject":"<urn:a>","predicate":"<urn:p>","object":"<urn:b>",
             "neighbor":"<urn:b>","direction":"out"}
            """.strip();
    private static final String FOUND = """
            {"status":"found","version":"1-2","examined_edges":1,"edges":[%s]}
            """.formatted(EDGE);

    private static ShortestPathResult decode(String body) throws Exception {
        return Results.shortestPath(body.getBytes(StandardCharsets.UTF_8), "<urn:a>", "<urn:b>",
                new NeighborhoodOptions(null, false, List.of("urn:p"), NeighborhoodOptions.Direction.OUT, 2, 3, "1-2"));
    }

    @Test void validatesOriginalImmutablePathAndBounds() throws Exception {
        var path = decode(FOUND);
        assertEquals(ShortestPathResult.Status.FOUND, path.status());
        assertEquals(new ShortestPathResult.Edge(null, "<urn:a>", "<urn:p>", "<urn:b>", "<urn:b>",
                NeighborhoodOptions.Direction.OUT), path.edges().get(0));
        assertThrows(UnsupportedOperationException.class, path.edges()::clear);
        var limited = decode(FOUND.replace("found", "edge_limit").replace(EDGE, "").replace("edges\":1", "edges\":3"));
        assertEquals(ShortestPathResult.Status.EDGE_LIMIT, limited.status());

        String cycle = EDGE.replace("\"<urn:a>\"", "\"<urn:b>\"")
                .replace("\"object\":\"<urn:b>\"", "\"object\":\"<urn:a>\"")
                .replace("\"neighbor\":\"<urn:b>\"", "\"neighbor\":\"<urn:a>\"");
        for (var bad : List.of("", "[]", FOUND + " []", FOUND.replace("\"version\":\"1-2\"", "\"version\":\"1-2\",\"version\":\"4-5\""), FOUND.replace("1-2", "4-5"),
                FOUND.replace("\"graph\":null", "\"graph\":\"<urn:other>\""),
                FOUND.replace("\"graph\":null,", ""),
                FOUND.replace("urn:p", "urn:q"), FOUND.replace("urn:b", "urn:c"),
                FOUND.replace("\"out\"", "\"in\""), FOUND.replace("\"out\"", "\"both\""),
                FOUND.replace("edges\":1", "edges\":1.0"), FOUND.replace("edges\":1", "edges\":999"),
                FOUND.replace("edges\":1", "edges\":0"), FOUND.replace("found", "hop_limit"),
                FOUND.replace("found", "edge_limit").replace(EDGE, ""), FOUND.replace(EDGE, ""),
                FOUND.replace(EDGE, EDGE + "," + cycle).replace("edges\":1", "edges\":2"),
                FOUND.replace("\"<urn:b>\"", "\"literal\""))) {
            assertEquals("response_format", assertThrows(ServiceException.class, () -> decode(bad), bad).code());
        }
    }

    @Test void rejectsRedirectsFakeStaleAndOversizedBodiesWithoutProxy() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        URI base = URI.create("http://127.0.0.1:" + server.getAddress().getPort());
        AtomicInteger requests = new AtomicInteger(), sink = new AtomicInteger(), proxyCalls = new AtomicInteger();
        AtomicInteger authenticatedRequests = new AtomicInteger();
        String token = "a".repeat(43);
        server.createContext("/sink", exchange -> {
            try (exchange) { sink.incrementAndGet(); exchange.sendResponseHeaders(204, -1); }
        });
        server.createContext("/v1/shortest-path", exchange -> {
            try (exchange) {
                requests.incrementAndGet();
                String bearer = exchange.getRequestHeaders().getFirst("Authorization");
                if (!exchange.getRequestMethod().equals("GET") || (bearer != null && !bearer.equals("Bearer " + token))) {
                    exchange.sendResponseHeaders(403, -1);
                    return;
                }
                if (bearer != null) authenticatedRequests.incrementAndGet();
                var query = exchange.getRequestURI().getQuery();
                var headers = exchange.getResponseHeaders();
                headers.set("Content-Type", "application/json");
                if (!query.contains("<urn:fake>")) headers.set("X-TripleBit-API-Version", "1");
                if (query.contains("<urn:redirect>")) {
                    headers.set("Location", base + "/sink");
                    exchange.sendResponseHeaders(302, -1);
                } else if (query.contains("<urn:big>") || query.contains("<urn:big-error>")) {
                    boolean error = query.contains("<urn:big-error>");
                    exchange.sendResponseHeaders(error ? 409 : 200, 0);
                    for (int i = 0; i < (error ? 2 : 129); i++) exchange.getResponseBody().write(new byte[8192]);
                } else if (query.contains("<urn:denied>")) {
                    byte[] bytes = ("{\"code\":\"forbidden\",\"message\":\"private-peer-message " + token + "\"}").getBytes(StandardCharsets.UTF_8);
                    exchange.sendResponseHeaders(403, bytes.length);
                    exchange.getResponseBody().write(bytes);
                } else {
                    boolean wrongStatus = query.contains("<urn:wrong-status>");
                    String response = query.contains("<urn:a>") ? FOUND :
                            "{\"code\":\"stale_dataset\",\"message\":\"dataset changed\"}";
                    byte[] bytes = response.getBytes(StandardCharsets.UTF_8);
                    exchange.sendResponseHeaders(query.contains("<urn:a>") ? 200 : wrongStatus ? 400 : 409, bytes.length);
                    exchange.getResponseBody().write(bytes);
                }
            } catch (IOException expectedAfterCancellation) {
                // The reader cancels once a streamed body reaches its limit.
            }
        });
        server.start();
        var oldSelector = ProxySelector.getDefault();
        try {
            ProxySelector.setDefault(new ProxySelector() {
                @Override public List<Proxy> select(URI uri) {
                    proxyCalls.incrementAndGet();
                    return List.of(new Proxy(Proxy.Type.HTTP, InetSocketAddress.createUnresolved("127.0.0.1", 1)));
                }
                @Override public void connectFailed(URI uri, SocketAddress address, IOException failure) {}
            });
            var client = new TripleBitClient(base, Duration.ofSeconds(5));
            var authenticated = TripleBitClient.withToken(base, token);
            assertThrows(IllegalArgumentException.class,
                    () -> new TripleBitClient(URI.create("http://localhost:" + base.getPort())).shortestPath("urn:a", "urn:b"));
            assertThrows(IllegalArgumentException.class, () -> client.shortestPath("_:old", "urn:b"));
            assertThrows(IllegalArgumentException.class, () -> client.shortestPath("urn:a", "relative"));
            String unicode = "urn:" + "北".repeat(600);
            assertThrows(IllegalArgumentException.class, () -> client.shortestPath(unicode, unicode));
            assertEquals(0, requests.get());

            assertEquals(ShortestPathResult.Status.FOUND, client.shortestPath("urn:a", "urn:b").status());
            var redirect = assertThrows(ServiceException.class, () -> client.shortestPath("urn:x", "urn:redirect"));
            assertEquals("redirect_refused", redirect.code());
            var stale = assertThrows(ServiceException.class, () -> client.shortestPath("urn:x", "urn:stale"));
            assertEquals(409, stale.status());
            assertEquals("stale_dataset", stale.code());
            for (String target : List.of("urn:fake", "urn:wrong-status")) {
                assertEquals("http_error", assertThrows(ServiceException.class, () -> client.shortestPath("urn:x", target)).code());
            }
            for (String target : List.of("urn:big", "urn:big-error")) {
                assertEquals("response_too_large",
                        assertThrows(ServiceException.class, () -> client.shortestPath("urn:x", target)).code());
            }
            assertEquals(7, requests.get(), "each actual call attempts one request");
            assertEquals(ShortestPathResult.Status.FOUND, authenticated.shortestPath("urn:a", "urn:b").status());
            assertEquals("redirect_refused", assertThrows(ServiceException.class,
                    () -> authenticated.shortestPath("urn:x", "urn:redirect")).code());
            assertEquals("stale_dataset", assertThrows(ServiceException.class,
                    () -> authenticated.shortestPath("urn:x", "urn:stale")).code());
            var denied = assertThrows(ServiceException.class,
                    () -> authenticated.shortestPath("urn:x", "urn:denied"));
            assertEquals(403, denied.status());
            assertEquals("forbidden", denied.code());
            assertFalse(denied.getMessage().contains(token));
            assertFalse(denied.getMessage().contains("private-peer-message"));
            assertEquals(4, authenticatedRequests.get());
            assertEquals(11, requests.get());
            assertEquals(0, sink.get());
            assertEquals(0, proxyCalls.get());
            System.out.println("Java SDK shortest path validates bounds and refuses local redirects and proxies");
        } finally {
            ProxySelector.setDefault(oldSelector);
            server.stop(0);
        }
    }
}
