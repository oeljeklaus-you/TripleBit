import org.triplebit.sdk.*;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicReference;
import java.time.Duration;
import java.util.List;

public class InstalledCancellation {
    static final String OPERATOR=System.getenv("TB_SYNTHETIC_OPERATOR"),
            READ=System.getenv("TB_SYNTHETIC_READ"), WRITE=System.getenv("TB_SYNTHETIC_WRITE");
    interface Action { void run() throws Exception; }
    static void require(boolean ok) { if(!ok) throw new AssertionError("Cancellation contract mismatch"); }
    static void illegal(Action action) throws Exception {
        try { action.run(); } catch(IllegalArgumentException expected) { return; }
        throw new AssertionError("Expected local ID/origin rejection");
    }
    static void reject(int status,String code,Action action) throws Exception {
        try { action.run(); }
        catch(ServiceException error) {
            require(!(error instanceof QueryCancellationOutcomeUnknownException)
                    && error.status()==status && error.code().equals(code)
                    && error.getCause()==null && !error.toString().contains(OPERATOR));
            return;
        }
        throw new AssertionError("Expected known cancellation refusal");
    }
    static void unknown(String id,String cause,Action action) throws Exception {
        try { action.run(); }
        catch(QueryCancellationOutcomeUnknownException error) {
            require(error.queryId().equals(id) && error.code().equals("cancellation_outcome_unknown")
                    && (cause==null||cause.equals(error.causeCode())) && error.getCause()==null);
            for(String token:List.of(OPERATOR,READ,WRITE))require(!error.toString().contains(token));
            return;
        }
        throw new AssertionError("Expected uncertain cancellation");
    }
    static TripleBitClient client(String url,String bearer,String ca,Duration timeout) throws IOException {
        return TripleBitClient.withTlsToken(URI.create(url),timeout,bearer,ca.equals("-")?null:Path.of(ca));
    }
    public static void main(String[] args) throws Exception {
        String mode=args[0],url=args[1],ca=args[2];
        var operator=client(url,OPERATOR,ca,Duration.ofSeconds(mode.equals("timeout")?3:10));
        switch(mode) {
            case "control" -> {
                for(String invalid:List.of("","../a","a/b","a?b","a\n","a".repeat(65)))
                    illegal(()->operator.cancelQuery(invalid));
                illegal(()->operator.cancelQuery(null));
                illegal(()->operator.update("INSERT DATA {}"));
                illegal(()->TripleBitClient.withTlsToken(URI.create("https://localhost:1"),OPERATOR));
                illegal(()->TripleBitClient.withTlsToken(URI.create("https://127.0.0.2:1"),OPERATOR));
                var active=operator.listQueries();
                require(active.size()==2 && active.get(0).id().equals("long") && active.get(1).id().equals("pending")
                        && active.get(0).state().equals("running") && active.get(1).state().equals("queued"));
                reject(403,"forbidden",()->client(url,READ,ca,Duration.ofSeconds(5)).cancelQuery("long"));
                reject(403,"forbidden",()->client(url,WRITE,ca,Duration.ofSeconds(5)).cancelQuery("pending"));
                operator.cancelQuery("pending");
                unknown("long",null,()->operator.cancelQuery("long"));
            }
            case "scoped" -> reject(403,"forbidden",()->operator.cancelQuery("a"));
            case "unknown" -> unknown("a",null,()->operator.cancelQuery("a"));
            case "timeout" -> unknown("a","timeout",()->operator.cancelQuery("a"));
            case "interrupt" -> {
                Path marker=Path.of(args[3]);
                var failure=new AtomicReference<Throwable>();
                var worker=new Thread(()->{
                    try {
                        unknown("a","interrupted",()->operator.cancelQuery("a"));
                        require(Thread.currentThread().isInterrupted());
                    } catch(Throwable error) {failure.set(error);}
                });
                worker.start();
                long deadline=System.nanoTime()+Duration.ofSeconds(5).toNanos();
                while(!Files.exists(marker)&&worker.isAlive()&&System.nanoTime()<deadline)Thread.sleep(10);
                require(Files.exists(marker));worker.interrupt();worker.join(5000);
                require(!worker.isAlive()&&failure.get()==null);
            }
            case "wire" -> {
                operator.cancelQuery("a");
                operator.cancelQuery("a");
                reject(404,"unknown_query",()->operator.cancelQuery("a"));
                reject(401,"unauthenticated",()->operator.cancelQuery("a"));
                reject(403,"forbidden",()->operator.cancelQuery("a"));
                reject(503,"busy",()->operator.cancelQuery("a"));
                unknown("a",null,()->operator.cancelQuery("a")); // lost ACK
                for(int i=0;i<14;i++)unknown("a",null,()->operator.cancelQuery("a"));
                unknown("a","redirect_refused",()->operator.cancelQuery("a"));
                unknown("a","unconfirmed_rejection",()->operator.cancelQuery("a"));
            }
            default -> throw new AssertionError("Unknown fixture mode");
        }
        System.out.println("Packaged Java verified TLS cancel "+mode+" PASS");
    }
}
