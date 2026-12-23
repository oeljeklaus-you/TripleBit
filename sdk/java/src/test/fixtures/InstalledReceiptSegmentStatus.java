import java.net.URI;
import java.math.BigInteger;
import java.util.List;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.ReceiptSegmentStatus;

class InstalledReceiptSegmentStatus {
    interface Action {void run() throws Exception;}
    static void check(boolean ok) {if(!ok) throw new AssertionError("Receipt segment status mismatch");}
    static void fail(Action action,int status,String code) throws Exception {
        try {action.run();throw new AssertionError("Expected error");}
        catch(ServiceException e) {check(e.status()==status && code.equals(e.code()));}
    }
    public static void main(String[] args) throws Exception {
        var base=URI.create(args[0]);String version=args[1],stale=args[2],segment=args[3],state=args[4];
        var op=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_OPERATOR"));
        if(state.equals("disabled")) fail(()->op.receiptSegmentStatus(version),404,"not_found");
        else if(state.equals("damaged")) fail(()->op.receiptSegmentStatus(version),500,"verification_failed");
        else {
            var actual=op.receiptSegmentStatus(version,"segment-status-java");
            check(actual.equals(new ReceiptSegmentStatus(version,BigInteger.ONE,BigInteger.valueOf(1024),
                    BigInteger.valueOf(1023),List.of(segment),BigInteger.ONE,BigInteger.valueOf(64),
                    BigInteger.valueOf(63),BigInteger.TWO,BigInteger.valueOf(4096))));
            fail(()->op.receiptSegmentStatus(stale),409,"stale_dataset");
            for(String role:List.of("READ","WRITE","RECEIPT_MONITOR")){
                var other=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_"+role));
                fail(()->other.receiptSegmentStatus(version),403,"forbidden");
            }
        }
        System.out.println("Installed Java receipt segment status: "+state);
    }
}
