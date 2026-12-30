#pragma once
#include <cstdint>
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
namespace triplebit::detail {
struct TwoPatternStatsCounters {
    std::uint64_t lookups{}, opposite_degrees{}, certificate_bodies{};
    bool operator==(const TwoPatternStatsCounters&) const = default;
};
void two_pattern_stats_reset() noexcept;
TwoPatternStatsCounters two_pattern_stats_observed() noexcept;
}
#endif
