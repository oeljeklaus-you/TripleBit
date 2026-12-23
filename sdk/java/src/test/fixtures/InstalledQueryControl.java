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
        System.out.println("Installed Java operator cancelled real queued and running reads");
    }
}
