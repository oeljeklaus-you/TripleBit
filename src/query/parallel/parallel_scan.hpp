#pragma once

#include "storage/graph.hpp"
#include "query_workers.hpp"

namespace triplebit::detail {

// Returns one when the workload should use the serial cursor.
std::size_t scan_worker_count(const Graph& graph, Id predicate, std::size_t worker_limit);

struct CountScan {
    Id predicate = 0;
    Graph::ScanChunk::Match equal{};
    bool per_predicate = false;
    bool metadata = false, empty = false;
    static constexpr std::size_t max_metadata_groups = 4096;
    std::size_t workers = 1;
    std::vector<bool> bound;
};
std::optional<CountScan> plan_count_scan(const Graph& graph, const Query::Group& root,
                                         const Query& query, std::size_t workers);
struct CountScanResult {
    std::uint64_t matched = 0;
    std::vector<std::pair<Id, std::uint64_t>> predicates;
};
CountScanResult run_count_scan(const Graph& graph, const CountScan& plan, QueryProfile* profile,
                             std::stop_token cancellation);

// A true result from consume ends the scan and stops the workers.
void scan_parallel(const Graph& graph, Id predicate, QueryWorkers& workers,
                   const std::function<bool(const Triple&)>& consume,
                   QueryProfile::PatternProfile* stats, std::stop_token cancellation);

}  // namespace triplebit::detail
