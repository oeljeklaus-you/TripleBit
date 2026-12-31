#pragma once
#ifdef TRIPLEBIT_TEST_UNBOUND_PREDICATE_COUNTS
#include <cstdint>
namespace triplebit::detail {
struct UnboundPredicateCounters {
    std::uint64_t admissions=0, visits=0, unbound_lookups=0, hits=0, bound_lookups=0;
    std::uint64_t sequence=14695981039346656037ULL;
};
void upc_reset() noexcept;
UnboundPredicateCounters upc_counts() noexcept;
}
#endif
