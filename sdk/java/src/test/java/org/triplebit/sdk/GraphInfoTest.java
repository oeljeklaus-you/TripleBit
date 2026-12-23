package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import com.sun.net.httpserver.HttpServer;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

class GraphInfoTest {
    @Test void strictGraphReceiptAndTypedFailures() throws Exception {
        String token="x".repeat(43);
        String good="{\"scope\":\"single_graph\",\"version\":\"1-2\",\"graph\":null,\"triples\":18446744073709551615,\"wal_segments\":0}";
        var body=new AtomicReference<>(good);
        var status=new AtomicInteger(200);
        var calls=new AtomicInteger();
        var route=new AtomicReference<String>();
        var id=new AtomicReference<String>();
        var auth=new AtomicReference<String>();
        var media=new AtomicReference<>("application/json");
        var api=new AtomicReference<>("1");
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{
            try(x) {
                calls.incrementAndGet(); route.set(x.getRequestURI().toString());
                id.set(x.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
                auth.set(x.getRequestHeaders().getFirst("Authorization"));
                x.getResponseHeaders().set("X-TripleBit-API-Version",api.get());
                x.getResponseHeaders().set("Content-Type",media.get());
                x.getResponseHeaders().set("Location","/forbidden");
                byte[] bytes=body.get().getBytes(StandardCharsets.UTF_8);
                x.sendResponseHeaders(status.get(),bytes.length); x.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());
            var client=TripleBitClient.withToken(uri,token);
            assertEquals(new GraphInfo(null,"1-2",new BigInteger("18446744073709551615"),BigInteger.ZERO),
                    client.graphInfo("DEFAULT","1-2","info-A"));
            assertEquals("/v1/maintenance/info?graph=DEFAULT&version=1-2",route.get());
            assertEquals("info-A",id.get()); assertEquals("Bearer "+token,auth.get());
            for(String bad:new String[]{"","wrong",null})
                assertThrows(IllegalArgumentException.class,()->client.graphInfo(bad));
            for(String bad:new String[]{"relative",null,"urn:bad space"})
                assertThrows(IllegalArgumentException.class,()->client.graphInfo(bad,"1-2"));
            assertThrows(IllegalArgumentException.class,()->client.graphInfo("DEFAULT","1-2","bad/id"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).graphInfo("1-2"));
            assertEquals(1,calls.get());
            for(String bad:new String[]{good.replace("18446744073709551615","18446744073709551616"),
                    good.replace("18446744073709551615","-1"), good.replace("18446744073709551615","1.0"),
                    good.replace("18446744073709551615","true"),good.replace("\"triples\":","\"triples\":1,\"triples\":"),
                    good.replace("\"version\":\"1-2\"","\"version\":\"1-3\""),good.replace("single_graph","dataset"),
                    good.replace("\"graph\":null","\"graph\":\"urn:x\""),good.replace("\"wal_segments\":0","\"wal_segments\":false"),
                    good.substring(0,good.length()-1)+",\"extra\":0}",good+"{}"}) {
                body.set(bad); assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            }
            body.set(good.replace("\"graph\":null","\"graph\":\"urn:x%2F+\"").replace("18446744073709551615","0")
                    .replace("\"wal_segments\":0","\"wal_segments\":18446744073709551615"));
            assertEquals(new GraphInfo("urn:x%2F+","1-2",BigInteger.ZERO,new BigInteger("18446744073709551615")),
                    client.graphInfo("urn:x%2F+","1-2"));
            assertEquals("/v1/maintenance/info?graph=urn%3Ax%252F%2B&version=1-2",route.get());
            body.set(good.replace("18446744073709551615","9007199254740993"));
            assertEquals(new BigInteger("9007199254740993"),client.graphInfo("1-2").triples());
            for(String pair:new String[]{"400 graph_info_parameters","401 unauthenticated","403 forbidden","404 graph_not_found",
                    "409 stale_dataset","409 query_cancelled","409 duplicate_query","422 memory_budget",
                    "500 engine_error","503 busy","504 timeout"}) {
                String[] parts=pair.split(" "); status.set(Integer.parseInt(parts[0]));
                body.set("{\"code\":\""+parts[1]+"\",\"message\":\"private diagnostic "+token+"\"}");
                var e=assertThrows(ServiceException.class,()->client.graphInfo("1-2"));
                assertEquals(parts[1],e.code()); assertEquals(status.get(),e.status());assertFalse(e.getMessage().contains("private diagnostic"));
            }
            status.set(409);body.set("{\"code\":\"stale_dataset\",\"code\":\"query_cancelled\",\"message\":\"secret\"}");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            status.set(200);body.set(good+" ".repeat(8192));
            assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            body.set(good);media.set("text/plain");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            media.set("application/json");api.set("2");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            api.set("1");status.set(307);int before=calls.get();
            assertEquals("redirect_refused",assertThrows(ServiceException.class,()->client.graphInfo("1-2")).code());
            assertEquals(before+1,calls.get());
        } finally {server.stop(0);}
    }
}
