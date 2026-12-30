#pragma once
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
#include <cstddef>
namespace triplebit::detail {
enum class ChunkEnvelopeStage { Admitted, Prepared, Restricted, Empty };
struct ChunkEnvelopeObservation {
    ChunkEnvelopeStage stage;
    std::size_t before = 0, after = 0;
    bool lower_search = false, upper_search = false;
};
using ChunkEnvelopeObserver = void(*)(const ChunkEnvelopeObservation&);
inline thread_local ChunkEnvelopeObserver chunk_envelope_observer = nullptr;
inline void observe_chunk_envelope(const ChunkEnvelopeObservation& event) {
    if (chunk_envelope_observer) chunk_envelope_observer(event);
}
}
#endif
