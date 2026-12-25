package org.triplebit.sdk;

/** Staging acknowledgement unverified; this action did not request a native write. */
public final class StagedTransactionStateUnknown extends StagedTransactionException {
    StagedTransactionStateUnknown(StagedUpdatePlan plan, Phase phase, int status, String cause, Integer sequence) {
        super(plan, phase, status, "transaction_state_unknown",
                "Staging state unknown; preserve the exact plan and inspect or repeat that action", cause, sequence, false);
    }
    @Override public String writeOutcome() { return null; }
}
