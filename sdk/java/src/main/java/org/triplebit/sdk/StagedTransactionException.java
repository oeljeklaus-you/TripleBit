package org.triplebit.sdk;

/** Sanitized staged-operation error, with the original plan identity but no credentials or script. */
public abstract class StagedTransactionException extends ServiceException {
    public enum Phase { BEGIN, APPEND, STATUS, COMMIT, ROLLBACK }
    private final String requestId, expectedVersion, scriptSha256, causeCode;
    private final Phase phase;
    private final Integer sequence;

    StagedTransactionException(StagedUpdatePlan plan, Phase phase, int status, String code,
                               String message, String causeCode, Integer sequence, boolean refusal) {
        super(status, code, message, refusal);
        requestId = plan.requestId(); expectedVersion = plan.expectedVersion(); scriptSha256 = plan.scriptSha256();
        this.phase = phase; this.causeCode = causeCode; this.sequence = sequence;
    }
    public String requestId() { return requestId; }
    public String expectedVersion() { return expectedVersion; }
    public String scriptSha256() { return scriptSha256; }
    public Phase phase() { return phase; }
    public Integer sequence() { return sequence; }
    public String causeCode() { return causeCode; }
    /** Null for staging-only actions; "not_committed" or "unknown" for commit. */
    public abstract String writeOutcome();
}
