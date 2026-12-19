package org.triplebit.sdk;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.ProxySelector;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class WriteReceiptUsageTest {
    private static final String TOKEN = "m".repeat(43);
    private static final String VALID = """
            {"version":"1-5","used":1070,"limit":1024,"remaining":0}
            """;

    @Test void decodesAndRejectsInvalidResponses() throws Exception {
        var body = new AtomicReference<>(VALID);
        var origin = server();
        var requests = new AtomicInteger();
        origin.createContext("/", exchange -> {
            if (exchange.getRequestURI().toString().equals("/v1/write-receipts")
                    && exchange.getRequestMethod().equals("GET")
                    && ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization"))
                    && exchange.getRequestBody().readAllBytes().length == 0) requests.incrementAndGet();
            reply(exchange, 200, body.get());
        });
        origin.start();
        try {
            var client = TripleBitClient.withToken(uri(origin), TOKEN);
            assertEquals(new WriteReceiptUsage("1-5", BigInteger.valueOf(1070),
                    BigInteger.valueOf(1024), BigInteger.ZERO), client.writeReceiptUsage());
            var invalid = List.of("", "null", "[]", VALID + "{}", VALID.replace("1-5", TOKEN),
                    VALID.replace("1070", "-1"), VALID.replace("1070", "true"),
                    VALID.replace("1070", "1070.0"), VALID.replace("1070", "\"1070\""),
                    VALID.replace("1070", "18446744073709551616"), VALID.replace("1024", "0"),
                    VALID.replace("1070", "1000"), VALID.replace("remaining\":0", "remaining\":1"),
                    VALID.replace(",\"remaining\":0", ""), VALID.replace("1070", "1070,\"used\":1070"));
            for (String value : invalid) {
                body.set(value);
                var error = assertThrows(ServiceException.class, client::writeReceiptUsage);
                assertEquals("response_format", error.code());
                assertFalse(error.getMessage().contains(TOKEN));
                assertNull(error.getCause());
            }
            body.set(VALID + " ".repeat(4096));
            assertEquals("response_too_large", assertThrows(ServiceException.class, client::writeReceiptUsage).code());
            assertEquals(invalid.size() + 2, requests.get());
        } finally {
            origin.stop(0);
        }
    }

    @Test void doesNotUseProxyFollowRedirectsOrAcceptOtherHosts() throws Exception {
        var origin = server();
        var trap = server();
        var hits = new AtomicInteger();
        origin.createContext("/", exchange -> {
            exchange.getResponseHeaders().set("Location", uri(trap) + "/leak");
            reply(exchange, 307, "{}");
        });
        trap.createContext("/", exchange -> {
            hits.incrementAndGet();
            reply(exchange, 200, VALID);
        });
        var previous = ProxySelector.getDefault();
        origin.start();
        trap.start();
        try {
            ProxySelector.setDefault(ProxySelector.of(trap.getAddress()));
            var client = TripleBitClient.withToken(uri(origin), TOKEN);
            assertEquals("redirect_refused", assertThrows(ServiceException.class, client::writeReceiptUsage).code());
            var nonLocal = new TripleBitClient(URI.create("http://localhost:" + origin.getAddress().getPort()));
            assertThrows(IllegalArgumentException.class, nonLocal::writeReceiptUsage);
            assertEquals(0, hits.get());
        } finally {
            ProxySelector.setDefault(previous);
            origin.stop(0);
            trap.stop(0);
        }
    }

    private static HttpServer server() throws IOException {
        return HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    }

    private static URI uri(HttpServer server) {
        return URI.create("http://127.0.0.1:" + server.getAddress().getPort());
    }

    private static void reply(HttpExchange exchange, int status, String value) throws IOException {
        try (exchange) {
            byte[] data = value.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("X-TripleBit-API-Version", "1");
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, data.length == 0 ? -1 : data.length);
            if (data.length != 0) exchange.getResponseBody().write(data);
        }
    }
}
