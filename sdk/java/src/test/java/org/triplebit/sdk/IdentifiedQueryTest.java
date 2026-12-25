package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import java.net.URI;
import java.net.InetSocketAddress;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.nio.charset.StandardCharsets;
import com.sun.net.httpserver.HttpServer;

class IdentifiedQueryTest {
    @Test void exactIdScopeAndStrictProblem() throws Exception {
        var count=new AtomicInteger();
        var path=new AtomicReference<String>();
        var id=new AtomicReference<String>();
        var body=new AtomicReference<>("{\"head\":{},\"boolean\":true}");
        var media=new AtomicReference<>("application/sparql-results+json");
        var status=new AtomicInteger(200);
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",exchange->{
            try(exchange){
                path.set(exchange.getRequestURI().toString());
                id.set(exchange.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
                if(exchange.getRequestMethod().equals("POST")&&
                    new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8).equals("ASK {}"))count.incrementAndGet();
                exchange.getResponseHeaders().set("X-TripleBit-API-Version","1");
                exchange.getResponseHeaders().set("Content-Type",media.get());
                byte[] bytes=body.get().getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(status.get(),bytes.length);
                exchange.getResponseBody().write(bytes);
            }
        });
        server.start();
        try{
            var client=new TripleBitClient(URI.create("http://127.0.0.1:"+server.getAddress().getPort()));
            assertTrue(client.askWithId("ASK {}",new ReadDataset(List.of("urn:scope"),List.of()),"scope-A"));
            assertEquals("/v1/sparql?default-graph-uri=urn%3Ascope",path.get());
            assertEquals("scope-A",id.get());
            assertTrue(client.askWithId("ASK {}","scope-B"));
            assertEquals("/v1/sparql",path.get());
            for(String bad:new String[]{"","x/y","x\n","a".repeat(65),null})
                assertThrows(IllegalArgumentException.class,()->client.askWithId("ASK {}",bad));
            assertEquals(2,count.get());
            status.set(409);media.set("application/json");body.set("{\"code\":\"duplicate_query\",\"message\":\"synthetic secret\"}");
            var e=assertThrows(ServiceException.class,()->client.askWithId("ASK {}","a"));
            assertEquals("duplicate_query",e.code());assertEquals(409,e.status());assertFalse(e.getMessage().contains("synthetic secret"));
            for(String bad:new String[]{"{\"code\":\"duplicate_query\",\"code\":\"query_cancelled\",\"message\":\"x\"}","{\"code\":\"duplicate_query\"}","null","{"}){
                body.set(bad);
                assertEquals("response_format",assertThrows(ServiceException.class,()->client.askWithId("ASK {}","a")).code());
            }
            status.set(504);body.set("{\"code\":\"timeout\",\"message\":\"x\"}");
            assertEquals("timeout",assertThrows(ServiceException.class,()->client.askWithId("ASK {}","a")).code());
            var wrong=new TripleBitClient(URI.create("http://localhost:"+server.getAddress().getPort()));
            assertThrows(IllegalArgumentException.class,()->wrong.askWithId("ASK {}","a"));
        }finally{server.stop(0);}
    }

    @Test void graphDocumentUsesExactScopeAndRejectsMalformedResponses() throws Exception {
        var count = new AtomicInteger();
        var body = new AtomicReference<>("<urn:s> <urn:p> \"轴😀\" .\n".getBytes(StandardCharsets.UTF_8));
        var media = new AtomicReference<>("application/n-triples");
        var status = new AtomicInteger(200);
        var path = new AtomicReference<String>();
        var id = new AtomicReference<String>();
        var accept = new AtomicReference<String>();
        var type = new AtomicReference<String>();
        var method = new AtomicReference<String>();
        var payload = new AtomicReference<String>();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }";
        server.createContext("/", exchange -> {
            try (exchange) {
                count.incrementAndGet();
                path.set(exchange.getRequestURI().toString());
                id.set(exchange.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
                accept.set(exchange.getRequestHeaders().getFirst("Accept"));
                type.set(exchange.getRequestHeaders().getFirst("Content-Type"));
                method.set(exchange.getRequestMethod());
                payload.set(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
                exchange.getResponseHeaders().set("X-TripleBit-API-Version","1");
                exchange.getResponseHeaders().set("Content-Type",media.get());
                if (status.get() == 302) exchange.getResponseHeaders().set("Location","/redirect-trap");
                byte[] bytes = body.get();
                exchange.sendResponseHeaders(status.get(),bytes.length);
                exchange.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var client = new TripleBitClient(URI.create("http://127.0.0.1:"+server.getAddress().getPort()));
            var scope = new ReadDataset(List.of("urn:scope%2F+&name#轴"),List.of("urn:named"));
            assertEquals("<urn:s> <urn:p> \"轴😀\" .\n", client.graphWithId(query,scope,"graph-A"));
            assertEquals("/v1/sparql?default-graph-uri=urn%3Ascope%252F%2B%26name%23%E8%BD%B4&named-graph-uri=urn%3Anamed",path.get());
            assertEquals("graph-A",id.get());
            assertEquals(query,payload.get());
            assertEquals("POST",method.get());
            assertEquals("application/n-triples",accept.get());
            assertEquals("application/sparql-query",type.get());
            body.set(new byte[0]);
            assertEquals("",client.graphWithId(query,"graph-B"));
            assertEquals("/v1/sparql",path.get());
            for (String bad : new String[]{"","x/y","x\n","a".repeat(65),null}) {
                assertThrows(IllegalArgumentException.class,()->client.graphWithId(query,bad));
            }
            assertEquals(2,count.get());
            body.set(new byte[]{(byte)0xC0,(byte)0xAF});
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphWithId(query,"graph-C")).code());
            body.set("[]".getBytes(StandardCharsets.UTF_8));
            media.set("application/sparql-results+json");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphWithId(query,"graph-D")).code());
            media.set("application/n-triples");
            body.set(new byte[0]);
            status.set(302);
            assertEquals("redirect_refused",assertThrows(ServiceException.class,()->client.graphWithId(query,"graph-E")).code());
            assertEquals(5,count.get()); // no hidden redirect or retry
            status.set(406);
            media.set("application/json");
            body.set("{\"code\":\"not_acceptable\",\"message\":\"synthetic secret\"}".getBytes(StandardCharsets.UTF_8));
            var problem=assertThrows(ServiceException.class,()->client.graphWithId(query,"graph-F"));
            assertEquals("not_acceptable",problem.code());
            assertEquals(406,problem.status());
            assertFalse(problem.getMessage().contains("synthetic secret"));
            status.set(200);
            media.set("application/n-triples");
            body.set(new byte[16*1024*1024+1]);
            assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.graphWithId(query,"graph-G")).code());
            var remote = new TripleBitClient(URI.create("http://localhost:"+server.getAddress().getPort()));
            assertThrows(IllegalArgumentException.class,()->remote.graphWithId(query,"graph-H"));
            assertEquals(7,count.get());
        } finally { server.stop(0); }
    }
}
