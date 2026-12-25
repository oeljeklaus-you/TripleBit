package org.triplebit.sdk;

import java.util.List;

/** Exact versioned, bounded local personalized rank. Noncomplete statuses carry no scores. */
public record PersonalizedRankResult(String status, String seed, String graph, List<String> predicates,
                                     String version, int maxHops, int maxNodes, int maxEdges,
                                     int topK, int requestedIterations, double damping,
                                     int examinedEdges, int transitionEdges, int discoveredNodes,
                                     int expandedNodes, int iterations, double totalMass,
                                     List<PersonalizedRankNode> ranks) {
    public PersonalizedRankResult {
        predicates = List.copyOf(predicates);
        ranks = List.copyOf(ranks);
    }
}
