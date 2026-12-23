package org.triplebit.sdk;

import java.math.BigInteger;

/** A full integrity verification receipt for one reviewed catalog generation.
 * Scope is dataset or single_graph; graph is null for the default graph.
 * A graph count is present only for the whole dataset.
 */
public record DatasetVerification(String version, String scope, String graph, BigInteger graphs) {}
