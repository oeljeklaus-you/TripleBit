package org.triplebit.sdk;

import java.util.List;

/**
 * Explicit graph scope for a managed read, replacing any FROM/FROM NAMED in the query.
 * Pass full, locally registered IRIs without angle brackets. The service validates the IRIs
 * and never fetches them. Use an empty list for either side; both may not be empty.
 *
 * @param defaultGraphUris source graphs to merge into the default graph
 * @param namedGraphUris graphs to expose as named graphs
 */
public record ReadDataset(List<String> defaultGraphUris, List<String> namedGraphUris) {
    private static final int MAX_SELECTORS = 16;

    public ReadDataset {
        defaultGraphUris = List.copyOf(defaultGraphUris);
        namedGraphUris = List.copyOf(namedGraphUris);
        if (defaultGraphUris.isEmpty() && namedGraphUris.isEmpty()) {
            // An omitted URL scope would query the ordinary dataset, not an empty one.
            throw new IllegalArgumentException("Choose at least one graph for an explicit read dataset");
        }
        if (defaultGraphUris.size() > MAX_SELECTORS
                || namedGraphUris.size() > MAX_SELECTORS - defaultGraphUris.size()) {
            throw new IllegalArgumentException("Expected at most 16 graph selectors");
        }
    }
}
