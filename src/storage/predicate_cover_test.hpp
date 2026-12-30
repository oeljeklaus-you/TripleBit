#pragma once
#include <triplebit.hpp>

namespace triplebit::detail {
#ifdef TRIPLEBIT_PCM_DIAGNOSTIC
// Test-only observation of the actual resolved posting in the native
// query route. No persisted state, no product timing build may define it.
enum class PcmPostingKind { Missing, Sparse, Packed };
using PcmPostingObserver = void(*)(Id, bool, PcmPostingKind);
inline thread_local PcmPostingObserver pcm_posting_observer = nullptr;
inline void observe_pcm_posting(Id endpoint, bool incoming, PcmPostingKind kind) {
    if (pcm_posting_observer) pcm_posting_observer(endpoint, incoming, kind);
}
#endif
}  // namespace triplebit::detail
