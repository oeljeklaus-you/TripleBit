package org.triplebit.sdk;

import java.util.List;

/** First-witness RDF edges in discovery order, not the complete induced graph. */
public record NeighborhoodResult(String root, String version, int examinedEdges, boolean truncated, List<Edge> edges) {
    public NeighborhoodResult {
        edges = List.copyOf(edges);
    }

    /** Exact RDF lexical terms. A null graph denotes the default graph. */
    public record Edge(String graph, String subject, String predicate, String object, String neighbor,
                       NeighborhoodOptions.Direction direction, int hop) {}
}
