import java.net.URI;
import java.time.Duration;
import java.util.List;
import org.triplebit.sdk.ReadDataset;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

/** Runs only against the SDK JAR produced by Maven and a disposable managed dataset. */
class InstalledCredentials {
    public static void main(String[] args) throws Exception {
        var url = URI.create(args[0]);
        var anonymous = new TripleBitClient(url);
        var reader = TripleBitClient.withToken(url, System.getenv("TB_SYNTHETIC_READ"));
        var writer = TripleBitClient.withToken(url, Duration.ofSeconds(8), System.getenv("TB_SYNTHETIC_WRITE"));
        var noUpdates = TripleBitClient.withToken(URI.create(args[1]), System.getenv("TB_SYNTHETIC_WRITE"));
        String graph = "urn:java-credential-check";
        String insert = "INSERT DATA { GRAPH <" + graph + "> { <urn:java-credential:s> <urn:p> <urn:o> } }";
        String old = reader.listGraphs().version();
        denied(401, "unauthenticated", () -> anonymous.update(insert));
        denied(401, "unauthenticated", anonymous::listGraphs);
        denied(401, "unauthenticated", () -> anonymous.getNamedGraph(graph));
        denied(403, "forbidden", () -> reader.update(insert));
        denied(403, "read_only", () -> noUpdates.update(insert));
        check(old.equals(reader.listGraphs().version()), "a denied request changed the catalog");

        writer.update(insert);
        check(reader.listGraphs().graphs().contains(graph), "authenticated graph catalog is missing the write");
        check(reader.ask("ASK { <urn:java-credential:s> <urn:p> <urn:o> }",
                new ReadDataset(List.of(graph), List.of())), "authenticated scoped ASK did not see the write");
        check(reader.select("SELECT ?s { GRAPH <" + graph + "> { ?s <urn:p> <urn:o> } }")
                .rows().size() == 1, "authenticated SELECT did not see the write");
        String committed = reader.listGraphs().version();
        check(reader.getNamedGraph(graph).strip().equals("<urn:java-credential:s> <urn:p> <urn:o> ."),
                "authenticated Graph Store read did not see the selected graph");
        check(!reader.getDefaultGraph().contains("<urn:java-credential:s>"),
                "Graph Store default read leaked the named graph");
        check(committed.equals(reader.listGraphs().version()), "Graph Store read advanced the catalog");
        System.out.println("Packaged Java SDK reads exactly one managed graph with a read credential");
        check(!reader.explain("SELECT ?s { ?s ?p ?o }").isBlank(), "authenticated EXPLAIN is empty");
        System.out.println("Packaged Java SDK authenticates to the loopback API and enforces role and write gates");
    }

    @FunctionalInterface
    private interface Call { void run() throws Exception; }

    private static void denied(int status, String code, Call call) throws Exception {
        try {
            call.run();
        } catch (ServiceException error) {
            check(status == error.status() && code.equals(error.code()), "unexpected denial");
            return;
        }
        throw new AssertionError("request was not denied");
    }

    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }
}
