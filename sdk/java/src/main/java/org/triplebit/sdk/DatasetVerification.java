package org.triplebit.sdk;

import java.math.BigInteger;

/** A full integrity verification receipt for one reviewed catalog generation.
 * Scope is dataset or single_graph; graph is null for the default graph.
 * A graph count is present only for the whole dataset. A triple count is
 * present only for an explicitly counted single-graph verification.
 */
public record DatasetVerification(String version, String scope, String graph, BigInteger graphs, BigInteger triples) {
    /** Backward-compatible constructor for verification without a selected graph count. */
    public DatasetVerification(String version, String scope, String graph, BigInteger graphs) {
        this(version, scope, graph, graphs, null);
    }
}
