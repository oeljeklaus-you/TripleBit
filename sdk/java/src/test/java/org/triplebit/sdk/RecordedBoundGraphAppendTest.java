package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.math.BigInteger;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RecordedBoundGraphAppendTest {
    static final String TOKEN = "m".repeat(43);
    static final String DATA = "<urn:a> <urn:p> \"Ω\" .";
    static final String ID = "a".repeat(32);
    static final String VERSION = "1-2";
    static final String RECEIPT = "{\"status\":\"committed\",\"request_id\":\"" + ID +
            "\",\"previous_version\":\"1-2\",\"committed_version\":\"1-3\",\"inserted\":5,\"deleted\":0}";
    record Reply(int status, String body, String version, boolean drop) {}

    @Test void strictReceiptAndSingleFixedAuthenticatedPost() throws Exception {
        var next = new AtomicReference<>(new Reply(200, RECEIPT, "1", false));
        var seen = new AtomicInteger();
        var valid = new AtomicInteger();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            try (exchange) {
                seen.incrementAndGet();
                byte[] body = exchange.getRequestBody().readAllBytes();
                if ("POST".equals(exchange.getRequestMethod()) &&
                    "/v1/recorded-append-graph".equals(exchange.getRequestURI().toString()) &&
                    ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization")) &&
                    "application/n-triples".equals(exchange.getRequestHeaders().getFirst("Content-Type")) &&
                    ID.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-ID")) &&
                    VERSION.equals(exchange.getRequestHeaders().getFirst("X-TripleBit-Write-Expect-Version")) &&
                    DATA.equals(new String(body, StandardCharsets.UTF_8))) valid.incrementAndGet();
                var response = next.get();
                if (response.drop()) return;
                exchange.getResponseHeaders().set("X-TripleBit-API-Version", response.version());
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                if (response.status()==302) exchange.getResponseHeaders().set("Location", "/wrong");
                byte[] bytes=response.body().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(response.status(),bytes.length);
                exchange.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());
            var writer=TripleBitClient.withToken(uri,TOKEN);
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).appendBoundGraphRecordedAt(DATA,ID,VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt(new byte[]{(byte)255},ID,VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt("轴".repeat(22000),ID,VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt("\ud800",ID,VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt("",ID,VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt(DATA,ID+"\n",VERSION));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraphRecordedAt(DATA,ID,"invalid-version"));
            assertEquals(0,seen.get());
            int expectedPosts = 0;
            var expected = new WriteReceipt(ID, VERSION, "1-3", BigInteger.valueOf(5), BigInteger.ZERO);
            assertEquals(expected,writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)); expectedPosts++;
            assertEquals(expected,writer.appendBoundGraphRecordedAt(DATA.getBytes(StandardCharsets.UTF_8),ID,VERSION)); expectedPosts++;
            for (String bad : new String[]{RECEIPT.replace(ID,"b".repeat(32)),RECEIPT.replace("1-2","1-1"),
                    RECEIPT.replace("1-3","1-2"),RECEIPT.replace("1-3","bad"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":true"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":-1"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":65537"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":5.0"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":5e0"),
                    RECEIPT.replace("\"inserted\":5","\"inserted\":5,\"ins\\u0065rted\":5"),
                    RECEIPT.replace("\"deleted\":0","\"deleted\":1"),
                    RECEIPT.replace("\"deleted\":0","\"deleted\":0,\"extra\":0"),
                    RECEIPT+" trailing","{}","[]"}) {
                next.set(new Reply(200,bad,"1",false));
                var e = assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                        ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION));
                assertEquals("response_format", e.causeCode()); assertEquals(ID,e.requestId());
                assertEquals(VERSION,e.expectedVersion()); assertEquals("unknown",e.writeOutcome());
                expectedPosts++;
            }
            next.set(new Reply(200,RECEIPT,"2",false));
            assertEquals("version_mismatch",assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)).causeCode()); expectedPosts++;
            next.set(new Reply(302,"{}","1",false));
            assertEquals("redirect_refused",assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)).causeCode()); expectedPosts++;
            for (var entry : java.util.Map.of("stale_write_catalog",409,"invalid_ground_batch",400,
                    "receipt_capacity",507,"storage_reserve",507,"graph_unavailable",404,
                    "write_request_conflict",409,"busy",503).entrySet()) {
                String code=entry.getKey(); int status=entry.getValue();
                String base="{\"code\":\""+code+"\",\"message\":\""+TOKEN+"\"";
                next.set(new Reply(status,base+",\"write_outcome\":\"not_committed\"}","1",false));
                var reject=assertThrows(RecordedGraphAppendRejectedException.class,
                        ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION));
                assertEquals("not_committed",reject.writeOutcome());assertEquals(code,reject.code());
                assertEquals(status,reject.status());assertEquals(ID,reject.requestId());
                assertEquals(VERSION,reject.expectedVersion());assertFalse(reject.getMessage().contains(TOKEN));
                expectedPosts++;
                for(String suffix:new String[]{"}",",\"write_outcome\":\"unknown\"}"}) {
                    next.set(new Reply(status,base+suffix,"1",false));
                    var unknown=assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                            ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION));
                    assertEquals(status>=500?"server_error":"unconfirmed_rejection",unknown.causeCode());
                    assertFalse(unknown.getMessage().contains(TOKEN)); expectedPosts++;
                }
            }
            next.set(new Reply(401,"{\"code\":\"unauthenticated\",\"message\":\""+TOKEN+"\"}","1",false));
            assertEquals("unauthenticated",assertThrows(RecordedGraphAppendRejectedException.class,
                    ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)).code()); expectedPosts++;
            next.set(new Reply(503,"{\"code\":\"recorded_append_outcome_unknown\",\"message\":\""+TOKEN+"\",\"write_outcome\":\"unknown\"}","1",false));
            assertEquals("recorded_append_outcome_unknown",assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)).causeCode()); expectedPosts++;
            next.set(new Reply(409,"{\"code\":\"stale_write_catalog\",\"message\":\"x\",\"write_outcome\":\"unknown\",\"write_outcome\":\"not_committed\"}","1",false));
            assertEquals("response_format",assertThrows(RecordedGraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)).causeCode()); expectedPosts++;
            next.set(new Reply(200,"","1",true));
            assertThrows(RecordedGraphAppendOutcomeUnknownException.class,()->writer.appendBoundGraphRecordedAt(DATA,ID,VERSION)); expectedPosts++;
            assertEquals(expectedPosts,seen.get());assertEquals(seen.get(),valid.get());
        } finally { server.stop(0); }
    }
}
