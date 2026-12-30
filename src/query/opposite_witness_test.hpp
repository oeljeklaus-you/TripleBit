#pragma once
#include <cstddef>

namespace triplebit::detail {
enum class OppositeWitnessStage : unsigned {
    PointProbe, PostingCheck, DegreeRead, Decline, Admitted,
    ReverseOpen, ReverseRow, CurrentMembership, WitnessUnique, EraseCheck
};
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
inline thread_local void (*opposite_witness_test_hook)(OppositeWitnessStage, std::size_t) = nullptr;
inline void observe_opposite_witness(OppositeWitnessStage stage, std::size_t count) {
    if (opposite_witness_test_hook) opposite_witness_test_hook(stage, count);
}
#else
inline void observe_opposite_witness(OppositeWitnessStage, std::size_t) {}
#endif
}
