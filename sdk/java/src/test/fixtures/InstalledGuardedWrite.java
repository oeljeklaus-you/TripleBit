import java.net.URI;
import java.math.BigInteger;
import java.time.Duration;
import org.triplebit.sdk.*;

public class InstalledGuardedWrite {
    static void require(boolean value) {
        if (!value) throw new AssertionError("guarded write fixture failed");
    }
    public static void main(String[] args) throws Exception {
        var client = TripleBitClient.withToken(URI.create(args[0]), Duration.ofSeconds(15), System.getenv("TB_SYNTHETIC_WRITE"));
        var read = TripleBitClient.withToken(URI.create(args[0]), System.getenv("TB_SYNTHETIC_READ"));
        String mode = args[1], version = args[2], id = "a".repeat(32), lost = "b".repeat(32);
        String good = "INSERT DATA { <urn:focus> <urn:p> <urn:new> }";
        String bad = "DELETE DATA { <urn:focus> <urn:p> <urn:old> }";
        String lostBody = "INSERT DATA { <urn:focus> <urn:p> <urn:lost> }";
        switch(mode) {
            case "live" -> {
                var rejection = (GuardedWriteRejection) client.updateRecordedValidatedAt(bad,id,version,"DEFAULT","urn:rules");
                require(!rejection.shaclConforms() && rejection.report().results().get(0).count().equals(BigInteger.ZERO));
                require(client.writeReceipt(id).isEmpty());
                var committed = (GuardedWriteCommitted) client.updateRecordedValidatedAt(good,id,version,"DEFAULT","urn:rules");
                require(committed.shaclConforms() && committed.receipt().inserted().equals(BigInteger.ONE));
                require(committed.receipt().equals(client.writeReceipt(id).orElseThrow()));
                require(committed.equals(client.updateRecordedValidatedAt(good,id,version,"DEFAULT","urn:rules")));
                try { client.updateRecordedValidatedAt(bad,id,version,"DEFAULT","urn:rules"); throw new AssertionError("digest changed"); }
                catch(WriteOutcomeUnknownException e) { require(id.equals(e.requestId())); }
                try { client.updateRecordedValidatedAt(good,"d".repeat(32),version,"DEFAULT","urn:rules"); throw new AssertionError("stale ID accepted"); }
                catch(ServiceException e) { require(e.status()==409 && e.code().equals("stale_write_catalog")); }
                try { read.updateRecordedValidatedAt(good,"d".repeat(32),version,"DEFAULT","urn:rules"); throw new AssertionError("read token accepted"); }
                catch(ServiceException e) { require(e.status()==403 && e.code().equals("forbidden")); }
            }
            case "lost" -> {
                try { client.updateRecordedValidatedAt(lostBody,lost,version,"DEFAULT","urn:rules"); throw new AssertionError("dropped response accepted"); }
                catch(WriteOutcomeUnknownException e) { require(lost.equals(e.requestId())); }
            }
            case "recover" -> {
                var prior=client.writeReceipt(lost).orElseThrow();
                require(prior.previousVersion().equals(version));
                require(new GuardedWriteCommitted(prior).equals(client.updateRecordedValidatedAt(lostBody,lost,version,"DEFAULT","urn:rules")));
            }
            case "reserve" -> {
                String pending="f".repeat(32);
                try { client.updateRecordedValidatedAt(good,pending,version,"DEFAULT","urn:rules"); throw new AssertionError("reserve bypassed"); }
                catch(ServiceException e) { require(e.status()==507 && e.code().equals("storage_reserve")); }
                require(client.writeReceipt(pending).isEmpty());
            }
            case "timeout" -> {
                String pending="e".repeat(32);
                try { client.updateRecordedValidatedAt(good,pending,version,"DEFAULT","urn:rules"); throw new AssertionError("blocked write accepted"); }
                catch(WriteOutcomeUnknownException e) { require(pending.equals(e.requestId())); }
            }
            default -> throw new AssertionError("unknown mode");
        }
        System.out.println("Packaged Java guarded writer " + mode + " verified");
    }
}
