#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"
#include "retrieval/index_file.hpp"

#include <algorithm>
#include <deque>
#include <limits>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>

namespace triplebit {
namespace {

Query outgoing(const std::string& subject, const std::string& predicate) {
    Query q;
    const Query::Term property = predicate.empty() ? Query::Term{true, "predicate"} : Query::Term{false, predicate};
    q.patterns.push_back({{false, subject}, property, {true, "object"}});
    q.projection = {"object"};
    if (predicate.empty()) q.projection.push_back("predicate");
    return q;
}

void expand(const Store& view, HybridHit& hit, const HybridOptions& opts) {
    if (!opts.depth || !opts.edges) return;
    std::deque<std::pair<std::string, std::size_t>> queue{{hit.resource, 0}};
    std::unordered_set<std::string> seen{hit.resource};
    while (!queue.empty() && hit.graph.size() < opts.edges) {
        auto [subject, depth] = std::move(queue.front());
        queue.pop_front();
        auto query = outgoing(subject, opts.expand_predicate);
        query.limit = opts.edges - hit.graph.size();
        view.select(query, [&](const auto& row) {
            const std::string object(row[0]);
            hit.graph.push_back({subject, opts.expand_predicate.empty() ? std::string(row[1]) : opts.expand_predicate,
                                 object, depth + 1});
            const auto kind = detail::rdf_value(object).kind;
            if (depth + 1 < opts.depth && (kind == detail::RdfKind::Iri || kind == detail::RdfKind::Blank) &&
                seen.insert(object).second)
                queue.emplace_back(object, depth + 1);
        });
    }
}

constexpr std::string_view evidence_namespace = "urn:triplebit:evidence:";
constexpr std::size_t max_representation_bytes = 1U << 20;
constexpr std::size_t max_quote_scalars = 4096;

struct Field {
    std::string term;
    bool found = false, invalid = false;
};

Field evidence_field(const Store& view, const std::string& node, std::string_view field, std::size_t limit = 4096) {
    auto query = outgoing(node, "<" + std::string(evidence_namespace) + std::string(field) + ">");
    query.limit = 2;
    Field result;
    view.select(query, [&](const auto& row) {
        if (result.found || row[0].size() > limit) result.invalid = true;
        else result.term = row[0];
        result.found = true;
    });
    return result;
}

std::optional<std::size_t> evidence_offset(const Field& f) {
    const auto value = detail::rdf_value(f.term);
    if (!f.found || f.invalid || value.kind != detail::RdfKind::Integer || value.number < 0 ||
        value.number > max_representation_bytes) return {};
    return static_cast<std::size_t>(value.number);
}

std::optional<std::string> evidence_quote(std::string_view contents, std::size_t start, std::size_t end) {
    const auto length = contents.size();
    std::size_t index = 0, begin_byte = 0, end_byte = 0;
    unsigned scalar;
    auto pending = contents;
    while (!pending.empty()) {
        if (index == start) begin_byte = length - pending.size();
        if (index == end) end_byte = length - pending.size();
        if (!detail::next_scalar(pending, scalar)) return {};
        ++index;
    }
    if (index < end) return {};
    if (index == end) end_byte = length;
    return std::string(contents.substr(begin_byte, end_byte - begin_byte));
}

EvidenceSource resolve_source(const Store& view, const std::string& resource) {
    EvidenceSource result;
    const auto representation = evidence_field(view, resource, "representation");
    const auto start = evidence_field(view, resource, "start");
    const auto end = evidence_field(view, resource, "end");
    const auto fail = [&](std::string_view state, std::string_view reason) {
        result.state = state;
        result.reason = reason;
        return result;
    };
    if (!representation.found)
        return fail(start.found || end.found ? "invalid" : "missing", "no_representation");
    if (representation.invalid || detail::rdf_value(representation.term).kind != detail::RdfKind::Iri)
        return fail("invalid", "invalid_representation");
    result.representation = representation.term;

    const auto document = evidence_field(view, representation.term, "document");
    const auto revision = evidence_field(view, representation.term, "revision");
    const auto rev_value = detail::rdf_value(revision.term);
    if (document.invalid || (document.found && detail::rdf_value(document.term).kind != detail::RdfKind::Iri) ||
        revision.invalid || (revision.found && rev_value.kind != detail::RdfKind::String))
        return fail("invalid", "invalid_document_revision");
    if (document.found) result.document = document.term;
    if (revision.found) {
        auto decoded = detail::unescape(rev_value.lexical, std::pmr::get_default_resource());
        if (decoded.empty()) return fail("invalid", "invalid_document_revision");
        result.revision = std::string(decoded);
    }
    if (!result.document || !result.revision) return fail("partial", "no_document_revision");
    if (!start.found && !end.found) return fail("partial", "no_span");
    const auto first = evidence_offset(start), last = evidence_offset(end);
    if (!first || !last || *first >= *last || *last - *first > max_quote_scalars)
        return fail("invalid", "invalid_span");
    const auto content = evidence_field(view, representation.term, "content", max_representation_bytes);
    if (!content.found) return fail("partial", "no_content");
    const auto value = detail::rdf_value(content.term);
    if (content.invalid || (value.kind != detail::RdfKind::String && value.kind != detail::RdfKind::Language))
        return fail("invalid", "invalid_content");
    const auto decoded = detail::unescape(value.lexical, std::pmr::get_default_resource());
    auto quote = evidence_quote(decoded, *first, *last);
    if (!quote) return fail("invalid", "invalid_span");
    result.start = first;
    result.end = last;
    result.quote = std::move(quote);
    result.state = "complete";
    return result;
}

std::vector<EvidencePath> witness_paths(const HybridHit& hit) {
    std::vector<EvidencePath> paths;
    paths.reserve(hit.graph.size());
    // The bounded BFS already emitted these statements from the pinned
    // graph. Do not reopen the graph or synthesize extra edges.
    std::unordered_map<std::string_view, std::size_t> found;
    constexpr auto root = std::numeric_limits<std::size_t>::max();
    found.emplace(hit.resource, root);
    for (std::size_t i = 0; i < hit.graph.size(); ++i) {
        const auto& edge = hit.graph[i];
        const auto kind = detail::rdf_value(edge.object).kind;
        if (kind != detail::RdfKind::Iri && kind != detail::RdfKind::Blank) continue;
        const auto parent = found.find(edge.subject);
        if (parent == found.end() || found.contains(edge.object)) continue;
        auto prefix = parent->second == root ? std::vector<std::size_t>{} : paths[parent->second].edge_indices;
        prefix.push_back(i);
        found.emplace(edge.object, paths.size());
        paths.push_back({edge.object, std::move(prefix)});
    }
    return paths;
}

}  // namespace

HybridIndex::HybridIndex(const Store& view, std::string embedding, std::string_view literal)
    : view_(view), embedding_(std::move(embedding)), vectors_(view_, embedding_), text_(view_, literal) {}

std::vector<HybridHit> HybridIndex::search(std::string_view query, std::span<const float> vector,
                                           const HybridOptions& opts) const {
    if (opts.limit > opts.candidates) throw std::invalid_argument("candidate window is smaller than result limit");
    if (!opts.expand_predicate.empty() && detail::rdf_value(opts.expand_predicate).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected an expansion predicate IRI");
    std::unordered_set<std::string> allowed;
    if (opts.filter) {
        const auto& cols = opts.filter->projection;
        const auto it = std::find(cols.begin(), cols.end(), "resource");
        if (opts.filter->form != Query::Form::Select || it == cols.end())
            throw std::invalid_argument("SPARQL filter must select ?resource");
        const auto column = static_cast<std::size_t>(it - cols.begin());
        if (opts.limit && (!query.empty() || !vector.empty())) {
            view_.select(*opts.filter, [&](const auto& row) {
                allowed.emplace(row[column]);
            });
        }
    }
    if (!opts.limit) return {};
    const auto* eligible = opts.filter ? &allowed : nullptr;
    std::unordered_map<std::string, HybridHit> candidates;
    const auto add = [&](const std::string& name, std::size_t rank) -> HybridHit& {
        auto& hit = candidates[name];
        hit.resource = name;
        hit.score += 1.0 / (60.0 + rank);
        return hit;
    };
    if (!query.empty()) {
        auto lexical = text_.rank(query, opts.candidates, opts.language, true, eligible);
        for (std::size_t i = 0; i < lexical.hits.size(); ++i) {
            auto& hit = add(lexical.hits[i].resource, i + 1);
            hit.text_rank = i + 1;
            hit.text = std::move(lexical.hits[i]);
        }
    }
    if (!vector.empty()) {
        const auto dense = vectors_.search_candidates(vector, opts.candidates, opts.vector_budget, eligible);
        for (std::size_t i = 0; i < dense.hits.size(); ++i) {
            auto& hit = add(dense.hits[i].resource, i + 1);
            hit.vector_rank = i + 1;
            hit.cosine = dense.hits[i].score;
        }
    }
    std::vector<HybridHit> ranked;
    ranked.reserve(candidates.size());
    for (auto& [key, hit] : candidates) ranked.push_back(std::move(hit));
    const auto count = std::min(opts.limit, ranked.size());
    std::partial_sort(ranked.begin(), ranked.begin() + count, ranked.end(), [](const auto& a, const auto& b) {
        return a.score == b.score ? a.resource < b.resource : a.score > b.score;
    });
    ranked.resize(count);
    for (auto& hit : ranked) {
        if (hit.vector_rank)
            view_.select(outgoing(hit.resource, embedding_), [&](const auto& row) {
                hit.embedding = GraphEvidence{hit.resource, embedding_, std::string(row[0]), 0};
            });
        expand(view_, hit, opts);
    }
    return ranked;
}

ManagedHybridIndex ManagedHybridIndex::open(const std::filesystem::path& directory,
                                                 const std::filesystem::path& lexical,
                                                 const std::filesystem::path& dense) {
    auto [dataset, version] = DatasetStore::open_versioned_disk(directory, index_file::graph_workspace);
    const auto text = ManagedTextIndex::open_at(lexical, version);
    const auto vectors = ManagedVectorIndex::open_at(dense, version);
    if (text.graph() != vectors.graph()) throw std::invalid_argument("text and vector sidecars must index the same graph");
    std::optional<HybridIndex> index;
    dataset.visit_graphs([&](std::string_view graph, const Store& store) {
        if (graph == text.graph()) index.emplace(HybridIndex(store, vectors.predicate(), vectors.index(), text.index()));
    });
    if (!index) throw std::invalid_argument("persisted hybrid graph does not exist");
    return ManagedHybridIndex(std::move(*index), std::move(version), text.graph());
}

EvidenceResult ManagedHybridIndex::retrieve(std::string_view graph, std::string_view text,
                                            std::span<const float> vector, const HybridOptions& options) const {
    if (graph != graph_) throw std::invalid_argument("requested evidence graph does not match both indexes");
    if (text.size() > 8192 || vector.size() > 4096 || options.limit > 32 || options.candidates > 128 ||
        options.edges > 16 || options.depth > 2 || options.vector_budget > 100000)
        throw std::invalid_argument("evidence request exceeds retrieval limits");
    EvidenceResult result{version_, graph_, {}};
    if (text.empty() && vector.empty()) return result;
    auto bounded = options;
    if (bounded.expand_predicate.empty()) bounded.edges = 0;
    auto hits = index_.search(text, vector, bounded);
    result.hits.reserve(hits.size());
    for (auto& hit : hits) {
        auto source = resolve_source(index_.view_, hit.resource);
        auto paths = witness_paths(hit);
        result.hits.push_back({std::move(hit), std::move(source), std::move(paths)});
    }
    return result;
}

}  // namespace triplebit
