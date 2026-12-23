import java.math.BigInteger;
import java.net.URI;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.WriteOutcomeUnknownException;

class InstalledFencedWrite {
    static final String FIRST = "1".repeat(32);
    static final String ABSENT = "2".repeat(32);
    static final String FRESH = "3".repeat(32);
    static final String DATA = "INSERT DATA { <urn:fence> <urn:p> <urn:once> }";
    static final String OTHER = "INSERT DATA { <urn:fence> <urn:p> <urn:fresh> }";

    interface Action { void run() throws Exception; }
    static void check(boolean yes) { if (!yes) throw new AssertionError(); }
    static void error(int status, String code, Action action) throws Exception {
        try { action.run(); }
        catch (ServiceException e) {
            if (e.status() == status && code.equals(e.code())) return;
            throw e;
        }
        throw new AssertionError("Expected " + code);
    }

    public static void main(String[] args) throws Exception {
        var writer = TripleBitClient.withToken(URI.create(args[0]), System.getenv("TB_SYNTHETIC_WRITE"));
        String mode = args[1], original = args[2];
        if (mode.equals("old-restored")) {
            var restored = writer.writeReceiptUsage();
            check(!restored.version().equals(original) && restored.used().signum() == 0);
            error(409, "stale_write_catalog", () -> writer.updateRecordedAt(DATA, FIRST, original));
            check(writer.writeReceipt(FIRST).isEmpty() && restored.equals(writer.writeReceiptUsage()));
            check(writer.select("SELECT ?o { <urn:fence> <urn:p> ?o }").rows().isEmpty());
            writer.updateRecordedAt(OTHER, FRESH, restored.version());
            check(writer.writeReceipt(FRESH).orElseThrow().inserted().equals(BigInteger.ONE));
            check(writer.writeReceiptUsage().used().equals(BigInteger.ONE));
            return;
        }
        if (mode.equals("current-restored") || mode.equals("reopened")) {
            var receipt = writer.writeReceipt(FIRST).orElseThrow();
            var before = writer.writeReceiptUsage();
            writer.updateRecordedAt(DATA, FIRST, original);
            check(receipt.equals(writer.writeReceipt(FIRST).orElseThrow()));
            check(before.equals(writer.writeReceiptUsage()));
            check(writer.select("SELECT ?o { <urn:fence> <urn:p> ?o }").rows().size() == 1);
            return;
        }
        var proxy = TripleBitClient.withToken(URI.create(args[3]), System.getenv("TB_SYNTHETIC_WRITE"));
        var reader = TripleBitClient.withToken(URI.create(args[0]), System.getenv("TB_SYNTHETIC_READ"));
        check(writer.writeReceiptUsage().version().equals(original));
        check(writer.writeReceipt(FIRST).isEmpty());
        error(403, "forbidden", () -> reader.updateRecordedAt(DATA, FIRST, original));
        for (String bad : new String[]{"", "x", "1-2\r\n", "1".repeat(21)+"-1", null}) {
            try { proxy.updateRecordedAt(DATA, FIRST, bad); throw new AssertionError("bad version"); }
            catch (IllegalArgumentException expected) {}
        }
        try {
            proxy.updateRecordedAt(DATA, FIRST, original);
            throw new AssertionError("expected lost acknowledgment");
        } catch (WriteOutcomeUnknownException e) { check(FIRST.equals(e.requestId())); }
        var receipt = writer.writeReceipt(FIRST).orElseThrow();
        var current = writer.writeReceiptUsage();
        check(receipt.previousVersion().equals(original) && receipt.committedVersion().equals(current.version()));
        check(receipt.inserted().equals(BigInteger.ONE) && receipt.deleted().signum()==0);
        writer.updateRecordedAt(DATA, FIRST, original);
        check(receipt.equals(writer.writeReceipt(FIRST).orElseThrow()));
        error(409, "write_request_mismatch", () -> writer.updateRecordedAt(OTHER, FIRST, original));
        error(409, "stale_write_catalog", () -> writer.updateRecordedAt(OTHER, ABSENT, original));
        check(current.equals(writer.writeReceiptUsage()) && writer.writeReceipt(ABSENT).isEmpty());
        check(writer.select("SELECT ?o { <urn:fence> <urn:p> ?o }").rows().size() == 1);
    }
}
