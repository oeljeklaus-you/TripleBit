package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class GraphReadinessTest {
    private static final String READY = """
        {"status":"ready","scope":"single_graph","check":"metadata","graph":"urn:hot",
         "version":"1-2","wal_segments":18446744073709551615}
        """;
    private static final String NOT_READY = """
        {"status":"not_ready","scope":"single_graph","check":"metadata","graph":"urn:hot",
         "reason":"metadata_unavailable"}
        """;
    private static GraphReadiness read(int status, String text, String graph, String version) throws ServiceException {
        return Results.graphReadiness(status, text.getBytes(StandardCharsets.UTF_8), graph, version);
    }
    @Test void exactReadyOrUnavailable() throws ServiceException {
        assertEquals(new GraphReadiness("urn:hot", true, null, "1-2", new BigInteger("18446744073709551615")),
                read(200, READY, "urn:hot", "1-2"));
        assertEquals(new GraphReadiness(null, true, null, "1-2", new BigInteger("18446744073709551615")),
                read(200, READY.replace("\"urn:hot\"", "null"), null, null));
        for (String reason : new String[]{"metadata_unavailable","probe_busy","probe_timeout","probe_failed"}) {
            assertEquals(new GraphReadiness("urn:hot", false, reason, null, null),
                    read(503, NOT_READY.replace("metadata_unavailable",reason), "urn:hot", "1-2"));
        }
    }
    @Test void refusesMalformedAndMismatchedReadiness() {
        for (String bad : new String[]{ READY.replace("18446744073709551615","18446744073709551616"),
                READY.replace("18446744073709551615","false"), READY.replace("\"urn:hot\"","null"),
                READY.replace("single_graph","dataset"), READY.replace("\"version\":\"1-2\"",
                        "\"version\":\"1-2\",\"version\":\"1-2\""),
                READY.replace("\"version\":\"1-2\"","\"reason\":\"probe_timeout\"")}) {
            assertEquals("response_format", assertThrows(ServiceException.class,
                    () -> read(200,bad,"urn:hot","1-2")).code());
        }
        assertThrows(ServiceException.class,()->read(200, READY,"urn:hot","2-3"));
        assertThrows(ServiceException.class,()->read(503, READY,"urn:hot",null));
        assertThrows(ServiceException.class,()->read(503, NOT_READY.replace("\"reason\":\"metadata_unavailable\"",
                "\"version\":\"1-2\""),"urn:hot",null));
        assertThrows(ServiceException.class,()->read(503, NOT_READY.replace("metadata_unavailable","unknown"),
                "urn:hot",null));
    }
}
