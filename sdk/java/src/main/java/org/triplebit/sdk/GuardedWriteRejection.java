package org.triplebit.sdk;

/** No successful receipt or counts: SHACL rejected the staged request. */
public record GuardedWriteRejection(String requestId, ShaclReport report) implements GuardedWriteResult {
    public GuardedWriteRejection {
        if (requestId == null || report == null || report.conforms())
            throw new IllegalArgumentException("Expected a request ID and nonconforming report");
    }
    @Override public String version() { return report.version(); }
    @Override public boolean shaclConforms() { return false; }
}
