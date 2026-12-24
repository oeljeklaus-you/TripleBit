package org.triplebit.sdk;
import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

class SubclassMembershipTest {
    @Test void strictTypedReceiptAndError() throws Exception {
        String token="x".repeat(43);
        String good="{\"version\":\"1-2\",\"data_graph\":\"<urn:d>\",\"schema_graph\":\"<urn:s>\",\"pairs\":[{\"entity\":\"<urn:x>\",\"class\":\"<urn:A>\"}]}";
        var body=new AtomicReference<>(good);
        var status=new AtomicInteger(200);
        var calls=new AtomicInteger();
        var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",x->{
            try(x) {
                calls.incrementAndGet();
                assertTrue(List.of("/v1/maintenance/subclass-membership?data=urn%3Ad&schema=urn%3As&version=1-2",
                    "/v1/maintenance/domain-range-membership?data=urn%3Ad&schema=urn%3As&version=1-2",
                    "/v1/maintenance/subproperty-membership?data=urn%3Ad&schema=urn%3As&version=1-2",
                    "/v1/maintenance/equivalent-class-membership?data=urn%3Ad&schema=urn%3As&version=1-2").contains(x.getRequestURI().toString()));
                assertEquals("Bearer "+token,x.getRequestHeaders().getFirst("Authorization"));
                assertEquals("membership-A",x.getRequestHeaders().getFirst("X-TripleBit-Query-ID"));
                x.getResponseHeaders().set("Content-Type","application/json");
                x.getResponseHeaders().set("X-TripleBit-API-Version","1");
                x.getResponseHeaders().set("Location","/forbidden");
                byte[] bytes=body.get().getBytes(StandardCharsets.UTF_8);
                x.sendResponseHeaders(status.get(),bytes.length);x.getResponseBody().write(bytes);
            }
        });
        server.start();
        try {
            var uri=URI.create("http://127.0.0.1:"+server.getAddress().getPort());
            var c=TripleBitClient.withToken(uri,token);
            var actual=c.subclassMembership("urn:d","urn:s","1-2","membership-A");
            assertEquals(new SubclassMembership("1-2","urn:d","urn:s",List.of(new SubclassMembership.Pair("<urn:x>","<urn:A>"))),actual);
            assertThrows(UnsupportedOperationException.class,()->actual.pairs().clear());
            assertThrows(IllegalArgumentException.class,()->c.subclassMembership("urn:d","urn:d","1-2","membership-A"));
            assertThrows(IllegalArgumentException.class,()->c.subclassMembership("relative","urn:s","1-2"));
            assertThrows(IllegalArgumentException.class,()->c.subclassMembership("urn:d","urn:s","bad"));
            assertThrows(IllegalArgumentException.class,()->c.subclassMembership("urn:d","urn:s","1-2","bad/id"));
            assertThrows(IllegalArgumentException.class,()->new TripleBitClient(uri).subclassMembership("urn:d","urn:s","1-2"));
            assertEquals(1,calls.get());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.domainRangeMembership("urn:d","urn:s","1-2","membership-A")).code());
            var broader=good.substring(0,good.length()-1)+",\"profile\":\"domain_range_subclass\"}";
            body.set(broader);
            var domain=c.domainRangeMembership("urn:d","urn:s","1-2","membership-A");
            assertEquals("domain_range_subclass",domain.profile());assertEquals(actual.pairs(),domain.pairs());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.subclassMembership("urn:d","urn:s","1-2","membership-A")).code());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.subpropertyMembership("urn:d","urn:s","1-2","membership-A")).code());
            body.set(broader.replace("domain_range_subclass","subproperty_domain_range_subclass"));
            var inherited=c.subpropertyMembership("urn:d","urn:s","1-2","membership-A");
            assertEquals("subproperty_domain_range_subclass",inherited.profile());
            assertEquals(actual.pairs(),inherited.pairs());
            assertThrows(UnsupportedOperationException.class,()->inherited.pairs().clear());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.equivalentClassMembership("urn:d","urn:s","1-2","membership-A")).code());
            body.set(broader.replace("domain_range_subclass","equivalent_class_subclass"));
            var equivalent=c.equivalentClassMembership("urn:d","urn:s","1-2","membership-A");
            assertEquals("equivalent_class_subclass",equivalent.profile());
            assertEquals(actual.pairs(),equivalent.pairs());
            assertThrows(UnsupportedOperationException.class,()->equivalent.pairs().clear());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.subpropertyMembership("urn:d","urn:s","1-2","membership-A")).code());
            assertThrows(IllegalArgumentException.class,()->c.equivalentClassMembership("urn:d","urn:d","1-2","membership-A"));
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.domainRangeMembership("urn:d","urn:s","1-2","membership-A")).code());
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.subclassMembership("urn:d","urn:s","1-2","membership-A")).code());
            body.set(good);
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.subpropertyMembership("urn:d","urn:s","1-2","membership-A")).code());
            body.set(broader.replace("domain_range_subclass","full_rdfs"));
            assertEquals("response_format",assertThrows(ServiceException.class,()->c.domainRangeMembership("urn:d","urn:s","1-2","membership-A")).code());

            for(String bad:new String[]{good.replace("\"1-2\"","\"1-3\""),good.replace("<urn:s>","<urn:other>"),
                good.replace("<urn:x>","_:x"),good.replace("\"pairs\":","\"pairs\":[],\"pairs\":"),
                good.replace("}]}","},{\"entity\":\"<urn:x>\",\"class\":\"<urn:A>\"}]}"),good+"{}"}) {
                body.set(bad);
                assertEquals("response_format",assertThrows(ServiceException.class,()->c.subclassMembership("urn:d","urn:s","1-2","membership-A")).code());
            }
            for(String pair:new String[]{"400 invalid_subclass_schema","403 forbidden","404 graph_not_found","409 stale_dataset","409 query_cancelled","413 result_too_large","422 memory_budget","503 busy","504 timeout"}) {
                var fields=pair.split(" ");status.set(Integer.parseInt(fields[0]));
                body.set("{\"code\":\""+fields[1]+"\",\"message\":\"private diagnostic\"}");
                var error=assertThrows(ServiceException.class,()->c.subclassMembership("urn:d","urn:s","1-2","membership-A"));
                assertEquals(fields[1],error.code());assertFalse(error.getMessage().contains("private diagnostic"));
            }
            status.set(200);body.set(good+" ".repeat(1024*1024));
            assertEquals("response_too_large",assertThrows(ServiceException.class,()->c.subclassMembership("urn:d","urn:s","1-2","membership-A")).code());
        } finally {server.stop(0);}
    }
}
