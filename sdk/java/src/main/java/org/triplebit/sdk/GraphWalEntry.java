package org.triplebit.sdk;

import java.math.BigInteger;

/** One graph's committed WAL backlog. Null graph denotes the default graph.
 * Segment counts and logical bytes are unsigned 64-bit integers. They do
 * not describe allocated disk space or prove payload integrity.
 */
public record GraphWalEntry(String graph, BigInteger walSegments, BigInteger walLogicalBytes) {}
