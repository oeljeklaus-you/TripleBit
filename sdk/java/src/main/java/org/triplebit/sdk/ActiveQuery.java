package org.triplebit.sdk;

import java.math.BigInteger;

/** A point-in-time admitted read, without SPARQL text or user data. */
public record ActiveQuery(String id, String state, BigInteger elapsedMs) {}
