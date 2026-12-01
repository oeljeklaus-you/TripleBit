#pragma once

#include "storage/graph.hpp"
#include "query_workers.hpp"

namespace triplebit::detail {

// Returns one when the workload should use the serial cursor.
std::size_t scan_worker_count(const Graph& graph, Id predicate, std::size_t worker_limit);

// A true result from consume ends the scan and stops the workers.
void scan_parallel(const Graph& graph, Id predicate, QueryWorkers& workers,
                   const std::function<bool(const Triple&)>& consume,
                   QueryProfile::PatternProfile* stats, std::stop_token cancellation);

}  // namespace triplebit::detail
