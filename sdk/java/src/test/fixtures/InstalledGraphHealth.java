import java.net.URI;
import java.math.BigInteger;
import org.triplebit.sdk.GraphReadiness;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledGraphHealth {
    static void check(boolean ok) {
        if (!ok) throw new AssertionError("graph health mismatch");
    }

    public static void main(String[] args) throws Exception {
        URI base = URI.create(args[0]);
        String version = args[1], stale = args[2], graph = args[3], state = args[4];
        var operator = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_OPERATOR"));
        var reader = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_READ"));
        var dataset = operator.datasetReadiness();
        if (state.equals("fixed")) {
            check(dataset.equals(new org.triplebit.sdk.DatasetReadiness(true,null,BigInteger.TWO,BigInteger.ONE,BigInteger.TWO,version)));
            System.out.println("Installed Java fixed-catalog dataset readiness exact version");
            return;
        }
        check(dataset.equals(state.equals("healthy") ?
            new org.triplebit.sdk.DatasetReadiness(true,null,BigInteger.TWO,BigInteger.ONE,BigInteger.TWO,null) :
            new org.triplebit.sdk.DatasetReadiness(false,"metadata_unavailable",null,null,null,null)));
        try {reader.datasetReadiness();throw new AssertionError("read role accessed readiness");}
        catch(ServiceException ex){check(ex.status()==403);}
        var named = operator.graphHealth(graph, version);
        var def = operator.graphHealth("DEFAULT", version);
        check(named.equals(state.equals("selected_missing")
            ? new GraphReadiness(graph, false, "metadata_unavailable", null, null)
            : new GraphReadiness(graph, true, null, version, BigInteger.ONE)));
        check(def.equals(state.equals("other_missing")
            ? new GraphReadiness(null, false, "metadata_unavailable", null, null)
            : new GraphReadiness(null, true, null, version, BigInteger.ONE)));
        try {
            operator.graphHealth(graph, stale);
            throw new AssertionError("accepted stale version");
        } catch (ServiceException ex) {
            check(ex.status() == 409 && "stale_dataset".equals(ex.code()));
        }
        try {
            reader.graphHealth(graph, version);
            throw new AssertionError("accepted read role on operator route");
        } catch (ServiceException ex) {
            check(ex.status() == 403 && "forbidden".equals(ex.code()));
        }
        System.out.println("Installed Java scoped graph health: " + state);
    }
}
