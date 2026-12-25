import java.net.URI;
import java.math.BigInteger;
import java.time.Duration;
import java.util.concurrent.*;
import org.triplebit.sdk.DatasetVerification;
import org.triplebit.sdk.GraphInfo;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledVerification {
    interface Action { void run() throws Exception; }
    static void check(boolean ok) {
        if (!ok) throw new AssertionError("Verification mismatch");
    }
    static void failure(Action action, int status, String code) throws Exception {
        try { action.run(); throw new AssertionError("Expected verification failure"); }
        catch (ServiceException e) { check(e.status()==status && code.equals(e.code())); }
    }
    public static void main(String[] args) throws Exception {
        URI base=URI.create(args[0]);
        String version=args[1],stale=args[2],iri=args[3],state=args[4];
        var client=TripleBitClient.withToken(base,Duration.ofSeconds(15),System.getenv("TB_SYNTHETIC_OPERATOR"));
        switch(state) {
            case "disabled" -> {
                failure(()->client.verifyDataset(version),404,"not_found");
                check(client.graphInfo(version).equals(new GraphInfo(null,version,BigInteger.ZERO,BigInteger.ZERO)));
            }
            case "healthy" -> {
                check(client.verifyDataset(version).equals(new DatasetVerification(version,"dataset",null,BigInteger.TWO)));
                check(client.verifyDataset(version,iri,null).equals(new DatasetVerification(version,"single_graph",iri,null)));
                check(client.verifyDataset(version,"DEFAULT",null).equals(new DatasetVerification(version,"single_graph",null,null)));
                check(client.verifyDataset(version,iri,null,true).equals(new DatasetVerification(version,"single_graph",iri,null,BigInteger.valueOf(65537))));
                check(client.verifyDataset(version,"DEFAULT",null,true).equals(new DatasetVerification(version,"single_graph",null,null,BigInteger.ZERO)));
                failure(()->client.verifyDataset(stale,iri,null,true),409,"stale_dataset");
                failure(()->client.verifyDataset(stale),409,"stale_dataset");
                failure(()->client.verifyDataset(version,"urn:missing",null),404,"graph_not_found");
                var read=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_READ"));
                failure(()->read.verifyDataset(version),403,"forbidden");
                check(client.graphInfo(iri,version).equals(new GraphInfo(iri,version,BigInteger.valueOf(65537),BigInteger.ONE)));
                check(client.graphInfo(version).equals(new GraphInfo(null,version,BigInteger.ZERO,BigInteger.ZERO)));
                failure(()->client.graphInfo(iri,stale),409,"stale_dataset");
                failure(()->client.graphInfo("urn:missing",version),404,"graph_not_found");
                failure(()->read.graphInfo(version),403,"forbidden");
            }
            case "damaged" -> {
                failure(()->client.verifyDataset(version),500,"verification_failed");
                failure(()->client.verifyDataset(version,iri,null),500,"verification_failed");
                failure(()->client.verifyDataset(version,iri,null,true),500,"verification_failed");
                check(client.verifyDataset(version,"DEFAULT",null,true).triples().equals(BigInteger.ZERO));
                check(client.verifyDataset(version,"DEFAULT",null).graph()==null);
                failure(()->client.graphInfo(iri,version),500,"engine_error");
                check(client.graphInfo(version).triples().equals(BigInteger.ZERO));
                failure(()->client.graphInfo(iri,stale),409,"stale_dataset");
            }
            case "memory" -> {
                failure(()->client.verifyDataset(version),422,"memory_budget");
                failure(()->client.verifyDataset(version,iri,null,true),422,"memory_budget");
                check(client.verifyDataset(version,"DEFAULT",null,true).triples().equals(BigInteger.ZERO));
            }
            case "timeout" -> {
                failure(()->client.verifyDataset(version),504,"timeout");
                failure(()->client.graphInfo(iri,version),504,"timeout");
            }
            case "cancel" -> {
                var pool=Executors.newSingleThreadExecutor();
                try {
                    var pending=pool.submit(()->{failure(()->client.verifyDataset(version,null,"verify-java"),409,"query_cancelled");return null;});
                    long until=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
                    try {
                        while(client.listQueries().stream().noneMatch(q->q.id().equals("verify-java")&&q.state().equals("running"))) {
                            check(System.nanoTime()<until);Thread.sleep(10);
                        }
                        failure(()->client.verifyDataset(version,"DEFAULT",null),503,"busy");
                        failure(()->client.graphInfo(version),503,"busy");
                    } finally {client.cancelQuery("verify-java");}
                    pending.get(5,TimeUnit.SECONDS);
                    var count=pool.submit(()->{failure(()->client.graphInfo(iri,version,"count-java"),409,"query_cancelled");return null;});
                    until=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
                    try {
                        while(client.listQueries().stream().noneMatch(q->q.id().equals("count-java")&&q.state().equals("running"))) {
                            check(System.nanoTime()<until);Thread.sleep(10);
                        }
                        failure(()->client.graphInfo(version),503,"busy");
                    } finally {client.cancelQuery("count-java");}
                    count.get(5,TimeUnit.SECONDS);
                } finally {pool.shutdownNow();}
            }
            default -> throw new AssertionError("Unknown scenario");
        }
        System.out.println("Installed Java operator integrity verification: "+state);
    }
}
