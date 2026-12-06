package org.triplebit.sdk;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ResultsTest {
    private static byte[] utf8(String text) { return text.getBytes(StandardCharsets.UTF_8); }

    @Test void preservesTermsUnboundVariablesAndDuplicateSolutions() throws Exception {
        var table = Results.select(utf8("""
                {"head":{"vars":["s","lang","number","empty","missing"]},"results":{"bindings":[
                  {"s":{"type":"bnode","value":"b1"},"lang":{"type":"literal","value":"北京","xml:lang":"zh"},
                   "number":{"type":"literal","value":"01","datatype":"http://www.w3.org/2001/XMLSchema#integer"},
                   "empty":{"type":"literal","value":""}}, {}, {}]}}
                """));
        assertEquals(List.of("s", "lang", "number", "empty", "missing"), table.columns());
        assertEquals(3, table.rows().size());
        var row = table.rows().get(0);
        assertEquals(SelectResult.Kind.BLANK_NODE, row.get("s").kind());
        assertEquals(new SelectResult.Term(SelectResult.Kind.LITERAL, "北京", "zh", null), row.get("lang"));
        assertEquals("01", row.get("number").value());
        assertEquals("http://www.w3.org/2001/XMLSchema#integer", row.get("number").datatype());
        assertEquals("", row.get("empty").value());
        assertFalse(row.containsKey("missing"));
        assertTrue(table.rows().get(2).isEmpty());
        assertThrows(UnsupportedOperationException.class, row::clear);
    }

    @Test void handlesAskAndEmptyProjection() throws Exception {
        assertFalse(Results.ask(utf8("{\"head\":{},\"boolean\":false}")));
        assertTrue(Results.ask(utf8("{\"boolean\":true}")));
        var result = Results.select(utf8("{\"head\":{\"vars\":[]},\"results\":{\"bindings\":[{}]}}"));
        assertEquals(1, result.rows().size());
        assertTrue(result.columns().isEmpty());
    }

    @Test void rejectsInvalidResponseShapesAndJson() {
        for (String text : List.of("", "{", "null", "{\"boolean\":\"false\"}", "{\"boolean\":false} true")) {
            var error = assertThrows(ServiceException.class, () -> Results.ask(utf8(text)));
            assertEquals("response_format", error.code());
        }
        assertThrows(ServiceException.class, () -> Results.select(utf8("{\"boolean\":true}")));
        assertThrows(ServiceException.class, () -> Results.select(utf8("""
                {"head":{"vars":["x"]},"results":{"bindings":[{"x":{"type":"literal","value":2}}]}}
                """)));
    }

    @Test void retainsServerErrorsAndFallsBackForProxyErrors() {
        var error = Results.httpError(409, utf8("{\"code\":\"conflict\",\"message\":\"snapshot changed\"}"));
        assertEquals(409, error.status());
        assertEquals("conflict", error.code());
        assertEquals("snapshot changed", error.getMessage());
        for (String body : List.of("", "null", "<html>bad gateway</html>")) {
            assertEquals("http_error", Results.httpError(502, utf8(body)).code());
        }
    }

    @Test void rejectsAmbiguousServiceAddresses() {
        for (String uri : List.of("/v1", "http://localhost?q=1", "http://localhost/#fragment", "file:///tmp/db")) {
            assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(URI.create(uri)));
        }
    }
}
