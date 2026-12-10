#pragma once

#include <triplebit.hpp>

namespace triplebit::experimental {

// Read-only CSR for one predicate in one graph of a version-pinned view.
// Includes committed WAL overlays in the same per-endpoint order as disk traversal.
class MemoryAdjacency {
public:
    MemoryAdjacency(Dataset pinned, std::string version, std::string predicate, std::size_t index_budget,
                    std::string graph = {});
    ShortestPathResult shortest_path(std::string_view source, std::string_view target,
        const ShortestPathOptions& options) const;
    std::size_t bytes() const;
    std::string_view version() const { return version_; }
private:
    struct Csr {
        std::vector<Id> offset;
        std::vector<Id> neighbor;
    };
    Dataset pinned_;
    std::string version_, predicate_, graph_name_, edge_predicate_;
    const detail::Graph& selected_graph() const;
    Csr out_, in_;
    std::vector<std::uint8_t> resource_;
};

} // namespace triplebit::experimental
