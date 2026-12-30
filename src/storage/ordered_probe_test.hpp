#pragma once
namespace triplebit::detail {

#ifdef TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR
enum class OrderedProbeStage { Pair, Key, BlockReuse, ChunkSeek, PlanAttempt, PlanSeedEstimate,
                               PlanTargetEstimate, PlanForcedRejected, PlanAccepted };
#else
enum class OrderedProbeStage { Pair, Key, BlockReuse, ChunkSeek };
#endif
inline thread_local void (*ordered_probe_test_hook)(OrderedProbeStage) = nullptr;
inline void observe_ordered_probe(OrderedProbeStage stage) {
    if (ordered_probe_test_hook) ordered_probe_test_hook(stage);
}

} // namespace triplebit::detail
