package org.triplebit.sdk;

import java.util.List;

/** One bounded, version-pinned unweighted path, or a distinct reason none was returned. */
public record ShortestPathResult(String source, String target, Status status, String version,
                                 int examinedEdges, List<Edge> edges) {
    public ShortestPathResult {
        edges = List.copyOf(edges);
    }

    public enum Status { FOUND, UNREACHABLE, HOP_LIMIT, EDGE_LIMIT }

    /** Original RDF witnesses. Direction describes traversal, not stored RDF order. */
    public record Edge(String graph, String subject, String predicate, String object, String neighbor,
                       NeighborhoodOptions.Direction direction) {}
}
