#pragma once
#include <cstddef>
namespace triplebit::detail {

// Exact work evidence for independent validation, no inferred latency.
enum class DomainChunkStage {
    PointProbe, DomainCandidates, PlanningLookup, ChunkRangeLookup, LearnedRangeLookup, HeaderRangeLookup,
    BoundarySeekRows, RejectedCluster, AdmittedCluster, SequentialDecodeRows, WitnessChecks,
    ResidualCandidates, ResidualChunkLookup, ResidualBlockReuse, ResidualAnchorDecode,
    ResidualSequentialDecode, ResidualWitnessChecks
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
