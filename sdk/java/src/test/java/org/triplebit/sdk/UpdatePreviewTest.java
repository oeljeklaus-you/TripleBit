package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;

class UpdatePreviewTest {
    static final String OK = """
        {"status":"preview","version":"1-2","staged_inserted":18446744073709551615,
         "staged_deleted":0,"registered_graphs":["urn:g"],"removed_graphs":[]}
        """;
    static final String NO = """
        {"status":"rejected","version":"1-2","shacl_conforms":false,"data_graph":null,
         "shapes_graph":"urn:rules","results":[{"shape":"<urn:s>","focus":"<urn:f>",
         "path":"<urn:p>","constraint":"minCount","count":0,"bound":1}]}
        """;
    private static UpdatePreviewResult read(String content, String shapes) throws ServiceException {
        return Results.updatePreview(content.getBytes(StandardCharsets.UTF_8), "1-2", null, shapes);
    }
    @Test void distinctImmutableResults() throws ServiceException {
        var plain = assertInstanceOf(UpdatePreview.class, read(OK, null));
        assertEquals(new BigInteger("18446744073709551615"), plain.stagedInserted());
        assertNull(plain.shaclConforms());
        assertEquals(List.of("urn:g"), plain.registeredGraphs());
        assertThrows(UnsupportedOperationException.class, () -> plain.registeredGraphs().clear());
        var valid = assertInstanceOf(UpdatePreview.class, read(OK.replace("\"staged_deleted\":0",
            "\"staged_deleted\":0,\"shacl_conforms\":true"), "urn:rules"));
        assertTrue(valid.shaclConforms());
        var rejected = assertInstanceOf(UpdatePreviewRejection.class, read(NO, "urn:rules"));
        assertFalse(rejected.shaclConforms());
        assertEquals("1-2", rejected.version());
        assertEquals("<urn:f>", rejected.report().results().get(0).focus());
        assertThrows(UnsupportedOperationException.class, () -> rejected.report().results().clear());
    }
    @Test void rejectMalformedPreviewAndScope() {
        for (String bad : List.of(OK.replace("1-2", "2-3"), OK.replace("18446744073709551615", "18446744073709551616"),
                OK.replace("\"staged_deleted\":0", "\"staged_deleted\":true"),
                OK.replace("\"staged_deleted\":0", "\"staged_deleted\":0,\"staged_deleted\":0"),
                OK.replace("\"removed_graphs\":[]", "\"removed_graphs\":[\"urn:g\"]"),
                OK.replace("\"urn:g\"", "\"relative\""), OK + "{}"))
            assertEquals("response_format", assertThrows(ServiceException.class, () -> read(bad, null)).code());
        for (String bad : List.of(NO.replace("1-2", "2-3"), NO.replace("urn:rules", "urn:other"),
                NO.replace("\"data_graph\":null", "\"data_graph\":\"urn:other\""),
                NO.replace("false", "true"), NO.replaceFirst("(?s)\\[\\{.*?\\}\\]", "[]"),
                NO.replace("\"status\":\"rejected\"", "\"status\":\"rejected\",\"staged_inserted\":0")))
            assertEquals("response_format", assertThrows(ServiceException.class, () -> read(bad, "urn:rules")).code(), bad);
        assertThrows(ServiceException.class, () -> read(NO, null));
        assertThrows(ServiceException.class, () -> read(OK, "urn:rules"));
    }
}
