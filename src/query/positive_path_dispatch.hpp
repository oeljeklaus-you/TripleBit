#pragma once

#include "algebra.hpp"

#if defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE) && TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE == 1
namespace triplebit::detail {

// Same private top-level ABI as the ordinary algebra entry. Only the two
// existing callers select this name; all generic algebra code stays intact.
void execute_algebra_positive_dispatch(const Graph& graph, const Query& query,
        const std::function<void(const Store::Row&)>& emit, QueryPlan* plan,
        QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
        std::size_t workspace, std::size_t workers, bool operator_details);

}  // namespace triplebit::detail
#endif
