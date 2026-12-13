package org.triplebit.sdk;

import java.util.List;

/** Keyword hits and original RDF witnesses from one committed catalog generation. */
public record EvidenceResult(String version, String graph, List<Hit> hits) {
    public EvidenceResult { hits = List.copyOf(hits); }

    public record Hit(String resource, double score, int textRank, Edge text, List<Edge> edges, List<Path> paths,
                      Source source) {
        public Hit {
            edges = List.copyOf(edges);
            paths = List.copyOf(paths);
        }
    }

    public record Edge(String subject, String predicate, String object, int depth) {}

    public record Path(String target, List<Integer> edgeIndices, List<Edge> edges) {
        public Path {
            edgeIndices = List.copyOf(edgeIndices);
            edges = List.copyOf(edges);
        }
    }

    /** Offsets, if present, count Unicode code points. Incomplete sources have no quote or offsets. */
    public record Source(String state, String reason, String document, String revision, String representation,
                         Integer start, Integer end, String quote) {}
}
