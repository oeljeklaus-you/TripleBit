package org.triplebit.sdk;

import static org.triplebit.sdk.StagedTransactionException.Phase.*;
import static org.triplebit.sdk.StagedTransactionStatus.State.*;

import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.time.Duration;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.SSLContext;

/** Opaque authenticated local session. All actions are explicit one-attempt calls. */
public final class StagedTransaction {
    private static final Set<String> PRE_DISPATCH = Set.of(
            "400:transaction_parameters", "400:transaction_sequence", "400:encoding",
            "400:truncated", "400:write_request_id", "401:unauthenticated",
            "403:forbidden", "403:host", "403:origin", "403:read_only",
            "404:not_found", "409:transaction_conflict", "409:transaction_manifest",
            "411:length_required", "413:request_too_large", "413:transaction_capacity",
            "415:content_type", "503:transaction_capacity", "503:audit_unavailable",
            "503:busy", "504:timeout");
    private static final Set<String> NATIVE_REFUSALS = Set.of(
            "400:invalid_sparql", "409:write_request_mismatch", "409:stale_write_catalog",
            "409:conflict", "409:fenced_receipts_required", "409:graph_exists",
            "503:storage_probe_unavailable", "504:write_admission_timeout",
            "507:storage_reserve", "507:write_receipt_capacity");
    private final int port;
    private final Duration timeout;
    private final SSLContext tls;
    private final String bearer;
    private final StagedUpdatePlan plan;
    private final AtomicBoolean pending = new AtomicBoolean();
    private String session;
    private boolean uncertain, acknowledged;

    private StagedTransaction(int port, Duration timeout, String bearer, SSLContext tls,
                              StagedUpdatePlan plan, boolean reconcile) {
        this.port = port; this.timeout = timeout; this.bearer = bearer; this.tls = tls;
        this.plan = plan; uncertain = reconcile;
    }

    static StagedTransaction begin(int port, Duration timeout, String bearer, SSLContext tls,
                                   StagedUpdatePlan plan, boolean reconcile) throws IOException {
        if (plan == null) throw new IllegalArgumentException("Expected a StagedUpdatePlan");
        var handle = new StagedTransaction(port, timeout, bearer, tls, plan, reconcile);
        handle.observe(handle.exchange(BEGIN, null));
        return handle;
    }

    public StagedUpdatePlan plan() { return plan; }

    @Override public String toString() {
        return "StagedTransaction[requestId=" + plan.requestId() + ", expectedVersion=" + plan.expectedVersion() + "]";
    }

    private StagedTransactionException unknown(StagedTransactionException.Phase phase, int status,
                                               String cause, Integer sequence) {
        return phase == COMMIT ? new StagedTransactionOutcomeUnknown(plan, status, cause)
                : new StagedTransactionStateUnknown(plan, phase, status, cause, sequence);
    }

    private StagedTransactionException rejection(GraphCreationTransport.ControlReply reply,
                                                  StagedTransactionException.Phase phase, Integer sequence) {
        JsonNode obj = reply.body();
        int status = reply.status();
        if (!(obj.size() == 2 || obj.size() == 3 && obj.has("write_outcome"))
                || !obj.path("code").isTextual() || !obj.path("message").isTextual()
                || obj.has("write_outcome") && (!obj.path("write_outcome").isTextual()
                    || !Set.of("not_committed", "unknown").contains(obj.get("write_outcome").textValue())))
            return unknown(phase, status, "response_format", sequence);
        String code = obj.get("code").textValue();
        String outcome = obj.has("write_outcome") ? obj.get("write_outcome").textValue() : null;
        String key = status + ":" + code;
        boolean known = PRE_DISPATCH.contains(key) && (outcome == null || "not_committed".equals(outcome))
                || phase == COMMIT && NATIVE_REFUSALS.contains(key) && "not_committed".equals(outcome);
        if (key.equals("503:busy") && !reply.retryAfterOne()) known = false;
        if (known) {
            if (phase == COMMIT && (uncertain || key.equals("503:busy")
                    && "transaction commit already in flight".equals(obj.get("message").textValue())))
                return unknown(phase, status, code, sequence);
            return new StagedTransactionRejected(plan, phase, status, code, sequence);
        }
        String cause = key.equals("503:transaction_outcome_unknown") ? "transaction_outcome_unknown"
                : NATIVE_REFUSALS.contains(key) && "unknown".equals(outcome) ? code : "unconfirmed_rejection";
        return unknown(phase, status, cause, sequence);
    }

    private StagedTransactionStatus exchange(StagedTransactionException.Phase phase, Integer sequence) throws IOException {
        GraphCreationTransport.ControlReply reply;
        try {
            reply = GraphCreationTransport.staged(port, timeout, bearer, session, plan, phase, sequence, tls);
        } catch (ServiceException transport) {
            throw unknown(phase, transport.status(), transport.code(), sequence);
        } catch (IOException failed) {
            throw unknown(phase, 0, "transport_error", sequence);
        }
        int status = reply.status();
        if (status >= 400) throw rejection(reply, phase, sequence);
        if (status == 204) return null;
        JsonNode obj = reply.body();
        if (obj.size() != (phase == BEGIN ? 9 : 8)
                || !sameText(obj, "request_id", plan.requestId()) || !sameText(obj, "expected_version", plan.expectedVersion())
                || !integer(obj.path("operations"), plan.fragmentCount())
                || !integer(obj.path("bytes"), plan.byteCount()) || !obj.path("script_sha256").isTextual()
                || !obj.path("state").isTextual() || !obj.path("ever_submitted").isBoolean()
                || !integer(obj.path("expires_in_ms"), 300000))
            throw unknown(phase, status, "response_format", sequence);
        int operations = obj.get("operations").intValue();
        var prefix = plan.prefix(operations);
        int bytes = obj.get("bytes").intValue();
        String hash = obj.get("script_sha256").textValue();
        if (bytes != prefix.bytes() || !hash.equals(prefix.sha256()))
            throw unknown(phase, status, "response_format", sequence);
        var state = switch (obj.get("state").textValue()) {
            case "staging" -> STAGING;
            case "frozen" -> FROZEN;
            case "committing" -> COMMITTING;
            default -> null;
        };
        boolean submitted = obj.get("ever_submitted").booleanValue();
        if (state == null || state == STAGING && submitted
                || state != STAGING && operations != plan.fragmentCount()
                || phase == BEGIN && status == 201 && (operations != 0 || state != STAGING)
                || phase == APPEND && operations <= sequence)
            throw unknown(phase, status, "response_format", sequence);
        if (phase == BEGIN) {
            JsonNode token = obj.path("token");
            if (!token.isTextual() || !token.textValue().matches("[A-Za-z0-9_-]{43}")
                    || bearer.equals(token.textValue()))
                throw unknown(phase, status, "response_format", sequence);
            session = token.textValue();
        }
        return new StagedTransactionStatus(plan.requestId(), plan.expectedVersion(), operations, hash, bytes,
                state, submitted, obj.get("expires_in_ms").intValue());
    }

    private static boolean sameText(JsonNode obj, String name, String exact) {
        return obj.path(name).isTextual() && exact.equals(obj.path(name).textValue());
    }
    private static boolean integer(JsonNode value, int max) {
        return value.isIntegralNumber() && value.canConvertToInt() && value.intValue() >= 0 && value.intValue() <= max;
    }

    private void observe(StagedTransactionStatus snapshot) {
        if (!acknowledged && (snapshot.everSubmitted() || snapshot.state() == COMMITTING)) uncertain = true;
    }

    private StagedTransactionStatus perform(StagedTransactionException.Phase phase, Integer sequence) throws IOException {
        if (!pending.compareAndSet(false, true)) throw new IllegalStateException("Staged transaction actions must be sequential");
        try {
            if (phase == ROLLBACK && uncertain)
                throw new StagedTransactionOutcomeUnknown(plan, 0, "reconciliation_required");
            var result = exchange(phase, sequence);
            if (phase == COMMIT) {
                uncertain = false;
                acknowledged = true; // never used to skip an explicit replay
            } else if (result != null) observe(result);
            return result;
        } catch (StagedTransactionOutcomeUnknown failure) {
            if (phase == COMMIT) uncertain = true;
            throw failure;
        } finally { pending.set(false); }
    }

    /** Append/repeat one original zero-based fragment exactly once. */
    public StagedTransactionStatus append(int sequence) throws IOException {
        if (sequence < 0 || sequence >= plan.fragmentCount())
            throw new IllegalArgumentException("Operation sequence must index the pinned plan");
        return perform(APPEND, sequence);
    }

    /** Inspect only volatile staging metadata. */
    public StagedTransactionStatus status() throws IOException { return perform(STATUS, null); }

    /** One explicit submission or replay of the complete exact original plan. */
    public void commit() throws IOException { perform(COMMIT, null); }

    /** Discard unsubmitted staging, not a native commit; blocked when outcome is unresolved. */
    public void rollback() throws IOException { perform(ROLLBACK, null); }
}
