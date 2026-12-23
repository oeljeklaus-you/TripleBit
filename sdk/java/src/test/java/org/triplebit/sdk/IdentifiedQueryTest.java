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
}
