#pragma once
namespace triplebit::detail {

// Internal test evidence only; positive exact SP/OP degree probes are not row scans.
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
inline thread_local void (*domain_degree_test_hook)() = nullptr;
inline void observe_domain_degree_probe() {
    if (domain_degree_test_hook) domain_degree_test_hook();
}
#else
inline void observe_domain_degree_probe() noexcept {}
#endif

} // namespace triplebit::detail
