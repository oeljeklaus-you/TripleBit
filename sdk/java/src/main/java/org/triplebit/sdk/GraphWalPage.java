package org.triplebit.sdk;

import java.util.List;

/** One immutable, read-only WAL inventory page from a pinned catalog. */
public record GraphWalPage(String version, List<GraphWalEntry> graphs, GraphCatalogCursor nextCursor) {
    public GraphWalPage {
        graphs = List.copyOf(graphs);
    }
}
