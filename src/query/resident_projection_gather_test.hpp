#pragma once
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
#include <cstdint>
namespace triplebit::detail {
struct ProjectionGatherCounters { std::uint64_t queries=0, candidates=0, rows=0, skipped=0; };
void rpg_reset() noexcept;
ProjectionGatherCounters rpg_counts() noexcept;
}
#endif
