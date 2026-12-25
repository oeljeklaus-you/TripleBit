#pragma once

namespace triplebit::detail {

// Private in-process cancellation probe. No observer in ordinary callers.
enum class RankStage { Scan, Iteration };
inline thread_local void (*rank_test_hook)(RankStage) = nullptr;
inline void observe_rank_stage(RankStage stage) {
    if (rank_test_hook) rank_test_hook(stage);
}

} // namespace triplebit::detail
