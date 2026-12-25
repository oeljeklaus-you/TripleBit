import org.triplebit.sdk.TripleBitClient;
import java.net.URI;
import java.nio.file.Path;
class InstalledBoundOrderExistsEvidence {
    public static void main(String[] args) throws Exception {
        var client = TripleBitClient.withTlsToken(URI.create(args[0]),System.getenv("TB_SYNTHETIC_TOKEN"),Path.of(args[1]));
        System.out.print(client.selectBoundGraphTsv(args[2]));
    }
}
