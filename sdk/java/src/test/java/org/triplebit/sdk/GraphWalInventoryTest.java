package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class GraphWalInventoryTest {
    private static final String PAGE = """
        {"version":"1-2","graphs":[null,"urn:hot"],"wal_segments":[0,2],
         "wal_logical_bytes":[0,18446744073709551615],"next_offset":2}
        """;

    private static GraphWalPage read(String body, int limit, GraphCatalogCursor cursor)
            throws ServiceException {
        return Results.graphWalInventory(body.getBytes(StandardCharsets.UTF_8), limit, cursor);
    }

    @Test void readsExactUnsignedValuesAndCursor() throws ServiceException {
        var page = read(PAGE, 2, null);
        assertEquals("1-2", page.version());
        assertNull(page.graphs().get(0).graph());
        assertEquals(BigInteger.ZERO, page.graphs().get(0).walLogicalBytes());
        assertEquals("urn:hot", page.graphs().get(1).graph());
        assertEquals(BigInteger.TWO, page.graphs().get(1).walSegments());
        assertEquals(new BigInteger("18446744073709551615"), page.graphs().get(1).walLogicalBytes());
        assertEquals(new GraphCatalogCursor("1-2", 2), page.nextCursor());
        assertThrows(UnsupportedOperationException.class, () -> page.graphs().clear());
        var last = read("""
                {"version":"1-2","graphs":["urn:empty"],"wal_segments":[0],
                 "wal_logical_bytes":[0],"next_offset":null}
                """, 2, page.nextCursor());
        assertNull(last.nextCursor());
        assertEquals(BigInteger.ZERO, last.graphs().get(0).walSegments());
    }

    @Test void rejectsMalformedInventory() {
        for (String bad : new String[] {
                PAGE.replace("18446744073709551615", "18446744073709551616"),
                PAGE.replace("[0,2]", "[0,true]"),
                PAGE.replace("[0,2]", "[0,-2]"),
                PAGE.replace("[0,2]", "[2]"),
                PAGE.replace("[0,18446744073709551615]", "[1,18446744073709551615]"),
                PAGE.replace("\"urn:hot\"", "null"),
                PAGE.replace("\"urn:hot\"", "\"relative\""),
                PAGE.replace("\"version\":\"1-2\"", "\"version\":\"1-2\",\"version\":\"1-2\""),
                PAGE.replace("\"next_offset\":2", "\"next_offset\":1"),
                PAGE.replace("\"next_offset\":2", "\"unexpected\":2")
        }) {
            assertEquals("response_format", assertThrows(ServiceException.class,
                    () -> read(bad, 2, null)).code(), bad);
        }
        assertThrows(ServiceException.class, () -> read(PAGE, 2, new GraphCatalogCursor("2-3", 2)));
        assertThrows(ServiceException.class, () -> read("""
                {"version":"1-2","graphs":["urn:hot","urn:hot"],"wal_segments":[1,2],
                 "wal_logical_bytes":[8,16],"next_offset":null}
                """, 2, new GraphCatalogCursor("1-2", 2)));
    }
}
