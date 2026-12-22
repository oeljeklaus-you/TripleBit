package org.triplebit.sdk;

import java.math.BigInteger;

/** One graph's metadata readiness; null graph denotes the default graph.
 * Version and segment count are present only for a successful probe.
 */
public record GraphReadiness(String graph, boolean ready, String reason,
                             String version, BigInteger walSegments) {}
