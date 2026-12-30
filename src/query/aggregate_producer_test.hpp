#pragma once
#include <cstdint>

namespace triplebit::detail {
// Private physical count-producer tag, not a public query-plan DTO.
enum class AggregateProducerKind : std::uint8_t {
    Ordinary, CountMetadata, CountChunks, FactorizedStar, BoundedIdGroupAttempt, BoundedIdGroup
};
enum class AggregateProducerStage : std::uint8_t {Selected, Trial, PreOutputFallback, Actual};
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
inline thread_local void (*aggregate_producer_test_hook)(AggregateProducerStage, AggregateProducerKind) = nullptr;
inline void observe_aggregate_producer(AggregateProducerStage stage, AggregateProducerKind kind) {
    if (aggregate_producer_test_hook) aggregate_producer_test_hook(stage, kind);
}
#else
inline void observe_aggregate_producer(AggregateProducerStage, AggregateProducerKind) {}
#endif
}
