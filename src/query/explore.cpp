#include <triplebit.hpp>

#include "rdf/rdf_value.hpp"
#include "storage/graph.hpp"
#include "path_test.hpp"

#include <algorithm>
#include <array>
#include <deque>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>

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

std::vector<std::string> validate_traversal(const NeighborOptions& options) {
    if (!options.predicate.empty() && !options.predicates.empty())
        throw std::invalid_argument("use one predicate filter representation");
    if (options.predicates.size() > NeighborOptions::max_allowed_predicates)
        throw std::invalid_argument("expected at most eight distinct predicate IRIs");
    if (!options.max_edges || options.max_edges > NeighborOptions::max_allowed_edges)
        throw std::invalid_argument("expected neighbor edge budget in 1..10000");
    if (options.direction != EdgeDirection::Out && options.direction != EdgeDirection::In &&
        options.direction != EdgeDirection::Both)
        throw std::invalid_argument("invalid neighbor direction");

    auto predicates = options.predicates;
    if (!options.predicate.empty()) predicates.push_back(options.predicate);
    for (auto& predicate : predicates) {
        if (!iri_token(predicate)) throw std::invalid_argument("expected a neighbor predicate IRI");
        if (auto canonical = detail::canonical_term(predicate)) predicate = std::move(*canonical);
    }
    std::sort(predicates.begin(), predicates.end());
    if (std::adjacent_find(predicates.begin(), predicates.end()) != predicates.end())
        throw std::invalid_argument("expected distinct predicate IRIs");
    return predicates;
}

std::string path_node(std::string_view term) {
    if (!resource_token(term)) throw std::invalid_argument("expected a path endpoint IRI or blank node");
    auto canonical = detail::canonical_term(term);
    return canonical ? std::move(*canonical) : std::string(term);
}

std::string lexical(const detail::Graph& storage, Id id) {
    if (!storage.on_disk()) return std::string(storage.term(id));
    std::pmr::string value;
    storage.read_term(id, value);
    return std::string(value);
}

// A single pinned graph can traverse one immutable dictionary directly. Keep
// the existing lexical traversal for graph-local blank identities (including
// any blank discovered en route) and for cross-graph joins. The optional
// result signals that the caller must use that authoritative path instead.
std::optional<ShortestPathResult> indexed_resource_path(const detail::Graph& graph,
            std::string_view graph_name, std::string_view source, std::string_view target,
            const ShortestPathOptions& options, const std::vector<std::string>& predicates) {
    using Status = ShortestPathResult::Status;
    using detail::PathStage;
    const auto start = graph.lookup(source);
    ShortestPathResult result;
    if (!start) return result;

    std::array<Id, NeighborOptions::max_allowed_predicates> selected{};
    std::size_t selected_count = 0;
    if (predicates.empty()) ++selected_count;
    else for (const auto& iri : predicates)
        if (const auto id = graph.lookup(iri)) selected[selected_count++] = id;

    // Check every distinct RDF term of every examined edge, even if the
    // neighbor is already visited, a literal, or is beyond the discovery
    // of the goal within this vertex's examined prefix. The pinned graph's
    // ordinary checked lexical reader still verifies the first use. Keep
    // only a classification, not a potentially unbounded literal string.
    struct Checked { bool resource, goal; };
    std::unordered_map<Id, Checked> checked;
    const auto inspect = [&](Id id) -> std::optional<Checked> {
        if (const auto it = checked.find(id); it != checked.end()) {
            detail::observe_path_stage(PathStage::TermReuse);
            return it->second;
        }
        detail::observe_path_stage(PathStage::TermRead);
        const auto value = lexical(graph, id);
        if (value.starts_with("_:") || (id == start && value != source)) return {};
        const Checked proof{resource_token(value), value == target};
        checked.emplace(id, proof);
        return proof;
    };

    struct Step {
        Id previous = 0;
        detail::Triple row{};
        EdgeDirection direction = EdgeDirection::Out;
    };
    std::unordered_map<Id, Step> visited;
    visited.try_emplace(start);
    std::deque<std::pair<Id, std::size_t>> queue{{start, 0}};
    // Cursor reset retains the last checked base block and bucket descriptor
    // only for this Graph. Successive endpoints of one predicate frequently
    // occupy that same block; no index or cache survives this traversal.
    detail::Graph::Cursor cursor;
    bool clipped_depth = false;
    while (!queue.empty()) {
        const auto [node, depth] = queue.front();
        queue.pop_front();
        if (depth == options.max_hops) {
            clipped_depth = true;
            continue;
        }
        const auto remaining = options.traversal.max_edges - result.examined_edges;
        if (!remaining) {
            result.status = Status::EdgeLimit;
            return result;
        }
        std::size_t seen = 0;
        bool clipped = false, fallback = false;
        Id found = 0;
        const auto scan = [&](Id predicate, EdgeDirection direction) {
            const bool incoming = direction == EdgeDirection::In;
            cursor.reset(graph, {incoming ? 0 : node, predicate, incoming ? node : 0});
            detail::Triple row;
            while (cursor.next(row)) {
                if (incoming && options.traversal.direction == EdgeDirection::Both && row[0] == node) continue;
                if (seen == remaining) { clipped = true; return; }
                ++seen;
                const auto subject = inspect(row[0]);
                const auto object = inspect(row[2]);
                if (!subject || !object || !inspect(row[1])) { fallback = true; return; }
                // The lexical shortest path counts the complete scanned
                // adjacency prefix before it consumes the first goal edge.
                // Retain exactly that accounting and tie order, including
                // checks of terms later in the prefix.
                if (found) continue;
                const auto neighbor = incoming ? row[0] : row[2];
                const auto proof = incoming ? *subject : *object;
                if (!proof.resource || !visited.try_emplace(neighbor, Step{node, row, direction}).second) continue;
                if (proof.goal) found = neighbor;
                else queue.emplace_back(neighbor, depth + 1);
            }
        };
        const auto direction = [&](EdgeDirection value) {
            for (std::size_t i = 0; i < selected_count && !clipped && !fallback; ++i)
                scan(selected[i], value);
        };
        if (options.traversal.direction != EdgeDirection::In) direction(EdgeDirection::Out);
        if (!clipped && !fallback && options.traversal.direction != EdgeDirection::Out) direction(EdgeDirection::In);
        if (fallback) return {};
        result.examined_edges += seen;
        if (found) {
            const auto witness = [&](Id id) {
                detail::observe_path_stage(PathStage::WitnessRead);
                return lexical(graph, id);
            };
            for (auto node = found; node != start;) {
                const auto& step = visited.at(node);
                auto subject = witness(step.row[0]);
                auto object = witness(step.row[2]);
                auto neighbor = step.direction == EdgeDirection::In ? subject : object;
                result.edges.push_back({std::string(graph_name), std::move(subject), witness(step.row[1]),
                                        std::move(object), std::move(neighbor), step.direction});
                node = step.previous;
            }
            std::reverse(result.edges.begin(), result.edges.end());
            result.status = Status::Found;
            return result;
        }
        if (clipped) {
            result.status = Status::EdgeLimit;
            return result;
        }
    }
    result.status = clipped_depth ? Status::HopLimit : Status::Unreachable;
    return result;
}

}  // namespace

NeighborResult Dataset::neighbors(std::string_view node, const NeighborOptions& options) const {
    if (!resource_token(node)) throw std::invalid_argument("expected a neighbor resource IRI or blank node");
    return neighbors_in_scope(node, options, validate_traversal(options));
}

NeighborResult Dataset::neighbors_in_scope(std::string_view node, const NeighborOptions& options,
                                            const std::vector<std::string>& predicates) const {
    NeighborResult result;
    const auto scan = [&](std::string_view name, const Store& store) {
        const auto& graph = *store.graph_;
        const auto center = graph.lookup(node);
        if (!center) return;
        // With no subset, let the index pick its existing wildcard order.
        // For a subset, resolve only these IDs in the pinned graph, never widen
        // an absent IRI into a wildcard scan.
        std::array<Id, NeighborOptions::max_allowed_predicates> selected{};
        std::size_t selected_count = 0;
        if (predicates.empty()) ++selected_count;  // ID 0 is the wildcard.
        else for (const auto& iri : predicates)
            if (const auto id = graph.lookup(iri)) selected[selected_count++] = id;
        const auto scan_predicate = [&](Id predicate, EdgeDirection edge_direction) {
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
        const auto direction = [&](EdgeDirection value) {
            for (std::size_t i = 0; i < selected_count; ++i) {
                scan_predicate(selected[i], value);
                if (result.truncated) break;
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

NeighborhoodResult Dataset::neighborhood(std::string_view node, std::size_t max_hops,
                                          const NeighborOptions& options) const {
    if (!max_hops || max_hops > ShortestPathOptions::max_allowed_hops)
        throw std::invalid_argument("expected neighborhood hop limit in 1..64");
    const auto predicates = validate_traversal(options);
    const auto root = path_node(node);
    NeighborhoodResult result;
    result.root = root;
    std::unordered_set<std::string> visited{root};
    std::deque<std::pair<std::string, std::size_t>> pending{{root, 0}};
    auto scan_options = options;
    while (!pending.empty()) {
        auto [current, depth] = std::move(pending.front());
        pending.pop_front();
        scan_options.max_edges = options.max_edges - result.examined_edges;
        // When the budget is exactly exhausted, the internal zero-cap scan
        // can detect one more eligible edge without decoding or emitting it.
        auto adjacent = neighbors_in_scope(current, scan_options, predicates);
        result.examined_edges += adjacent.edges.size();
        const auto hop = depth + 1;
        for (auto& edge : adjacent.edges) {
            if (!visited.emplace(edge.neighbor).second) continue;
            if (hop < max_hops && resource_token(edge.neighbor))
                pending.emplace_back(edge.neighbor, hop);
            result.discoveries.push_back({std::move(edge), hop});
        }
        if (adjacent.truncated) {
            result.truncated = true;
            break;
        }
    }
    return result;
}

ShortestPathResult Dataset::shortest_path(std::string_view source, std::string_view target,
                                          const ShortestPathOptions& options) const {
    using Status = ShortestPathResult::Status;
    const auto predicates = validate_traversal(options.traversal);
    if (!options.max_hops || options.max_hops > ShortestPathOptions::max_allowed_hops)
        throw std::invalid_argument("expected path hop limit in 1..64");
    const auto start = path_node(source), goal = path_node(target);
    ShortestPathResult result;
    auto scan_options = options.traversal;
    if (start == goal) {
        // A zero-edge path requires an actual endpoint in the selected scope,
        // but has no direction or predicate to which a filter could apply.
        scan_options.direction = EdgeDirection::Both;
        scan_options.max_edges = 1;
        const auto witness = neighbors_in_scope(start, scan_options, {});
        result.examined_edges = witness.edges.size();
        result.status = witness.edges.empty() ? Status::Unreachable : Status::Found;
        return result;
    }

    if (scan_options.graph && iri_token(start) && iri_token(goal)) {
        const auto& selected = *scan_options.graph;
        if (selected.empty()) {
            if (auto path = indexed_resource_path(*default_.graph_, {}, start, goal, options, predicates))
                return std::move(*path);
        } else {
            if (!iri_token(selected)) throw std::invalid_argument("expected a neighbor graph IRI");
            const auto canonical = detail::canonical_term(selected);
            const auto entry = named_.find(canonical ? *canonical : selected);
            if (entry == named_.end()) throw std::invalid_argument("unknown neighbor graph");
            if (auto path = indexed_resource_path(*entry->second.graph_, entry->first, start, goal, options, predicates))
                return std::move(*path);
        }
    }

    struct Previous {
        std::string node;
        NeighborEdge edge;
    };
    std::unordered_map<std::string, Previous> visited;
    visited.try_emplace(start);
    std::deque<std::pair<std::string, std::size_t>> queue{{start, 0}};
    bool clipped_depth = false;
    while (!queue.empty()) {
        auto [node, depth] = std::move(queue.front());
        queue.pop_front();
        if (depth == options.max_hops) {
            clipped_depth = true;
            continue;
        }
        scan_options.max_edges = options.traversal.max_edges - result.examined_edges;
        if (!scan_options.max_edges) {
            result.status = Status::EdgeLimit;
            return result;
        }
        auto adjacent = neighbors_in_scope(node, scan_options, predicates);
        result.examined_edges += adjacent.edges.size();
        for (auto& edge : adjacent.edges) {
            // Literals remain visible in the neighbor API but are not
            // intermediate vertices or endpoints for a resource path.
            if (!resource_token(edge.neighbor) || visited.contains(edge.neighbor)) continue;
            const auto next = edge.neighbor;
            visited.emplace(next, Previous{node, std::move(edge)});
            if (next == goal) {
                for (auto cursor = goal; cursor != start;) {
                    const auto& step = visited.at(cursor);
                    result.edges.push_back(step.edge);
                    cursor = step.node;
                }
                std::reverse(result.edges.begin(), result.edges.end());
                result.status = Status::Found;
                return result;
            }
            queue.emplace_back(next, depth + 1);
        }
        if (adjacent.truncated) {
            result.status = Status::EdgeLimit;
            return result;
        }
    }
    result.status = clipped_depth ? Status::HopLimit : Status::Unreachable;
    return result;
}

}  // namespace triplebit
