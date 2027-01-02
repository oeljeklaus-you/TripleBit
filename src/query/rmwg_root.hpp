#pragma once

#include "storage/graph.hpp"

namespace triplebit::detail {

#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
// False only before any result callback or cursor setup.
// True means complete, including an empty answer. Exceptions propagate.
bool try_rmw_root_select(const Graph& graph, const Query& query,
                         const std::function<void(const Store::Row&)>& emit,
                         std::stop_token cancellation);
#endif

}  // namespace triplebit::detail
