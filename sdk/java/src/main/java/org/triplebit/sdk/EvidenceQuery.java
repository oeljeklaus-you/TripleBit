package org.triplebit.sdk;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/** A read-only evidence request for one configured graph. A null graph selects the default graph. */
public record EvidenceQuery(String graph, String text, String filter, String expand, int limit, int edges, int depth,
                            List<Double> vector, int candidates, int vectorBudget) {
    private static final Pattern SCHEME = Pattern.compile("[A-Za-z][A-Za-z0-9+.-]*:");
    private static final Pattern ALIAS = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    public EvidenceQuery {
        if (graph != null) checkIri(graph);
        if (expand != null) checkIri(expand);
        if (!wireString(text) || text.getBytes(StandardCharsets.UTF_8).length > 8192
                || (text.isBlank() && (vector == null || !text.isEmpty()))) {
            throw new IllegalArgumentException("Expected nonblank keywords of at most 8192 UTF-8 bytes or an exact empty string with a vector");
        }
        if (vector != null) {
            if (vector.isEmpty() || vector.size() > 4096) {
                throw new IllegalArgumentException("Expected 1..4096 vector dimensions");
            }
            // Snapshot the caller's data before transport. In particular, don't rely
            // on a list view whose values can mutate between check and serialization.
            var values = new ArrayList<>(vector);
            if (values.isEmpty() || values.size() > 4096) {
                throw new IllegalArgumentException("Expected 1..4096 vector dimensions");
            }
            boolean nonzero = false;
            for (Double value : values) {
                if (value == null || !Double.isFinite(value) || Math.abs(value) > Float.MAX_VALUE) {
                    throw new IllegalArgumentException("Expected finite float-range vector values");
                }
                float component = value.floatValue();
                if (value != 0.0 && component == 0.0f) {
                    throw new IllegalArgumentException("Vector value underflows float precision");
                }
                nonzero |= component != 0.0f;
            }
            if (!nonzero) throw new IllegalArgumentException("Expected a nonzero vector at float precision");
            vector = List.copyOf(values);
        }
        if (filter != null && !ALIAS.matcher(filter).matches()) {
            throw new IllegalArgumentException("Expected a registered filter alias");
        }
        if (limit < 0 || limit > 32 || candidates < limit || candidates > 128
                || vectorBudget < 0 || vectorBudget > 100_000 || (vector == null && vectorBudget != 0)
                || edges < 0 || edges > 16 || depth < 0 || depth > 2
                || (expand == null && (edges != 0 || depth != 0))) {
            throw new IllegalArgumentException("Invalid evidence ranking, vector or expansion bounds");
        }
    }

    /** Keyword-only constructor with the server's default candidate window. */
    public EvidenceQuery(String graph, String text, String filter, String expand, int limit, int edges, int depth) {
        this(graph, text, filter, expand, limit, edges, depth, null, 32, 0);
    }

    public static EvidenceQuery keyword(String graph, String text) {
        return new EvidenceQuery(graph, text, null, null, 10, 0, 0);
    }

    /** Vector-only query with exact search (zero vector budget). */
    public static EvidenceQuery vector(String graph, List<Double> vector) {
        return new EvidenceQuery(graph, "", null, null, 10, 0, 0, vector, 32, 0);
    }

    /** Query both modalities; the server fuses ranks after applying any registered filter. */
    public static EvidenceQuery hybrid(String graph, String text, List<Double> vector) {
        if (text == null || text.isBlank() || vector == null) {
            throw new IllegalArgumentException("Hybrid evidence requires both keywords and a vector");
        }
        return new EvidenceQuery(graph, text, null, null, 10, 0, 0, vector, 32, 0);
    }

    static boolean wireString(String s) {
        return s != null && s.indexOf(0) < 0 && StandardCharsets.UTF_8.newEncoder().canEncode(s);
    }

    private static void checkIri(String iri) {
        if (!wireString(iri) || !SCHEME.matcher(iri).lookingAt() || iri.getBytes(StandardCharsets.UTF_8).length > 2048
                || iri.codePoints().anyMatch(c -> c < 32 || c == 127 || Character.isWhitespace(c)
                        || Character.isSpaceChar(c) || "<>\"{}|^`\\".indexOf(c) >= 0)) {
            throw new IllegalArgumentException("Expected a raw absolute graph or predicate IRI");
        }
    }
}
