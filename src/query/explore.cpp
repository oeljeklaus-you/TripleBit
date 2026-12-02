#include <triplebit.hpp>

#include "rdf/rdf_value.hpp"
#include "storage/graph.hpp"

#include <stdexcept>

namespace triplebit {
namespace {

bool iri_token(std::string_view value) {
    return value.size() >= 3 && value.starts_with('<') && value.ends_with('>') &&
        value.find_first_of(" <>\t\r\n", 1) == value.size() - 1;
}

bool resource_token(std::string_view value) {
    return iri_token(value) || (value.size() > 2 && value.starts_with("_:") &&
        value.find_first_of(" \t\r\n<>") == std::string_view::npos);
}

std::string lexical(const detail::Graph& storage, Id id) {
    if (!storage.on_disk()) return std::string(storage.term(id));
    std::pmr::string value;
    storage.read_term(id, value);
    return std::string(value);
}

}  // namespace

NeighborResult Dataset::neighbors(std::string_view node, const NeighborOptions& options) const {
    if (!resource_token(node)) throw std::invalid_argument("expected a neighbor resource IRI or blank node");
    if (!options.predicate.empty() && !iri_token(options.predicate))
        throw std::invalid_argument("expected a neighbor predicate IRI");
    if (!options.max_edges || options.max_edges > NeighborOptions::max_allowed_edges)
        throw std::invalid_argument("expected neighbor edge budget in 1..10000");
    if (options.direction != EdgeDirection::Out && options.direction != EdgeDirection::In &&
        options.direction != EdgeDirection::Both)
        throw std::invalid_argument("invalid neighbor direction");

    NeighborResult result;
    const auto scan = [&](std::string_view name, const Store& store) {
        const auto& graph = *store.graph_;
        const auto center = graph.lookup(node);
        if (!center) return;
        const auto predicate = options.predicate.empty() ? 0 : graph.lookup(options.predicate);
        if (!options.predicate.empty() && !predicate) return;
        const auto direction = [&](EdgeDirection edge_direction) {
            const bool incoming = edge_direction == EdgeDirection::In;
            detail::Graph::Cursor cursor;
            cursor.reset(graph, {incoming ? 0 : center, predicate, incoming ? center : 0});
            detail::Triple row;
            while (cursor.next(row)) {
                // A loop belongs to both directions but is one RDF statement.
                if (incoming && options.direction == EdgeDirection::Both && row[0] == center) continue;
                if (result.edges.size() == options.max_edges) {
                    result.truncated = true;
                    return;
                }
                auto subject = lexical(graph, row[0]);
                auto object = lexical(graph, row[2]);
                auto neighbor = incoming ? subject : object;
                result.edges.push_back({std::string(name), std::move(subject), lexical(graph, row[1]),
                                        std::move(object), std::move(neighbor), edge_direction});
            }
        };
        if (options.direction != EdgeDirection::In) direction(EdgeDirection::Out);
        if (!result.truncated && options.direction != EdgeDirection::Out) direction(EdgeDirection::In);
    };

    if (!options.graph) {
        scan({}, default_);
        for (const auto& [name, graph] : named_) {
            if (result.truncated) break;
            scan(name, graph);
        }
    } else if (options.graph->empty()) {
        scan({}, default_);
    } else {
        if (!iri_token(*options.graph)) throw std::invalid_argument("expected a neighbor graph IRI");
        const auto canonical = detail::canonical_term(*options.graph);
        const auto entry = named_.find(canonical ? *canonical : *options.graph);
        if (entry == named_.end()) throw std::invalid_argument("unknown neighbor graph");
        scan(entry->first, entry->second);
    }
    return result;
}

}  // namespace triplebit
