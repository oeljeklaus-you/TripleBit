package org.triplebit.sdk;

import java.math.BigInteger;

/** Exact post-WAL committed triple and segment counts for one graph and catalog. */
public record GraphInfo(String graph, String version, BigInteger triples, BigInteger walSegments) {}
