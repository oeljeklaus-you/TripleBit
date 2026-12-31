#pragma once
#include <cstdint>
namespace triplebit::detail {
struct BoundRepeatEstimateCounters {
    std::uint64_t reductions=0, empty=0, selected=0, fallback=0, partial=0, nonbranch=0;
    std::uint64_t scan_budget_skips=0, probe_budget_skips=0;
    std::uint64_t legacy_reductions=0, candidates=0, unbound=0, hits=0, misses=0;
    std::uint64_t zero_hits=0, oracle_choices=0;
};
inline thread_local BoundRepeatEstimateCounters bre_counters;
inline void bre_reset() noexcept { bre_counters = {}; }
inline BoundRepeatEstimateCounters bre_counts() noexcept { return bre_counters; }
}
