import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.HashSet;
import java.util.LinkedHashMap;
import org.triplebit.sdk.GraphCreationOutcomeUnknownException;
import org.triplebit.sdk.GraphCreationRejectedException;
import org.triplebit.sdk.TripleBitClient;

/** Runs only against a packaged SDK JAR and explicitly disposable services. */
class InstalledGraphCreation {
    private static final String PAYLOAD = "<urn:java-sdk:exact> <urn:p> \"Ω\" .\n";

    public static void main(String[] args) throws Exception {
        String mode = args[0];
        var url = URI.create(args[1]);
        var token = System.getenv("TB_SYNTHETIC_GRAPH_TOKEN");
        var client = token == null ? new TripleBitClient(url) : TripleBitClient.withToken(url, token);
        switch (mode) {
            case "live" -> {
                String defaultGraph = client.getDefaultGraph();
                var known = new LinkedHashMap<String, String>();
                known.put(client.createGraph(PAYLOAD), PAYLOAD);
                known.put(client.createGraph(PAYLOAD.getBytes(StandardCharsets.UTF_8)), PAYLOAD);
                known.put(client.createGraph(new byte[0]), "");
                check(known.size() == 3, "independent creates did not return distinct names");
                if (args[2].equals("rdf")) {
                    known.put(client.createGraph("@prefix e: <urn:e:> . e:s e:p \"ttl\" .", "text/turtle"),
                            "<urn:e:s> <urn:e:p> \"ttl\" .\n");
                    known.put(client.createGraph("<rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\" xmlns:p=\"urn:x:\"><rdf:Description rdf:about=\"urn:x:s\"><p:p>xml</p:p></rdf:Description></rdf:RDF>", "application/rdf+xml"),
                            "<urn:x:s> <urn:x:p> \"xml\" .\n");
                    known.put(client.createGraph("{\"@id\":\"urn:x:s\",\"urn:x:p\":\"json\"}", "application/ld+json"),
                            "<urn:x:s> <urn:x:p> \"json\" .\n");
                    check(known.size() == 6, "multiple media types reused a graph name");
                } else {
                    denied(415, "rdf_dependency", () -> client.createGraph("<urn:s> <urn:p> <urn:o> .", "text/turtle"));
                }
                denied(400, "invalid_rdf", () -> client.createGraph("<urn:s> <urn:p>"));
                var names = new HashSet<>(known.keySet());
                names.add(null);
                check(new HashSet<>(client.listGraphs().graphs()).equals(names), "unexpected generated graph catalog");
                check(client.getDefaultGraph().equals(defaultGraph), "default graph changed");
                for (var entry : known.entrySet()) {
                    check(client.getNamedGraph(entry.getKey()).equals(entry.getValue()), "graph bytes differ");
                    System.out.println(entry.getKey() + "\t" + Base64.getEncoder().encodeToString(entry.getValue().getBytes(StandardCharsets.UTF_8)));
                }
            }
            case "reject" -> denied(Integer.parseInt(args[2]), args[3], () -> client.createGraph(PAYLOAD));
            case "auth-create" -> System.out.println(client.createGraph(PAYLOAD));
            case "lost" -> {
                try {
                    client.createGraph(PAYLOAD);
                } catch (GraphCreationOutcomeUnknownException unknown) {
                    check("unknown".equals(unknown.writeOutcome()), "lost result certainty is wrong");
                    System.out.println("Unconfirmed result; no automatic retry");
                    return;
                }
                throw new AssertionError("lost acknowledgment was not reported");
            }
            default -> throw new AssertionError("unknown graph creation fixture mode");
        }
    }

    @FunctionalInterface private interface Call { void run() throws Exception; }

    private static void denied(int status, String code, Call call) throws Exception {
        try {
            call.run();
        } catch (GraphCreationRejectedException error) {
            check(status == error.status() && code.equals(error.code())
                    && "not_committed".equals(error.writeOutcome()), "unexpected denial");
            return;
        }
        throw new AssertionError("request was not rejected before publication");
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
