package org.triplebit.sdk;

import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.regex.Pattern;

/** Filters and bounds for a read-only, versioned neighborhood. Null graph selects the default graph. */
public record NeighborhoodOptions(String graph, boolean allGraphs, List<String> predicates,
                                  Direction direction, int maxHops, int maxEdges, String version) {
    private static final Pattern IRI_SCHEME = Pattern.compile("[A-Za-z][A-Za-z0-9+.-]*:");

    public enum Direction {
        OUT("out"), IN("in"), BOTH("both");

        private final String wire;
        Direction(String wire) { this.wire = wire; }
        String wire() { return wire; }
    }

    public NeighborhoodOptions {
        if (graph != null && allGraphs) {
            throw new IllegalArgumentException("Pass one named graph or allGraphs=true, not both");
        }
        if (graph != null) graph = iri(graph);
        Objects.requireNonNull(predicates, "predicates");
        if (predicates.size() > 8) throw new IllegalArgumentException("Expected at most eight predicate IRIs");
        predicates = predicates.stream().map(NeighborhoodOptions::iri).toList();
        if (new HashSet<>(predicates).size() != predicates.size()) {
            throw new IllegalArgumentException("Expected distinct predicate IRIs");
        }
        Objects.requireNonNull(direction, "direction");
        if (maxHops < 1 || maxHops > 64 || maxEdges < 1 || maxEdges > 1000) {
            throw new IllegalArgumentException("Expected maxHops in 1..64 and maxEdges in 1..1000");
        }
        if (version != null && !GraphCatalogCursor.validVersion(version)) {
            throw new IllegalArgumentException("Invalid dataset version");
        }
    }

    public static NeighborhoodOptions defaults() {
        return new NeighborhoodOptions(null, false, List.of(), Direction.OUT, 8, 200, null);
    }

    /** Return the same bounds and scope, pinned to the given catalog version. */
    public NeighborhoodOptions withVersion(String version) {
        return new NeighborhoodOptions(graph, allGraphs, predicates, direction, maxHops, maxEdges,
                Objects.requireNonNull(version, "version"));
    }

    private static void validateTerm(String term) {
        if (term == null || !StandardCharsets.UTF_8.newEncoder().canEncode(term)
                || term.getBytes(StandardCharsets.UTF_8).length > 2048) {
            throw new IllegalArgumentException("Expected an RDF term of at most 2048 UTF-8 bytes");
        }
    }

    static String root(String term, String version) {
        validateTerm(term);
        if (term.startsWith("_:")) {
            if (version == null || term.length() == 2 || term.substring(2).codePoints().anyMatch(ch ->
                    Character.isWhitespace(ch) || Character.isSpaceChar(ch)
                            || ch <= 0x20 || ch == 0x7f || ch == '<' || ch == '>')) {
                throw new IllegalArgumentException("Expected a blank-node label with a dataset version");
            }
            return term;
        }
        return iri(term);
    }

    private static String iri(String term) {
        validateTerm(term);
        String value = term.startsWith("<") && term.endsWith(">") ? term.substring(1, term.length() - 1) : term;
        if (!IRI_SCHEME.matcher(value).lookingAt() || value.codePoints().anyMatch(ch ->
                Character.isWhitespace(ch) || Character.isSpaceChar(ch) || ch <= 0x20 || ch == 0x7f
                        || "<>\"{}|^\u0060\\".indexOf(ch) >= 0)) {
            throw new IllegalArgumentException("Expected an absolute RDF IRI");
        }
        String normalized = "<" + value + ">";
        validateTerm(normalized);
        return normalized;
    }
}
