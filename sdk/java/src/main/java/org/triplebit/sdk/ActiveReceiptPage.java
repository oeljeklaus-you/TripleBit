package org.triplebit.sdk;

import java.util.List;

/** A pinned, read-only page of active committed receipts; archived receipts are excluded. */
public record ActiveReceiptPage(WriteReceiptUsage usage, List<WriteReceipt> receipts, String nextAfter) {
    public ActiveReceiptPage {
        receipts = List.copyOf(receipts);
    }
}
