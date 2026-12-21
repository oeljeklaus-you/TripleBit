package org.triplebit.sdk;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** A read-only preview from one committed catalog; this is not a maintenance operation. */
public record CheckpointPlan(String version, Mode mode, int minWalSegments,
                             List<Candidate> eligibleGraphs, long skippedGraphs,
                             Integer eligibleGraphLimit, Boolean graphLimitExceeded) {
    public enum Mode {
        FULL("full", 1), WAL("wal", 2);

        private final String wire;
        private final int floor;

        Mode(String wire, int floor) {
            this.wire = wire;
            this.floor = floor;
        }

        String wire() { return wire; }
        int floor() { return floor; }
    }

    /** A named graph's raw IRI, or null for the default graph. */
    public record Candidate(String graph, long walSegments) {}

    public CheckpointPlan {
        eligibleGraphs = List.copyOf(eligibleGraphs);
    }

    static boolean validGraph(String name) {
        try {
            return name != null && StandardCharsets.UTF_8.newEncoder().canEncode(name)
                    && name.getBytes(StandardCharsets.UTF_8).length <= 2048
                    && name.codePoints().noneMatch(c -> Character.isWhitespace(c) || Character.isSpaceChar(c)
                        || c <= 32 || (c >= 127 && c <= 159))
                    && URI.create(name).isAbsolute();
        } catch (IllegalArgumentException ignored) {
            return false;
        }
    }
}
