package org.triplebit.sdk;

/** A TLS cancellation request may have signalled an active query; its acknowledgement was unverified. */
public final class QueryCancellationOutcomeUnknownException extends ServiceException {
    private final String queryId, causeCode;

    QueryCancellationOutcomeUnknownException(String queryId, int status, String causeCode) {
        super(status, "cancellation_outcome_unknown",
                "Query cancellation outcome unknown; inspect active queries before requesting cancellation again");
        this.queryId = queryId;
        this.causeCode = causeCode;
    }

    /** Original caller-owned identifier. Never contains credentials or peer-supplied text. */
    public String queryId() { return queryId; }
    public String causeCode() { return causeCode; }
}
