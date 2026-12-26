import java.net.URI;
import java.util.List;
import java.util.Map;
import org.triplebit.sdk.ReadDataset;
import org.triplebit.sdk.SelectResult;
import org.triplebit.sdk.TripleBitClient;

class InstalledGroupKeyExists {
    private static final String XSD = "http://www.w3.org/2001/XMLSchema#";
    private static SelectResult.Term bool(boolean value) {
        return new SelectResult.Term(SelectResult.Kind.LITERAL, String.valueOf(value), null, XSD + "boolean");
    }
    private static SelectResult.Term count(int value) {
        return new SelectResult.Term(SelectResult.Kind.LITERAL, Integer.toString(value), null, XSD + "integer");
    }
    private static Map<String, SelectResult.Term> row(boolean flag, int count) {
        return Map.of("flag", bool(flag), "n", count(count));
    }
    private static void exact(SelectResult actual, List<Map<String, SelectResult.Term>> rows) {
        if (!actual.columns().equals(List.of("flag", "n")) || !actual.rows().equals(rows))
            throw new AssertionError("unexpected GROUP BY EXISTS typed result: " + actual);
    }
    public static void main(String[] args) throws Exception {
        var client = new TripleBitClient(URI.create(args[0]));
        String values = " VALUES ?order { <urn:o1> <urn:o1> <urn:o2> UNDEF } ";
        String witness = "EXISTS { GRAPH <urn:ship> { ?order <urn:step1> ?s . ?s <urn:step2> ?c . ?c <urn:step3> <urn:done> } }";
        String direct = "SELECT ?flag (COUNT(*) AS ?n) {" + values + "} GROUP BY (" + witness + " AS ?flag) ORDER BY ?flag";
        String bind = "SELECT ?flag (COUNT(*) AS ?n) {" + values + " BIND(" + witness + " AS ?flag)} GROUP BY ?flag ORDER BY ?flag";
        var expected = List.of(row(false, 1), row(true, 3));
        exact(client.select(direct), expected);
        exact(client.select(bind), expected);
        exact(client.select(direct, new ReadDataset(List.of(), List.of("urn:ship"))), expected);
        exact(client.select(direct, new ReadDataset(List.of(), List.of("urn:empty"))), List.of(row(false, 4)));
        System.out.println("Packaged Java SDK GROUP BY EXISTS typed exact direct/BIND and managed graph scope");
    }
}
