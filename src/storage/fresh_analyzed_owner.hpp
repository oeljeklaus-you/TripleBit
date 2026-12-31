#pragma once

#include <cstddef>
#include <iosfwd>
#include <memory>
#include <stop_token>

namespace triplebit::detail {

class Graph;

// Internal complete-eager owner provenance. One named ODR-identical type
// across storage, query and test translation units; never a copied Graph flag.
class FreshAnalyzedDelete {
    const Graph* const owner_;
    explicit FreshAnalyzedDelete(const Graph* owner) noexcept : owner_(owner) {}
    friend std::shared_ptr<const Graph> make_complete_fresh_analyzed(
        std::istream&, std::size_t, std::stop_token);
public:
    FreshAnalyzedDelete(const FreshAnalyzedDelete&) noexcept = default;
    FreshAnalyzedDelete(FreshAnalyzedDelete&&) noexcept = default;
    FreshAnalyzedDelete& operator=(const FreshAnalyzedDelete&) = delete;
    FreshAnalyzedDelete& operator=(FreshAnalyzedDelete&&) = delete;
    ~FreshAnalyzedDelete() = default;
    void operator()(const Graph* graph) const noexcept;
    bool owns(const Graph* graph) const noexcept { return owner_ == graph; }
};

// Sole creation path. The graph is constructed complete and genuinely const
// before a Store sees it; no loaded/budgeted/replayed owner is marked.
std::shared_ptr<const Graph> make_complete_fresh_analyzed(
    std::istream& triples, std::size_t max_predicates, std::stop_token stop);

// Requires the exact live shared owner (not merely a Graph address).
bool is_complete_fresh_analyzed_owner(const std::shared_ptr<const Graph>& graph) noexcept;

} // namespace triplebit::detail
