package org.triplebit.sdk;

/** Verified refusal of this recorded append attempt, not proof about earlier attempts. */
public final class RecordedGraphAppendRejectedException extends ServiceException {
    private final String requestId;
    private final String expectedVersion;

    RecordedGraphAppendRejectedException(String requestId, String expectedVersion, int status, String code) {
        super(status, code, "Recorded append attempt rejected by the service", true);
        this.requestId = requestId;
        this.expectedVersion = expectedVersion;
    }

    public String writeOutcome() { return "not_committed"; }
    public String requestId() { return requestId; }
    public String expectedVersion() { return expectedVersion; }
}
