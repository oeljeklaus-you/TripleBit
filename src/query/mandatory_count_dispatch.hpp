#pragma once

#include "algebra.hpp"

#if defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK
namespace triplebit::detail {

// Private top-level dispatch seam. Existing algebra.hpp and algebra.cpp are
// deliberately unchanged; the ordinary executor owns the same ABI as before.
void execute_algebra_dispatch(const Graph& graph, const Query& query,
        const std::function<void(const Store::Row&)>& emit, QueryPlan* plan,
        QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
        std::size_t workspace, std::size_t workers, bool operator_details);

}  // namespace triplebit::detail
#endif
