import java.net.URI;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

/** Runs against the packaged SDK and real export-only loopback credentials. */
class InstalledBoundGraphExport {
    public static void main(String[] args) throws Exception {
        var uri = URI.create(args[0]);
        var only = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_EXPORT_ONLY"));
        String turtle = only.exportBoundGraph();
        if (!turtle.contains("<urn:export-allowed> <urn:p> <urn:o>") ||
                turtle.contains("urn:export-denied") || turtle.contains("urn:export-default"))
            throw new AssertionError("unexpected scope for graph export");
        var empty = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_EXPORT_EMPTY"));
        if (!empty.exportBoundGraph().isEmpty()) throw new AssertionError("expected an empty named graph");
        var missing = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_EXPORT_MISSING"));
        denied(503, "graph_unavailable", missing::exportBoundGraph);
        denied(403, "forbidden", () -> only.getNamedGraph("urn:export-other"));
        try {
            new TripleBitClient(uri).exportBoundGraph();
            throw new AssertionError("anonymous client made a bound graph export request");
        } catch (IllegalArgumentException expected) {
            // Invalid credentials fail before transport.
        }
        System.out.println("Packaged Java SDK downloads only the credential-bound Turtle graph");
    }

    private static void denied(int status, String code, Checked call) throws Exception {
        try {
            call.run();
        } catch (ServiceException error) {
            if (error.status() == status && code.equals(error.code())) return;
            throw error;
        }
        throw new AssertionError("expected a typed export denial");
    }

    @FunctionalInterface
    interface Checked { void run() throws Exception; }
}
