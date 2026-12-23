package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;

class ActiveQueryTest {
    static final String GOOD = """
            {"queries":[{"id":"a","state":"queued","elapsed_ms":18446744073709551615},
                        {"id":"b","state":"cancelling","elapsed_ms":0}]}
            """;
    static List<ActiveQuery> read(String text) throws ServiceException {
        return Results.activeQueries(text.getBytes(StandardCharsets.UTF_8));
    }
    @Test void exactImmutableRows() throws ServiceException {
        var rows=read(GOOD);
        assertEquals(List.of(new ActiveQuery("a","queued",new BigInteger("18446744073709551615")),
                new ActiveQuery("b","cancelling",BigInteger.ZERO)),rows);
        assertThrows(UnsupportedOperationException.class,()->rows.clear());
        assertEquals(List.of(),read("{\"queries\":[]}"));
    }
    @Test void localWireAndExactCancellation() throws Exception {
        var body = new java.util.concurrent.atomic.AtomicReference<>(GOOD);
        var status = new java.util.concurrent.atomic.AtomicInteger(200);
        var api = new java.util.concurrent.atomic.AtomicReference<>("1");
        var calls = new java.util.concurrent.atomic.AtomicInteger();
        var token = "a".repeat(43);
        var server = com.sun.net.httpserver.HttpServer.create(new java.net.InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            try (exchange) {
                if (("Bearer " + token).equals(exchange.getRequestHeaders().getFirst("Authorization"))
                        && exchange.getRequestBody().readAllBytes().length == 0
                        && (exchange.getRequestMethod().equals("GET") && exchange.getRequestURI().toString().equals("/v1/queries")
                            || exchange.getRequestMethod().equals("DELETE") && exchange.getRequestURI().toString().equals("/v1/queries/a"))) {
                    calls.incrementAndGet();
                }
                exchange.getResponseHeaders().set("X-TripleBit-API-Version", api.get());
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                byte[] bytes = body.get().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(status.get(), bytes.length == 0 ? -1 : bytes.length);
                if (bytes.length > 0) exchange.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var client = TripleBitClient.withToken(java.net.URI.create("http://127.0.0.1:" + server.getAddress().getPort()), token);
            assertEquals(read(GOOD), client.listQueries());
            assertEquals(1, calls.get());
            status.set(204);body.set("");
            client.cancelQuery("a");
            assertEquals(2, calls.get());
            for (String invalid : new String[]{"", "a/b", "a?b", "../x", "a".repeat(65), "a\n"}) {
                assertThrows(IllegalArgumentException.class, () -> client.cancelQuery(invalid));
            }
            assertEquals(2, calls.get());
            status.set(404);body.set("{\"code\":\"unknown_query\",\"message\":\"gone\"}");
            assertEquals("unknown_query",assertThrows(ServiceException.class,()->client.cancelQuery("a")).code());
            status.set(204);body.set("");api.set("2");
            assertEquals("version_mismatch",assertThrows(ServiceException.class,()->client.cancelQuery("a")).code());
            status.set(200);api.set("1");body.set(GOOD);
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.cancelQuery("a")).code());
            var wrong = new TripleBitClient(java.net.URI.create("http://localhost:" + server.getAddress().getPort()));
            assertThrows(IllegalArgumentException.class, wrong::listQueries);
            assertThrows(IllegalArgumentException.class, () -> wrong.cancelQuery("a"));
        } finally { server.stop(0); }
    }

    @Test void malformedRowsAreNotSilentlyAccepted() {
        for(String bad: new String[]{GOOD.replace("18446744073709551615","18446744073709551616"),
                GOOD.replace("18446744073709551615","1.0"),GOOD.replace("18446744073709551615","-1"),
                GOOD.replace("18446744073709551615","true"),GOOD.replace("queued","other"),
                GOOD.replace("\"id\":\"a\"","\"id\":\"a/b\""),GOOD.replace("\"id\":\"b\"","\"id\":\"a\""),
                GOOD.replace("\"id\":\"b\"","\"id\":\"0\""),GOOD.replace("\"state\":\"queued\"","\"state\":\"queued\",\"state\":\"running\""),
                GOOD.replace("\"elapsed_ms\":0","\"elapsed_ms\":0,\"text\":\"x\""),"null","{}"}) {
            assertEquals("response_format",assertThrows(ServiceException.class,()->read(bad)).code());
        }
    }
}
