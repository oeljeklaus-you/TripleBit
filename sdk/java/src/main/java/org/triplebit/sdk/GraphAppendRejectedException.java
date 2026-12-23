package org.triplebit.sdk;

/** A verified pre-publication rejection of an append to a credential-bound graph. */
public final class GraphAppendRejectedException extends ServiceException {
    GraphAppendRejectedException(int status, String code) {
        super(status, code, "Graph append rejected by the service");
    }

    public String writeOutcome() { return "not_committed"; }
}
