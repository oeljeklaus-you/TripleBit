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
            failure(client, EvidenceQuery.hybrid("urn:evidence:local", "bearing", List.of(1.0, 0.0)),
                    409, "stale_evidence");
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

        var direction = List.of(1.0, 0.0);
        var dense = client.retrieve(EvidenceQuery.vector("urn:evidence:local", direction));
        require(dense.version().equals(args[2]) && dense.hits().size() == 2, "Wrong vector generation or hits");
        var top = dense.hits().get(0);
        require(top.resource().equals("<urn:evidence:vector>") && top.vectorRank() == 1 && top.textRank() == 0
                && top.text() == null && Math.abs(top.cosine() - 1.0) < 1e-12, "Wrong exact vector rank");
        require(top.embedding().equals(new EvidenceResult.Edge("<urn:evidence:vector>", "<urn:evidence:embedding>",
                "\"[1,0]\"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON>", 0)), "Wrong original vector witness");

        var hybrid = new EvidenceQuery("urn:evidence:local", "bearing", "selected", "urn:evidence:related",
                1, 4, 2, direction, 2, 0);
        var hybridHits = client.retrieve(hybrid);
        require(hybridHits.version().equals(args[2]) && hybridHits.hits().size() == 1, "Wrong filtered hybrid result");
        var joint = hybridHits.hits().get(0);
        require(joint.resource().equals(h.resource()) && joint.textRank() == 1 && joint.vectorRank() == 1
                && joint.text().equals(h.text()) && joint.source().equals(source) && joint.paths().equals(h.paths()),
                "Filtered fusion changed RDF, paths or source");
        require(Math.abs(joint.cosine() - 0.8) < 1e-6, "Wrong filtered vector score");
        var limited = new EvidenceQuery("urn:evidence:local", "bearing", "selected", null,
                1, 0, 0, direction, 1, 1);
        var checked = client.retrieve(limited);
        require(checked.version().equals(args[2]) && checked.hits().size() == 1
                && checked.hits().get(0).resource().equals(h.resource()) && checked.hits().get(0).vectorRank() == 1,
                "Candidate or vector budget bypassed the registered filter");
        var noHits = new EvidenceQuery("urn:evidence:local", "", null, null, 0, 0, 0, direction, 0, 0);
        require(client.retrieve(noHits).hits().isEmpty(), "Zero-sized ranking must return no hits");

        var allModes = client.retrieve(EvidenceQuery.hybrid("urn:evidence:local", "bearing", direction)).hits();
        require(allModes.size() == 3 && allModes.get(0).resource().equals("<urn:evidence:hit>")
                && allModes.stream().anyMatch(x -> x.resource().equals("<urn:evidence:missing>")
                          && x.textRank() > 0 && x.vectorRank() == 0 && x.embedding() == null && x.cosine() == null)
                && allModes.stream().anyMatch(x -> x.resource().equals("<urn:evidence:vector>")
                          && x.textRank() == 0 && x.vectorRank() > 0 && x.text() == null),
                "Hybrid must allow either modality without inventing the other");
        failure(client, EvidenceQuery.vector("urn:evidence:unregistered", direction), 404, "evidence_graph");
        System.out.println("Installed Java evidence: keyword, exact vector and filtered hybrid verify committed RDF and provenance");
    }
}
