#pragma once
#include <cstddef>

namespace triplebit::detail {
enum class MergeSkipStage {
    Advance, Attempt, HeaderProbe, AnchorProbe, Jump, Cooldown
};
#ifdef TRIPLEBIT_MERGE_SKIP_WORK_COUNTERS
using MergeSkipTestHook = void (*)(const void*, MergeSkipStage, std::size_t);
inline thread_local MergeSkipTestHook merge_skip_test_hook = nullptr;
inline void observe_merge_skip(const void* cursor, MergeSkipStage stage, std::size_t value=1) {
    if (merge_skip_test_hook) merge_skip_test_hook(cursor, stage, value);
}
#else
inline void observe_merge_skip(const void*, MergeSkipStage, std::size_t=1) {}
#endif
}
