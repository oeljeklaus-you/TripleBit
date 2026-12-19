package org.triplebit.sdk;

import java.math.BigInteger;

/** A committed write and its original catalog versions. Counts are unsigned 64-bit integers. */
public record WriteReceipt(String requestId, String previousVersion, String committedVersion,
                           BigInteger inserted, BigInteger deleted) {}
