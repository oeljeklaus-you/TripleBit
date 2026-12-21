package org.triplebit.sdk;

/** A recorded write attempt rejected before publication; the client never retried it. */
public final class RecordedWriteConflictException extends ServiceException {
    private final String requestId;

    RecordedWriteConflictException(String requestId, String message) {
        super(409, "conflict", message, true);
        this.requestId = requestId;
    }

    public String requestId() { return requestId; }
}
