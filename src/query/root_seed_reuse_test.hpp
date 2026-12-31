#pragma once
#include <cstdint>
#include <limits>
namespace triplebit::detail {
struct RootSeedReuseCounters {
    static constexpr std::uint64_t absent=std::numeric_limits<std::uint64_t>::max();
    std::uint64_t seed_calls=0,seed_estimates=0,root_calls=0,root_estimates=0;
    std::uint64_t eligible=0,reused=0,root_started=0;
    std::uint64_t seed_pattern=absent,first_pattern=absent,intended=absent,actual=absent;
    std::uint64_t selected_workers=0,reserved_workers=0,patterns=0,pair_present=0;
};
inline thread_local RootSeedReuseCounters root_seed_reuse_counters;
enum class RootSeedTracePhase {None,Seed,Root};
inline thread_local RootSeedTracePhase root_seed_trace_phase=RootSeedTracePhase::None;
struct RootSeedTraceScope {
    RootSeedTracePhase old;
    explicit RootSeedTraceScope(RootSeedTracePhase phase) noexcept:old(root_seed_trace_phase){root_seed_trace_phase=phase;}
    ~RootSeedTraceScope(){root_seed_trace_phase=old;}
};
inline void root_seed_reset() noexcept {root_seed_reuse_counters={};root_seed_trace_phase=RootSeedTracePhase::None;}
inline RootSeedReuseCounters root_seed_counts() noexcept {return root_seed_reuse_counters;}
}
