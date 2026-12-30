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
    // Private, untimed diagnostic: address identity of live encoded Bucket
    // owners and logical encoded vector element bytes, not allocator/RSS.
    struct BucketSharing {
        std::size_t previous_buckets = 0, current_buckets = 0;
        std::size_t previous_sealed = 0, current_sealed = 0;
        std::size_t shared_payloads = 0;
        std::uint64_t previous_rows = 0, shared_rows = 0;
        std::uint64_t previous_encoded_bytes = 0, shared_encoded_bytes = 0;
    };
    static BucketSharing inspect_bucket_sharing(const Store& previous, const Store& current);
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop);
};

}  // namespace triplebit::experimental
