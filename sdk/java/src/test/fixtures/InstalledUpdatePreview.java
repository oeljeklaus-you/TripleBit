import java.net.URI;
import java.math.BigInteger;
import java.util.List;
import org.triplebit.sdk.*;

class InstalledUpdatePreview {
    interface Task { void run() throws Exception; }
    static void error(Task task, int status, String code) throws Exception {
        try {
            task.run();
            throw new AssertionError("missing error: " + code);
        } catch (ServiceException failure) {
            if (failure.status() != status || !failure.code().equals(code))
                throw new AssertionError("wrong error " + failure.status() + " " + failure.code(), failure);
        }
    }
    static void require(boolean value) { if (!value) throw new AssertionError("unexpected preview result"); }
    public static void main(String[] args) throws Exception {
        URI uri = URI.create(args[0]);
        var client = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_OPERATOR"));
        String version = args[1], stale = args[2], named = args[3], rules = "urn:rules";
        String add = "INSERT DATA { GRAPH <urn:preview> { <urn:extra> <urn:p> <urn:o> } }";
        if (args[4].equals("timeout")) {
            error(() -> client.previewUpdate(add, version), 504, "timeout");
            return;
        }
        require(client.previewUpdate(add, version).equals(
            new UpdatePreview(version, BigInteger.ONE, BigInteger.ZERO, List.of("urn:preview"), List.of(), null)));
        require(client.previewUpdate(add, version, named, rules).equals(
            new UpdatePreview(version, BigInteger.ONE, BigInteger.ZERO, List.of("urn:preview"), List.of(), true)));
        var rejected = (UpdatePreviewRejection) client.previewUpdate(add, version, "DEFAULT", rules);
        require(rejected.report().equals(new ShaclReport(false, version, null, rules, List.of(
            new ShaclViolation("<urn:property>", "<urn:focus>", "<urn:required>", "minCount",
                null, BigInteger.ZERO, BigInteger.ONE, null, null, null, null, null)))));
        error(() -> client.previewUpdate(add, stale), 409, "stale_dataset");
        error(() -> client.previewUpdate(add, version, "DEFAULT", "urn:missing"), 404, "graph_not_found");
        var reader = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_READ"));
        error(() -> reader.previewUpdate(add, version), 403, "forbidden");
        try {
            new TripleBitClient(uri).previewUpdate(add, version);
            throw new AssertionError("anonymous preview accepted");
        } catch (IllegalArgumentException expected) {}
        try {
            client.previewUpdate(add, version, "DEFAULT", null);
            throw new AssertionError("unpaired validation scope accepted");
        } catch (IllegalArgumentException expected) {}
        System.out.println("Packaged Java update preview: typed success/rejection and exact scope/authorization");
    }
}
