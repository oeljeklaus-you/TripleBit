package org.triplebit.sdk;

/** The service refused this particular attempt; not proof about independent earlier attempts. */
public final class StagedTransactionRejected extends StagedTransactionException {
    StagedTransactionRejected(StagedUpdatePlan plan, Phase phase, int status, String code, Integer sequence) {
        super(plan, phase, status, code, "Staged transaction request refused", code, sequence, phase == Phase.COMMIT);
    }
    @Override public String writeOutcome() { return phase() == Phase.COMMIT ? "not_committed" : null; }
}
