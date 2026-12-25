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
            String graphSlow="CONSTRUCT { <urn:r> <urn:p> <urn:o> } WHERE { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }";
            var graph=executor.submit(()->reader.graphWithId(graphSlow,"java-graph-long"));
            long graphLimit=System.nanoTime()+5_000_000_000L;
            while(operator.listQueries().stream().noneMatch(q->q.id().equals("java-graph-long")&&q.state().equals("running"))) {
                check(System.nanoTime()<graphLimit);Thread.sleep(10);
            }
            String fast="CONSTRUCT { <urn:r> <urn:p> <urn:o> } WHERE {}";
            try {reader.graphWithId(fast,"java-graph-long");throw new AssertionError("duplicate graph ID accepted");}
            catch(ServiceException e){check(e.status()==409&&e.code().equals("duplicate_query"));}
            operator.cancelQuery("java-graph-long");
            try {graph.get(5,java.util.concurrent.TimeUnit.SECONDS);throw new AssertionError("graph query was not cancelled");}
            catch(java.util.concurrent.ExecutionException e){
                check(e.getCause() instanceof ServiceException failure && failure.status()==409 && failure.code().equals("query_cancelled"));
            }
            check(reader.graphWithId(fast,"java-graph-long").equals("<urn:r> <urn:p> <urn:o> .\n"));
            check(operator.listQueries().isEmpty());
        } finally {executor.shutdownNow();}
        var scoped=new TripleBitClient(URI.create(args[1]));
        String query="ASK { <urn:only> <urn:p> <urn:o> }";
        check(scoped.askWithId(query,new org.triplebit.sdk.ReadDataset(List.of("urn:scope"),List.of()),"java-scope-A"));
        check(!scoped.askWithId(query,"java-scope-B"));
        var scope=new org.triplebit.sdk.ReadDataset(List.of("urn:scope"),List.of());
        check(scoped.graphWithId("DESCRIBE <urn:only>",scope,"java-graph-scope").equals("<urn:only> <urn:p> <urn:o> .\n"));
        String construct="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }";
        check(scoped.graphWithId(construct,"java-graph-default").isEmpty());
        check(scoped.graphWithId(construct,scope,"java-graph-construct").equals("<urn:only> <urn:p> <urn:o> .\n"));
        System.out.println("Installed Java operator cancelled real queued and running reads; identified SELECT, ASK and graph duplicate, cancellation, reuse");
    }
}
