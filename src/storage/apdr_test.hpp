#pragma once

#ifdef TRIPLEBIT_APDR_WORK_COUNTERS
#include <cstdint>
namespace triplebit::detail {
struct ApdrWork {
    std::uint64_t orientations = 0;
    std::uint64_t subject_degrees = 0;
    std::uint64_t object_degrees = 0;
    std::uint64_t intersection_degrees = 0;
    std::uint64_t rejects = 0;
    std::uint64_t ranges = 0;
    std::uint64_t block_headers = 0;
    std::uint64_t segment_headers = 0;
};
inline thread_local ApdrWork apdr_work{};
}
#endif
