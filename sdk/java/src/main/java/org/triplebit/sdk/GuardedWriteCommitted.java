package org.triplebit.sdk;

/** An immutable receipt from an accepted guarded recorded write. */
public record GuardedWriteCommitted(WriteReceipt receipt) implements GuardedWriteResult {
    public GuardedWriteCommitted {
        if (receipt == null) throw new IllegalArgumentException("Expected a committed receipt");
    }
    @Override public String requestId() { return receipt.requestId(); }
    @Override public String version() { return receipt.previousVersion(); }
    @Override public boolean shaclConforms() { return true; }
}
