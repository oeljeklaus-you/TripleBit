package org.triplebit.sdk;

import java.util.List;

/** Immutable read-only validation report; null dataGraph denotes the default graph. */
public record ShaclReport(boolean conforms, String version, String dataGraph,
                          String shapesGraph, List<ShaclViolation> results) {
    public ShaclReport {
        results = List.copyOf(results);
    }
}
