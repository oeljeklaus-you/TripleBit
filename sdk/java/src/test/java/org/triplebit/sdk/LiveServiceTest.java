package org.triplebit.sdk;

import java.net.URI;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import static org.junit.jupiter.api.Assertions.*;

/** tests/java_sdk.py supplies real services backed by one disposable managed dataset. */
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
        var invalidGraph = assertThrows(ServiceException.class, () ->
                writer.graphWithId("INSERT DATA { <urn:java-graph-write-escape> <urn:p> <urn:o> }", "graph-write-escape"));
        assertEquals(400, invalidGraph.status());
        assertEquals("invalid_sparql", invalidGraph.code());
        assertFalse(reader.ask("ASK { <urn:java-graph-write-escape> <urn:p> <urn:o> }"));
        assertFalse(reader.explain("SELECT ?s { ?s ?p ?o }").isBlank());
        var readOnly = assertThrows(ServiceException.class, () -> reader.update("CLEAR GRAPH <urn:places>"));
        assertEquals(403, readOnly.status());
        assertEquals("read_only", readOnly.code());
        var invalid = assertThrows(ServiceException.class, () -> reader.select("SELECT {"));
        assertEquals(400, invalid.status());
        assertEquals("invalid_sparql", invalid.code());
    }

    @Test void readsExactlyOneGraphUsingGraphStore() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        writer.update("""
                CREATE GRAPH <urn:java-gsp:empty>;
                INSERT DATA {
                  <urn:java-gsp:default> <urn:gsp-p> "默认" .
                  GRAPH <urn:java-gsp:selected%2F+&name#北京> {
                    <urn:java-gsp:only> <urn:gsp-p> "苏州"@zh .
                  }
                  GRAPH <urn:java-gsp:other> { <urn:java-gsp:other> <urn:gsp-p> "wrong graph" . }
                }
                """);

        for (String endpoint : List.of("triplebit.readonly", "triplebit.diskReadonly")) {
            var reader = new TripleBitClient(URI.create(System.getProperty(endpoint)));
            assertEquals("<urn:java-gsp:only> <urn:gsp-p> \"苏州\"@zh .",
                    reader.getNamedGraph("urn:java-gsp:selected%2F+&name#北京").strip(), endpoint);
            String defaultGraph = reader.getDefaultGraph();
            assertTrue(defaultGraph.contains("<urn:java-gsp:default> <urn:gsp-p> \"默认\" ."), endpoint);
            assertFalse(defaultGraph.contains("urn:java-gsp:only"), endpoint);
            assertEquals("", reader.getNamedGraph("urn:java-gsp:empty"), endpoint);
            var missing = assertThrows(ServiceException.class, () -> reader.getNamedGraph("urn:java-gsp:missing"));
            assertEquals(404, missing.status(), endpoint);
            assertEquals("graph_not_found", missing.code(), endpoint);
        }
    }

    @Test void readsGraphAtOneReviewVersionAndRejectsAStaleView() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        var reader = new TripleBitClient(URI.create(System.getProperty("triplebit.diskReadonly")));
        String name = "urn:java-pinned%2F+&南京";
        writer.update("CREATE GRAPH <urn:java-pinned-empty>; INSERT DATA { GRAPH <" + name +
                "> { <urn:java-pinned-row> <urn:p> \"selected\" } }");
        String checked = reader.listGraphs().version();
        assertEquals("<urn:java-pinned-row> <urn:p> \"selected\" .\n", reader.getNamedGraph(name, checked));
        assertEquals("", reader.getNamedGraph("urn:java-pinned-empty", checked));
        writer.update("DROP GRAPH <" + name + ">");
        var stale = assertThrows(ServiceException.class, () -> reader.getNamedGraph(name, checked));
        assertEquals(409, stale.status());
        assertEquals("stale_dataset", stale.code());
        String current = reader.listGraphs().version();
        var missing = assertThrows(ServiceException.class, () -> reader.getNamedGraph(name, current));
        assertEquals(404, missing.status());
        assertEquals("graph_not_found", missing.code());
    }

    @Test void selectsOnlyRequestedGraphsInBothReadModes() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        writer.update("CREATE GRAPH <urn:scoped:empty>");
        writer.update("""
                INSERT DATA {
                  <urn:default> <urn:scope-p> <urn:o> .
                  GRAPH <urn:scoped:left> {
                    <urn:a> <urn:scope-p> <urn:o> . <urn:shared> <urn:scope-p> <urn:o>
                  }
                  GRAPH <urn:scoped:right> {
                    <urn:b> <urn:scope-p> <urn:o> . <urn:shared> <urn:scope-p> <urn:o>
                  }
                  GRAPH <urn:scoped:encoded%2F+&name#part> {
                    <urn:encoded> <urn:scope-p> <urn:o>
                  }
                }
                """);
        var left = new ReadDataset(List.of("urn:scoped:left"), List.of());
        var rightNamed = new ReadDataset(List.of(), List.of("urn:scoped:right"));
        var mixed = new ReadDataset(List.of("urn:scoped:left"), List.of("urn:scoped:right"));
        var merged = new ReadDataset(List.of("urn:scoped:left", "urn:scoped:right", "urn:scoped:left"), List.of());
        var emptyGraph = new ReadDataset(List.of("urn:scoped:empty"), List.of("urn:scoped:empty"));
        var encoded = new ReadDataset(List.of("urn:scoped:encoded%2F+&name#part"), List.of());
        String select = "SELECT ?s { ?s <urn:scope-p> <urn:o> } ORDER BY ?s";

        for (String endpoint : List.of("triplebit.readonly", "triplebit.diskReadonly")) {
            var reader = new TripleBitClient(URI.create(System.getProperty(endpoint)));
            assertEquals(List.of("urn:default"), subjects(reader.select(select)), endpoint);
            assertEquals(List.of("urn:a", "urn:b", "urn:shared"), subjects(reader.select(select, merged)), endpoint);
            assertEquals(List.of(), subjects(reader.select(select, rightNamed)), endpoint);
            assertEquals(List.of(), subjects(reader.select(select, emptyGraph)), endpoint);
            assertEquals(List.of("urn:encoded"), subjects(reader.select(select, encoded)), endpoint);
            assertTrue(reader.ask("ASK { GRAPH <urn:scoped:empty> {} }", emptyGraph), endpoint);
            assertTrue(reader.ask("ASK { GRAPH <urn:scoped:right> {} }", rightNamed), endpoint);
            assertFalse(reader.ask("ASK FROM NAMED <urn:scoped:right> { GRAPH <urn:scoped:right> {} }", left), endpoint);
            assertTrue(reader.ask("""
                    ASK FROM <urn:missing> FROM NAMED <urn:scoped:left> {
                      <urn:a> <urn:scope-p> <urn:o> .
                      GRAPH <urn:scoped:right> { <urn:b> <urn:scope-p> <urn:o> }
                    }
                    """, mixed), endpoint);
            assertEquals("<urn:a> <urn:scope-p> <urn:o> .",
                    reader.graph("CONSTRUCT { <urn:a> <urn:scope-p> ?o } WHERE { <urn:a> <urn:scope-p> ?o }",
                            left).strip(), endpoint);
            assertEquals("<urn:a> <urn:scope-p> <urn:o> .", reader.graph("DESCRIBE <urn:a>", left).strip(), endpoint);
            String construct = "CONSTRUCT { ?s <urn:scope-p> ?o } FROM <urn:scoped:right> WHERE { ?s <urn:scope-p> ?o }";
            assertEquals(reader.graph(construct,left),reader.graphWithId(construct,left,"java-graph-scope"),endpoint);
            assertFalse(reader.graphWithId(construct,left,"java-graph-scope2").contains("<urn:b>"),endpoint);
            assertEquals(reader.graph("DESCRIBE <urn:a>",left),reader.graphWithId("DESCRIBE <urn:a>",left,"java-graph-describe"),endpoint);
            assertEquals("",reader.graphWithId("CONSTRUCT { ?s ?p ?o } WHERE { ?s <urn:missing> ?o }","java-graph-empty"),endpoint);
            var wrongMedia=assertThrows(ServiceException.class,()->reader.graphWithId("ASK {}","java-graph-wrong"));
            assertEquals("not_acceptable",wrongMedia.code(),endpoint);
            assertEquals(406,wrongMedia.status(),endpoint);

            var missing = assertThrows(ServiceException.class,
                    () -> reader.select(select, new ReadDataset(List.of(), List.of("urn:scoped:missing"))));
            assertEquals(400, missing.status(), endpoint);
            assertEquals("unregistered_dataset_graph", missing.code(), endpoint);
            var malformed = assertThrows(ServiceException.class,
                    () -> reader.ask("ASK {}", new ReadDataset(List.of("relative"), List.of())));
            assertEquals(400, malformed.status(), endpoint);
            assertEquals("dataset_parameters", malformed.code(), endpoint);
            var badQuery = assertThrows(ServiceException.class, () -> reader.select("SELECT {", left));
            assertEquals("invalid_sparql", badQuery.code(), endpoint);
            assertEquals(List.of("urn:default"), subjects(reader.select(select)), endpoint);
        }
    }

    @Test void reusesClientAcrossShortLivedConnectionsAndQueryErrors() throws Exception {
        for (String endpoint : List.of("triplebit.readonly", "triplebit.diskReadonly")) {
            var reader = new TripleBitClient(URI.create(System.getProperty(endpoint)));
            for (int i = 0; i < 20; i++) {
                var early = assertThrows(ServiceException.class,
                        () -> reader.ask("ASK {}", new ReadDataset(List.of("relative"), List.of())));
                assertEquals("dataset_parameters", early.code(), endpoint);
                var parsed = assertThrows(ServiceException.class, () -> reader.select("SELECT {"));
                assertEquals("invalid_sparql", parsed.code(), endpoint);
                assertTrue(reader.ask("ASK {}"), endpoint);
            }
        }
        System.out.println("Java SDK continues after repeated early and parsed query errors");
    }

    @Test void discoversVersionedNeighborhoodsOnRealManagedServices() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        String named = "https://example.test/java-witness%2F+&name#北京";
        writer.update("""
                INSERT DATA {
                  GRAPH <%s> { <urn:java-witness:a> <urn:java-witness:p> _:bridge }
                  GRAPH <urn:java-witness:other> { _:bridge <urn:java-witness:q> "北京"@zh }
                }
                """.formatted(named));
        var options = new NeighborhoodOptions(null, true, List.of("urn:java-witness:p", "urn:java-witness:q"),
                NeighborhoodOptions.Direction.OUT, 2, 10, null);
        String old = null;
        for (String endpoint : List.of("triplebit.readonly", "triplebit.diskReadonly")) {
            var reader = new TripleBitClient(URI.create(System.getProperty(endpoint)));
            var result = reader.neighborhood("urn:java-witness:a", options);
            old = result.version();
            assertFalse(result.truncated(), endpoint);
            assertEquals(2, result.examinedEdges(), endpoint);
            assertEquals(List.of(1, 2), result.edges().stream().map(NeighborhoodResult.Edge::hop).toList(), endpoint);
            String blank = result.edges().get(0).neighbor();
            assertTrue(blank.startsWith("_:"), endpoint);
            assertEquals("<" + named + ">", result.edges().get(0).graph(), endpoint);
            var continued = reader.neighborhood(blank, options.withVersion(old));
            assertEquals(old, continued.version(), endpoint);
            assertEquals(List.of(new NeighborhoodResult.Edge("<urn:java-witness:other>", blank,
                    "<urn:java-witness:q>", "\"北京\"@zh", "\"北京\"@zh", NeighborhoodOptions.Direction.OUT, 1)),
                    continued.edges(), endpoint);
            var narrow = new NeighborhoodOptions(named, false, List.of(), NeighborhoodOptions.Direction.OUT, 2, 10, old);
            assertEquals(1, reader.neighborhood("urn:java-witness:a", narrow).edges().size(), endpoint);
            var bound = new NeighborhoodOptions(null, true, List.of(), NeighborhoodOptions.Direction.OUT, 2, 1, old);
            assertTrue(reader.neighborhood("urn:java-witness:a", bound).truncated(), endpoint);
        }
        writer.update("CREATE GRAPH <urn:java-witness:later>");
        var reader = new TripleBitClient(URI.create(System.getProperty("triplebit.readonly")));
        var stale = options.withVersion(old);
        var error = assertThrows(ServiceException.class, () -> reader.neighborhood("urn:java-witness:a", stale));
        assertEquals(409, error.status());
        assertEquals("stale_dataset", error.code());
        System.out.println("Java SDK versioned neighborhood with original edges and stale continuation passed");
    }

    @Test void followsOriginalBoundedShortestPathsOnRealManagedReaders() throws Exception {
        String a = "urn:j-path:a", b = "urn:j-path:b", p = "urn:j-path:p";
        String graph = "https://example.test/j-path%2F+&graph#北京";
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        writer.update("""
                INSERT DATA {
                  GRAPH <%s> { <%s> <%s> _:bridge }
                  GRAPH <urn:j-path:other> { <%s> <%s> _:bridge }
                }
                """.formatted(graph, a, p, b, p));
        var both = NeighborhoodOptions.Direction.BOTH;
        var options = new NeighborhoodOptions(null, true, List.of(p), both, 3, 20, null);
        var readers = List.of("triplebit.readonly", "triplebit.diskReadonly").stream()
                .map(property -> new TripleBitClient(URI.create(System.getProperty(property)))).toList();
        String version = readers.get(0).listGraphs().version();
        var pinned = options.withVersion(version);
        for (var reader : readers) {
            var path = reader.shortestPath(a, b, pinned);
            assertEquals(ShortestPathResult.Status.FOUND, path.status());
            assertEquals(version, path.version());
            assertEquals(2, path.edges().size());
            String blank = path.edges().get(0).neighbor();
            assertTrue(blank.startsWith("_:"));
            assertEquals(List.of(
                    new ShortestPathResult.Edge("<" + graph + ">", "<" + a + ">", "<" + p + ">", blank, blank,
                            NeighborhoodOptions.Direction.OUT),
                    new ShortestPathResult.Edge("<urn:j-path:other>", "<" + b + ">", "<" + p + ">", blank, "<" + b + ">",
                            NeighborhoodOptions.Direction.IN)
            ), path.edges());
            assertEquals(List.of(path.edges().get(1)), reader.shortestPath(blank, b, pinned).edges());
            var same = reader.shortestPath(a, a, pinned);
            assertEquals(ShortestPathResult.Status.FOUND, same.status());
            assertTrue(same.edges().isEmpty());
            assertEquals(ShortestPathResult.Status.UNREACHABLE, reader.shortestPath(a, b).status());
            assertEquals(ShortestPathResult.Status.UNREACHABLE,
                    reader.shortestPath(a, b, new NeighborhoodOptions(graph, false, List.of(p), both, 3, 20, version)).status());
            assertEquals(ShortestPathResult.Status.EDGE_LIMIT,
                    reader.shortestPath(a, b, new NeighborhoodOptions(null, true, List.of(p), both, 3, 1, version)).status());
            assertEquals(ShortestPathResult.Status.HOP_LIMIT,
                    reader.shortestPath(a, b, new NeighborhoodOptions(null, true, List.of(p), both, 1, 20, version)).status());
            assertEquals(version, reader.listGraphs().version(), "path reads do not change HEAD");
            assertTrue(reader.ask("ASK { GRAPH <" + graph + "> { <" + a + "> <" + p + "> ?blank } }"));
        }
        writer.update("CREATE GRAPH <urn:j-path:later>");
        for (var reader : readers) {
            var error = assertThrows(ServiceException.class, () -> reader.shortestPath(a, b, pinned));
            assertEquals(409, error.status());
            assertEquals("stale_dataset", error.code());
        }
        System.out.println("Java SDK shortest path preserves exact RDF edges and distinguishes stale and bounded results");
    }

    @Test void listsManagedGraphsAndScopesAQuery() throws Exception {
        var writer = new TripleBitClient(URI.create(System.getProperty("triplebit.writable")));
        var readers = List.of("triplebit.readonly", "triplebit.diskReadonly").stream()
                .map(property -> new TripleBitClient(URI.create(System.getProperty(property)))).toList();
        String named = "https://example.test/java-catalog%2F+&name#part";
        String empty = "urn:java-catalog:北京";
        writer.update("""
                CREATE GRAPH <%s>; CREATE GRAPH <urn:java-catalog:a>; CREATE GRAPH <urn:java-catalog:b>;
                CREATE GRAPH <urn:java-catalog:c>; CREATE GRAPH <urn:java-catalog:d>;
                INSERT DATA { GRAPH <%s> { <urn:java-catalog:s> <urn:p> <urn:o> } }
                """.formatted(empty, named));
        List<GraphCatalogCursor> previous = new ArrayList<>();
        for (var reader : readers) {
            var page = reader.listGraphs(2);
            assertNull(page.graphs().get(0));
            assertNotNull(page.nextCursor());
            previous.add(page.nextCursor());
            var names = new ArrayList<>(page.graphs());
            int pageCount = 1;
            while (page.nextCursor() != null) {
                var cursor = page.nextCursor();
                assertEquals((long) names.size(), cursor.offset());
                assertTrue(pageCount < 20, "catalog cursor did not terminate");
                page = reader.listGraphs(3, cursor);
                assertEquals(cursor.version(), page.version());
                names.addAll(page.graphs());
                pageCount++;
            }
            assertTrue(pageCount >= 3);
            assertEquals(names.size(), new HashSet<>(names).size());
            assertEquals(names, reader.listGraphs().graphs());
            assertTrue(names.containsAll(List.of(empty, named, "urn:java-catalog:d")));
            String listed = names.stream().filter(named::equals).findFirst().orElseThrow();
            assertTrue(reader.ask("ASK { <urn:java-catalog:s> <urn:p> <urn:o> }",
                    new ReadDataset(List.of(listed), List.of())));
            assertTrue(reader.ask("ASK { GRAPH <%s> {} }".formatted(empty),
                    new ReadDataset(List.of(), List.of(empty))));
        }
        writer.update("DROP GRAPH <%s>".formatted(empty));
        for (int i = 0; i < readers.size(); i++) {
            var reader = readers.get(i);
            var old = previous.get(i);
            var stale = assertThrows(ServiceException.class, () -> reader.listGraphs(2, old));
            assertEquals(409, stale.status());
            assertEquals("stale_dataset", stale.code());
            var latest = reader.listGraphs();
            assertNotEquals(old.version(), latest.version());
            assertFalse(latest.graphs().contains(empty));
        }
        System.out.println("Java SDK version-pinned graph catalog paging and scoped query passed");
    }

    private static List<String> subjects(SelectResult table) {
        return table.rows().stream().map(row -> row.get("s").value()).toList();
    }
}
