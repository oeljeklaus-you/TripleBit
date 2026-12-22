#pragma once

#include "triplebit.hpp"
#include "storage/recovery_test.hpp"

#include <algorithm>
#include <array>
#include <string_view>
#include <utility>

namespace triplebit::detail {

// Query-owned lexical views must remain valid during this memo's lifetime.
// Use one memo per immutable graph and one planning invocation; the
// caller's lookup handles canonicalization and any graph-local blank scope.
class ConstantLookup {
public:
    template<class Lookup>
    Id get(std::string_view key, bool enabled, Lookup&& lookup) {
        if (enabled) {
            const auto end = entries_.begin() + count_;
            const auto entry = std::find_if(entries_.begin(), end, [&](const auto& item) {
                return item.first == key;
            });
            if (entry != end) {
                observe_recovery_stage(RecoveryStage::DiskConstantReuse);
                return entry->second;
            }
            observe_recovery_stage(RecoveryStage::DiskConstantLookup);
        }
        const auto id = lookup(key);
        if (enabled && count_ < entries_.size()) entries_[count_++] = {key, id};
        return id;
    }

private:
    std::array<std::pair<std::string_view, Id>, 16> entries_{};
    std::size_t count_ = 0;
};
static_assert(sizeof(ConstantLookup) <= 512);

} // namespace triplebit::detail
