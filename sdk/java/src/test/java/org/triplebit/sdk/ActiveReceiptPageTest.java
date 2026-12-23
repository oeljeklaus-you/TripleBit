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

class ActiveReceiptPageTest {
    @Test void strictPageAndLocalRoute() throws Exception {
        String id="a".repeat(32), next="b".repeat(32);
        String good="{\"scope\":\"active_receipts\",\"receipt_usage\":{\"version\":\"1-3\",\"used\":2,\"limit\":1024,\"remaining\":1022},\"receipts\":[{\"status\":\"committed\",\"request_id\":\""+id+"\",\"previous_version\":\"1-1\",\"committed_version\":\"1-2\",\"inserted\":18446744073709551615,\"deleted\":0}],\"next_after\":\""+id+"\"}";
        var body=new AtomicReference<>(good);var status=new AtomicInteger(200);var calls=new AtomicInteger();
        var route=new AtomicReference<String>();var credential=new AtomicReference<String>();
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{try(x){
            calls.incrementAndGet();route.set(x.getRequestURI().toString());
            credential.set(x.getRequestHeaders().getFirst("Authorization"));
            x.getResponseHeaders().set("X-TripleBit-API-Version","1");
            x.getResponseHeaders().set("Content-Type","application/json");
            byte[] data=body.get().getBytes(StandardCharsets.UTF_8);x.sendResponseHeaders(status.get(),data.length);
            x.getResponseBody().write(data);
        }});server.start();
        try {
            URI uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());String token="x".repeat(43);
            var client=TripleBitClient.withToken(uri,token);
            var page=client.activeReceipts(1,null,"1-3");
            assertEquals("1-3",page.usage().version());assertEquals(id,page.nextAfter());
            assertEquals(new BigInteger("18446744073709551615"),page.receipts().getFirst().inserted());
            assertThrows(UnsupportedOperationException.class,()->page.receipts().clear());
            assertEquals("/v1/maintenance/active-receipts?limit=1&version=1-3",route.get());
            assertEquals("Bearer "+token,credential.get());
            assertThrows(IllegalArgumentException.class,()->client.activeReceipts(1,id,null));
            assertThrows(IllegalArgumentException.class,()->client.activeReceipts(101,null,null));
            assertThrows(IllegalArgumentException.class,()->client.activeReceipts(1,id+"\n","1-3"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).activeReceipts());
            assertEquals(1,calls.get());
            for(String bad:new String[]{good.replace("active_receipts","cold_receipts"),good.replace("1022","1023"),
                    good.replace("18446744073709551615","18446744073709551616"),
                    good.replace("\"deleted\":0","\"deleted\":0,\"deleted\":0"),
                    good.replace("\"deleted\":0","\"deleted\":0,\"digest\":\"secret\""),
                    good.replace("\"next_after\":\""+id+"\"","\"next_after\":null"),
                    good.replace("\"next_after\":\""+id+"\"","\"next_after\":\""+next+"\""),
                    good.replace("1-3","1-4"),good.replace("1-2","1-1"),good+"{}"}) {
                body.set(bad);assertEquals("response_format",assertThrows(ServiceException.class,()->client.activeReceipts(1,null,"1-3")).code());
            }
            body.set(good);assertEquals("response_format",assertThrows(ServiceException.class,()->client.activeReceipts(1,id,"1-3")).code());
            body.set(good+" ".repeat(65536));assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.activeReceipts(1,null,"1-3")).code());
            body.set("{\"code\":\"stale_dataset\",\"message\":\"stale\"}");status.set(409);
            var e=assertThrows(ServiceException.class,()->client.activeReceipts(1,id,"1-3"));
            assertEquals(409,e.status());assertEquals("stale_dataset",e.code());
        } finally {server.stop(0);}
    }
}
