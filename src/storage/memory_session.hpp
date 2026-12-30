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
    // Private untimed identity witness. Logical compressed stream/restart
    // elements only, never allocator bytes or process RSS.
    struct BlockSharing {
        std::size_t before_blocks=0, after_blocks=0, before_sealed=0, after_sealed=0, shared_blocks=0;
        std::uint64_t before_stream=0, after_stream=0, shared_stream=0;
        std::uint64_t before_restarts=0, after_restarts=0, shared_restarts=0;
    };
    static BlockSharing inspect_block_sharing(const Store& before, const Store& after);
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_C1_TEST_FAULTS
    enum class C1Fault { Cancel, Allocation };
    static Staged stage_c1_fault(const Store& current, std::istream& request,
                                C1Fault fault, std::size_t after, std::size_t& completed);
#endif
};

}  // namespace triplebit::experimental
