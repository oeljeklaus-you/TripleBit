package org.triplebit.sdk;

import java.net.URI;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static org.junit.jupiter.api.Assertions.*;

/** tests/java_sdk.py supplies two real services backed by one disposable managed dataset. */
@EnabledIfSystemProperty(named = "triplebit.writable", matches = ".+")
class LiveServiceTest {
    @Test void roundTripAcrossClients() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        var reader = new TripleBitClient(URI.create(System.getProperty("triplebit.readonly") + "/"));
        writer.update("INSERT DATA { GRAPH <urn:places> { <urn:beijing> <urn:name> \"北京\"@zh } }");
        String query = """
                SELECT ?s ?name ?absent WHERE { GRAPH <urn:places> {
                  ?s <urn:name> ?name OPTIONAL { ?s <urn:missing> ?absent } } }
                """;
        var table = reader.select(query);
        assertEquals(List.of("s", "name", "absent"), table.columns());
        assertEquals(1, table.rows().size());
        var row = table.rows().get(0);
        assertEquals(new SelectResult.Term(SelectResult.Kind.IRI, "urn:beijing", null, null), row.get("s"));
        assertEquals(new SelectResult.Term(SelectResult.Kind.LITERAL, "北京", "zh", null), row.get("name"));
        assertNull(row.get("absent"));
        assertTrue(reader.ask("ASK { GRAPH <urn:places> { <urn:beijing> <urn:name> ?label } }"));
        assertFalse(reader.ask("ASK { <urn:beijing> <urn:name> ?label }"));
        assertEquals("<urn:beijing> <urn:name> \"北京\"@zh .",
                reader.graph("CONSTRUCT { ?s <urn:name> ?o } WHERE { GRAPH <urn:places> { ?s <urn:name> ?o } }").strip());
        assertFalse(reader.explain("SELECT ?s { ?s ?p ?o }").isBlank());
        var readOnly = assertThrows(ServiceException.class, () -> reader.update("CLEAR GRAPH <urn:places>"));
        assertEquals(403, readOnly.status());
        assertEquals("read_only", readOnly.code());
        var invalid = assertThrows(ServiceException.class, () -> reader.select("SELECT {"));
        assertEquals(400, invalid.status());
        assertEquals("invalid_sparql", invalid.code());
    }
}
