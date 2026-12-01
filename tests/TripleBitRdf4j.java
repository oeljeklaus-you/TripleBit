import org.eclipse.rdf4j.query.BindingSet;
import org.eclipse.rdf4j.query.TupleQueryResult;
import org.eclipse.rdf4j.repository.RepositoryConnection;
import org.eclipse.rdf4j.repository.sparql.SPARQLRepository;

public final class TripleBitRdf4j {
    private static String one(RepositoryConnection connection, String query, String variable) {
        try (TupleQueryResult result = connection.prepareTupleQuery(query).evaluate()) {
            if (!result.hasNext()) throw new AssertionError("query returned no rows");
            BindingSet row = result.next();
            String value = row.getValue(variable).stringValue();
            if (result.hasNext()) throw new AssertionError("query returned more than one row");
            return value;
        }
    }

    public static void main(String[] args) {
        SPARQLRepository repository = new SPARQLRepository(args[0]);
        repository.init();
        try (RepositoryConnection connection = repository.getConnection()) {
            connection.prepareUpdate("""
                INSERT DATA {
                  <urn:root> <urn:left> <urn:a> .
                  GRAPH <urn:rdf4j:left> { <urn:a> <urn:p> <urn:b> }
                  GRAPH <urn:rdf4j:right> { <urn:b> <urn:q> <urn:c> }
                }
                """).execute();
            String join = """
                SELECT ?end WHERE {
                  <urn:root> <urn:left> ?a .
                  GRAPH <urn:rdf4j:left> { ?a <urn:p> ?b }
                  GRAPH <urn:rdf4j:right> { ?b <urn:q> ?end }
                }
                """;
            if (!one(connection, join, "end").equals("urn:c"))
                throw new AssertionError("cross-graph join returned the wrong value");
            connection.prepareUpdate("""
                CLEAR GRAPH <urn:rdf4j:left>;
                INSERT DATA { GRAPH <urn:rdf4j:left> { <urn:a> <urn:p> <urn:new> } }
                """).execute();
            String preserved = """
                SELECT ?end WHERE {
                  GRAPH <urn:rdf4j:left> { <urn:a> <urn:p> ?middle }
                  GRAPH <urn:rdf4j:right> { <urn:b> <urn:q> ?end }
                }
                """;
            if (!one(connection, preserved, "end").equals("urn:c"))
                throw new AssertionError("replacing one graph changed the other graph");
            if (!connection.prepareBooleanQuery(
                    "ASK { GRAPH <urn:rdf4j:left> { <urn:a> <urn:p> <urn:new> } }").evaluate())
                throw new AssertionError("replacement graph was not visible");
        } finally {
            repository.shutDown();
        }
        System.out.println("RDF4J SPARQLRepository named-graph round trip passed");
    }
}
