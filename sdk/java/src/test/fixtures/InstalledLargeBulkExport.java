import java.io.BufferedInputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.Arrays;
import java.util.HexFormat;
import org.triplebit.sdk.TripleBitClient;

public class InstalledLargeBulkExport {
    static final String GRAPH = "urn:bulk:report";
    static final String QUERY = "SELECT ?value { ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value }";
    static void require(boolean result) { if (!result) throw new AssertionError("unexpected large bulk export result"); }
    public static void main(String[] args) throws Exception {
        var client = TripleBitClient.withToken(URI.create(args[0]), Duration.ofSeconds(35), System.getenv("TB_BULK_TOKEN"));
        String pin = args[1], expectedDigest = args[3];
        long expectedBytes = Long.parseLong(args[2]);
        int expectedRows = Integer.parseInt(args[4]);
        Path privateRoot = Path.of(System.getProperty("java.io.tmpdir"));
        byte[] header = "?value\n".getBytes(StandardCharsets.US_ASCII);
        byte[] row = ("\"" + "x".repeat(768) + "\"\n").getBytes(StandardCharsets.US_ASCII);
        var digest = MessageDigest.getInstance("SHA-256");
        long bytes = 0;
        int rows = 0;
        try (var result = client.exportNamedQueryTsv(GRAPH, QUERY, pin, "java-large-bulk")) {
            require(pin.equals(result.datasetVersion()));
            require(result.byteCount() == expectedBytes);
            require(result.sha256().equals(expectedDigest));
            try (var directories = Files.list(privateRoot)) {
                var spools = directories.toList();
                require(spools.size() == 1);
                Path directory = spools.get(0);
                require(Files.getPosixFilePermissions(directory).equals(PosixFilePermissions.fromString("rwx------")));
                Path file = directory.resolve("result.tsv");
                require(Files.getPosixFilePermissions(file).equals(PosixFilePermissions.fromString("rw-------")));
                require(Files.size(file) == expectedBytes);
            }
            try (var input = new BufferedInputStream(result.openStream())) {
                byte[] actual = input.readNBytes(header.length);
                require(Arrays.equals(header, actual)); digest.update(actual); bytes += actual.length;
                while ((actual = input.readNBytes(row.length)).length != 0) {
                    require(Arrays.equals(row, actual));
                    rows++; bytes += actual.length; digest.update(actual);
                    require(rows <= expectedRows);
                }
            }
        }
        require(rows == expectedRows && bytes == expectedBytes);
        require(expectedDigest.equals(HexFormat.of().formatHex(digest.digest())));
        try (var paths = Files.list(privateRoot)) { require(paths.findAny().isEmpty()); }
        System.out.println("Verified actual managed Java bulk TSV: rows=" + rows + " bytes=" + bytes + " sha256=" + expectedDigest);
    }
}
