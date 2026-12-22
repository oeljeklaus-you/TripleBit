import java.net.URI;
import java.math.BigInteger;
import org.triplebit.sdk.GraphCatalogCursor;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledWalInventory {
    static void check(boolean ok) {
        if (!ok) throw new AssertionError("WAL inventory mismatch");
    }

    public static void main(String[] args) throws Exception {
        URI base = URI.create(args[0]);
        var operator = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_OPERATOR"));
        var reader = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_READ"));
        var first = operator.walInventory(1);
        check(first.version().equals(args[1]) && first.graphs().size() == 1);
        check(first.graphs().get(0).graph() == null);
        check(first.graphs().get(0).walSegments().equals(BigInteger.ONE));
        check(first.graphs().get(0).walLogicalBytes().equals(new BigInteger(args[3])));
        var second = operator.walInventory(1, first.nextCursor());
        check(second.version().equals(first.version()) && second.graphs().size() == 1);
        check(second.graphs().get(0).graph().equals("urn:hot"));
        check(second.graphs().get(0).walSegments().equals(BigInteger.TWO));
        check(second.graphs().get(0).walLogicalBytes().equals(new BigInteger(args[4])));
        check(second.nextCursor() == null);
        try {
            operator.walInventory(1, new GraphCatalogCursor(args[2], 1));
            throw new AssertionError("accepted stale catalog");
        } catch (ServiceException ex) {
            check(ex.status() == 409 && "stale_dataset".equals(ex.code()));
        }
        try {
            reader.walInventory();
            throw new AssertionError("accepted read credential on operator route");
        } catch (ServiceException ex) {
            check(ex.status() == 403 && "forbidden".equals(ex.code()));
        }
        System.out.println("Installed Java WAL inventory matches exact CLI bytes, cursor and operator role");
    }
}
