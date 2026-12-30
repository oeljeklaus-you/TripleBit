#pragma once
#include <cstddef>

namespace triplebit::detail {
enum class DomainIncidentStage : unsigned {
    SeedLookup, ProbeLookup, SeedMembership, ProbeMembership,
    SeedReuse, ProbeReuse, SeedFastRow, ProbeFastRow, LegacyRow
};
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
inline thread_local void (*domain_incident_test_hook)(DomainIncidentStage, std::size_t) = nullptr;
inline void observe_domain_incident(DomainIncidentStage stage, std::size_t count = 1) {
    if (domain_incident_test_hook) domain_incident_test_hook(stage, count);
}
#else
inline void observe_domain_incident(DomainIncidentStage, std::size_t = 1) {}
#endif
} // namespace triplebit::detail
