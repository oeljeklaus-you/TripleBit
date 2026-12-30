#pragma once
#include <cstdint>
namespace triplebit::experimental::spip_test {
struct Work {
    std::uint64_t rebuilt=0, buckets=0, inline_postings=0, legacy_singletons=0;
    std::uint64_t endpoints=0, logical_entries=0, singleton_entries=0, singleton_capacity=0;
    std::uint64_t vector_capacity=0, reference_rows=0, wah_postings=0;
    std::uint64_t posting_size=0, posting_alignment=0, reference_size=0, reference_alignment=0;
};
#ifdef TRIPLEBIT_SPIP_WORK_COUNTERS
inline thread_local Work work;
inline void reset() { work={}; }
inline Work read() { return work; }
#else
inline void reset() {}
inline Work read() { return {}; }
#endif
}
