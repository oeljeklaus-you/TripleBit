#pragma once
#include <triplebit.hpp>
namespace triplebit::detail {
struct ResidentMonotoneCounters {
    std::uint64_t admissions = 0, reuses = 0, bounded_fallbacks = 0;
    QueryProfile::Scan scan{};
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE
    std::uint64_t single_seed_bypasses = 0, large_degree_bypasses = 0;
#endif
};
void resident_monotone_reset_counters() noexcept;
ResidentMonotoneCounters resident_monotone_counts() noexcept;
QueryProfile::Scan* resident_monotone_scan() noexcept;
void resident_monotone_admit() noexcept;
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE
void resident_monotone_single_seed_bypass() noexcept;
void resident_monotone_large_degree_bypass() noexcept;
#endif
}
