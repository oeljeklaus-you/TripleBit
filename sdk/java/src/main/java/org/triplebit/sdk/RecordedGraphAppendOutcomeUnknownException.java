package org.triplebit.sdk;

/** A bound append may have committed; explicitly replay only the exact original request. */
public final class RecordedGraphAppendOutcomeUnknownException extends ServiceException {
    private final String requestId;
    private final String expectedVersion;
    private final String causeCode;

    RecordedGraphAppendOutcomeUnknownException(String requestId, String expectedVersion, int status, String causeCode) {
        super(status, "recorded_append_outcome_unknown",
                "Recorded append outcome unknown; retry only the original ID, RDF and version");
        this.requestId = requestId;
        this.expectedVersion = expectedVersion;
        this.causeCode = causeCode;
    }

    public String writeOutcome() { return "unknown"; }
    public String requestId() { return requestId; }
    public String expectedVersion() { return expectedVersion; }
    public String causeCode() { return causeCode; }
}
