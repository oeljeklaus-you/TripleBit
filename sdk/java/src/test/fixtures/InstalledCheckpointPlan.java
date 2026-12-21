import java.net.URI;
import org.triplebit.sdk.CheckpointPlan;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledCheckpointPlan {
    static void check(boolean ok) {
        if (!ok) throw new AssertionError("checkpoint plan mismatch");
    }

    public static void main(String[] args) throws Exception {
        URI base = URI.create(args[0]);
        var operator = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_OPERATOR"));
        var reader = TripleBitClient.withToken(base, System.getenv("TB_SYNTHETIC_READ"));
        var plan = operator.checkpointPlan(CheckpointPlan.Mode.WAL, 2, null, args[1]);
        check(plan.version().equals(args[1]) && plan.eligibleGraphLimit() == 32 && !plan.graphLimitExceeded());
        check(plan.eligibleGraphs().size() == 1 && plan.eligibleGraphs().get(0).graph().equals("urn:hot"));
        check(plan.eligibleGraphs().get(0).walSegments() == 2 && plan.skippedGraphs() == 1);
        var scoped = operator.checkpointPlan(CheckpointPlan.Mode.FULL, null, "DEFAULT", args[1]);
        check(scoped.eligibleGraphs().size() == 1 && scoped.eligibleGraphs().get(0).graph() == null);
        try {
            operator.checkpointPlan(CheckpointPlan.Mode.WAL, null, null, args[2]);
            throw new AssertionError("accepted stale catalog");
        } catch (ServiceException ex) {
            check(ex.status() == 409 && "stale_dataset".equals(ex.code()));
        }
        try {
            reader.checkpointPlan();
            throw new AssertionError("accepted read credential on operator route");
        } catch (ServiceException ex) {
            check(ex.status() == 403 && "forbidden".equals(ex.code()));
        }
        System.out.println("Installed Java checkpoint plan respects role, scope and exact catalog");
    }
}
