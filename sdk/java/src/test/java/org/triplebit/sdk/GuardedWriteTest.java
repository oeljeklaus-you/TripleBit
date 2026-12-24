package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class GuardedWriteTest {
    private static final String TOKEN = "m".repeat(43), ID = "a".repeat(32), VERSION = "1-2";
    private static final String BODY = "INSERT DATA { <urn:s> <urn:p> <urn:o> }";
    private static final String GOOD = """
        {"status":"committed","request_id":"%s","previous_version":"1-2","committed_version":"3-4",
         "inserted":18446744073709551615,"deleted":0}
        """.formatted(ID);
    private static final String BAD = """
        {"status":"rejected","request_id":"%s","version":"1-2","data_graph":null,"shapes_graph":"urn:rules",
         "shacl_conforms":false,"results":[{"shape":"<urn:r>","focus":"<urn:f>","path":"<urn:p>",
         "constraint":"minCount","count":0,"bound":1,"messages":["\\"必填\\"@zh"]}]}
        """.formatted(ID);

    @Test void exactReceiptAndRejectionDecoder() throws Exception {
        var result = (GuardedWriteCommitted) Results.guardedWriteResult(GOOD.getBytes(StandardCharsets.UTF_8), ID, VERSION, null, "urn:rules");
        assertEquals(new BigInteger("18446744073709551615"), result.receipt().inserted());
        assertTrue(result.shaclConforms());
        var refused = (GuardedWriteRejection) Results.guardedWriteResult(BAD.getBytes(StandardCharsets.UTF_8), ID, VERSION, null, "urn:rules");
        assertFalse(refused.shaclConforms());
        assertEquals(ID, refused.requestId());
        assertEquals(List.of("\"必填\"@zh"), refused.report().results().get(0).messages());
        for (String malformed : List.of(
            GOOD.replace("18446744073709551615","18446744073709551616"),
            GOOD.replace("\"deleted\":0","\"deleted\":true"),
            GOOD.replace("\"deleted\":0","\"deleted\":0,\"deleted\":0"),
            GOOD.replace("\"previous_version\":\"1-2\"","\"previous_version\":\"3-4\""),
            GOOD.replace(ID,"b".repeat(32)), BAD.replace("\"data_graph\":null","\"data_graph\":\"urn:other\""),
            BAD.replace("\"shacl_conforms\":false","\"shacl_conforms\":true"),
            BAD.replace("\"shapes_graph\":\"urn:rules\"","\"shapes_graph\":\"urn:other\""),
            BAD.replace("\"status\":\"rejected\"","\"status\":\"rejected\",\"inserted\":0")))
            assertThrows(ServiceException.class, () -> Results.guardedWriteResult(malformed.getBytes(StandardCharsets.UTF_8), ID, VERSION, null, "urn:rules"));
    }

    @Test void singlePostAndTypedPrecommitVersusUnknown() throws Exception {
        var origin = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var response = new AtomicReference<>(GOOD);
        var status = new AtomicInteger(200);
        var seen = new AtomicInteger();
        var valid = new AtomicInteger();
        origin.createContext("/v1/guarded-recorded-sparql", exchange -> {
            try (exchange) {
                seen.incrementAndGet();
                if (exchange.getRequestMethod().equals("POST")
                        && exchange.getRequestURI().toString().equals("/v1/guarded-recorded-sparql?data=DEFAULT&shapes=urn%3Arules")
                        && ID.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-ID"))
                        && VERSION.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-Expect-Version"))
                        && ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization"))
                        && BODY.equals(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8))) valid.incrementAndGet();
                exchange.getResponseHeaders().set("X-TripleBit-API-Version", "1");
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                byte[] bytes = response.get().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(status.get(), bytes.length);
                exchange.getResponseBody().write(bytes);
            }
        });
        origin.start();
        try {
            var service = URI.create("http://127.0.0.1:" + origin.getAddress().getPort());
            var client = TripleBitClient.withToken(service, TOKEN);
            assertInstanceOf(GuardedWriteCommitted.class, client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            response.set(BAD);
            assertInstanceOf(GuardedWriteRejection.class, client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            response.set(GOOD.replace("\"deleted\":0","\"deleted\":true"));
            var badReceipt = assertThrows(WriteOutcomeUnknownException.class,
                    () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            assertEquals(ID, badReceipt.requestId());
            for (String error : List.of("guarded_write_timeout", "guarded_write_unknown", "busy", "stale_write_catalog")) {
                status.set(error.equals("busy") ? 503 : error.equals("stale_write_catalog") ? 409 : error.equals("guarded_write_timeout") ? 504 : 500);
                response.set("{\"code\":\"" + error + "\",\"message\":\"" + TOKEN + "\",\"write_outcome\":\"unknown\"}");
                var uncertain = assertThrows(WriteOutcomeUnknownException.class,
                    () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
                assertEquals(ID, uncertain.requestId());
                assertFalse(uncertain.toString().contains(TOKEN));
                assertFalse(uncertain.getCause().toString().contains(TOKEN));
            }
            status.set(409);
            response.set("{\"code\":\"stale_write_catalog\",\"message\":\"" + TOKEN + "\"}");
            assertThrows(WriteOutcomeUnknownException.class, () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            response.set("{\"code\":\"stale_write_catalog\",\"message\":\"" + TOKEN + "\",\"write_outcome\":\"not_committed\"}");
            var stale = assertThrows(ServiceException.class, () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            assertTrue(stale.confirmedPrecommitRefusal());
            assertFalse(stale.getMessage().contains(TOKEN));
            for (String code : List.of("storage_reserve","storage_probe_unavailable")) {
                status.set(code.equals("storage_reserve")?507:503);
                response.set("{\"code\":\"" + code + "\",\"message\":\"" + TOKEN + "\"}");
                assertThrows(WriteOutcomeUnknownException.class, () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
                response.set("{\"code\":\"" + code + "\",\"message\":\"" + TOKEN + "\",\"write_outcome\":\"not_committed\"}");
                var refused = assertThrows(ServiceException.class, () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
                assertEquals(code, refused.code());
                assertTrue(refused.confirmedPrecommitRefusal());
            }
            assertEquals(13, seen.get());
            assertEquals(13, valid.get());
            assertThrows(IllegalArgumentException.class, () -> client.updateRecordedValidatedAt(BODY, ID, VERSION, "urn:rules", "urn:rules"));
            assertThrows(IllegalArgumentException.class, () -> client.updateRecordedValidatedAt(BODY, ID, "bad", "DEFAULT", "urn:rules"));
            assertThrows(IllegalArgumentException.class, () -> client.updateRecordedValidatedAt("\ud800", ID, VERSION, "DEFAULT", "urn:rules"));
            assertThrows(IllegalArgumentException.class, () -> client.updateRecordedValidatedAt("x".repeat(1048577), ID, VERSION, "DEFAULT", "urn:rules"));
            assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(service).updateRecordedValidatedAt(BODY, ID, VERSION, "DEFAULT", "urn:rules"));
            assertEquals(13, seen.get());
        } finally { origin.stop(0); }
    }
}
