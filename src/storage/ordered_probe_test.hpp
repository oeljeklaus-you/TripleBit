#pragma once
namespace triplebit::detail {

enum class OrderedProbeStage { Pair, Key, BlockReuse, ChunkSeek };
inline thread_local void (*ordered_probe_test_hook)(OrderedProbeStage) = nullptr;
inline void observe_ordered_probe(OrderedProbeStage stage) {
    if (ordered_probe_test_hook) ordered_probe_test_hook(stage);
}

} // namespace triplebit::detail
