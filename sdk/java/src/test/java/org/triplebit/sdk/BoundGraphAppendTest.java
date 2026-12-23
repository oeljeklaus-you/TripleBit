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

class BoundGraphAppendTest {
    static final String TOKEN = "m".repeat(43);
    static final String DATA = "<urn:a> <urn:p> \"Ω\" .";
    record Reply(int status, String body, String version, boolean drop) {}

    @Test void oneFixedAuthenticatedRequestAndStrictAcknowledgment() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var next = new AtomicReference<>(new Reply(200, "{\"inserted\":0}", "1", false));
        var seen = new AtomicInteger();
        var valid = new AtomicInteger();
        server.createContext("/", exchange -> {
            try (exchange) {
                seen.incrementAndGet();
                byte[] body = exchange.getRequestBody().readAllBytes();
                if ("POST".equals(exchange.getRequestMethod()) &&
                    "/v1/append-graph".equals(exchange.getRequestURI().toString()) &&
                    ("Bearer " + TOKEN).equals(exchange.getRequestHeaders().getFirst("Authorization")) &&
                    "application/n-triples".equals(exchange.getRequestHeaders().getFirst("Content-Type")) &&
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
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).appendBoundGraph(DATA));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraph(new byte[]{(byte)255}));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraph("轴".repeat(22000)));
            assertThrows(IllegalArgumentException.class,()->writer.appendBoundGraph("\ud800"));
            assertEquals(0,seen.get());
            assertEquals(BigInteger.ZERO,writer.appendBoundGraph(DATA));
            next.set(new Reply(200,"{\"inserted\":18446744073709551615}","1",false));
            assertEquals(new BigInteger("18446744073709551615"),writer.appendBoundGraph(DATA.getBytes(StandardCharsets.UTF_8)));
            for (String bad : new String[]{"{\"inserted\":true}","{\"inserted\":-1}","{\"inserted\":1.0}",
                    "{\"inserted\":18446744073709551616}","{\"inserted\":1,\"inserted\":2}",
                    "{\"inserted\":1,\"extra\":0}","{}","[]"}) {
                next.set(new Reply(200,bad,"1",false));
                assertEquals("response_format",assertThrows(GraphAppendOutcomeUnknownException.class,
                        ()->writer.appendBoundGraph(DATA)).causeCode());
            }
            next.set(new Reply(200,"{\"inserted\":1}","2",false));
            assertEquals("version_mismatch",assertThrows(GraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraph(DATA)).causeCode());
            next.set(new Reply(302,"{}","1",false));
            assertEquals("redirect_refused",assertThrows(GraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraph(DATA)).causeCode());
            next.set(new Reply(400,"{\"code\":\"invalid_ground_batch\",\"message\":\""+TOKEN+"\"}","1",false));
            var refusal=assertThrows(GraphAppendRejectedException.class,()->writer.appendBoundGraph(DATA));
            assertEquals("not_committed",refusal.writeOutcome());assertEquals("invalid_ground_batch",refusal.code());
            assertFalse(refusal.getMessage().contains(TOKEN));
            next.set(new Reply(400,"{\"code\":\"invalid_ground_batch\",\"message\":\"x\",\"write_outcome\":\"unknown\"}","1",false));
            assertEquals("unconfirmed_rejection",assertThrows(GraphAppendOutcomeUnknownException.class,
                    ()->writer.appendBoundGraph(DATA)).causeCode());
            next.set(new Reply(503,"{\"code\":\"append_outcome_unknown\",\"message\":\""+TOKEN+"\"}","1",false));
            var unknown=assertThrows(GraphAppendOutcomeUnknownException.class,()->writer.appendBoundGraph(DATA));
            assertEquals("append_outcome_unknown",unknown.causeCode());
            assertEquals("unknown",unknown.writeOutcome());
            assertFalse(unknown.getMessage().contains(TOKEN));
            next.set(new Reply(200,"","1",true));
            assertThrows(GraphAppendOutcomeUnknownException.class,()->writer.appendBoundGraph(DATA));
            assertEquals(16,seen.get());
            assertEquals(seen.get(),valid.get());
        } finally { server.stop(0); }
    }
}
