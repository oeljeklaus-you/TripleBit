#pragma once

#include <triplebit.hpp>

namespace triplebit::detail { struct UpdateOperation; }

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

private:
    static std::optional<Staged> try_siga_stage(
        const Store& current, const std::vector<detail::UpdateOperation>& operations,
        const std::stop_token& stop);
};

}  // namespace triplebit::experimental
