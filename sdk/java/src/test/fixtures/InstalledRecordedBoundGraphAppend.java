import java.math.BigInteger;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import org.triplebit.sdk.RecordedGraphAppendOutcomeUnknownException;
import org.triplebit.sdk.RecordedGraphAppendRejectedException;
import org.triplebit.sdk.TripleBitClient;

class InstalledRecordedBoundGraphAppend {
    static final String DATA = "<urn:a> <urn:p> \"Ω\" .\n";
    static final String LOST = "<urn:x> <urn:p> \"lost\" .\n";
    static final String ID = "a".repeat(32), LOST_ID = "b".repeat(32);
    static void check(boolean yes) { if (!yes) throw new AssertionError("recorded bound append mismatch"); }

    public static void main(String[] args) throws Exception {
        String token = System.getenv("TB_SYNTHETIC_APPEND_A");
        var a=TripleBitClient.withToken(URI.create(args[0]),token);
        var b=TripleBitClient.withToken(URI.create(args[0]),System.getenv("TB_SYNTHETIC_APPEND_B"));
        var proxy=TripleBitClient.withToken(URI.create(args[1]),token);
        String original=args[2];
        var r=a.appendBoundGraphRecordedAt(DATA,ID,original);
        check(r.inserted().equals(BigInteger.ONE) && r.deleted().equals(BigInteger.ZERO));
        check(r.equals(a.appendBoundGraphRecordedAt(DATA.getBytes(StandardCharsets.UTF_8),ID,original)));
        try { b.appendBoundGraphRecordedAt(DATA,ID,original); throw new AssertionError("cross-scope replay accepted"); }
        catch (RecordedGraphAppendRejectedException expected) {
            check(expected.status()==409 && expected.code().equals("stale_write_catalog") &&
                    expected.writeOutcome().equals("not_committed"));
        }
        try { a.appendBoundGraphRecordedAt(DATA+" ",ID,original); throw new AssertionError("changed replay accepted"); }
        catch (RecordedGraphAppendRejectedException expected) {
            check(expected.status()==409 && expected.code().equals("write_request_conflict"));
        }
        try { proxy.appendBoundGraphRecordedAt(LOST,LOST_ID,r.committedVersion()); throw new AssertionError("lost response accepted"); }
        catch (RecordedGraphAppendOutcomeUnknownException expected) {
            check(expected.writeOutcome().equals("unknown") && expected.requestId().equals(LOST_ID) &&
                    expected.expectedVersion().equals(r.committedVersion()) && !expected.getMessage().contains(token));
        }
        var rr=a.appendBoundGraphRecordedAt(LOST,LOST_ID,r.committedVersion());
        check(rr.inserted().equals(BigInteger.ONE) && rr.previousVersion().equals(r.committedVersion()));
        check(rr.equals(a.appendBoundGraphRecordedAt(LOST,LOST_ID,r.committedVersion())));
        System.out.println("{\"version\":\""+rr.committedVersion()+"\"}");
    }
}
