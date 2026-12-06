package org.triplebit.sdk;

import java.util.List;
import java.util.Map;

/** Ordered projections and solutions. Each row contains only its bound variables. */
public record SelectResult(List<String> columns, List<Map<String, Term>> rows) {
    public SelectResult {
        columns = List.copyOf(columns);
        rows = rows.stream().map(Map::copyOf).toList();
    }

    public enum Kind { IRI, BLANK_NODE, LITERAL }

    /** Decoded lexical value. Language and datatype are nullable, as in SPARQL Results JSON. */
    public record Term(Kind kind, String value, String language, String datatype) {}
}
