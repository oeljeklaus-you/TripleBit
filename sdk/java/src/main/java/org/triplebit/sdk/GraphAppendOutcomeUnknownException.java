package org.triplebit.sdk;

/** The append may have committed; ask the local operator to read back before retrying. */
public final class GraphAppendOutcomeUnknownException extends ServiceException {
    private final String causeCode;

    GraphAppendOutcomeUnknownException(int status, String causeCode) {
        super(status, "graph_append_outcome_unknown",
                "Graph append result unknown; have the operator inspect the graph before retrying");
        this.causeCode = causeCode;
    }

    public String writeOutcome() { return "unknown"; }
    public String causeCode() { return causeCode; }
}
