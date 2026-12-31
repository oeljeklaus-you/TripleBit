#pragma once
#include <triplebit.hpp>
namespace triplebit::detail {
struct ResidentMonotoneCounters {
    std::uint64_t admissions = 0, reuses = 0, bounded_fallbacks = 0;
    QueryProfile::Scan scan{};
};
void resident_monotone_reset_counters() noexcept;
ResidentMonotoneCounters resident_monotone_counts() noexcept;
QueryProfile::Scan* resident_monotone_scan() noexcept;
void resident_monotone_admit() noexcept;
}
