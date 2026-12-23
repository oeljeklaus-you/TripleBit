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

class ReceiptPreflightTest {
    @Test void exactBoundedReceiptOnly() throws Exception {
        String good="{\"receipt_usage\":{\"version\":\"1-2\",\"used\":18446744073709551615,\"limit\":1024,\"remaining\":0},\"verified_pages\":1,\"verified_inline\":0,\"permanent_reader_lock\":true,\"rotation_authorized\":false}";
        var body=new AtomicReference<>(good);var status=new AtomicInteger(200);var calls=new AtomicInteger();
        var route=new AtomicReference<String>();var id=new AtomicReference<String>();
        var auth=new AtomicReference<String>();var media=new AtomicReference<>("application/json");var api=new AtomicReference<>("1");
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{try(x){
            calls.incrementAndGet();route.set(x.getRequestURI().toString());id.set(x.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
            auth.set(x.getRequestHeaders().getFirst("Authorization"));
            x.getResponseHeaders().set("X-TripleBit-API-Version",api.get());x.getResponseHeaders().set("Content-Type",media.get());
            x.getResponseHeaders().set("Location","/redirect");
            byte[] data=body.get().getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status.get(),data.length);x.getResponseBody().write(data);
        }});server.start();
        try {
            var uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());String token="x".repeat(43);
            var client=TripleBitClient.withToken(uri,token);
            assertEquals(new ReceiptPreflight("1-2",new BigInteger("18446744073709551615"),BigInteger.valueOf(1024),BigInteger.ZERO,BigInteger.ONE,BigInteger.ZERO,true,false),
                         client.receiptPreflight("1-2","preflight-A"));
            assertEquals("/v1/maintenance/receipt-preflight?version=1-2",route.get());assertEquals("preflight-A",id.get());assertEquals("Bearer "+token,auth.get());
            for(String bad:new String[]{null,"","bad"}) assertThrows(IllegalArgumentException.class,()->client.receiptPreflight(bad));
            assertThrows(IllegalArgumentException.class,()->client.receiptPreflight("1-2","bad/id"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).receiptPreflight("1-2"));
            assertEquals(1,calls.get());
            for(String bad:new String[]{good.replace("18446744073709551615","18446744073709551616"),good.replace("18446744073709551615","0"),
                    good.replace("\"remaining\":0","\"remaining\":1"),good.replace("\"limit\":1024","\"limit\":0"),
                    good.replace("\"rotation_authorized\":false","\"rotation_authorized\":true"),
                    good.replace("\"permanent_reader_lock\":true","\"permanent_reader_lock\":1"),
                    good.replace("\"verified_inline\":0","\"verified_inline\":0.0"),
                    good.replace("\"verified_pages\":1","\"verified_pages\":1,\"verified_pages\":2"),
                    good.replace("\"used\":","\"used\":0,\"used\":"),
                    good.replace("\"1-2\"","\"1-3\""),good+"{}",good.substring(0,good.length()-1)+",\"extra\":1}"}) {
                body.set(bad);assertEquals("response_format",assertThrows(ServiceException.class,()->client.receiptPreflight("1-2")).code());
            }
            for(String pair:new String[]{"401 unauthenticated","403 forbidden","404 not_found","409 stale_dataset","409 query_cancelled","422 memory_budget","500 verification_failed","503 busy","504 timeout"}) {
                String[] parts=pair.split(" ");status.set(Integer.parseInt(parts[0]));
                body.set("{\"code\":\""+parts[1]+"\",\"message\":\"private diagnostic\"}");
                var e=assertThrows(ServiceException.class,()->client.receiptPreflight("1-2"));
                assertEquals(parts[1],e.code());assertEquals(status.get(),e.status());assertFalse(e.getMessage().contains("private diagnostic"));
            }
            status.set(200);body.set(good+" ".repeat(8192));
            assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.receiptPreflight("1-2")).code());
            body.set(good);media.set("text/plain");assertEquals("response_format",assertThrows(ServiceException.class,()->client.receiptPreflight("1-2")).code());
            media.set("application/json");api.set("2");assertEquals("response_format",assertThrows(ServiceException.class,()->client.receiptPreflight("1-2")).code());
            api.set("1");status.set(307);assertEquals("redirect_refused",assertThrows(ServiceException.class,()->client.receiptPreflight("1-2")).code());
        } finally {server.stop(0);}
    }
}
