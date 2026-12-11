package org.triplebit.sdk;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class LocalCredentialsTest {
    private static final String TOKEN = "x".repeat(43); // Synthetic fixture secret.

    @Test void requiresCanonicalNumericLoopbackAndValidToken() {
        for (String uri : List.of("http://localhost:87", "https://127.0.0.1:87",
                "http://[::1]:87", "http://127.0.0.2:87", "http://127.1:87", "http://127.0.0.1",
                "http://127.0.0.1:0", "http://127.0.0.1:65536", "http://127.0.0.1:087",
                "http://127.0.0.1:87/v1/", "http://127.0.0.1:87?x", "http://127.0.0.1:87#x",
                "http://u@127.0.0.1:87")) {
            assertThrows(IllegalArgumentException.class, () -> TripleBitClient.withToken(URI.create(uri), TOKEN));
        }
        var local = URI.create("http://127.0.0.1:87/");
        assertThrows(IllegalArgumentException.class, () -> TripleBitClient.withToken(local, null));
        assertThrows(IllegalArgumentException.class, () -> TripleBitClient.withToken(local, "short"));
        assertThrows(IllegalArgumentException.class, () -> TripleBitClient.withToken(local, "x".repeat(42) + "="));
        assertThrows(IllegalArgumentException.class, () -> TripleBitClient.withToken(local, TOKEN + "\r\n"));
        assertNotNull(TripleBitClient.withToken(local, TOKEN));
    }

    @Test void doesNotFollowRedirectsOrUseJvmProxy() throws Exception {
        var traps = new AtomicInteger();
        var received = new AtomicInteger();
        var origin = server();
        var trap = server();
        var location = new AtomicReference<String>();
        var status = new AtomicInteger();
        trap.createContext("/", e -> {
            traps.incrementAndGet();
            respond(e, 418, "{}");
        });
        origin.createContext("/target", e -> {
            traps.incrementAndGet();
            respond(e, 418, "{}");
        });
        origin.createContext("/v1/", e -> {
            if (("Bearer " + TOKEN).equals(e.getRequestHeaders().getFirst("Authorization"))
                    && !e.getRequestURI().toString().contains(TOKEN)) received.incrementAndGet();
            e.getResponseHeaders().set("Location", location.get());
            respond(e, status.get(), "{}");
        });
        origin.start();
        trap.start();
        var old = ProxySelector.getDefault();
        try {
            ProxySelector.setDefault(ProxySelector.of(trap.getAddress()));
            var client = TripleBitClient.withToken(uri(origin), Duration.ofSeconds(4), TOKEN);
            for (String target : List.of(uri(trap) + "/v1/sparql", "/target")) {
                location.set(target);
                for (int redirect : List.of(301, 302, 303, 307, 308)) {
                    status.set(redirect);
                    var get = assertThrows(ServiceException.class, client::listGraphs);
                    var post = assertThrows(ServiceException.class, () -> client.ask("ASK {}"));
                    assertEquals(redirect, get.status());
                    assertEquals(redirect, post.status());
                    assertEquals("redirect_refused", get.code());
                    assertEquals("redirect_refused", post.code());
                }
            }
            assertEquals(20, received.get());
            assertEquals(0, traps.get());
        } finally {
            ProxySelector.setDefault(old);
            origin.stop(0);
            trap.stop(0);
        }
        System.out.println("Java SDK credentials stay on the selected local origin without redirects or proxies");
    }

    @Test void doesNotExposeCredentialInResponseErrors() throws Exception {
        var origin = server();
        origin.createContext("/v1/graphs", e -> respond(e, 403,
                "{\"code\":\"forbidden-" + TOKEN + "\",\"message\":\"echo " + TOKEN + "\"}"));
        origin.createContext("/v1/sparql", e -> {
            e.getResponseHeaders().set("X-TripleBit-API-Version", "1");
            e.getResponseHeaders().set("Content-Type", "application/sparql-results+json");
            respond(e, 200, TOKEN); // Invalid JSON that a nested parser error could quote.
        });
        origin.start();
        try {
            var client = TripleBitClient.withToken(uri(origin), Duration.ofSeconds(4), TOKEN);
            var remote = assertThrows(ServiceException.class, client::listGraphs);
            assertEquals("forbidden-[redacted]", remote.code());
            assertEquals("echo [redacted]", remote.getMessage());
            var invalid = assertThrows(ServiceException.class, () -> client.select("SELECT * {}"));
            assertEquals("response_format", invalid.code());
            assertFalse(invalid.getMessage().contains(TOKEN));
            assertNull(invalid.getCause());
        } finally {
            origin.stop(0);
        }
    }

    private static HttpServer server() throws IOException {
        return HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    }

    private static URI uri(HttpServer server) {
        return URI.create("http://127.0.0.1:" + server.getAddress().getPort());
    }

    private static void respond(HttpExchange exchange, int status, String value) throws IOException {
        try (exchange) {
            exchange.getRequestBody().readAllBytes();
            byte[] body = value.getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(status, body.length);
            exchange.getResponseBody().write(body);
        }
    }
}
