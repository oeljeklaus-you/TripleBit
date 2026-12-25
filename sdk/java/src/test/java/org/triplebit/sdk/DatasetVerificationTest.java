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

class DatasetVerificationTest {
    @Test void boundedStrictReceiptAndErrors() throws Exception {
        String token="x".repeat(43);
        String good="{\"status\":\"verified\",\"scope\":\"dataset\",\"version\":\"1-2\",\"graphs\":18446744073709551615}";
        var body=new AtomicReference<>(good);
        var status=new AtomicInteger(200);
        var calls=new AtomicInteger();
        var route=new AtomicReference<String>();
        var id=new AtomicReference<String>();
        var authorization=new AtomicReference<String>();
        var media=new AtomicReference<>("application/json");
        var api=new AtomicReference<>("1");
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{
            try(x) {
                calls.incrementAndGet(); route.set(x.getRequestURI().toString());
                id.set(x.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
                authorization.set(x.getRequestHeaders().getFirst("Authorization"));
                x.getResponseHeaders().set("X-TripleBit-API-Version",api.get());
                x.getResponseHeaders().set("Content-Type",media.get());
                byte[] bytes=body.get().getBytes(StandardCharsets.UTF_8);
                x.sendResponseHeaders(status.get(),bytes.length); x.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());
            var client=TripleBitClient.withToken(uri,token);
            assertEquals(new DatasetVerification("1-2","dataset",null,new BigInteger("18446744073709551615")),
                    client.verifyDataset("1-2",null,"verify-A"));
            assertEquals("/v1/maintenance/verify?version=1-2",route.get());
            assertEquals("verify-A",id.get()); assertEquals("Bearer "+token,authorization.get());
            for(String bad:new String[]{"","wrong",null})
                assertThrows(IllegalArgumentException.class,()->client.verifyDataset(bad));
            assertThrows(IllegalArgumentException.class,()->client.verifyDataset("1-2","relative",null));
            assertThrows(IllegalArgumentException.class,()->client.verifyDataset("1-2",null,"bad/id"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).verifyDataset("1-2"));
            assertEquals(1,calls.get());
            for(String bad:new String[]{good.replace("18446744073709551615","18446744073709551616"),
                    good.replace("18446744073709551615","0"),good.replace("18446744073709551615","1.0"),
                    good.replace("18446744073709551615","true"),good.replace("\"graphs\":","\"graphs\":1,\"graphs\":"),
                    good.replace("\"version\":\"1-2\"","\"version\":\"1-3\""),good.replace("verified","ready")}) {
                body.set(bad); assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
            }
            body.set("{\"status\":\"verified\",\"scope\":\"single_graph\",\"version\":\"1-2\",\"graph\":\"urn:x%2F+\"}");
            assertEquals(new DatasetVerification("1-2","single_graph","urn:x%2F+",null),client.verifyDataset("1-2","urn:x%2F+",null));
            assertEquals("/v1/maintenance/verify?version=1-2&graph=urn%3Ax%252F%2B",route.get());
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2","DEFAULT",null)).code());
            String counted="{\"status\":\"verified\",\"scope\":\"single_graph\",\"version\":\"1-2\",\"graph\":null,\"triples\":18446744073709551615}";
            body.set(counted);
            assertEquals(new DatasetVerification("1-2","single_graph",null,null,new BigInteger("18446744073709551615")),
                    client.verifyDataset("1-2","DEFAULT",null,true));
            assertEquals("/v1/maintenance/verify?version=1-2&graph=DEFAULT&with_triple_count=true",route.get());
            body.set(counted.replace("18446744073709551615","0"));
            assertEquals(BigInteger.ZERO,client.verifyDataset("1-2","DEFAULT",null,true).triples());
            int before=calls.get();
            assertThrows(IllegalArgumentException.class,()->client.verifyDataset("1-2",null,null,true));
            assertEquals(before,calls.get());
            for(String bad:new String[]{counted.replace("18446744073709551615","18446744073709551616"),
                    counted.replace("18446744073709551615","-1"),counted.replace("18446744073709551615","1.0"),
                    counted.replace("18446744073709551615","true"),counted.replace("18446744073709551615","null"),
                    counted.replace("\"triples\":","\"triples\":0,\"triples\":"),
                    counted.replace("1-2","1-3"),counted.replace(",\"triples\":18446744073709551615",""),
                    counted.substring(0,counted.length()-1)+",\"extra\":0}"}) {
                body.set(bad);
                assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2","DEFAULT",null,true)).code());
            }
            body.set(counted.replace("\"graph\":null","\"graph\":\"urn:x%2F+\""));
            assertEquals(new BigInteger("18446744073709551615"),client.verifyDataset("1-2","urn:x%2F+",null,true).triples());
            assertEquals("/v1/maintenance/verify?version=1-2&graph=urn%3Ax%252F%2B&with_triple_count=true",route.get());
            body.set(counted);
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2","DEFAULT",null,false)).code());
            body.set(counted.replace(",\"triples\":18446744073709551615",""));
            assertEquals(new DatasetVerification("1-2","single_graph",null,null),
                    client.verifyDataset("1-2","DEFAULT",null,false));
            for(String pair:new String[]{"409 stale_dataset","409 query_cancelled","409 duplicate_query","422 memory_budget",
                    "500 verification_failed","503 busy","504 timeout"}) {
                String[] parts=pair.split(" "); status.set(Integer.parseInt(parts[0]));
                body.set("{\"code\":\""+parts[1]+"\",\"message\":\"private diagnostic "+token+"\"}");
                var e=assertThrows(ServiceException.class,()->client.verifyDataset("1-2"));
                assertEquals(parts[1],e.code());assertEquals(status.get(),e.status());assertFalse(e.getMessage().contains("private diagnostic"));
            }
            status.set(409);body.set("{\"code\":\"stale_dataset\",\"code\":\"query_cancelled\",\"message\":\"secret\"}");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
            status.set(200);body.set(good+" ".repeat(8192));
            assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
            body.set(good);media.set("text/plain");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
            media.set("application/json");api.set("2");
            assertEquals("response_format",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
            api.set("1");status.set(307);
            assertEquals("redirect_refused",assertThrows(ServiceException.class,()->client.verifyDataset("1-2")).code());
        } finally {server.stop(0);}
    }
}
