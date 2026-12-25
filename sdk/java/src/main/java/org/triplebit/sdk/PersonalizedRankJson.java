package org.triplebit.sdk;

import com.fasterxml.jackson.databind.JsonNode;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

final class PersonalizedRankJson {
    private static final Set<String> FIELDS = Set.of("status", "seed", "graph", "predicates", "max_hops",
            "max_nodes", "max_edges", "top_k", "requested_iterations", "damping", "examined_edges",
            "transition_edges", "discovered_nodes", "expanded_nodes", "iterations", "total_mass", "ranks", "version");
    private static final Set<String> STATUSES = Set.of("complete", "unknown_seed", "node_limit", "edge_limit",
            "term_limit", "label_limit", "workspace_limit");
    private static final Set<String> ROW_FIELDS = Set.of("iri", "hop", "score");
    private static final Pattern ESCAPE = Pattern.compile("\\\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})");
    private static final double TOLERANCE = 1e-9;

    private PersonalizedRankJson() {}

    private static ServiceException invalid() {
        return new ServiceException(200, "response_format", "Invalid personalized rank response");
    }

    private static boolean exact(JsonNode node, Set<String> fields) {
        return node != null && node.isObject() && node.size() == fields.size() && fields.stream().allMatch(node::has);
    }

    private static int counter(JsonNode value, int maximum) throws ServiceException {
        if (!value.isIntegralNumber() || !value.canConvertToInt() || value.intValue() < 0 || value.intValue() > maximum)
            throw invalid();
        return value.intValue();
    }

    private static double number(JsonNode value) throws ServiceException {
        if (!value.isNumber() || !Double.isFinite(value.doubleValue())) throw invalid();
        return value.doubleValue();
    }

    private static boolean lexicalIri(String term) {
        if (term == null || term.length() < 3 || term.length() > 4096 || !term.startsWith("<") ||
                !term.endsWith(">") || !StandardCharsets.UTF_8.newEncoder().canEncode(term) ||
                term.getBytes(StandardCharsets.UTF_8).length > 4096) return false;
        String raw = term.substring(1, term.length() - 1);
        for (int i = 0; i < raw.length();) {
            int cp = raw.codePointAt(i);
            if (cp == '\\') {
                var match = ESCAPE.matcher(raw).region(i, raw.length());
                if (!match.lookingAt()) return false;
                long escaped = Long.parseLong(match.group().substring(2), 16);
                if (escaped > 0x10ffff || escaped >= 0xd800 && escaped <= 0xdfff) return false;
                i = match.end();
            } else {
                if (PersonalizedRankOptions.forbidden(cp)) return false;
                i += Character.charCount(cp);
            }
        }
        return true;
    }

    static PersonalizedRankResult decode(JsonNode data, String seed, PersonalizedRankOptions request)
            throws ServiceException {
        if (!exact(data, FIELDS)) throw invalid();
        String status = data.path("status").textValue(), version = data.path("version").textValue();
        if (status == null || !STATUSES.contains(status) || !GraphCatalogCursor.validVersion(version) ||
                request.version() != null && !request.version().equals(version) ||
                !seed.equals(data.path("seed").textValue()) ||
                (request.graph() == null ? !data.path("graph").isNull() : !request.graph().equals(data.path("graph").textValue())))
            throw invalid();
        var predicates = data.path("predicates");
        if (!predicates.isArray() || predicates.size() != request.predicates().size()) throw invalid();
        for (int i = 0; i < predicates.size(); i++)
            if (!request.predicates().get(i).equals(predicates.get(i).textValue())) throw invalid();
        if (counter(data.path("max_hops"), 8) != request.maxHops() ||
                counter(data.path("max_nodes"), 1024) != request.maxNodes() ||
                counter(data.path("max_edges"), 1000) != request.maxEdges() ||
                counter(data.path("top_k"), 32) != request.topK() ||
                counter(data.path("requested_iterations"),32) != request.iterations() ||
                number(data.path("damping")) != 0.85) throw invalid();

        int examined = counter(data.path("examined_edges"),request.maxEdges());
        int transitions = counter(data.path("transition_edges"),examined);
        int discovered = counter(data.path("discovered_nodes"),request.maxNodes());
        int expanded = counter(data.path("expanded_nodes"),discovered);
        int iterations = counter(data.path("iterations"),request.iterations());
        double mass = number(data.path("total_mass"));
        var rows = data.path("ranks");
        if (!rows.isArray()) throw invalid();
        var result = new ArrayList<PersonalizedRankNode>();
        if (!status.equals("complete")) {
            if (!rows.isEmpty() || iterations != 0 || mass != 0 ||
                    status.equals("unknown_seed") && (examined != 0 || transitions != 0 || discovered != 0 || expanded != 0) ||
                    status.equals("edge_limit") && examined != request.maxEdges() ||
                    status.equals("node_limit") && discovered != request.maxNodes()) throw invalid();
        } else {
            if (iterations != request.iterations() || expanded < 1 || transitions < discovered - 1 ||
                    Math.abs(mass - 1) > TOLERANCE || rows.size() != Math.min(request.topK(), discovered))
                throw invalid();
            var seen = new HashSet<String>();
            PersonalizedRankNode previous = null;
            double returnedMass = 0;
            int interior = 0;
            for (JsonNode row : rows) {
                if (!exact(row, ROW_FIELDS)) throw invalid();
                String iri = row.path("iri").textValue();
                int hop = counter(row.path("hop"),request.maxHops());
                double score = number(row.path("score"));
                if (!lexicalIri(iri) || !seen.add(iri) || (hop == 0) != iri.equals(seed) ||
                        score < 0 || score > 1 + TOLERANCE ||
                        previous != null && (score > previous.score() || score == previous.score() &&
                                PersonalizedRankOptions.compareUtf8(iri.substring(1, iri.length()-1),
                                        previous.iri().substring(1, previous.iri().length()-1)) < 0))
                    throw invalid();
                var rank = new PersonalizedRankNode(iri, hop, score);
                result.add(rank);previous=rank;
                returnedMass += score;
                if (hop < request.maxHops()) interior++;
            }
            if (returnedMass > mass + TOLERANCE || result.size() == discovered &&
                    (!seen.contains(seed) || Math.abs(returnedMass - mass) > TOLERANCE || interior != expanded))
                throw invalid();
        }
        return new PersonalizedRankResult(status, seed, request.graph(), request.predicates(), version,
                request.maxHops(), request.maxNodes(), request.maxEdges(), request.topK(), request.iterations(),
                0.85, examined, transitions, discovered, expanded, iterations, mass, result);
    }
}
