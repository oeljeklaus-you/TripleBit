package org.triplebit.sdk;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.SocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

final class EvidenceTest {
    private static final EvidenceQuery QUERY = new EvidenceQuery(
            "urn:example:docs", "轴承", "public", "urn:example:related", 1, 4, 2);
    private static final String RESPONSE = """
            {"version":"2-10","graph":"<urn:example:docs>","hits":[{
              "resource":"<urn:example:hit>","score":0.5,"text_rank":1,"vector_rank":0,"cosine":null,
              "text":{"subject":"<urn:example:hit>","predicate":"<urn:example:label>","object":"\\\"轴承\\\"","depth":0},
              "embedding":null,"edges":[
                {"subject":"<urn:example:hit>","predicate":"<urn:example:related>","object":"<urn:example:one>","depth":1},
                {"subject":"<urn:example:one>","predicate":"<urn:example:related>","object":"<urn:example:two>","depth":2}],
              "paths":[{"target":"<urn:example:two>","edge_indices":[0,1]}],
              "source":{"state":"complete","reason":null,"document":"<urn:example:doc>","revision":"r1",
                "representation":"<urn:example:content>","start":1,"end":3,"quote":"😀轴"}}]}
            """;

    private static EvidenceResult read(String response) throws ServiceException {
        return EvidenceJson.read(response.getBytes(StandardCharsets.UTF_8), QUERY);
    }

    @Test void preservesOriginalWitnessesAndUnicodeCodePointOffsets() throws Exception {
        var result = read(RESPONSE);
        assertEquals("2-10", result.version());
        var h = result.hits().get(0);
        assertEquals("😀轴", h.source().quote());
        assertEquals(2, h.source().end() - h.source().start());
        assertEquals("<urn:example:doc>", h.source().document());
        assertEquals(h.edges(), h.paths().get(0).edges());
        assertEquals(List.of(0, 1), h.paths().get(0).edgeIndices());
        assertThrows(UnsupportedOperationException.class, () -> h.paths().get(0).edges().clear());
        assertThrows(UnsupportedOperationException.class, () -> result.hits().clear());
    }

    @Test void refusesMisScopedMalformedAndInventedEvidence() {
        for (String wrong : List.of(
                RESPONSE.replace("\"graph\":\"<urn:example:docs>\"", "\"graph\":null"),
                RESPONSE.replace("\"2-10\"", "\"wrong-pin\""),
                RESPONSE.replace("\"edge_indices\":[0,1]", "\"edge_indices\":[1,0]"),
                RESPONSE.replace("\"edge_indices\":[0,1]", "\"edge_indices\":[0,9]"),
                RESPONSE.replace("\"end\":3", "\"end\":4"),
                RESPONSE.replace("\"state\":\"complete\"", "\"state\":\"missing\""),
                RESPONSE.replace("\"vector_rank\":0", "\"vector_rank\":1"),
                RESPONSE.replace("\"score\":0.5", "\"score\":1e400"),
                RESPONSE.replace("\"graph\":", "\"graph\":null,\"graph\":"),
                RESPONSE + "{}")) {
            var ex = assertThrows(ServiceException.class, () -> read(wrong), wrong);
            assertEquals("response_format", ex.code());
        }
    }

    @Test void preservesIndependentModalitiesAndRejectsFabricatedRanks() throws Exception {
        String embedding = """
                {"subject":"<urn:example:hit>","predicate":"<urn:example:embedding>","object":"orig","depth":0}""";
        String hybridWire = RESPONSE.replace("\"vector_rank\":0", "\"vector_rank\":1")
                .replace("\"cosine\":null", "\"cosine\":0.75")
                .replace("\"embedding\":null", "\"embedding\":" + embedding);
        var hybrid = EvidenceQuery.hybrid(QUERY.graph(), QUERY.text(), List.of(1.0, 0.0));
        var expand = new EvidenceQuery(hybrid.graph(), hybrid.text(), null, QUERY.expand(), 1, 4, 2,
                hybrid.vector(), 1, 0);
        var h = EvidenceJson.read(hybridWire.getBytes(StandardCharsets.UTF_8), expand).hits().get(0);
        assertEquals(1, h.textRank());
        assertEquals(1, h.vectorRank());
        assertEquals(0.75, h.cosine());
        assertEquals("<urn:example:embedding>", h.embedding().predicate());

        // A hybrid result may contain a vector-only hit. A vector-only request
        // must not present one with a text rank, even if the RDF text is known.
        String vectorOnly = hybridWire.lines()
                .map(line -> line.stripLeading().startsWith("\"text\":") ? "\"text\":null," : line)
                .reduce((a, b) -> a + "\n" + b).orElseThrow().replace("\"text_rank\":1", "\"text_rank\":0");
        var v = EvidenceJson.read(vectorOnly.getBytes(StandardCharsets.UTF_8), expand).hits().get(0);
        assertNull(v.text());
        assertEquals(0, v.textRank());
        var vectorQuery = new EvidenceQuery(QUERY.graph(), "", null, QUERY.expand(), 1, 4, 2,
                List.of(1.0, 0.0), 1, 0);
        assertEquals(1, EvidenceJson.read(vectorOnly.getBytes(StandardCharsets.UTF_8), vectorQuery)
                .hits().get(0).vectorRank());
        assertThrows(ServiceException.class, () -> EvidenceJson.read(hybridWire.getBytes(StandardCharsets.UTF_8), vectorQuery));

        for (String wrong : List.of(hybridWire.replace("\"vector_rank\":1", "\"vector_rank\":2"),
                hybridWire.replace("\"cosine\":0.75", "\"cosine\":1e400"),
                hybridWire.replace("\"cosine\":0.75", "\"cosine\":1.25"),
                hybridWire.replace("\"embedding\":" + embedding, "\"embedding\":null"),
                hybridWire.replace("\"embedding\":" + embedding,
                        "\"embedding\":" + embedding.replace("<urn:example:hit>", "<urn:example:other>")),
                hybridWire.replace("\"vector_rank\":1", "\"vector_rank\":0"))) {
            var error = assertThrows(ServiceException.class,
                    () -> EvidenceJson.read(wrong.getBytes(StandardCharsets.UTF_8), expand), wrong);
            assertEquals("response_format", error.code());
        }
    }

    @Test void boundsAndSnapshotsVectorRequestsBeforeTheyReachTransport() throws Exception {
        var source = new ArrayList<>(List.of(1.0, 0.0));
        var request = new EvidenceQuery(null, "", "eligible", null, 2, 0, 0, source, 16, 500);
        source.set(0, 9.0);
        assertEquals(List.of(1.0, 0.0), request.vector());
        assertThrows(UnsupportedOperationException.class, () -> request.vector().clear());
        String wire = new String(EvidenceJson.request(request), StandardCharsets.UTF_8);
        assertTrue(wire.contains("\"vector\":[1.0,0.0]"));
        assertTrue(wire.contains("\"candidates\":16"));
        assertTrue(wire.contains("\"vector_budget\":500"));
        for (List<Double> invalid : List.of(List.<Double>of(), List.of(0.0, -0.0),
                List.of(Double.NaN), List.of(Double.POSITIVE_INFINITY), List.of(Double.MAX_VALUE),
                List.of(Double.MIN_VALUE), List.of(1.0, Double.MIN_VALUE), Arrays.asList(1.0, null),
                Collections.nCopies(4097, 1.0))) {
            assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.vector(null, invalid));
        }
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.vector(null, null));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.hybrid(null, " ", List.of(1.0)));
        assertThrows(IllegalArgumentException.class,
                () -> new EvidenceQuery(null, "x", null, null, 2, 0, 0, List.of(1.0), 1, 0));
        assertThrows(IllegalArgumentException.class,
                () -> new EvidenceQuery(null, "", null, null, 1, 0, 0, List.of(1.0), 1, 100_001));
        assertFalse(new String(EvidenceJson.request(QUERY), StandardCharsets.UTF_8).contains("\"vector\""));
    }

    @Test void validatesLocalRequestAndPreservesDefaultGraphNull() throws Exception {
        String body = new String(EvidenceJson.request(EvidenceQuery.keyword(null, "轴承")), StandardCharsets.UTF_8);
        assertTrue(body.contains("\"graph\":null"));
        assertTrue(body.contains("\"text\":\"轴承\""));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.keyword("<urn:x>", "x"));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.keyword("urn:x", " "));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.keyword("urn:x", "é".repeat(4097)));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.keyword(null, "\ud800"));
        assertThrows(IllegalArgumentException.class, () -> new EvidenceQuery(null, "x", "a/b", null, 1, 0, 0));
        assertThrows(IllegalArgumentException.class, () -> new EvidenceQuery(null, "x", null, null, 1, 1, 0));
        assertThrows(IllegalArgumentException.class, () -> EvidenceQuery.keyword("urn:x\n", "x"));
        for (String uri : List.of("http://localhost:12345", "https://127.0.0.1:12345", "http://127.0.0.1:12345/sub")) {
            var c = new TripleBitClient(URI.create(uri));
            assertThrows(IllegalArgumentException.class, () -> c.retrieve(QUERY));
        }
        var authenticated = TripleBitClient.withToken(URI.create("http://127.0.0.1:12345"), "A".repeat(43));
        assertThrows(IllegalArgumentException.class, () -> authenticated.retrieve(QUERY));
    }

    @Test void localTransportNeverUsesProxyOrRedirectAndBoundsResponse() throws Exception {
        var server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
        int port = server.getAddress().getPort();
        var contents = new AtomicReference<>(RESPONSE.getBytes(StandardCharsets.UTF_8));
        var status = new AtomicInteger(200);
        var captures = new AtomicReference<String>();
        var redirects = new AtomicInteger();
        server.createContext("/v1/retrieve", exchange -> {
            try (exchange) {
                assertEquals("POST", exchange.getRequestMethod());
                assertNull(exchange.getRequestHeaders().getFirst("Authorization"));
                assertEquals("application/json", exchange.getRequestHeaders().getFirst("Content-Type"));
                captures.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
                var response = contents.get();
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.getResponseHeaders().add("X-TripleBit-API-Version", "1");
                if (status.get() == 307) exchange.getResponseHeaders().add("Location", "/forbidden");
                exchange.sendResponseHeaders(status.get(), 0); // chunked: no Content-Length
                exchange.getResponseBody().write(response);
            } catch (IOException expectedClientCancellation) {
                // The bounded subscriber intentionally cancels the oversized body.
            }
        });
        server.createContext("/forbidden", exchange -> {
            try (exchange) {
                redirects.incrementAndGet();
                exchange.sendResponseHeaders(204, -1);
            }
        });
        ProxySelector original = ProxySelector.getDefault();
        var proxyCalls = new AtomicInteger();
        ProxySelector.setDefault(new ProxySelector() {
            @Override public List<Proxy> select(URI uri) {
                proxyCalls.incrementAndGet();
                return List.of(new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", 1)));
            }
            @Override public void connectFailed(URI uri, SocketAddress addr, IOException error) { }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:" + port));
            assertEquals(1, client.retrieve(QUERY).hits().size());
            assertTrue(captures.get().contains("\"filter\":\"public\""));
            status.set(409);
            contents.set("{\"code\":\"stale_evidence\",\"message\":\"refresh indexes\"}".getBytes(StandardCharsets.UTF_8));
            var stale = assertThrows(ServiceException.class, () -> client.retrieve(QUERY));
            assertEquals(409, stale.status());
            assertEquals("stale_evidence", stale.code());
            status.set(307);
            contents.set("{}".getBytes(StandardCharsets.UTF_8));
            assertEquals(307, assertThrows(ServiceException.class, () -> client.retrieve(QUERY)).status());
            assertEquals(0, redirects.get());
            assertEquals(0, proxyCalls.get());
            status.set(200);
            contents.set(new byte[1024 * 1024 + 1]);
            assertEquals("response_too_large", assertThrows(ServiceException.class, () -> client.retrieve(QUERY)).code());
        } finally {
            server.stop(0);
            ProxySelector.setDefault(original);
        }
    }
}
