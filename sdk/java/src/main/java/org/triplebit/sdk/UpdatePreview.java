package org.triplebit.sdk;

import java.math.BigInteger;
import java.util.List;

/** Immutable staged counts and graph changes; not a commit receipt. */
public record UpdatePreview(String version, BigInteger stagedInserted, BigInteger stagedDeleted,
                            List<String> registeredGraphs, List<String> removedGraphs,
                            Boolean shaclConforms) implements UpdatePreviewResult {
    public UpdatePreview {
        registeredGraphs = List.copyOf(registeredGraphs);
        removedGraphs = List.copyOf(removedGraphs);
    }
}
