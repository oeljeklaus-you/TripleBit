package org.triplebit.sdk;

import java.math.BigInteger;

/**
 * Aggregate receipt usage from one committed catalog. Counts are unsigned 64-bit integers.
 * Used can exceed the current admission limit after a quota reset or restore;
 * in that case remaining is zero.
 */
public record WriteReceiptUsage(String version, BigInteger used, BigInteger limit, BigInteger remaining) {}
