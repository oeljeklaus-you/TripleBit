#pragma once
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
#include "algebra.hpp"
namespace triplebit::detail {
struct EeieCounters {
    std::uint64_t calls = 0, rejected = 0, legacy = 0, dense = 0, wide_slots = 0;
    std::uint64_t xor_calls = 0, identical = 0, visits = 0, eligible = 0;
};
void eeie_reset() noexcept;
EeieCounters eeie_counts() noexcept;
// 0 legacy, 1 wide slots, 2 dense, 3 identical, 4 XOR.
// Direct shape-only diagnostic invokes the exact production enumeration;
// no graph/route/result or timing claim from this helper.
int eeie_inspect_slots(const std::vector<JoinPattern>& patterns,
                       std::vector<std::pair<std::size_t, std::size_t>>& pairs);
}  // namespace triplebit::detail
#endif
