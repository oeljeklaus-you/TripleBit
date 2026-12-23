package org.triplebit.sdk;

import java.math.BigInteger;

/** Read-only integrity receipt for the reviewed receipt inventory, not authorization to rotate. */
public record ReceiptPreflight(String version, BigInteger used, BigInteger limit, BigInteger remaining,
                               BigInteger verifiedPages, BigInteger verifiedInline,
                               boolean permanentReaderLock, boolean rotationAuthorized) {}
