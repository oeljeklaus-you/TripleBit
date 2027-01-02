#pragma once

#include "storage/graph.hpp"

#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP == 1
namespace triplebit::detail {

// Strict public resident star dispatch. False is returned only before any
// cursor or callback; callers retain the exact original generic executor.
bool try_zwaj_root(const Graph& graph, const Query& query,
                   const std::function<void(const Store::Row&)>& emit,
                   std::stop_token stop);

}  // namespace triplebit::detail
#endif
