package org.triplebit.sdk;

import java.math.BigInteger;
import java.util.List;

/** Fully verified active and archived receipt counts, pinned to one catalog. */
public record ReceiptSegmentStatus(String version, BigInteger used, BigInteger limit, BigInteger remaining,
                                   List<String> segmentIds, BigInteger segmentsUsed, BigInteger segmentsLimit,
                                   BigInteger segmentsRemaining, BigInteger archivedReceipts,
                                   BigInteger entriesPerSegmentLimit) {
    public ReceiptSegmentStatus {
        segmentIds = List.copyOf(segmentIds);
    }
}
