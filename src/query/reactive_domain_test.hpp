#pragma once
#ifdef TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS
#include <cstddef>
#include <cstdint>
namespace triplebit::detail {
struct ReactiveDomainDiagnostic {
    std::uint64_t phases{}, initial_shrunk{}, arcs{}, charged_probes{}, visited_rows{},
                  removed{}, cap_stops{}, initial_scan_left{}, initial_probe_left{},
                  remaining_scan{}, remaining_probe{};
    std::size_t pending_peak{};
};
inline thread_local ReactiveDomainDiagnostic* reactive_domain_diagnostic=nullptr;
inline thread_local void (*reactive_domain_row_hook)()=nullptr;
}
#endif
