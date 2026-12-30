#pragma once
#include <cstdint>
namespace triplebit::experimental::hprf_test {
struct Work {
    std::uint64_t rebuilds = 0, header_checks = 0, folded_blocks = 0,
        small_buckets_bypassed = 0, large_buckets_checked = 0, legacy_nonwah_bypasses = 0, predicate_buckets = 0,
        skipped_rows = 0, decoded_rows = 0, hash_updates = 0,
        reference_rows = 0, preseal_verified = 0, sealed_verified = 0, wah_postings = 0;
};
inline thread_local Work work{};
inline void reset() { work = {}; }
inline Work read() { return work; }
}
