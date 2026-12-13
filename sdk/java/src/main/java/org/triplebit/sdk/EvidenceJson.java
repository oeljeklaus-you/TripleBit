package org.triplebit.sdk;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Objects;

final class EvidenceJson {
    private static final ObjectMapper JSON = new ObjectMapper()
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .enable(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY);

    private EvidenceJson() {}

    static byte[] request(EvidenceQuery query) throws IOException {
        var body = JSON.createObjectNode()
                .put("graph", query.graph())
                .put("text", query.text())
                .put("limit", query.limit())
                .put("edges", query.edges())
                .put("depth", query.depth());
        if (query.filter() != null) body.put("filter", query.filter());
        if (query.expand() != null) body.put("expand", query.expand());
        byte[] bytes = JSON.writeValueAsBytes(body);
        if (bytes.length > 128 * 1024) throw new IllegalArgumentException("Evidence request exceeds 128 KiB");
        return bytes;
    }

    static EvidenceResult read(byte[] body, EvidenceQuery query) throws ServiceException {
        JsonNode root;
        try {
            root = JSON.readTree(body);
        } catch (IOException e) {
            throw invalid("Invalid evidence JSON");
        }
        if (root == null || !root.isObject()) throw invalid("Expected an evidence object");
        String version = string(root, "version");
        String graph = nullable(root, "graph");
        String expected = query.graph() == null ? null : "<" + query.graph() + ">";
        if (!GraphCatalogCursor.validVersion(version) || !Objects.equals(expected, graph)) {
            throw invalid("Evidence graph or version mismatch");
        }

        var hits = new ArrayList<EvidenceResult.Hit>();
        var resources = new HashSet<String>();
        for (var hit : array(root, "hits", query.limit())) {
            var record = hit(hit, query);
            if (!resources.add(record.resource())) throw invalid("Duplicate evidence resource");
            hits.add(record);
        }
        return new EvidenceResult(version, graph, hits);
    }

    private static EvidenceResult.Hit hit(JsonNode obj, EvidenceQuery query) throws ServiceException {
        String resource = term(obj, "resource");
        int rank = positive(obj, "text_rank");
        if (integer(obj, "vector_rank") != 0 || !obj.path("cosine").isNull() || !obj.path("embedding").isNull()) {
            throw invalid("Unexpected vector evidence for a keyword query");
        }
        var score = obj.path("score");
        if (!score.isNumber() || !Double.isFinite(score.doubleValue())) throw invalid("Invalid evidence score");
        var text = edge(obj.path("text"));
        if (!text.subject().equals(resource) || text.depth() != 0) throw invalid("Invalid keyword witness");

        var edges = new ArrayList<EvidenceResult.Edge>();
        String expectedPredicate = "<" + query.expand() + ">";
        for (var row : array(obj, "edges", query.edges())) {
            var edge = edge(row);
            if (query.expand() == null || !expectedPredicate.equals(edge.predicate())
                    || edge.depth() < 1 || edge.depth() > query.depth()) {
                throw invalid("Invalid evidence expansion scope or bounds");
            }
            edges.add(edge);
        }
        var paths = new ArrayList<EvidenceResult.Path>();
        var targets = new HashSet<String>();
        for (var row : array(obj, "paths", edges.size())) {
            String target = term(row, "target");
            var indices = array(row, "edge_indices", query.depth());
            if (indices.isEmpty() || !targets.add(target)) throw invalid("Invalid evidence path");
            var selected = new ArrayList<EvidenceResult.Edge>();
            var positions = new ArrayList<Integer>();
            var seen = new HashSet<String>();
            seen.add(resource);
            String last = resource;
            for (var index : indices) {
                if (!index.isIntegralNumber() || !index.canConvertToInt() || index.intValue() < 0
                        || index.intValue() >= edges.size()) throw invalid("Invalid evidence edge index");
                var edge = edges.get(index.intValue());
                if (!edge.subject().equals(last) || edge.depth() != selected.size() + 1 || !seen.add(edge.object())) {
                    throw invalid("Discontinuous evidence path");
                }
                last = edge.object();
                positions.add(index.intValue());
                selected.add(edge);
            }
            if (!target.equals(last)) throw invalid("Wrong evidence path target");
            paths.add(new EvidenceResult.Path(target, positions, selected));
        }
        return new EvidenceResult.Hit(resource, score.doubleValue(), rank, text, edges, paths, source(obj.path("source")));
    }

    private static EvidenceResult.Source source(JsonNode obj) throws ServiceException {
        String state = string(obj, "state"), reason = nullable(obj, "reason"), doc = nullable(obj, "document"),
                revision = nullable(obj, "revision"), representation = nullable(obj, "representation"),
                quote = nullable(obj, "quote");
        Integer start = obj.path("start").isNull() ? null : integer(obj, "start");
        Integer end = obj.path("end").isNull() ? null : integer(obj, "end");
        if (state.equals("complete")) {
            if (reason != null || doc == null || doc.isEmpty() || revision == null || revision.isEmpty()
                    || representation == null || representation.isEmpty() || quote == null || quote.isEmpty()
                    || start == null || end == null || end - start != quote.codePointCount(0, quote.length())) {
                throw invalid("Invalid evidence source span");
            }
        } else if (!(state.equals("missing") || state.equals("partial") || state.equals("invalid"))
                || reason == null || reason.isEmpty() || start != null || end != null || quote != null) {
            throw invalid("Invalid incomplete evidence source");
        }
        return new EvidenceResult.Source(state, reason, doc, revision, representation, start, end, quote);
    }

    private static EvidenceResult.Edge edge(JsonNode obj) throws ServiceException {
        return new EvidenceResult.Edge(term(obj, "subject"), term(obj, "predicate"), term(obj, "object"),
                integer(obj, "depth"));
    }

    private static JsonNode array(JsonNode obj, String key, int max) throws ServiceException {
        var v = obj.path(key);
        if (!v.isArray() || v.size() > max) throw invalid("Invalid " + key + " array");
        return v;
    }

    private static int integer(JsonNode obj, String key) throws ServiceException {
        var v = obj.path(key);
        if (!v.isIntegralNumber() || !v.canConvertToInt() || v.intValue() < 0) throw invalid("Invalid " + key);
        return v.intValue();
    }

    private static int positive(JsonNode obj, String key) throws ServiceException {
        int n = integer(obj, key);
        if (n == 0) throw invalid("Expected positive " + key);
        return n;
    }

    private static String string(JsonNode obj, String key) throws ServiceException {
        String s = obj.path(key).textValue();
        if (!EvidenceQuery.wireString(s)) throw invalid("Invalid " + key);
        return s;
    }

    private static String term(JsonNode obj, String key) throws ServiceException {
        String s = string(obj, key);
        if (s.isEmpty()) throw invalid("Empty " + key);
        return s;
    }

    private static String nullable(JsonNode obj, String key) throws ServiceException {
        return obj.path(key).isNull() ? null : string(obj, key);
    }

    private static ServiceException invalid(String message) {
        return new ServiceException(200, "response_format", message);
    }
}
