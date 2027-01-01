#pragma once
#include <cstddef>

// Explicit 0/1: absent or zero is the unmodified held DCC route.
#if defined(TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL)
#if TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL != 0 && TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL != 1
#error "paid-span residual accepts only 0 or 1"
#endif
#if TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL == 1
#if defined(TRIPLEBIT_EXPERIMENTAL_DCC_RESIDUAL_WITNESS)
#error "paid-span residual conflicts with the defined-only legacy RWC switch"
#endif
#if defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK)
#error "paid-span residual requires DCC"
#endif
#endif
#endif
namespace triplebit::detail {

// Exact work evidence for independent validation, no inferred latency.
enum class DomainChunkStage {
    PointProbe, DomainCandidates, PlanningLookup, ChunkRangeLookup, LearnedRangeLookup, HeaderRangeLookup,
    BoundarySeekRows, RejectedCluster, AdmittedCluster, SequentialDecodeRows, WitnessChecks,
    PaidSpanRun, PaidSpanKey, PaidSpanFirstAnchorAvoid, PaidSpanAnchor, PaidSpanPrefix,
    PaidSpanRow, PaidSpanMembership
};
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
inline thread_local void (*domain_chunk_test_hook)(DomainChunkStage, std::size_t) = nullptr;
inline void observe_domain_chunk(DomainChunkStage stage, std::size_t count) {
    if (domain_chunk_test_hook) domain_chunk_test_hook(stage, count);
}
#else
inline void observe_domain_chunk(DomainChunkStage, std::size_t) noexcept {}
#endif

} // namespace triplebit::detail
