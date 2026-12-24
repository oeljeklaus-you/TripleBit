package org.triplebit.sdk;

/** A durable guarded commit, or a staged SHACL rejection without a receipt. */
public sealed interface GuardedWriteResult permits GuardedWriteCommitted, GuardedWriteRejection {
    String requestId();
    String version();
    boolean shaclConforms();
}
