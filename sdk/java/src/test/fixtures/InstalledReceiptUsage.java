import java.math.BigInteger;
import java.net.URI;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.WriteReceiptUsage;

class InstalledReceiptUsage {
    interface Action { void run() throws Exception; }

    static void error(int status, Action action) throws Exception {
        try { action.run(); }
        catch (ServiceException e) {
            if (e.status() == status) return;
            throw e;
        }
        throw new AssertionError("Expected status " + status);
    }

    public static void main(String[] args) throws Exception {
        var uri = URI.create(args[0]);
        var monitor = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_MONITOR"));
        if (args[1].equals("disabled")) {
            error(404, monitor::writeReceiptUsage);
            return;
        }
        var read = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_READ"));
        error(403, read::writeReceiptUsage);
        error(403, () -> monitor.ask("ASK {}"));
        error(403, () -> monitor.writeReceipt("0".repeat(32)));
        error(403, () -> monitor.update("INSERT DATA { <urn:denied> <urn:test> <urn:value> }"));
        var expected = new WriteReceiptUsage(args[1], new BigInteger(args[2]),
                new BigInteger(args[3]), new BigInteger(args[4]));
        if (!monitor.writeReceiptUsage().equals(expected)) throw new AssertionError("Wrong receipt usage");
        var writer = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_WRITE"));
        if (!writer.writeReceiptUsage().equals(expected)) throw new AssertionError("Wrong writer receipt usage");
    }
}
