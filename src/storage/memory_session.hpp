#pragma once

#include <triplebit.hpp>

namespace triplebit::experimental {

// Internal CLI preview only: immutable eager generations, not a durable Store
// transaction. Caller serializes access and decides when to publish a stage.
class MemorySession {
public:
    enum class PostingPath { Unchanged, Full, Incremental, RequestedCap, EndpointCap };
    struct Staged {
        Store store;
        Store::UpdateResult changes;
        PostingPath posting_path = PostingPath::Unchanged;
    };
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop,
                        bool incremental_postings = false);
};

}  // namespace triplebit::experimental
