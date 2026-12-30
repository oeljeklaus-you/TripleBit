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
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
    // Internal correctness reference only: no owner, version or publication.
    // Both private images are built sequentially from current, then patch-forward.
    enum class PairFault { None, AfterFirst, BeforePatch, AfterBucket };
    struct PairStages { Staged first, second; };
    static PairStages pair_reference(const Store& current, std::string_view first,
                                     std::string_view second, std::stop_token stop,
                                     PairFault fault = PairFault::None);
    static std::string reference_payload(const Store& current);
    static bool reference_incoming_compressed(const Store& current, std::string_view term);
private:
    struct Scope { Id subject, predicate, removed, inserted; };
    struct Draft {
        std::shared_ptr<detail::Graph> graph;
        Store::UpdateResult changes;
        std::optional<Scope> scope;
    };
    static Draft stage_draft(const Store& current, std::istream& request,
                             std::stop_token stop, bool pair, const Scope* peer);
#endif
};

}  // namespace triplebit::experimental
