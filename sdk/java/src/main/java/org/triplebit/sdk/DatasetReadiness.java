package org.triplebit.sdk;

import java.math.BigInteger;

/** Managed dataset metadata probe, not a full graph consistency check.
 * Counts and optional fixed catalog version exist only when ready.
 */
public record DatasetReadiness(boolean ready, String reason, BigInteger graphs,
                               BigInteger namedGraphs, BigInteger walSegments, String version) {}
