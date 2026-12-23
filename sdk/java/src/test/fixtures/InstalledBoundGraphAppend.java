import java.math.BigInteger;
import java.net.URI;
import org.triplebit.sdk.GraphAppendOutcomeUnknownException;
import org.triplebit.sdk.GraphAppendRejectedException;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledBoundGraphAppend {
    static final String A = "<urn:s> <urn:p> \"a\" .\n";
    static final String B = "<urn:s> <urn:p> \"b\" .\n";
    static final String LOST = "<urn:s> <urn:p> \"lost\" .\n";
    static void check(boolean yes) { if (!yes) throw new AssertionError("bound append mismatch"); }

    public static void main(String[] args) throws Exception {
        var a=TripleBitClient.withToken(URI.create(args[0]),System.getenv("TB_SYNTHETIC_APPEND_A"));
        var b=TripleBitClient.withToken(URI.create(args[0]),System.getenv("TB_SYNTHETIC_APPEND_B"));
        var proxy=TripleBitClient.withToken(URI.create(args[1]),System.getenv("TB_SYNTHETIC_APPEND_A"));
        check(a.appendBoundGraph(A).equals(BigInteger.ONE));
        check(a.appendBoundGraph(A).equals(BigInteger.ZERO));
        check(b.appendBoundGraph(B.getBytes(java.nio.charset.StandardCharsets.UTF_8)).equals(BigInteger.ONE));
        try { a.appendBoundGraph("_:b <urn:p> <urn:x> ."); throw new AssertionError("blank accepted"); }
        catch (GraphAppendRejectedException expected) {
            check(expected.status()==400 && expected.code().equals("invalid_ground_batch")
                    && expected.writeOutcome().equals("not_committed"));
        }
        try { a.ask("ASK {}"); throw new AssertionError("write-only credential read allowed"); }
        catch (ServiceException expected) { check(expected.status()==403); }
        try { proxy.appendBoundGraph(LOST); throw new AssertionError("lost response accepted"); }
        catch (GraphAppendOutcomeUnknownException expected) {
            check(expected.writeOutcome().equals("unknown") && !expected.getMessage().contains(System.getenv("TB_SYNTHETIC_APPEND_A")));
        }
    }
}
