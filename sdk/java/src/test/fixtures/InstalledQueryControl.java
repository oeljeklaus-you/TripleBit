import java.net.URI;
import java.math.BigInteger;
import java.util.List;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledQueryControl {
    static void check(boolean ok) {
        if(!ok)throw new AssertionError("query control mismatch");
    }
    public static void main(String[] args) throws Exception {
        URI base=URI.create(args[0]);
        var operator=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_OPERATOR"));
        var reader=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_READ"));
        try {reader.listQueries();throw new AssertionError("read role listed operations");}
        catch(ServiceException e){check(e.status()==403 && "forbidden".equals(e.code()));}
        try {reader.cancelQuery("pending");throw new AssertionError("read role cancelled query");}
        catch(ServiceException e){check(e.status()==403 && "forbidden".equals(e.code()));}
        var queries=operator.listQueries();
        check(queries.stream().map(q->q.id()).toList().equals(List.of("long","pending")));
        check(queries.stream().map(q->q.state()).toList().equals(List.of("running","queued")));
        check(queries.stream().allMatch(q->q.elapsedMs().compareTo(BigInteger.ZERO)>=0));
        operator.cancelQuery("pending");
        operator.cancelQuery("long");
        try {operator.cancelQuery("../bad");throw new AssertionError("accepted invalid id");}
        catch(IllegalArgumentException e){}
        while(!operator.listQueries().isEmpty()) Thread.sleep(10);
        String slow="SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }";
        var executor=java.util.concurrent.Executors.newSingleThreadExecutor();
        try {
            var read=executor.submit(()->reader.selectWithId(slow,"java-long"));
            long limit=System.nanoTime()+5_000_000_000L;
            while(operator.listQueries().stream().noneMatch(q->q.id().equals("java-long")&&q.state().equals("running"))) {
                check(System.nanoTime()<limit);Thread.sleep(10);
            }
            try {reader.askWithId("ASK {}","java-long");throw new AssertionError("duplicate ID accepted");}
            catch(ServiceException e){check(e.status()==409&&e.code().equals("duplicate_query"));}
            operator.cancelQuery("java-long");
            try {read.get(5,java.util.concurrent.TimeUnit.SECONDS);throw new AssertionError("query was not cancelled");}
            catch(java.util.concurrent.ExecutionException e){
                check(e.getCause() instanceof ServiceException failure && failure.status()==409 && failure.code().equals("query_cancelled"));
            }
            check(reader.askWithId("ASK {}","java-long"));
            check(operator.listQueries().isEmpty());
        } finally {executor.shutdownNow();}
        var scoped=new TripleBitClient(URI.create(args[1]));
        String query="ASK { <urn:only> <urn:p> <urn:o> }";
        check(scoped.askWithId(query,new org.triplebit.sdk.ReadDataset(List.of("urn:scope"),List.of()),"java-scope-A"));
        check(!scoped.askWithId(query,"java-scope-B"));
        System.out.println("Installed Java operator cancelled real queued and running reads; identified SELECT and ASK duplicate, cancellation, reuse");
    }
}
