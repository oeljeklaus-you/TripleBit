package org.triplebit.sdk;

/** Validated volatile staging metadata, never a native commit receipt. */
public record StagedTransactionStatus(String requestId, String expectedVersion, int operations,
                                     String scriptSha256, int bytes, State state,
                                     boolean everSubmitted, int expiresInMs) {
    public enum State { STAGING, FROZEN, COMMITTING }
}
