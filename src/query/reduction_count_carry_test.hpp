#pragma once
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
#include <cstdint>
namespace triplebit::detail {
struct ReductionCountCarryCounters {
    std::uint64_t admissions=0, reduction_lookups=0, visits=0, unbound_lookups=0, carried=0, bound_lookups=0;
    std::uint64_t reduction_sequence=14695981039346656037ULL, sequence=14695981039346656037ULL;
};
void rcc_reset() noexcept;
ReductionCountCarryCounters rcc_counts() noexcept;
}
#endif
