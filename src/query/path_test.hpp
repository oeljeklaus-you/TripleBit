#pragma once

namespace triplebit::detail {

enum class PathStage { TermRead, TermReuse, WitnessRead };

// Private in-process operation-count instrumentation. No observer is
// installed by the product CLI/HTTP worker or ordinary native callers.
inline thread_local void (*path_test_hook)(PathStage) = nullptr;

inline void observe_path_stage(PathStage stage) {
    if (path_test_hook) path_test_hook(stage);
}

}  // namespace triplebit::detail
