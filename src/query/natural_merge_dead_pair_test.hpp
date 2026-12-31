#pragma once
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
#include <cstdint>
namespace triplebit::detail {
struct MergeDeadPairCounters { std::uint64_t calls=0,admitted=0,omitted=0,visits=0,eligible=0,
    witnesses=0,witness_absent=0,witness_interior=0; };
void mdp_reset() noexcept;
MergeDeadPairCounters mdp_counts() noexcept;
}
#endif
