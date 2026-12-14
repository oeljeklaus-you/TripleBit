import java.io.StringReader;
import java.net.ProxySelector;
import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;

import org.apache.jena.atlas.web.HttpException;
import org.apache.jena.rdf.model.Model;
import org.apache.jena.rdf.model.ModelFactory;
import org.apache.jena.rdfconnection.RDFConnectionRemote;
import org.apache.jena.riot.RDFFormat;

public final class JenaGraphStore {
    private static final String BASE = "https://example.org/interop/";
    private static final String SOURCE = BASE + "named";
    private static final String TARGET = BASE + "graph-store?scope=a&mode=b#named";
    private static final String EMPTY = BASE + "empty-graph-store";

    private static Model model(String triples) {
        return ModelFactory.createDefaultModel().read(
                new StringReader("@prefix ex: <" + BASE + "> .\n" + triples), null, "TURTLE");
    }

    private static void same(Model actual, Model expected, String label) {
        if (!actual.isIsomorphicWith(expected))
            throw new AssertionError(label + ": expected " + expected.size() + " triples, found " + actual.size());
    }

    private static void status(int expected, Runnable operation) {
        try {
            operation.run();
        } catch (HttpException error) {
            if (error.getStatusCode() != expected) throw error;
            return;
        }
        throw new AssertionError("Expected HTTP " + expected);
    }

    public static void main(String[] args) {
        URI service = URI.create(args[0]);
        if (!"http".equals(service.getScheme()) || !"127.0.0.1".equals(service.getHost())
                || service.getPort() <= 0 || !service.toString().equals("http://127.0.0.1:" + service.getPort()))
            throw new IllegalArgumentException("Expected the disposable loopback service");

        Model initial = model("""
            ex:graph-store ex:link _:b ; ex:value "007"^^ex:custom .
            _:b ex:label "café"@fr .
            """);
        Model append = model("ex:graph-store ex:marker \"extra\" .");
        Model replacement = model("ex:graph-store ex:status \"persisted\" .");
        Model empty = ModelFactory.createDefaultModel();

        try (var connection = RDFConnectionRemote.create()
                .destination(service.toString()).gspEndpoint("v1/data")
                .httpClient(HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5))
                        .proxy(ProxySelector.of(null)).followRedirects(HttpClient.Redirect.NEVER).build())
                .acceptHeaderGraph("text/turtle").triplesFormat(RDFFormat.NTRIPLES_UTF8).build()) {
            same(connection.fetch(), model("ex:a ex:rank 1 ; ex:value \"default only\" ."), "default graph");
            same(connection.fetch(SOURCE), model("""
                ex:a ex:rank 1 ; ex:value "café, gare\\nligne 2"@fr ; ex:link _:shared .
                ex:b ex:rank 2 ; ex:value "001"^^ex:custom ; ex:label "typed" ; ex:link _:shared .
                ex:c ex:rank 3 ; ex:value "001"^^ex:custom ; ex:label "typed" .
                _:shared ex:label "shared" .
                """), "original named graph");
            switch (args[1]) {
                case "read-only" -> {
                    status(404, () -> connection.fetch(TARGET));
                    status(403, () -> connection.put(SOURCE, initial));
                    status(403, () -> connection.load(SOURCE, append));
                    status(403, () -> connection.delete(SOURCE));
                }
                case "write" -> {
                    connection.put(TARGET, initial);
                    same(connection.fetch(TARGET), initial, "created graph");
                    connection.load(TARGET, append);
                    same(connection.fetch(TARGET), ModelFactory.createUnion(initial, append), "appended graph");
                    connection.put(TARGET, replacement);
                    same(connection.fetch(TARGET), replacement, "replaced graph");
                    connection.put(EMPTY, empty);
                    same(connection.fetch(EMPTY), empty, "registered empty graph");
                    connection.delete(EMPTY);
                    status(404, () -> connection.fetch(EMPTY));
                }
                case "reopen" -> {
                    same(connection.fetch(TARGET), replacement, "reopened graph");
                    status(404, () -> connection.fetch(EMPTY));
                }
                default -> throw new IllegalArgumentException("Unknown test phase");
            }
        }
    }
}
