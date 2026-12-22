package org.triplebit.sdk;

/** The graph may exist; inspect the catalog rather than automatically resubmitting. */
public final class GraphCreationOutcomeUnknownException extends ServiceException {
    private final String causeCode;

    GraphCreationOutcomeUnknownException(int status, String causeCode) {
        super(status, "graph_creation_outcome_unknown",
                "Graph creation result unknown; inspect the graph catalog, do not automatically resubmit");
        this.causeCode = causeCode;
    }

    public String writeOutcome() { return "unknown"; }
    public String causeCode() { return causeCode; }
}
