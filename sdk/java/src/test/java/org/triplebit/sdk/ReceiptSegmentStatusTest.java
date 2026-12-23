package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import com.sun.net.httpserver.HttpServer;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

class ReceiptSegmentStatusTest {
    @Test void strictPinnedCountersAndTransport() throws Exception {
        String id="a".repeat(64);
        String good="{\"receipt_usage\":{\"version\":\"1-3\",\"used\":18446744073709551615,\"limit\":1024,\"remaining\":0},\"segment_ids\":[\""+id+"\"],\"cold_usage\":{\"segments_used\":1,\"segments_limit\":64,\"segments_remaining\":63,\"archived_receipts\":2,\"entries_per_segment_limit\":4096}}";
        var body=new AtomicReference<>(good);var status=new AtomicInteger(200);var calls=new AtomicInteger();
        var route=new AtomicReference<String>();var credential=new AtomicReference<String>();var queryId=new AtomicReference<String>();
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{try(x){
            calls.incrementAndGet();route.set(x.getRequestURI().toString());
            credential.set(x.getRequestHeaders().getFirst("Authorization"));
            queryId.set(x.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
            x.getResponseHeaders().set("X-TripleBit-API-Version","1");x.getResponseHeaders().set("Content-Type","application/json");
            byte[] data=body.get().getBytes(StandardCharsets.UTF_8);x.sendResponseHeaders(status.get(),data.length);x.getResponseBody().write(data);
        }});server.start();
        try {
            URI uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());String token="x".repeat(43);
            var client=TripleBitClient.withToken(uri,token);
            var actual=client.receiptSegmentStatus("1-3","segment-check");
            assertEquals(new BigInteger("18446744073709551615"),actual.used());
            assertEquals(List.of(id),actual.segmentIds());assertThrows(UnsupportedOperationException.class,()->actual.segmentIds().clear());
            assertEquals("/v1/maintenance/receipt-segment-status?version=1-3",route.get());
            assertEquals("Bearer "+token,credential.get());assertEquals("segment-check",queryId.get());
            assertThrows(IllegalArgumentException.class,()->client.receiptSegmentStatus("bad"));
            assertThrows(IllegalArgumentException.class,()->client.receiptSegmentStatus("1-3","bad/id"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).receiptSegmentStatus("1-3"));
            assertEquals(1,calls.get());
            for(String bad:List.of(good.replace("1-3","1-4"),good.replace("18446744073709551615","18446744073709551616"),
                    good.replace("\"remaining\":0","\"remaining\":1"),good.replace(id,id+"\\n"),
                    good.replace("\""+id+"\"","\""+id+"\",\""+id+"\""),
                    good.replace("\"segments_remaining\":63","\"segments_remaining\":64"),
                    good.replace("\"archived_receipts\":2","\"archived_receipts\":4097"),
                    good.replace("\"archived_receipts\":2","\"archived_receipts\":0"),
                    good.replace("\"archived_receipts\":2","\"archived_receipts\":2,\"archived_receipts\":2"),
                    good.replace("\"archived_receipts\":2","\"archived_receipts\":true"),good+"{}")){
                body.set(bad);assertEquals("response_format",assertThrows(ServiceException.class,()->client.receiptSegmentStatus("1-3")).code());
            }
            body.set(good+" ".repeat(8192));assertEquals("response_too_large",assertThrows(ServiceException.class,()->client.receiptSegmentStatus("1-3")).code());
            for(String pair:List.of("401 unauthenticated","403 forbidden","404 not_found","409 stale_dataset","409 query_cancelled",
                    "422 memory_budget","500 verification_failed","503 busy","504 timeout")){
                String[] parts=pair.split(" ");status.set(Integer.parseInt(parts[0]));
                body.set("{\"code\":\""+parts[1]+"\",\"message\":\"private diagnostic\"}");
                var e=assertThrows(ServiceException.class,()->client.receiptSegmentStatus("1-3"));
                assertEquals(parts[1],e.code());assertEquals(status.get(),e.status());assertFalse(e.getMessage().contains("private diagnostic"));
            }
        } finally{server.stop(0);}
    }
}
