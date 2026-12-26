package org.triplebit.sdk;

import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.regex.Pattern;

final class Results {
    private static final ObjectMapper JSON = new ObjectMapper()
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);
    private static final ObjectMapper ERROR_JSON = JSON.copy().enable(JsonParser.Feature.STRICT_DUPLICATE_DETECTION);

    private static final Pattern IRI_SCHEME = Pattern.compile("[A-Za-z][A-Za-z0-9+.-]*:");

    private Results() {}

    static ServiceException httpError(int status, byte[] body) {
        try {
            JsonNode error = ERROR_JSON.readTree(body);
            if (error != null && error.path("code").isTextual() && error.path("message").isTextual()) {
                String code = error.get("code").textValue();
                boolean confirmedPrecommitRefusal = "not_committed".equals(error.path("write_outcome").textValue()) &&
                        ((status == 409 && ("conflict".equals(code) || "stale_write_catalog".equals(code))) ||
                         (status == 507 && "storage_reserve".equals(code)) ||
                         (status == 503 && "storage_probe_unavailable".equals(code)));
                return new ServiceException(status, code, error.get("message").textValue(), confirmedPrecommitRefusal);
            }
        } catch (IOException ignored) {
            // A proxy may supply an HTML or empty error page.
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    static ServiceException identifiedQueryError(int status, byte[] body) {
        try {
            JsonNode error = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
            if (error == null || !error.isObject() || !error.path("code").isTextual() ||
                    !error.path("message").isTextual()) {
                return new ServiceException(status, "response_format", "Invalid query problem response");
            }
            String code = error.get("code").textValue();
            boolean known = switch (status) {
                case 400 -> Set.of("query_id", "invalid_sparql", "dataset_parameters",
                        "unsupported_dataset", "unregistered_dataset_graph").contains(code);
                case 401 -> "unauthenticated".equals(code);
                case 403 -> "forbidden".equals(code);
                case 406 -> "not_acceptable".equals(code);
                case 409 -> "duplicate_query".equals(code) || "query_cancelled".equals(code);
                case 413 -> "result_too_large".equals(code);
                case 503 -> "busy".equals(code);
                case 504 -> "timeout".equals(code);
                default -> false;
            };
            if (known) return new ServiceException(status, code, "Identified query failed: " + code);
        } catch (IOException ignored) {
            return new ServiceException(status, "response_format", "Invalid query problem response");
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    private static ServiceException invalid(String message) {
        return new ServiceException(200, "response_format", message);
    }

    private static JsonNode json(byte[] body, String description) throws ServiceException {
        try {
            return JSON.readTree(body);
        } catch (IOException cause) {
            ServiceException error = invalid("Invalid " + description + " JSON");
            error.initCause(cause);
            throw error;
        }
    }

    static WriteReceipt writeReceipt(byte[] body, String requestedId) throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid write receipt JSON");
        }
        if (root == null || !"committed".equals(root.path("status").textValue())
                || !requestedId.equals(root.path("request_id").textValue())) {
            throw invalid("Unexpected write receipt status or ID");
        }
        String previous = root.path("previous_version").textValue();
        String committed = root.path("committed_version").textValue();
        if (!GraphCatalogCursor.validVersion(previous) || !GraphCatalogCursor.validVersion(committed)
                || previous.equals(committed)) {
            throw invalid("Invalid write receipt catalog version");
        }
        JsonNode inserted = root.path("inserted"), deleted = root.path("deleted");
        if (!u64(inserted) || !u64(deleted)) throw invalid("Invalid write receipt counters");
        return new WriteReceipt(requestedId, previous, committed, inserted.bigIntegerValue(), deleted.bigIntegerValue());
    }

    static WriteReceiptUsage writeReceiptUsage(byte[] body) throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid write receipt usage JSON");
        }
        if (root == null || !GraphCatalogCursor.validVersion(root.path("version").textValue())) {
            throw invalid("Invalid write receipt usage catalog version");
        }
        JsonNode used = root.path("used"), limit = root.path("limit"), remaining = root.path("remaining");
        if (!u64(used) || !u64(limit) || !u64(remaining)) {
            throw invalid("Invalid write receipt usage counters");
        }
        var count = used.bigIntegerValue();
        var capacity = limit.bigIntegerValue();
        var available = remaining.bigIntegerValue();
        if (capacity.signum() == 0 || !available.equals(capacity.subtract(count).max(BigInteger.ZERO))) {
            throw invalid("Inconsistent write receipt usage counters");
        }
        return new WriteReceiptUsage(root.get("version").textValue(), count, capacity, available);
    }

    static ActiveReceiptPage activeReceipts(byte[] body, int limit, String after, String version)
            throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid active receipt page JSON");
        }
        if (root == null || !root.isObject() || root.size() != 4
                || !"active_receipts".equals(root.path("scope").textValue())
                || !root.has("next_after") || !root.path("receipts").isArray()) {
            throw invalid("Invalid active receipt page");
        }
        JsonNode usage = root.path("receipt_usage");
        String token = usage.path("version").textValue();
        if (!usage.isObject() || usage.size() != 4 || !GraphCatalogCursor.validVersion(token)
                || (version != null && !version.equals(token))
                || !u64(usage.path("used")) || !u64(usage.path("limit")) || !u64(usage.path("remaining"))) {
            throw invalid("Invalid active receipt usage");
        }
        var used = usage.path("used").bigIntegerValue();
        var capacity = usage.path("limit").bigIntegerValue();
        var remaining = usage.path("remaining").bigIntegerValue();
        var count = BigInteger.valueOf(root.path("receipts").size());
        var bound = used.min(BigInteger.valueOf(limit));
        if (capacity.signum() == 0 || !remaining.equals(capacity.subtract(used).max(BigInteger.ZERO))
                || count.compareTo(bound) > 0 || (after == null && !count.equals(bound))) {
            throw invalid("Inconsistent active receipt page");
        }
        var receipts = new ArrayList<WriteReceipt>();
        String prior = after;
        for (var row : root.path("receipts")) {
            String id = row.path("request_id").textValue();
            String previous = row.path("previous_version").textValue();
            String committed = row.path("committed_version").textValue();
            if (!row.isObject() || row.size() != 6 || !"committed".equals(row.path("status").textValue())
                    || id == null || !id.matches("[0-9a-f]{32}")
                    || (prior != null && id.compareTo(prior) <= 0)
                    || !GraphCatalogCursor.validVersion(previous) || !GraphCatalogCursor.validVersion(committed)
                    || previous.equals(committed) || !u64(row.path("inserted")) || !u64(row.path("deleted"))) {
                throw invalid("Invalid active receipt row");
            }
            receipts.add(new WriteReceipt(id, previous, committed,
                    row.path("inserted").bigIntegerValue(), row.path("deleted").bigIntegerValue()));
            prior = id;
        }
        JsonNode next = root.path("next_after");
        if (!next.isNull()) {
            if (!next.isTextual() || receipts.size() != limit || receipts.isEmpty()
                    || !next.textValue().equals(prior) || used.compareTo(count) <= 0) {
                throw invalid("Invalid active receipt cursor");
            }
        } else if (after == null && used.compareTo(count) > 0) {
            throw invalid("Missing active receipt cursor");
        }
        return new ActiveReceiptPage(new WriteReceiptUsage(token, used, capacity, remaining),
                receipts, next.textValue());
    }

    static List<ActiveQuery> activeQueries(byte[] body) throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid active query list JSON");
        }
        if (root == null || !root.isObject() || root.size() != 1 || !root.path("queries").isArray()) {
            throw invalid("Invalid active query list");
        }
        var result = new ArrayList<ActiveQuery>();
        String previous = "";
        for (var row : root.path("queries")) {
            String id = row.path("id").textValue(), state = row.path("state").textValue();
            JsonNode elapsed = row.path("elapsed_ms");
            if (!row.isObject() || row.size() != 3 || id == null || !id.matches("[A-Za-z0-9_-]{1,64}")
                    || id.compareTo(previous) <= 0 || state == null
                    || !Set.of("queued", "running", "cancelling").contains(state) || !u64(elapsed)) {
                throw invalid("Invalid active query row");
            }
            result.add(new ActiveQuery(id, state, elapsed.bigIntegerValue()));
            previous = id;
        }
        return List.copyOf(result);
    }

    private static boolean u64(JsonNode value) {
        return value.isIntegralNumber() && value.bigIntegerValue().signum() >= 0
                && value.bigIntegerValue().bitLength() <= 64;
    }

    static GraphCatalogPage graphCatalog(byte[] body, int limit, GraphCatalogCursor cursor) throws ServiceException {
        return graphCatalog(json(body, "graph catalog"), limit, cursor);
    }

    private static GraphCatalogPage graphCatalog(JsonNode root, int limit, GraphCatalogCursor cursor)
            throws ServiceException {
        if (root == null) throw invalid("Expected a graph catalog page");
        String version = root.path("version").textValue();
        JsonNode names = root.path("graphs");
        JsonNode next = root.path("next_offset");
        if (!GraphCatalogCursor.validVersion(version) || (cursor != null && !cursor.version().equals(version))
                || !names.isArray() || names.size() > limit || next.isMissingNode()) {
            throw invalid("Invalid graph catalog page");
        }
        if (cursor == null && (names.isEmpty() || !names.get(0).isNull())) {
            throw invalid("Missing default graph in first catalog page");
        }
        List<String> graphs = new ArrayList<>(names.size());
        var utf8 = StandardCharsets.UTF_8.newEncoder();
        for (JsonNode node : names) {
            String name = node.textValue();
            if (graphs.isEmpty() && cursor == null) {
                graphs.add(null);
            } else {
                // Keep raw names intact for existing graph selectors.
                if (name == null || !IRI_SCHEME.matcher(name).lookingAt() || !utf8.canEncode(name)) {
                    throw invalid("Invalid graph catalog name");
                }
                graphs.add(name);
            }
        }
        GraphCatalogCursor continuation = null;
        if (!next.isNull()) {
            long offset = cursor == null ? 0 : cursor.offset();
            if (!next.isIntegralNumber() || !next.canConvertToLong() || graphs.size() != limit
                    || offset > Long.MAX_VALUE - graphs.size()
                    || next.longValue() != offset + graphs.size()) {
                throw invalid("Invalid graph catalog continuation");
            }
            continuation = new GraphCatalogCursor(version, next.longValue());
        }
        return new GraphCatalogPage(version, graphs, continuation);
    }

    static GuardedWriteResult guardedWriteResult(byte[] body, String id, String version,
                                                   String dataGraph, String shapesGraph) throws ServiceException {
        var invalid = invalid("Invalid guarded recorded write result");
        JsonNode root;
        try { root = ERROR_JSON.readTree(body); }
        catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || !id.equals(root.path("request_id").textValue())) throw invalid;
        if ("rejected".equals(root.path("status").textValue())) {
            if (root.size() != 7 || !version.equals(root.path("version").textValue())
                    || !root.path("shacl_conforms").isBoolean() || root.path("shacl_conforms").booleanValue()
                    || !(dataGraph == null ? root.path("data_graph").isNull() : dataGraph.equals(root.path("data_graph").textValue()))
                    || !shapesGraph.equals(root.path("shapes_graph").textValue()) || !root.path("results").isArray()) throw invalid;
            var report = JSON.createObjectNode().put("conforms", false).put("version", version);
            report.set("data_graph", root.get("data_graph"));
            report.set("shapes_graph", root.get("shapes_graph"));
            report.set("results", root.get("results"));
            try {
                return new GuardedWriteRejection(id, shaclReport(JSON.writeValueAsBytes(report), dataGraph, shapesGraph, version));
            } catch (IOException | IllegalArgumentException cause) { throw invalid; }
        }
        if (root.size() != 6 || !version.equals(root.path("previous_version").textValue())) throw invalid;
        return new GuardedWriteCommitted(writeReceipt(body, id));
    }

    static UpdatePreviewResult updatePreview(byte[] body, String version, String dataGraph, String shapesGraph)
            throws ServiceException {
        var invalid = invalid("Invalid update preview response");
        JsonNode root;
        try {
            root = ERROR_JSON.readTree(body);
        } catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || !version.equals(root.path("version").textValue())) throw invalid;
        if ("rejected".equals(root.path("status").textValue())) {
            if (shapesGraph == null || root.size() != 6
                    || !root.path("shacl_conforms").isBoolean() || root.path("shacl_conforms").booleanValue()
                    || !(dataGraph == null ? root.path("data_graph").isNull() : dataGraph.equals(root.path("data_graph").textValue()))
                    || !shapesGraph.equals(root.path("shapes_graph").textValue()) || !root.path("results").isArray()) throw invalid;
            var report = JSON.createObjectNode().put("conforms", false).put("version", version);
            report.set("data_graph", root.get("data_graph"));
            report.set("shapes_graph", root.get("shapes_graph"));
            report.set("results", root.get("results"));
            try {
                return new UpdatePreviewRejection(shaclReport(JSON.writeValueAsBytes(report), dataGraph, shapesGraph, version));
            } catch (IOException | IllegalArgumentException cause) { throw invalid; }
        }
        var conform = root.path("shacl_conforms");
        var inserted = root.path("staged_inserted");
        var deleted = root.path("staged_deleted");
        if (!"preview".equals(root.path("status").textValue()) || root.size() != (shapesGraph == null ? 6 : 7)
                || !u64(inserted) || !u64(deleted)
                || (shapesGraph == null ? !conform.isMissingNode() : !conform.isBoolean() || !conform.booleanValue()))
            throw invalid;
        var added = previewGraphs(root.path("registered_graphs"));
        var removed = previewGraphs(root.path("removed_graphs"));
        if (added.stream().anyMatch(new HashSet<>(removed)::contains)) throw invalid;
        return new UpdatePreview(version, inserted.bigIntegerValue(), deleted.bigIntegerValue(), added, removed,
                shapesGraph == null ? null : Boolean.TRUE);
    }

    private static List<String> previewGraphs(JsonNode nodes) throws ServiceException {
        if (!nodes.isArray()) throw invalid("Invalid update preview graph names");
        List<String> result = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (JsonNode node : nodes) {
            if (!node.isTextual() || !CheckpointPlan.validGraph(node.textValue()) || !seen.add(node.textValue()))
                throw invalid("Invalid update preview graph names");
            result.add(node.textValue());
        }
        return result;
    }

    static ShaclReport shaclReport(byte[] body, String dataGraph, String shapesGraph, String expectedVersion)
            throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid SHACL report JSON");
        }
        if (root == null || !root.isObject() || root.size() != 5
                || !(dataGraph == null ? root.path("data_graph").isNull()
                                      : dataGraph.equals(root.path("data_graph").textValue()))
                || !shapesGraph.equals(root.path("shapes_graph").textValue())
                || !root.path("conforms").isBoolean() || !root.path("results").isArray())
            throw invalid("Invalid SHACL report scope");
        String version = root.path("version").textValue();
        boolean conforms = root.path("conforms").booleanValue();
        JsonNode results = root.get("results");
        if (!GraphCatalogCursor.validVersion(version)
                || (expectedVersion != null && !expectedVersion.equals(version))
                || conforms != results.isEmpty())
            throw invalid("Invalid SHACL report version or conformance");
        var findings = new ArrayList<ShaclViolation>();
        for (JsonNode row : results) {
            if (!row.isObject() || !row.path("shape").isTextual() || row.path("shape").textValue().isEmpty()
                    || !row.path("focus").isTextual() || row.path("focus").textValue().isEmpty()
                    || !(row.path("path").isTextual() || row.path("path").isNull())
                    || !row.path("constraint").isTextual())
                throw invalid("Invalid SHACL finding");
            String kind = row.get("constraint").textValue();
            Set<String> required = switch (kind) {
                case "minCount", "maxCount" -> Set.of("count", "bound");
                case "qualifiedMinCount", "qualifiedMaxCount" -> Set.of("count", "bound", "expected");
                case "minLength", "maxLength" -> Set.of("value", "length", "bound");
                case "uniqueLang" -> Set.of("language", "count");
                case "hasValue" -> Set.of("expected");
                case "closed" -> Set.of("value");
                case "lessThan", "lessThanOrEquals" -> Set.of("value", "expected", "comparison_value");
                case "pattern", "minInclusive", "maxInclusive", "minExclusive", "maxExclusive",
                     "equals", "disjoint", "languageIn", "in", "nodeKind", "datatype", "class", "or", "and", "xone", "not", "node" ->
                        Set.of("value", "expected");
                default -> throw invalid("Unknown SHACL constraint");
            };
            var allowed = new HashSet<>(Set.of("shape", "focus", "path", "constraint", "inverse_predicate", "messages", "severity"));
            allowed.addAll(required);
            for (var fields = row.fieldNames(); fields.hasNext();) {
                if (!allowed.contains(fields.next())) throw invalid("Unexpected SHACL finding field");
            }
            for (String field : required) {
                JsonNode value = row.path(field);
                if (Set.of("count", "bound", "length").contains(field)) {
                    if (!u64(value) && !(field.equals("length") && value.isNull()))
                        throw invalid("Invalid SHACL finding counter");
                } else if (!value.isTextual()) throw invalid("Invalid SHACL finding value");
            }
            if (Set.of("or", "and", "xone", "not", "node").contains(kind) && !row.get("expected").textValue().matches("(?:<[^<>\\s]+>|_:[^<>\\s]+)"))
                throw invalid(kind.equals("or") ? "Invalid SHACL disjunction list head" :
                              kind.equals("not") ? "Invalid SHACL negated shape resource" :
                              kind.equals("node") ? "Invalid SHACL nested shape resource" : "Invalid SHACL logical list head");
            if (Set.of("qualifiedMinCount", "qualifiedMaxCount").contains(kind)) {
                if (!row.get("expected").textValue().matches("(?:<[^<>\\s]+>|_:[^<>\\s]+)"))
                    throw invalid("Invalid SHACL qualified shape resource");
                int compare = row.get("count").bigIntegerValue().compareTo(row.get("bound").bigIntegerValue());
                if (!(kind.equals("qualifiedMinCount") ? compare < 0 : compare > 0))
                    throw invalid("Invalid SHACL qualified cardinality result");
            }
            if (row.has("inverse_predicate") && !row.get("inverse_predicate").isTextual())
                throw invalid("Invalid SHACL inverse predicate");
            if (row.has("severity") && (!row.get("severity").isTextual() ||
                    !row.get("severity").textValue().matches("<[^<>\\s]+>")))
                throw invalid("Invalid SHACL finding severity");
            var messages = new ArrayList<String>();
            if (row.has("messages")) {
                var values = row.get("messages");
                if (!values.isArray() || values.isEmpty()) throw invalid("Invalid SHACL finding messages");
                var seen = new HashSet<String>();
                for (JsonNode message : values) {
                    if (!message.isTextual() || message.textValue().isEmpty() || !seen.add(message.textValue()))
                        throw invalid("Invalid SHACL finding message");
                    messages.add(message.textValue());
                }
            }
            findings.add(new ShaclViolation(row.get("shape").textValue(), row.get("focus").textValue(),
                    row.get("path").textValue(), kind, row.path("inverse_predicate").textValue(),
                    row.has("count") ? row.get("count").bigIntegerValue() : null,
                    row.has("bound") ? row.get("bound").bigIntegerValue() : null,
                    row.path("value").textValue(),
                    row.path("length").isIntegralNumber() ? row.get("length").bigIntegerValue() : null,
                    row.path("language").textValue(), row.path("expected").textValue(),
                    row.path("comparison_value").textValue(), messages, row.path("severity").textValue()));
        }
        return new ShaclReport(conforms, version, dataGraph, shapesGraph, findings);
    }

    static DatasetVerification datasetVerification(byte[] body, String graph, String version) throws ServiceException {
        return datasetVerification(body, graph, version, false);
    }

    static DatasetVerification datasetVerification(byte[] body, String graph, String version, boolean withTripleCount) throws ServiceException {
        var invalid = invalid("Invalid verification receipt");
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || root.size() != (withTripleCount ? 5 : 4) ||
                !"verified".equals(root.path("status").textValue()) ||
                !version.equals(root.path("version").textValue())) throw invalid;
        if (graph == null) {
            if (withTripleCount) throw invalid;
            JsonNode graphs = root.path("graphs");
            if (!"dataset".equals(root.path("scope").textValue()) || !u64(graphs) ||
                    graphs.bigIntegerValue().signum() == 0) throw invalid;
            return new DatasetVerification(version, "dataset", null, graphs.bigIntegerValue());
        }
        JsonNode actual = root.path("graph");
        if (!"single_graph".equals(root.path("scope").textValue()) ||
                !("DEFAULT".equals(graph) ? actual.isNull() : graph.equals(actual.textValue()))) throw invalid;
        if (withTripleCount) {
            JsonNode triples = root.path("triples");
            if (!u64(triples)) throw invalid;
            return new DatasetVerification(version, "single_graph", actual.textValue(), null, triples.bigIntegerValue());
        }
        return new DatasetVerification(version, "single_graph", actual.textValue(), null);
    }

    static ReceiptPreflight receiptPreflight(byte[] body, String version) throws ServiceException {
        var invalid = invalid("Invalid receipt preflight");
        JsonNode root;
        try {
            root = ERROR_JSON.readTree(body);
        } catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || root.size() != 5 ||
                !root.path("rotation_authorized").isBoolean() || root.path("rotation_authorized").booleanValue() ||
                !root.path("permanent_reader_lock").isBoolean()) throw invalid;
        JsonNode usage = root.path("receipt_usage"), pages = root.path("verified_pages"), inline = root.path("verified_inline");
        if (!usage.isObject() || usage.size() != 4 || !version.equals(usage.path("version").textValue()) ||
                !u64(pages) || !u64(inline)) throw invalid;
        JsonNode used=usage.path("used"), limit=usage.path("limit"), remaining=usage.path("remaining");
        if (!u64(used) || !u64(limit) || !u64(remaining)) throw invalid;
        BigInteger u=used.bigIntegerValue(), l=limit.bigIntegerValue(), r=remaining.bigIntegerValue();
        if (l.signum()==0 || !r.equals(l.subtract(u).max(BigInteger.ZERO)) ||
                pages.bigIntegerValue().compareTo(u)>0 || inline.bigIntegerValue().compareTo(u)>0) throw invalid;
        return new ReceiptPreflight(version,u,l,r,pages.bigIntegerValue(),inline.bigIntegerValue(),
                root.path("permanent_reader_lock").booleanValue(),false);
    }

    static ReceiptSegmentStatus receiptSegmentStatus(byte[] body, String version) throws ServiceException {
        var invalid = invalid("Invalid receipt segment status");
        JsonNode root;
        try { root = ERROR_JSON.readTree(body); }
        catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || root.size() != 3) throw invalid;
        JsonNode usage=root.path("receipt_usage"), ids=root.path("segment_ids"), cold=root.path("cold_usage");
        if (!usage.isObject() || usage.size()!=4 || !version.equals(usage.path("version").textValue())
                || !ids.isArray() || ids.size()>64 || !cold.isObject() || cold.size()!=5) throw invalid;
        var segments = new ArrayList<String>();
        var unique = new HashSet<String>();
        for (var id:ids) {
            if (!id.isTextual() || !id.textValue().matches("[0-9a-f]{64}") ||
                    !unique.add(id.textValue())) throw invalid;
            segments.add(id.textValue());
        }
        JsonNode used=usage.path("used"),limit=usage.path("limit"),remaining=usage.path("remaining"),
            count=cold.path("segments_used"),max=cold.path("segments_limit"),free=cold.path("segments_remaining"),
            archived=cold.path("archived_receipts"),per=cold.path("entries_per_segment_limit");
        for (var n : List.of(used,limit,remaining,count,max,free,archived,per))
            if (!u64(n)) throw invalid;
        BigInteger u=used.bigIntegerValue(), l=limit.bigIntegerValue(), r=remaining.bigIntegerValue(),
            c=count.bigIntegerValue(), m=max.bigIntegerValue(), f=free.bigIntegerValue(),
            a=archived.bigIntegerValue(), p=per.bigIntegerValue();
        if (l.signum()==0 || !r.equals(l.subtract(u).max(BigInteger.ZERO)) ||
                !m.equals(BigInteger.valueOf(64)) || !p.equals(BigInteger.valueOf(4096)) ||
                !c.equals(BigInteger.valueOf(segments.size())) || !f.equals(m.subtract(c)) ||
                a.compareTo(c)<0 || a.compareTo(c.multiply(p))>0) throw invalid;
        return new ReceiptSegmentStatus(version,u,l,r,segments,c,m,f,a,p);
    }

    static GraphInfo graphInfo(byte[] body, String graph, String version) throws ServiceException {
        var invalid = invalid("Invalid graph info receipt");
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || root.size() != 5 ||
                !"single_graph".equals(root.path("scope").textValue()) ||
                !version.equals(root.path("version").textValue())) throw invalid;
        JsonNode actual = root.path("graph"), triples = root.path("triples"), segments = root.path("wal_segments");
        if (!("DEFAULT".equals(graph) ? actual.isNull() : graph.equals(actual.textValue())) ||
                !u64(triples) || !u64(segments)) throw invalid;
        return new GraphInfo(actual.textValue(), version, triples.bigIntegerValue(), segments.bigIntegerValue());
    }

    static SubclassMembership subclassMembership(byte[] body,String data,String schema,String version,String profile) throws ServiceException {
        var invalid=invalid("Invalid subclass membership receipt");
        JsonNode root;
        try { root=JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body); }
        catch(IOException cause) { throw invalid; }
        if(root==null || !root.isObject() || root.size()!=(profile!=null?5:4) ||
                (profile!=null && !profile.equals(root.path("profile").textValue())) ||
                !version.equals(root.path("version").textValue()) ||
                !("<"+data+">").equals(root.path("data_graph").textValue()) ||
                !("<"+schema+">").equals(root.path("schema_graph").textValue()) ||
                !root.path("pairs").isArray() || root.path("pairs").size()>10000) throw invalid;
        var seen=new HashSet<SubclassMembership.Pair>();
        var pairs=new ArrayList<SubclassMembership.Pair>();
        for(JsonNode row:root.path("pairs")) {
            if(!row.isObject() || row.size()!=2) throw invalid;
            var pair=new SubclassMembership.Pair(pathResource(row,"entity",false),pathResource(row,"class",false));
            if(!seen.add(pair)) throw invalid;
            pairs.add(pair);
        }
        return new SubclassMembership(version,data,schema,pairs);
    }

    static ServiceException membershipError(int status,byte[] body) {
        try {
            JsonNode error=JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
            if(error==null || !error.isObject() || !error.path("code").isTextual() || !error.path("message").isTextual())
                throw new IOException("invalid membership problem");
            String code=error.path("code").textValue();
            boolean known=switch(status) {
                case 400 -> Set.of("membership_parameters","invalid_subclass_schema","query_id").contains(code);
                case 401 -> "unauthenticated".equals(code);
                case 403 -> "forbidden".equals(code);
                case 404 -> Set.of("not_found","graph_not_found").contains(code);
                case 409 -> Set.of("stale_dataset","duplicate_query","query_cancelled").contains(code);
                case 413 -> "result_too_large".equals(code);
                case 422 -> "memory_budget".equals(code);
                case 500 -> "engine_error".equals(code);
                case 503 -> Set.of("busy","audit_unavailable").contains(code);
                case 504 -> "timeout".equals(code);
                default -> false;
            };
            if(known) return new ServiceException(status,code,"Subclass membership failed: "+code);
        } catch(IOException ignored) {
            return new ServiceException(status,"response_format","Invalid subclass membership problem");
        }
        return new ServiceException(status,"http_error","HTTP "+status);
    }

    static ServiceException graphInfoError(int status, byte[] body) {
        try {
            JsonNode error = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
            if (error == null || !error.isObject() || !error.path("code").isTextual() ||
                    !error.path("message").isTextual()) throw new IOException("invalid graph info problem");
            String code = error.path("code").textValue();
            boolean known = switch (status) {
                case 400 -> Set.of("graph_info_parameters", "query_id").contains(code);
                case 401 -> "unauthenticated".equals(code);
                case 403 -> "forbidden".equals(code);
                case 404 -> Set.of("not_found", "graph_not_found").contains(code);
                case 409 -> Set.of("stale_dataset", "duplicate_query", "query_cancelled").contains(code);
                case 413 -> "result_too_large".equals(code);
                case 422 -> "memory_budget".equals(code);
                case 500 -> "engine_error".equals(code);
                case 503 -> Set.of("busy", "audit_unavailable").contains(code);
                case 504 -> "timeout".equals(code);
                default -> false;
            };
            if (known) return new ServiceException(status, code, "Graph info failed: " + code);
        } catch (IOException ignored) {
            return new ServiceException(status, "response_format", "Invalid graph info problem");
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    static ServiceException verificationError(int status, byte[] body) {
        try {
            JsonNode error = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
            if (error == null || !error.isObject() || !error.path("code").isTextual() ||
                    !error.path("message").isTextual()) throw new IOException("invalid verification problem");
            String code = error.path("code").textValue();
            boolean known = switch (status) {
                case 400 -> Set.of("verification_parameters", "query_id").contains(code);
                case 401 -> "unauthenticated".equals(code);
                case 403 -> "forbidden".equals(code);
                case 404 -> Set.of("not_found", "graph_not_found").contains(code);
                case 409 -> Set.of("stale_dataset", "duplicate_query", "query_cancelled").contains(code);
                case 413 -> "result_too_large".equals(code);
                case 422 -> "memory_budget".equals(code);
                case 500 -> Set.of("verification_failed", "engine_error").contains(code);
                case 503 -> Set.of("busy", "audit_unavailable").contains(code);
                case 504 -> "timeout".equals(code);
                default -> false;
            };
            if (known) return new ServiceException(status, code, "Verification failed: " + code);
        } catch (IOException ignored) {
            return new ServiceException(status, "response_format", "Invalid verification problem");
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    static DatasetReadiness datasetReadiness(int status, byte[] body) throws ServiceException {
        var invalid = new ServiceException(status, "response_format", "Invalid dataset readiness response");
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) { throw invalid; }
        if (root == null || !root.isObject() || !"metadata".equals(root.path("check").textValue())) throw invalid;
        if (status == 503) {
            String reason = root.path("reason").textValue();
            if (root.size() != 3 || !"not_ready".equals(root.path("status").textValue()) || reason == null ||
                    !Set.of("stale_dataset", "metadata_unavailable", "probe_busy", "probe_timeout", "probe_failed").contains(reason)) throw invalid;
            return new DatasetReadiness(false, reason, null, null, null, null);
        }
        boolean pinned = root.has("version");
        String version = root.path("version").textValue();
        JsonNode graphs = root.path("graphs"), named = root.path("named_graphs"), segments = root.path("wal_segments");
        if (status != 200 || root.size() != (pinned ? 6 : 5) || !"ready".equals(root.path("status").textValue()) ||
                pinned && !GraphCatalogCursor.validVersion(version) || !u64(graphs) || !u64(named) || !u64(segments) ||
                !graphs.bigIntegerValue().equals(named.bigIntegerValue().add(BigInteger.ONE))) throw invalid;
        return new DatasetReadiness(true, null, graphs.bigIntegerValue(), named.bigIntegerValue(), segments.bigIntegerValue(), version);
    }

    static GraphReadiness graphReadiness(int status, byte[] body, String graph, String expectedVersion)
            throws ServiceException {
        var invalid = new ServiceException(status, "response_format", "Invalid graph readiness response");
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid;
        }
        if (root == null || !root.isObject() || !"metadata".equals(root.path("check").textValue())
                || !"single_graph".equals(root.path("scope").textValue())) throw invalid;
        JsonNode actual = root.path("graph");
        if (graph == null ? !actual.isNull() : !graph.equals(actual.textValue())) throw invalid;
        if (status == 200) {
            String version = root.path("version").textValue();
            JsonNode segments = root.path("wal_segments");
            if (root.size() != 6 || !"ready".equals(root.path("status").textValue())
                    || !GraphCatalogCursor.validVersion(version) || expectedVersion != null && !expectedVersion.equals(version)
                    || !u64(segments)) throw invalid;
            return new GraphReadiness(graph, true, null, version, segments.bigIntegerValue());
        }
        String reason = root.path("reason").textValue();
        if (status != 503 || root.size() != 5 || !"not_ready".equals(root.path("status").textValue())
                || reason == null || !Set.of("metadata_unavailable", "probe_timeout", "probe_busy", "probe_failed").contains(reason))
            throw invalid;
        return new GraphReadiness(graph, false, reason, null, null);
    }

    static GraphWalPage graphWalInventory(byte[] body, int limit, GraphCatalogCursor cursor)
            throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid WAL inventory JSON");
        }
        if (root == null || !root.isObject() || root.size() != 5) {
            throw invalid("Invalid WAL inventory object");
        }
        GraphCatalogPage catalog = graphCatalog(root, limit, cursor);
        JsonNode segments = root.path("wal_segments"), sizes = root.path("wal_logical_bytes");
        if (!segments.isArray() || !sizes.isArray() || segments.size() != catalog.graphs().size()
                || sizes.size() != catalog.graphs().size()
                || new HashSet<>(catalog.graphs()).size() != catalog.graphs().size()) {
            throw invalid("Invalid WAL inventory arrays");
        }
        List<GraphWalEntry> entries = new ArrayList<>(catalog.graphs().size());
        for (int i = 0; i < catalog.graphs().size(); ++i) {
            JsonNode count = segments.get(i), size = sizes.get(i);
            if (!u64(count) || !u64(size)
                    || count.bigIntegerValue().signum() == 0 && size.bigIntegerValue().signum() != 0) {
                throw invalid("Invalid WAL inventory counters");
            }
            entries.add(new GraphWalEntry(catalog.graphs().get(i), count.bigIntegerValue(), size.bigIntegerValue()));
        }
        return new GraphWalPage(catalog.version(), entries, catalog.nextCursor());
    }

    static CheckpointPlan checkpointPlan(byte[] body, CheckpointPlan.Mode mode, int floor, String graph,
                                         String requestedVersion) throws ServiceException {
        JsonNode root;
        try {
            root = JSON.reader().with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(body);
        } catch (IOException cause) {
            throw invalid("Invalid checkpoint plan JSON");
        }
        if (root == null || !root.isObject()) throw invalid("Expected a checkpoint plan object");
        String scope = mode == CheckpointPlan.Mode.WAL ? "wal_compaction_plan" : "checkpoint_plan";
        String version = root.path("version").textValue();
        JsonNode minimum = root.path("min_wal_segments"), skipped = root.path("skipped_graphs");
        JsonNode entries = root.path("eligible_graphs");
        if (!scope.equals(root.path("scope").textValue()) || !GraphCatalogCursor.validVersion(version)
                || requestedVersion != null && !requestedVersion.equals(version)
                || !minimum.isIntegralNumber() || !minimum.canConvertToInt() || minimum.intValue() != floor
                || !u64(skipped) || !skipped.canConvertToLong() || !entries.isArray())
            throw invalid("Invalid checkpoint plan metadata");

        List<CheckpointPlan.Candidate> graphs = new ArrayList<>();
        Set<String> names = new HashSet<>();
        String expectedGraph = "DEFAULT".equals(graph) ? null : graph;
        for (JsonNode entry : entries) {
            var nameNode = entry.path("graph");
            String name = nameNode.textValue();
            var segments = entry.path("wal_segments");
            if (!nameNode.isNull() && (!nameNode.isTextual() || !CheckpointPlan.validGraph(name))
                    || !names.add(name) || !u64(segments) || !segments.canConvertToLong() || segments.longValue() < floor
                    || graph != null && !Objects.equals(expectedGraph, name))
                throw invalid("Invalid checkpoint plan graph");
            graphs.add(new CheckpointPlan.Candidate(name, segments.longValue()));
        }
        if (graph != null && (graphs.size() > 1 || skipped.longValue() != 1 - graphs.size()))
            throw invalid("Invalid scoped checkpoint graph count");
        Integer limit = null;
        Boolean exceeded = null;
        if (mode == CheckpointPlan.Mode.WAL) {
            var max = root.path("eligible_graph_limit");
            var over = root.path("graph_limit_exceeded");
            if (!max.isIntegralNumber() || !max.canConvertToInt() || max.intValue() < 1
                    || !over.isBoolean() || over.booleanValue() != (graphs.size() > max.intValue()))
                throw invalid("Invalid WAL-only graph limit");
            limit = max.intValue();
            exceeded = over.booleanValue();
        } else if (root.has("eligible_graph_limit") || root.has("graph_limit_exceeded")) {
            throw invalid("Unexpected WAL-only graph limit");
        }
        return new CheckpointPlan(version, mode, floor, graphs, skipped.longValue(), limit, exceeded);
    }

    static NeighborhoodResult neighborhood(byte[] body, String requestedRoot, NeighborhoodOptions options)
            throws ServiceException {
        var result = json(body, "neighborhood");
        if (result == null || !result.isObject()) throw invalid("Expected a neighborhood object");
        String root = result.path("root").textValue(), version = result.path("version").textValue();
        var count = result.path("examined_edges");
        var limited = result.path("truncated");
        var edges = result.path("edges");
        if (!requestedRoot.equals(root) || !GraphCatalogCursor.validVersion(version)
                || (options.version() != null && !options.version().equals(version))
                || !count.isIntegralNumber() || !count.canConvertToInt()
                || count.intValue() < 0 || count.intValue() > options.maxEdges()
                || !limited.isBoolean() || (limited.booleanValue() && count.intValue() != options.maxEdges())
                || !edges.isArray() || edges.size() > count.intValue()) {
            throw invalid("Invalid neighborhood scope or bounds");
        }
        Map<String, Integer> hops = new HashMap<>();
        hops.put(root, 0);
        int previousHop = 0;
        List<NeighborhoodResult.Edge> discovered = new ArrayList<>(edges.size());
        var utf8 = StandardCharsets.UTF_8.newEncoder();
        for (var edge : edges) {
            var graphNode = edge.path("graph");
            String graph = graphNode.textValue();
            if ((!graphNode.isNull() && (graph == null || !graph.startsWith("<") || !graph.endsWith(">")
                    || !utf8.canEncode(graph))) || (!options.allGraphs() && !Objects.equals(graph, options.graph()))) {
                throw invalid("Invalid neighborhood graph");
            }
            String subject = neighborhoodTerm(edge, "subject"), predicate = neighborhoodTerm(edge, "predicate");
            String object = neighborhoodTerm(edge, "object"), neighbor = neighborhoodTerm(edge, "neighbor");
            var sense = switch (edge.path("direction").asText("")) {
                case "out" -> NeighborhoodOptions.Direction.OUT;
                case "in" -> NeighborhoodOptions.Direction.IN;
                default -> throw invalid("Invalid neighborhood direction");
            };
            var hop = edge.path("hop");
            if ((options.direction() != NeighborhoodOptions.Direction.BOTH && options.direction() != sense)
                    || (!options.predicates().isEmpty() && !options.predicates().contains(predicate))
                    || !hop.isIntegralNumber() || !hop.canConvertToInt() || hop.intValue() < Math.max(1, previousHop)
                    || hop.intValue() > options.maxHops()) {
                throw invalid("Invalid neighborhood witness");
            }
            String parent = sense == NeighborhoodOptions.Direction.OUT ? subject : object;
            String child = sense == NeighborhoodOptions.Direction.OUT ? object : subject;
            if (!neighbor.equals(child) || !(parent.startsWith("<") || parent.startsWith("_:"))
                    || !Integer.valueOf(hop.intValue() - 1).equals(hops.get(parent))
                    || hops.putIfAbsent(neighbor, hop.intValue()) != null) {
                throw invalid("Discontinuous neighborhood witness");
            }
            previousHop = hop.intValue();
            discovered.add(new NeighborhoodResult.Edge(graph, subject, predicate, object, neighbor, sense, previousHop));
        }
        return new NeighborhoodResult(root, version, count.intValue(), limited.booleanValue(), discovered);
    }

    private static String neighborhoodTerm(JsonNode node, String field) throws ServiceException {
        String term = node.path(field).textValue();
        if (term == null || term.isEmpty() || term.indexOf(0) >= 0 || !StandardCharsets.UTF_8.newEncoder().canEncode(term)) {
            throw invalid("Invalid neighborhood RDF term");
        }
        return term;
    }

    static ServiceException shortestPathError(int status, byte[] body) {
        try {
            var error = ERROR_JSON.readTree(body);
            if (error == null || !error.isObject() || !error.path("code").isTextual() ||
                    !error.path("message").isTextual() || error.has("write_outcome")) {
                return new ServiceException(status, "response_format", "Invalid shortest path problem response");
            }
            String code = error.path("code").textValue();
            boolean known = switch (status) {
                case 400 -> Set.of("exploration_parameters", "query_id").contains(code);
                case 401 -> "unauthenticated".equals(code);
                case 403 -> Set.of("forbidden", "host", "origin").contains(code);
                case 404 -> Set.of("not_found", "graph_not_found").contains(code);
                case 409 -> "stale_dataset".equals(code);
                case 413 -> "result_too_large".equals(code);
                case 422 -> "memory_budget".equals(code);
                case 500 -> "engine_error".equals(code);
                case 503 -> Set.of("busy", "audit_unavailable").contains(code);
                case 504 -> "timeout".equals(code);
                default -> false;
            };
            if (known) return new ServiceException(status, code, "Shortest path failed: " + code);
            return new ServiceException(status, "http_error", "HTTP " + status);
        } catch (IOException invalid) {
            return new ServiceException(status, "response_format", "Invalid shortest path problem response");
        }
    }

    static ShortestPathResult shortestPath(byte[] body, String start, String end, NeighborhoodOptions options)
            throws ServiceException {
        JsonNode result;
        try { result = ERROR_JSON.readTree(body); }
        catch (IOException malformed) { throw invalid("Invalid shortest path JSON"); }
        if (result == null || !result.isObject()) throw invalid("Expected a shortest path object");
        String version = result.path("version").textValue();
        var count = result.path("examined_edges");
        var rows = result.path("edges");
        var status = switch (result.path("status").asText("")) {
            case "found" -> ShortestPathResult.Status.FOUND;
            case "unreachable" -> ShortestPathResult.Status.UNREACHABLE;
            case "hop_limit" -> ShortestPathResult.Status.HOP_LIMIT;
            case "edge_limit" -> ShortestPathResult.Status.EDGE_LIMIT;
            default -> throw invalid("Unknown shortest path status");
        };
        if (!GraphCatalogCursor.validVersion(version)
                || (options.version() != null && !options.version().equals(version))
                || !count.isIntegralNumber() || !count.canConvertToInt() || count.intValue() < 0
                || count.intValue() > options.maxEdges() || !rows.isArray()
                || rows.size() > Math.min(count.intValue(), options.maxHops())) {
            throw invalid("Invalid shortest path version or bounds");
        }
        boolean same = start.equals(end);
        int examined = count.intValue();
        if (status != ShortestPathResult.Status.FOUND) {
            if (!rows.isEmpty() || (same && status != ShortestPathResult.Status.UNREACHABLE)
                    || (status == ShortestPathResult.Status.EDGE_LIMIT && examined != options.maxEdges())
                    || (status == ShortestPathResult.Status.HOP_LIMIT && examined < options.maxHops())) {
                throw invalid("Unexpected bounded or unreachable path");
            }
            return new ShortestPathResult(start, end, status, version, examined, List.of());
        }
        if (same != rows.isEmpty()) throw invalid("Unexpected zero-edge path");
        String current = start;
        Set<String> visited = new HashSet<>();
        visited.add(start);
        List<ShortestPathResult.Edge> edges = new ArrayList<>(rows.size());
        for (var row : rows) {
            String graph = row.path("graph").isNull() ? null : pathResource(row, "graph", false);
            String subject = pathResource(row, "subject", true), predicate = pathResource(row, "predicate", false);
            String object = pathResource(row, "object", true), neighbor = pathResource(row, "neighbor", true);
            var direction = switch (row.path("direction").asText("")) {
                case "out" -> NeighborhoodOptions.Direction.OUT;
                case "in" -> NeighborhoodOptions.Direction.IN;
                default -> throw invalid("Invalid shortest path direction");
            };
            if ((!options.allGraphs() && !Objects.equals(graph, options.graph()))
                    || (!options.predicates().isEmpty() && !options.predicates().contains(predicate))
                    || (options.direction() != NeighborhoodOptions.Direction.BOTH && options.direction() != direction)) {
                throw invalid("Unexpected shortest path scope");
            }
            boolean outgoing = direction == NeighborhoodOptions.Direction.OUT;
            if (!current.equals(outgoing ? subject : object) || !neighbor.equals(outgoing ? object : subject)
                    || !visited.add(neighbor)) {
                throw invalid("Discontinuous or cyclic shortest path");
            }
            edges.add(new ShortestPathResult.Edge(graph, subject, predicate, object, neighbor, direction));
            current = neighbor;
        }
        if (!end.equals(current)) throw invalid("Shortest path does not reach the requested endpoint");
        return new ShortestPathResult(start, end, status, version, examined, edges);
    }

    private static String pathResource(JsonNode row, String field, boolean allowBlank) throws ServiceException {
        String term = row.path(field).textValue();
        if (term == null || !StandardCharsets.UTF_8.newEncoder().canEncode(term)) {
            throw invalid("Invalid shortest path RDF resource");
        }
        boolean blank = allowBlank && term.startsWith("_:") && term.length() > 2;
        boolean iri = term.length() > 2 && term.startsWith("<") && term.endsWith(">")
                && IRI_SCHEME.matcher(term.substring(1, term.length() - 1)).lookingAt();
        if (!blank && !iri) throw invalid("Expected a shortest path RDF resource");
        String raw = blank ? term.substring(2) : term.substring(1, term.length() - 1);
        String forbidden = blank ? "<>" : "<>\"{}|^\u0060\\";
        if (raw.codePoints().anyMatch(ch -> Character.isWhitespace(ch) || Character.isSpaceChar(ch)
                || ch <= 0x20 || (ch >= 0x7f && ch <= 0x85) || forbidden.indexOf(ch) >= 0)) {
            throw invalid("Invalid shortest path RDF resource");
        }
        return term;
    }

    static boolean ask(byte[] body) throws ServiceException {
        JsonNode value = json(body, "SPARQL Results").path("boolean");
        if (!value.isBoolean()) throw invalid("Expected an ASK boolean");
        return value.booleanValue();
    }

    static SelectResult select(byte[] body) throws ServiceException {
        JsonNode root = json(body, "SPARQL Results");
        JsonNode variables = root.path("head").path("vars");
        JsonNode bindings = root.path("results").path("bindings");
        if (!variables.isArray() || !bindings.isArray()) throw invalid("Expected a SELECT result");
        List<String> columns = new ArrayList<>();
        Set<String> projected = new HashSet<>();
        for (JsonNode variable : variables) {
            if (!variable.isTextual() || !projected.add(variable.textValue())) throw invalid("Invalid SELECT header");
            columns.add(variable.textValue());
        }
        List<Map<String, SelectResult.Term>> rows = new ArrayList<>();
        for (JsonNode binding : bindings) {
            if (!binding.isObject()) throw invalid("Expected a SELECT binding");
            Map<String, SelectResult.Term> row = new HashMap<>();
            for (var entry : binding.properties()) {
                if (!projected.contains(entry.getKey())) throw invalid("Binding outside SELECT header");
                row.put(entry.getKey(), term(entry.getValue()));
            }
            rows.add(row);
        }
        return new SelectResult(columns, rows);
    }

    private static SelectResult.Term term(JsonNode node) throws ServiceException {
        String value = node.path("value").textValue();
        if (value == null) throw invalid("Expected an RDF lexical value");
        var kind = switch (node.path("type").asText("")) {
            case "uri" -> SelectResult.Kind.IRI;
            case "bnode" -> SelectResult.Kind.BLANK_NODE;
            case "literal" -> SelectResult.Kind.LITERAL;
            default -> throw invalid("Unknown RDF term type");
        };
        String language = optionalText(node, "xml:lang");
        String datatype = optionalText(node, "datatype");
        if ((language != null && datatype != null) ||
                (kind != SelectResult.Kind.LITERAL && (language != null || datatype != null))) {
            throw invalid("Invalid RDF term metadata");
        }
        return new SelectResult.Term(kind, value, language, datatype);
    }

    private static String optionalText(JsonNode node, String name) throws ServiceException {
        if (!node.has(name)) return null;
        if (!node.get(name).isTextual()) throw invalid("Expected text for " + name);
        return node.get(name).textValue();
    }
}
