#pragma once
#include <cstdint>
namespace triplebit::detail {
struct WinningPairRouteCounters {
    std::uint64_t eligible=0, joined_rows=0, route_evaluations=0, winners=0;
};
inline thread_local WinningPairRouteCounters winning_pair_route_counters{};
inline void winning_pair_route_reset() noexcept { winning_pair_route_counters={}; }
inline WinningPairRouteCounters winning_pair_route_counts() noexcept { return winning_pair_route_counters; }
}
