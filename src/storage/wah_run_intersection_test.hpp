#pragma once
#include <cstdint>

namespace triplebit::detail {
#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
struct WriWork {
    std::uint64_t admitted = 0, declined = 0, candidate_ids = 0;
    std::uint64_t degree_calls = 0, code_reads = 0, alignments = 0;
    std::uint64_t skipped_groups = 0, common_predicates = 0;
    std::uint64_t subject_order = 0, object_order = 0, pair_ranges = 0;
};
inline thread_local WriWork wri_work;
inline thread_local void (*wri_scan_test_hook)() = nullptr;
#endif
} // namespace triplebit::detail
