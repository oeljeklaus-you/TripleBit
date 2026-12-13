package org.triplebit.sdk;

import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

/** A keyword-only evidence request for one explicitly configured local graph. A null graph selects the default graph. */
public record EvidenceQuery(String graph, String text, String filter, String expand, int limit, int edges, int depth) {
    private static final Pattern SCHEME = Pattern.compile("[A-Za-z][A-Za-z0-9+.-]*:");
    private static final Pattern ALIAS = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    public EvidenceQuery {
        if (graph != null) checkIri(graph);
        if (expand != null) checkIri(expand);
        if (!wireString(text) || text.isBlank() || text.getBytes(StandardCharsets.UTF_8).length > 8192) {
            throw new IllegalArgumentException("Expected a nonblank evidence keyword query of at most 8192 UTF-8 bytes");
        }
        if (filter != null && !ALIAS.matcher(filter).matches()) {
            throw new IllegalArgumentException("Expected a registered filter alias");
        }
        if (limit < 0 || limit > 32 || edges < 0 || edges > 16 || depth < 0 || depth > 2
                || (expand == null && (edges != 0 || depth != 0))) {
            throw new IllegalArgumentException("Evidence bounds: limit 0..32, up to 16 edges and 2 hops with expansion");
        }
    }

    public static EvidenceQuery keyword(String graph, String text) {
        return new EvidenceQuery(graph, text, null, null, 10, 0, 0);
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
