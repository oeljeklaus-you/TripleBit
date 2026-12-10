package org.triplebit.sdk;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * A read-only page of registered graph names, not a validation of their RDF contents.
 *
 * @param version the pinned catalog version for the listing
 * @param graphs raw IRIs in catalog order; the default graph is the first entry, represented by null
 * @param nextCursor the cursor for the next page, or null at the end
 */
public record GraphCatalogPage(String version, List<String> graphs, GraphCatalogCursor nextCursor) {
    public GraphCatalogPage {
        // List.copyOf would reject the default graph's null sentinel.
        graphs = Collections.unmodifiableList(new ArrayList<>(graphs));
    }
}
