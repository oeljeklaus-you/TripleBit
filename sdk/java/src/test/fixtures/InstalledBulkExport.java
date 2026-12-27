import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.HexFormat;
import java.util.Arrays;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.VerifiedBulkExport;
import org.triplebit.sdk.ServiceException;

public class InstalledBulkExport {
    static final String GRAPH = "urn:report:%2F+&name#北京";
    static final String QUERY = "SELECT ?s ?v ?missing WHERE { ?s <urn:p> ?v . OPTIONAL { ?s <urn:missing> ?missing } VALUES ?copy { 1 1 } } ORDER BY ?s ?v";
    static void require(boolean result) { if (!result) throw new AssertionError("unexpected bulk export result"); }

    public static void main(String[] args) throws Exception {
        var uri = URI.create(args[0]);
        String token = System.getenv("TB_BULK_TOKEN"), pin = args[2], mode = args[3];
        var client = args[1].equals("-") ? TripleBitClient.withToken(uri, Duration.ofSeconds(15), token)
            : TripleBitClient.withTlsToken(uri, Duration.ofSeconds(15), token, Path.of(args[1]));
        if (mode.equals("default") || mode.equals("named")) {
            byte[] expected = Files.readAllBytes(Path.of(args[4]));
            try (VerifiedBulkExport result = mode.equals("default")
                     ? client.exportDefaultQueryTsv(QUERY, pin, "java-default")
                     : client.exportNamedQueryTsv(GRAPH, QUERY, pin, "java-named")) {
                require(pin.equals(result.datasetVersion()));
                require(result.byteCount() == expected.length);
                require(result.sha256().equals(HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(expected))));
                require(Arrays.equals(expected, result.openStream().readAllBytes()));
            }
        } else {
            try (var unexpected = client.exportNamedQueryTsv(GRAPH, QUERY, pin, "java-refusal")) {
                throw new AssertionError("unexpected success");
            } catch (ServiceException refusal) {
                require(refusal.code().equals(mode));
                require(!refusal.getMessage().contains(token));
            }
        }
        try (var paths = Files.list(Path.of(System.getProperty("java.io.tmpdir")))) {
            require(paths.noneMatch(p -> p.getFileName().toString().startsWith("triplebit-bulk-")));
        }
    }
}
