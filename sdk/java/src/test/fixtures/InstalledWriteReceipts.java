import java.math.BigInteger;
import java.net.URI;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicReference;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.WriteOutcomeUnknownException;

class InstalledWriteReceipts {
    static final String DROP = "d".repeat(32);
    static final String INTERRUPT = "a".repeat(32);
    static final String TYPED = "b".repeat(32);
    static final String DROP_DATA = "INSERT DATA { _:node <urn:java-receipt> <urn:drop> }";
    static final String INTERRUPT_DATA = "INSERT DATA { _:node <urn:java-receipt> <urn:interrupt> }";

    interface Action { void run() throws Exception; }

    static void check(boolean yes) { if (!yes) throw new AssertionError(); }

    static void error(int status, String code, Action action) throws Exception {
        try { action.run(); }
        catch (ServiceException e) {
            if (e.status() == status && e.code().equals(code)) return;
            throw e;
        }
        throw new AssertionError("Expected " + code);
    }

    public static void main(String[] args) throws Exception {
        String write = System.getenv("TB_SYNTHETIC_WRITE");
        var direct = TripleBitClient.withToken(URI.create(args[0]), write);
        if (args[1].equals("reopened")) {
            for (String id : new String[] {DROP, INTERRUPT}) check(direct.writeReceipt(id).isPresent());
            check(direct.select("SELECT ?s ?o { ?s <urn:java-receipt> ?o }").rows().size() == 2);
            return;
        }
        if (args[1].equals("reserve")) {
            var prior = direct.writeReceipt(DROP).orElseThrow();
            direct.updateRecorded(DROP_DATA, DROP);
            check(prior.equals(direct.writeReceipt(DROP).orElseThrow()));
            error(507, "storage_reserve", () -> direct.updateRecorded(DROP_DATA, TYPED));
            check(direct.writeReceipt(TYPED).isEmpty());
            return;
        }
        if (args[1].equals("reserve-resume")) {
            direct.updateRecorded(DROP_DATA, TYPED);
            check(direct.writeReceipt(TYPED).orElseThrow().inserted().equals(BigInteger.ONE));
            return;
        }
        var proxy = TripleBitClient.withToken(URI.create(args[1]), Duration.ofSeconds(10), write);
        var read = TripleBitClient.withToken(URI.create(args[0]), System.getenv("TB_SYNTHETIC_READ"));
        error(403, "forbidden", () -> read.writeReceipt(DROP));
        check(direct.writeReceipt(DROP).isEmpty());
        for (String bad : new String[] {"D".repeat(32), "../sparql", "d".repeat(33), null}) {
            try { proxy.writeReceipt(bad); throw new AssertionError("invalid ID"); }
            catch (IllegalArgumentException expected) {}
            try { proxy.updateRecorded(DROP_DATA, bad); throw new AssertionError("invalid ID"); }
            catch (IllegalArgumentException expected) {}
        }
        try {
            proxy.updateRecorded(DROP_DATA, DROP);
            throw new AssertionError("Expected a lost response");
        } catch (WriteOutcomeUnknownException e) {
            check(DROP.equals(e.requestId()) && e.getMessage().contains(DROP));
        }
        var first = direct.writeReceipt(DROP).orElseThrow();
        check(first.requestId().equals(DROP) && first.inserted().equals(BigInteger.ONE)
                && first.deleted().signum() == 0 && !first.previousVersion().equals(first.committedVersion()));
        direct.updateRecorded(DROP_DATA, DROP);
        check(first.equals(direct.writeReceipt(DROP).orElseThrow()));
        error(409, "write_request_mismatch", () -> direct.updateRecorded(DROP_DATA + " ", DROP));

        var outcome = new AtomicReference<Throwable>();
        Thread submitter = new Thread(() -> {
            try { proxy.updateRecorded(INTERRUPT_DATA, INTERRUPT); }
            catch (Throwable failure) { outcome.set(failure); }
        });
        submitter.start();
        long deadline = System.nanoTime() + Duration.ofSeconds(5).toNanos();
        while (direct.writeReceipt(INTERRUPT).isEmpty() && System.nanoTime() < deadline) Thread.sleep(20);
        check(direct.writeReceipt(INTERRUPT).isPresent());
        submitter.interrupt();
        submitter.join(3000);
        check(!submitter.isAlive() && outcome.get() instanceof InterruptedException);
        check(direct.writeReceipt(INTERRUPT).orElseThrow().inserted().equals(BigInteger.ONE));
        error(504, "write_admission_timeout", () -> proxy.updateRecorded(DROP_DATA, TYPED));
        error(507, "write_receipt_capacity", () -> proxy.updateRecorded(DROP_DATA, "c".repeat(32)));
        error(404, "http_error", () -> proxy.writeReceipt(TYPED));
        error(200, "response_format", () -> proxy.writeReceipt("e".repeat(32)));
        error(200, "response_too_large", () -> proxy.writeReceipt("f".repeat(32)));
    }
}
