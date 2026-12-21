package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;

import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class CheckpointPlanTest {
    private static final String RESPONSE = """
        {"scope":"wal_compaction_plan","version":"1-2","min_wal_segments":2,
         "eligible_graphs":[{"graph":null,"wal_segments":5},{"graph":"urn:hot","wal_segments":2}],
         "skipped_graphs":1,"eligible_graph_limit":32,"graph_limit_exceeded":false}
        """;

    private static CheckpointPlan parse(String body, String version) throws ServiceException {
        return Results.checkpointPlan(body.getBytes(StandardCharsets.UTF_8),
                CheckpointPlan.Mode.WAL, 2, null, version);
    }

    @Test void readsPinnedPlan() throws ServiceException {
        var plan = parse(RESPONSE, "1-2");
        assertEquals(2, plan.eligibleGraphs().size());
        assertNull(plan.eligibleGraphs().get(0).graph());
        assertEquals(5, plan.eligibleGraphs().get(0).walSegments());
        assertEquals("urn:hot", plan.eligibleGraphs().get(1).graph());
        assertEquals(32, plan.eligibleGraphLimit());
        assertFalse(plan.graphLimitExceeded());
    }

    @Test void rejectsMalformedOrContradictoryPlan() {
        for (var text : new String[] {
                RESPONSE.replace("false", "true"),
                RESPONSE.replace("wal_compaction_plan", "checkpoint_plan"),
                RESPONSE.replace("\"urn:hot\"", "null"),
                RESPONSE.replace("\"urn:hot\"", "\"relative\""),
                RESPONSE.replace("\"wal_segments\":2", "\"wal_segments\":1"),
                RESPONSE.replace("\"skipped_graphs\":1", "\"skipped_graphs\":true"),
                RESPONSE.replace("\"version\":\"1-2\"", "\"version\":\"1-2\",\"version\":\"1-2\""),
        }) assertEquals("response_format", assertThrows(ServiceException.class, () -> parse(text, "1-2")).code());
        assertThrows(ServiceException.class, () -> parse(RESPONSE, "2-3"));
    }
}
