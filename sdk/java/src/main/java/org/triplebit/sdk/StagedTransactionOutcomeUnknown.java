package org.triplebit.sdk;

/** A native commit may have published; explicitly reconcile only the exact original plan. */
public final class StagedTransactionOutcomeUnknown extends StagedTransactionException {
    StagedTransactionOutcomeUnknown(StagedUpdatePlan plan, int status, String cause) {
        super(plan, Phase.COMMIT, status, "transaction_outcome_unknown",
                "Transaction outcome unknown; explicitly replay only the original ID, version and exact fragments",
                cause, null, false);
    }
    @Override public String writeOutcome() { return "unknown"; }
}
