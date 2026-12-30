#pragma once
#include <cstdint>
#ifdef TRIPLEBIT_PLJF_WORK_COUNTERS
namespace triplebit::experimental::pljf_test {
struct Work {
    std::uint64_t admitted=0, callbacks=0, probes=0, changed=0;
    std::uint64_t full_decode_rows=0, full_encode_rows=0, rebuilt=0, net_zero_buckets=0;
};
inline thread_local Work work{};
inline void reset() noexcept { work={}; }
inline Work read() noexcept { return work; }
}
#endif
