package org.triplebit.sdk;

import java.io.IOException;

/** The update may have committed; look up the same ID before deciding what to do next. */
public final class WriteOutcomeUnknownException extends IOException {
    private final String requestId;

    WriteOutcomeUnknownException(String requestId, IOException cause) {
        super("Recorded write outcome unknown; look up request ID " + requestId, cause);
        this.requestId = requestId;
    }

    public String requestId() { return requestId; }
}
