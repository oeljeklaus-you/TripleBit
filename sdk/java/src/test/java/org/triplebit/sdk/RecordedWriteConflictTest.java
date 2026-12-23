package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RecordedWriteConflictTest {
    private static final String TOKEN = "m".repeat(43);
    private static final String ID = "a".repeat(32);
    private static final String BODY = "INSERT DATA { <urn:s> <urn:p> <urn:o> }";
    private static final String CONFLICT = "{\"code\":\"conflict\",\"message\":\"" + TOKEN + "\"";
    private static final String PROOF = ",\"write_outcome\":\"not_committed\"}";

    @Test void onlyConfirmedAttemptBecomesTypedAndClientNeverRetries() throws Exception {
        var origin = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var problem = new AtomicReference<>(CONFLICT + PROOF);
        var status = new AtomicInteger(409);
        var requests = new AtomicInteger();
        var validRequests = new AtomicInteger();
        var advertiseV1 = new AtomicReference<>(true);
        origin.createContext("/v1/sparql", exchange -> {
            try (exchange) {
                requests.incrementAndGet();
                if (exchange.getRequestMethod().equals("POST")
                        && ID.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-ID"))
                        && ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization"))
                        && BODY.equals(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8))) {
                    validRequests.incrementAndGet();
                }
                if (advertiseV1.get()) exchange.getResponseHeaders().set("X-TripleBit-API-Version", "1");
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                byte[] bytes = problem.get().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(status.get(), bytes.length);
                exchange.getResponseBody().write(bytes);
            }
        });
        origin.start();
        try {
            var url = URI.create("http://127.0.0.1:" + origin.getAddress().getPort());
            var client = TripleBitClient.withToken(url, TOKEN);
            var confirmed = assertThrows(RecordedWriteConflictException.class, () -> client.updateRecorded(BODY, ID));
            assertEquals(ID, confirmed.requestId());
            assertEquals(409, confirmed.status());
            assertEquals("conflict", confirmed.code());
            assertFalse(confirmed.getMessage().contains(TOKEN));
            assertEquals(1, requests.get());

            problem.set(CONFLICT + "}");
            assertEquals(ServiceException.class,
                    assertThrows(ServiceException.class, () -> client.updateRecorded(BODY, ID)).getClass());
            problem.set(CONFLICT.replace("conflict", "write_request_mismatch") + PROOF);
            assertEquals("write_request_mismatch",
                    assertThrows(ServiceException.class, () -> client.updateRecorded(BODY, ID)).code());
            problem.set(CONFLICT + PROOF);
            advertiseV1.set(false);
            assertEquals(ID,
                    assertThrows(WriteOutcomeUnknownException.class, () -> client.updateRecorded(BODY, ID)).requestId());
            advertiseV1.set(true);
            status.set(500);
            assertEquals(ID,
                    assertThrows(WriteOutcomeUnknownException.class, () -> client.updateRecorded(BODY, ID)).requestId());
            for (var pair : java.util.Map.of(507,"storage_reserve", 503,"storage_probe_unavailable").entrySet()) {
                status.set(pair.getKey());
                String prefix = CONFLICT.replace("conflict", pair.getValue());
                problem.set(prefix + PROOF);
                var refusal = assertThrows(ServiceException.class, () -> client.updateRecorded(BODY, ID));
                assertEquals(pair.getValue(), refusal.code());
                assertTrue(refusal.confirmedPrecommitRefusal());
                problem.set(prefix + "}");
                assertEquals(ID, assertThrows(WriteOutcomeUnknownException.class,
                        () -> client.updateRecorded(BODY, ID)).requestId());
                problem.set(prefix + ",\"write_outcome\":\"unknown\"" + PROOF);
                assertEquals(ID, assertThrows(WriteOutcomeUnknownException.class,
                        () -> client.updateRecorded(BODY, ID)).requestId());
            }
            assertEquals(11, requests.get());
            assertEquals(11, validRequests.get());
        } finally {
            origin.stop(0);
        }
    }
    @Test void fencedWriteSendsOriginalPinOnceAndDoesNotTrustUnprovedStaleError() throws Exception {
        final String pin = "123-456";
        var origin = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var problem = new AtomicReference<>(CONFLICT.replace("conflict", "stale_write_catalog") + PROOF);
        var status = new AtomicInteger(409);
        var requests = new AtomicInteger();
        var valid = new AtomicInteger();
        origin.createContext("/v1/", exchange -> {
            try (exchange) {
                requests.incrementAndGet();
                if (exchange.getRequestMethod().equals("POST")
                        && exchange.getRequestURI().toString().equals("/v1/recorded-sparql")
                        && ID.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-ID"))
                        && pin.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-Expect-Version"))
                        && ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization"))
                        && BODY.equals(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8))) {
                    valid.incrementAndGet();
                }
                exchange.getResponseHeaders().set("X-TripleBit-API-Version", "1");
                if (status.get() == 204) {
                    exchange.sendResponseHeaders(204, -1);
                } else {
                    exchange.getResponseHeaders().set("Content-Type", "application/json");
                    byte[] bytes = problem.get().getBytes(StandardCharsets.UTF_8);
                    exchange.sendResponseHeaders(status.get(), bytes.length);
                    exchange.getResponseBody().write(bytes);
                }
            }
        });
        origin.start();
        try {
            var client = TripleBitClient.withToken(
                    URI.create("http://127.0.0.1:" + origin.getAddress().getPort()), TOKEN);
            for (String bad : new String[]{null, "", "x", "1-2\r\n", "1".repeat(21)+"-1"}) {
                assertThrows(IllegalArgumentException.class, () -> client.updateRecordedAt(BODY, ID, bad));
            }
            assertEquals(0, requests.get());
            var stale = assertThrows(ServiceException.class, () -> client.updateRecordedAt(BODY, ID, pin));
            assertEquals("stale_write_catalog", stale.code());
            assertTrue(stale.confirmedPrecommitRefusal());
            assertFalse(stale.getMessage().contains(TOKEN));
            problem.set(CONFLICT.replace("conflict", "stale_write_catalog") + "}");
            assertEquals(ID, assertThrows(WriteOutcomeUnknownException.class,
                    () -> client.updateRecordedAt(BODY, ID, pin)).requestId());
            problem.set(CONFLICT + PROOF);
            assertEquals(ID, assertThrows(RecordedWriteConflictException.class,
                    () -> client.updateRecordedAt(BODY, ID, pin)).requestId());
            status.set(204);
            client.updateRecordedAt(BODY, ID, pin);
            assertEquals(4, requests.get());
            assertEquals(4, valid.get());
        } finally {
            origin.stop(0);
        }
    }

}
