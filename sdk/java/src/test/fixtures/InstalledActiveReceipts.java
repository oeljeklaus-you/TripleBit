import java.net.URI;
import java.math.BigInteger;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.ServiceException;

class InstalledActiveReceipts {
    interface Action { void run() throws Exception; }
    static void check(boolean ok) { if (!ok) throw new AssertionError("Active receipt page mismatch"); }
    static void fail(Action action,int status,String code) throws Exception {
        try { action.run(); throw new AssertionError("Expected failure"); }
        catch(ServiceException e) {check(e.status()==status && code.equals(e.code()));}
    }
    public static void main(String[] args) throws Exception {
        var base=URI.create(args[0]);String version=args[1],stale=args[2];
        var operator=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_OPERATOR"));
        if(args[3].equals("disabled")) fail(()->operator.activeReceipts(),404,"not_found");
        else {
            var writer=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_WRITE"));
            var page=operator.activeReceipts(2,null,version);
            check(page.usage().version().equals(version) && page.usage().used().equals(BigInteger.valueOf(3)));
            check(page.receipts().size()==2 && page.nextAfter().equals(String.format("%032x",2)));
            var end=operator.activeReceipts(2,page.nextAfter(),version);
            check(end.receipts().size()==1 && end.nextAfter()==null && end.usage().equals(page.usage()));
            for(var row:page.receipts()) check(writer.writeReceipt(row.requestId()).orElseThrow().equals(row));
            check(writer.writeReceipt(end.receipts().getFirst().requestId()).orElseThrow().equals(end.receipts().getFirst()));
            fail(()->operator.activeReceipts(2,page.nextAfter(),stale),409,"stale_dataset");
            for(String role:new String[]{"READ","WRITE","RECEIPT_MONITOR"}) {
                var other=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_"+role));
                fail(()->other.activeReceipts(),403,"forbidden");
            }
        }
        System.out.println("Installed Java active receipt page: "+args[3]);
    }
}
