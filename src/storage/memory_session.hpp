#pragma once

#include <triplebit.hpp>

namespace triplebit::experimental {

// Internal CLI preview only: immutable eager generations, not a durable Store
// transaction. Caller serializes access and decides when to publish a stage.
class MemorySession {
public:
    struct Staged {
        Store store;
        Store::UpdateResult changes;
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
    // Untimed exact legacy-byte witness, not allocator bytes or speed.
    struct BkrProof {
        std::size_t blocks=0,relative_blocks=0;
        std::uint64_t stream_bytes=0,legacy_bytes=0,restart_bytes=0;
    };
    static BkrProof verify_bkr_legacy_roundtrip(const Store& current, const Store& reopened);
#endif
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop);
};

}  // namespace triplebit::experimental
