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
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
                        , bool share_dictionary = false
#endif
                        );
};

}  // namespace triplebit::experimental
