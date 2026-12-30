#pragma once
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
#include <triplebit.hpp>
#include <cstddef>
namespace triplebit::detail {
enum class BasicRootStage {
    AlgebraBarrier, CostedPair, MergeKey, Seed, ParallelSeedEstimate,
    ScanWorkerCount, Planned, ReserveRequest, Bound, Describe, ExplainEstimate, Dispatch
};
struct BasicRootObservation {
    BasicRootStage stage;
    QueryPlan::Strategy intended = QueryPlan::Strategy::Empty;
    QueryPlan::Strategy serial = QueryPlan::Strategy::Empty;
    QueryPlan::Strategy actual = QueryPlan::Strategy::Empty;
    std::size_t selected_workers = 0, actual_workers = 0;
    std::size_t seed = 0, pair_seed = 0, patterns = 0;
};
using BasicRootObserver = void(*)(const BasicRootObservation&);
inline thread_local BasicRootObserver basic_root_observer = nullptr;
inline void observe_basic_root(const BasicRootObservation& event) {
    if (basic_root_observer) basic_root_observer(event);
}
}
#endif
