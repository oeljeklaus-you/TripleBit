#pragma once

#include "graph.hpp"

namespace tripbit::detail {

// Returns false when the workload is too small to justify workers.
// A true result from consume ends the scan and stops the workers.
bool scan_parallel(const Graph& graph, Id predicate, std::size_t workers,
                   const std::function<bool(const Triple&)>& consume);

}  // namespace tripbit::detail
