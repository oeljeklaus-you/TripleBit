#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"

#include <algorithm>
#include <deque>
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

}  // namespace

HybridIndex::HybridIndex(const Store& view, std::string embedding, std::string_view literal)
    : view_(view), embedding_(std::move(embedding)), vectors_(view_, embedding_), text_(view_, literal) {}

std::vector<HybridHit> HybridIndex::search(std::string_view query, std::span<const float> vector,
                                           const HybridOptions& opts) const {
    if (opts.limit > opts.candidates) throw std::invalid_argument("candidate window is smaller than result limit");
    if (!opts.expand_predicate.empty() && detail::rdf_value(opts.expand_predicate).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected an expansion predicate IRI");
    std::size_t column = 0;
    if (opts.filter) {
        const auto& cols = opts.filter->projection;
        const auto it = std::find(cols.begin(), cols.end(), "resource");
        if (opts.filter->form != Query::Form::Select || it == cols.end())
            throw std::invalid_argument("SPARQL filter must select ?resource");
        column = static_cast<std::size_t>(it - cols.begin());
    }
    if (!opts.limit) return {};
    std::unordered_map<std::string, HybridHit> candidates;
    const auto add = [&](const std::string& name, std::size_t rank) -> HybridHit& {
        auto& hit = candidates[name];
        hit.resource = name;
        hit.score += 1.0 / (60.0 + rank);
        return hit;
    };
    if (!query.empty()) {
        auto lexical = text_.search_resources(query, opts.candidates, opts.language);
        for (std::size_t i = 0; i < lexical.hits.size(); ++i) {
            auto& hit = add(lexical.hits[i].resource, i + 1);
            hit.text_rank = i + 1;
            hit.text = std::move(lexical.hits[i]);
        }
    }
    if (!vector.empty()) {
        const auto dense = opts.vector_budget ? vectors_.nearest_approximate(vector, opts.candidates, opts.vector_budget)
                                              : vectors_.nearest(vector, opts.candidates);
        for (std::size_t i = 0; i < dense.hits.size(); ++i) {
            auto& hit = add(dense.hits[i].resource, i + 1);
            hit.vector_rank = i + 1;
            hit.cosine = dense.hits[i].score;
        }
    }
    std::unordered_set<std::string> allowed;
    if (opts.filter && !candidates.empty()) {
        view_.select(*opts.filter, [&](const auto& row) {
            auto found = candidates.find(std::string(row[column]));
            if (found != candidates.end()) allowed.insert(found->first);
        });
    }
    std::vector<HybridHit> ranked;
    for (auto& [key, hit] : candidates)
        if (!opts.filter || allowed.contains(key)) ranked.push_back(std::move(hit));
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

}  // namespace triplebit
