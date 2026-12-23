import java.net.URI;
import java.math.BigInteger;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledReceiptPreflight {
    interface Action { void run() throws Exception; }
    static void check(boolean ok) { if (!ok) throw new AssertionError("Receipt preflight mismatch"); }
    static void failure(Action action,int status,String code) throws Exception {
        try { action.run(); throw new AssertionError("Expected receipt preflight failure"); }
        catch(ServiceException e) {check(e.status()==status && code.equals(e.code()));}
    }
    public static void main(String[] args) throws Exception {
        var base=URI.create(args[0]);String version=args[1],stale=args[2];
        var client=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_OPERATOR"));
        if(args[3].equals("disabled")) failure(()->client.receiptPreflight(version),404,"not_found");
        else {
            var result=client.receiptPreflight(version,"preflight-java");
            check(result.version().equals(version) && result.used().equals(BigInteger.valueOf(3)) &&
                  result.limit().equals(BigInteger.valueOf(1024)) && result.remaining().equals(BigInteger.valueOf(1021)) &&
                  result.verifiedPages().signum()>0 && result.permanentReaderLock() && !result.rotationAuthorized());
            failure(()->client.receiptPreflight(stale),409,"stale_dataset");
            for(String role:new String[]{"READ","WRITE"}) {
                var other=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_"+role));
                failure(()->other.receiptPreflight(version),403,"forbidden");
            }
        }
        System.out.println("Installed Java receipt preflight: "+args[3]);
    }
}
