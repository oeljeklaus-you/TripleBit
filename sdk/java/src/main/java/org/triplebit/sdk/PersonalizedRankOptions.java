package org.triplebit.sdk;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.StringJoiner;
import java.util.regex.Pattern;

/** Explicit predicates, one graph and bounded personalized rank controls. Null graph selects default. */
public record PersonalizedRankOptions(List<String> predicates, String graph, int maxHops,
                                      int maxNodes, int maxEdges, int iterations, int topK,
                                      String version, String queryId) {
    private static final Pattern SCHEME = Pattern.compile("[A-Za-z][A-Za-z0-9+.-]*:.+");
    private static final Pattern BAD_PERCENT = Pattern.compile("%(?![0-9A-Fa-f]{2})");
    private static final Pattern ID = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    public PersonalizedRankOptions {
        if (predicates == null || predicates.isEmpty() || predicates.size() > 8)
            throw new IllegalArgumentException("Expected one to eight distinct rank predicates");
        predicates = predicates.stream().map(PersonalizedRankOptions::iri)
                .sorted(PersonalizedRankOptions::compareUtf8).toList();
        if (new HashSet<>(predicates).size() != predicates.size())
            throw new IllegalArgumentException("Expected distinct rank predicates");
        if (graph != null) graph = iri(graph);
        if (maxHops < 1 || maxHops > 8 || maxNodes < 1 || maxNodes > 1024 ||
                maxEdges < 1 || maxEdges > 1000 || iterations < 1 || iterations > 32 || topK < 1 || topK > 32)
            throw new IllegalArgumentException("Invalid personalized rank bounds");
        if (version != null && !GraphCatalogCursor.validVersion(version))
            throw new IllegalArgumentException("Invalid rank catalog version");
        if (queryId != null && !ID.matcher(queryId).matches())
            throw new IllegalArgumentException("Invalid rank query identifier");
    }

    public static PersonalizedRankOptions defaults(List<String> predicates) {
        return new PersonalizedRankOptions(predicates, null, 3, 512, 1000, 20, 20, null, null);
    }

    public PersonalizedRankOptions withVersion(String version) {
        if (version == null) throw new IllegalArgumentException("Expected rank catalog version");
        return new PersonalizedRankOptions(predicates, graph, maxHops, maxNodes, maxEdges, iterations,
                topK, version, queryId);
    }

    static boolean forbidden(int cp) {
        return cp <= 0x20 || cp >= 0x7f && cp <= 0x9f || Character.isWhitespace(cp) ||
                Character.isSpaceChar(cp) || "<>\"{}|^`".indexOf(cp) >= 0;
    }

    static String iri(String term) {
        if (term == null || term.length() > 2048 || !StandardCharsets.UTF_8.newEncoder().canEncode(term))
            throw new IllegalArgumentException("Expected an absolute rank IRI up to 2048 UTF-8 bytes");
        String raw = term.startsWith("<") && term.endsWith(">") ? term.substring(1, term.length() - 1) : term;
        String normalized = "<" + raw + ">";
        if (!SCHEME.matcher(raw).matches() || BAD_PERCENT.matcher(raw).find() ||
                raw.codePoints().anyMatch(cp -> forbidden(cp) || cp == '\\') ||
                normalized.getBytes(StandardCharsets.UTF_8).length > 2048)
            throw new IllegalArgumentException("Expected an absolute rank IRI up to 2048 UTF-8 bytes");
        return normalized;
    }

    static int compareUtf8(String left, String right) {
        return Arrays.compareUnsigned(left.getBytes(StandardCharsets.UTF_8), right.getBytes(StandardCharsets.UTF_8));
    }

    private static String encode(String value) {
        // Same ASCII encoding as Python urlencode/quote_plus.
        return URLEncoder.encode(value, StandardCharsets.UTF_8).replace("%7E", "~").replace("*", "%2A");
    }

    String query(String seed) {
        var query = new StringJoiner("&").add("seed=" + encode(seed));
        if (graph != null) query.add("graph=" + encode(graph));
        for (String predicate : predicates) query.add("predicate=" + encode(predicate));
        query.add("max_hops=" + maxHops).add("max_nodes=" + maxNodes).add("max_edges=" + maxEdges)
                .add("iterations=" + iterations).add("top_k=" + topK);
        if (version != null) query.add("version=" + version);
        if (query.length() > 8192) throw new IllegalArgumentException("Rank parameters exceed 8192 bytes");
        return query.toString();
    }
}
