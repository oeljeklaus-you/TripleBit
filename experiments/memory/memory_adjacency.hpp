#pragma once

#include <triplebit.hpp>
#include <stdexcept>

namespace triplebit::experimental {

class IndexBudgetExceeded : public std::length_error {
public:
    IndexBudgetExceeded() : std::length_error("memory adjacency index budget exceeded") {}
};


// Read-only CSR for an explicit predicate set in one graph of a version-pinned view.
// Includes committed WAL overlays in the same per-endpoint order as disk traversal.
class MemoryAdjacency {
public:
    MemoryAdjacency(Dataset pinned, std::string version, std::string predicate, std::size_t index_budget,
                    std::string graph = {});
    MemoryAdjacency(Dataset pinned, std::string version, std::vector<std::string> predicates,
                    std::size_t index_budget, std::string graph = {});
    ShortestPathResult shortest_path(std::string_view source, std::string_view target,
        const ShortestPathOptions& options) const;
    std::size_t bytes() const;
    std::string_view version() const { return version_; }
private:
    struct Csr {
        std::vector<Id> offset;
        std::vector<Id> neighbor;
    };
    struct Partition {
        Csr out, in;
        std::vector<std::uint8_t> resource;
        std::string predicate;
        std::size_t bytes() const;
    };
    Dataset pinned_;
    std::string version_, graph_name_;
    std::vector<std::string> predicates_;
    std::vector<Partition> partitions_;
    const detail::Graph& selected_graph() const;
};

} // namespace triplebit::experimental
