package org.triplebit.sdk;

/** A verified pre-publication rejection of a generated graph create. */
public final class GraphCreationRejectedException extends ServiceException {
    GraphCreationRejectedException(int status, String code) {
        super(status, code, "Graph creation rejected by the service");
    }

    public String writeOutcome() { return "not_committed"; }
}
