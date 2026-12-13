import java.net.URI;
import java.util.List;
import org.triplebit.sdk.EvidenceQuery;
import org.triplebit.sdk.EvidenceResult;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledEvidence {
    private static void require(boolean allowed, String message) {
        if (!allowed) throw new AssertionError(message);
    }

    private static void failure(TripleBitClient client, EvidenceQuery query, int status, String code) throws Exception {
        try {
            client.retrieve(query);
            throw new AssertionError("Expected " + code);
        } catch (ServiceException problem) {
            require(problem.status() == status && problem.code().equals(code), "Unexpected service error " + problem);
        }
    }

    public static void main(String[] args) throws Exception {
        var client = new TripleBitClient(URI.create(args[0]));
        var query = new EvidenceQuery("urn:evidence:local", "bearing", "selected", "urn:evidence:related", 1, 4, 2);
        if (args[1].equals("stale")) {
            failure(client, query, 409, "stale_evidence");
            return;
        }
        var result = client.retrieve(query);
        require(result.graph().equals("<urn:evidence:local>") && result.version().equals(args[2]), "Wrong scope");
        require(result.hits().size() == 1, "Wrong number of hits");
        var h = result.hits().get(0);
        require(h.resource().equals("<urn:evidence:hit>") && h.textRank() == 1, "Wrong hit");
        require(h.text().object().equals("\"bearing\""), "Missing original text witness");
        var source = new EvidenceResult.Source("complete", null, "<urn:evidence:doc>", args[3],
                "<urn:evidence:rep>", 1, 3, args[4]);
        require(h.source().equals(source), "Wrong document revision or code-point span: " + h.source());
        var path = h.paths().stream().filter(x -> x.target().equals("<urn:evidence:last>")).findFirst().orElseThrow();
        require(path.edges().equals(List.of(
                new EvidenceResult.Edge("<urn:evidence:hit>", "<urn:evidence:related>", "<urn:evidence:link>", 1),
                new EvidenceResult.Edge("<urn:evidence:link>", "<urn:evidence:related>", "<urn:evidence:last>", 2))),
                "Wrong graph witness");
        var empty = client.retrieve(EvidenceQuery.keyword("urn:evidence:local", "notfound"));
        require(empty.hits().isEmpty() && empty.version().equals(args[2]), "Wrong empty result");
        var all = client.retrieve(EvidenceQuery.keyword("urn:evidence:local", "bearing")).hits();
        require(all.size() == 2 && all.stream().anyMatch(x -> x.resource().equals("<urn:evidence:missing>")
                && x.source().state().equals("missing") && x.source().quote() == null), "Invented citation");
        failure(client, EvidenceQuery.keyword("urn:evidence:unregistered", "bearing"), 404, "evidence_graph");
        System.out.println("Installed Java keyword evidence: real committed RDF, Unicode source, graph boundary");
    }
}
