package org.triplebit.sdk;

/** SHACL rejected the staged update. No success counts or commit receipt. */
public record UpdatePreviewRejection(ShaclReport report) implements UpdatePreviewResult {
    public UpdatePreviewRejection {
        if (report == null || report.conforms()) throw new IllegalArgumentException("Expected nonconforming preview report");
    }
    @Override public String version() { return report.version(); }
    @Override public Boolean shaclConforms() { return false; }
}
