#pragma once
#include <cstdint>
#ifdef TRIPLEBIT_TEST_UMPC_PROBE_BYPASS
namespace triplebit::detail {
void umpc_probe_bypass_reset() noexcept;
std::uint64_t umpc_probe_bypass_certificate_bodies() noexcept;
}
#endif
