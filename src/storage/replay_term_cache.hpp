#pragma once

#include <triplebit.hpp>

#include <array>
#include <cstdint>
#include <functional>
#include <string_view>

namespace triplebit::detail {

// IDs resolved during one disk replay never change. This fixed scratch is
// confined to that replay; it contains no failed lookups or graph state.
class ReplayTermCache {
public:
    struct Entry {
        std::array<char, 96> key{};
        std::size_t length = 0;
        Id id = 0;

        bool matches(std::string_view term) const {
            return id != 0 && std::string_view(key.data(), length) == term;
        }
    };

    Entry* slot(std::string_view term, bool paired) {
        if (term.size() > slots_.front().key.size()) return nullptr;
        const auto hash = std::hash<std::string_view>{}(term);
        if (!paired) return &slots_[hash % slots_.size()];

        const auto set = hash % (slots_.size() / 2);
        auto& first = slots_[set * 2];
        auto& second = slots_[set * 2 + 1];
        const auto bit = static_cast<std::uint16_t>(1u << set);
        // Check both ways using the exact lexical key. On a miss prefer
        // an unused slot, then the less recently used way in this set.
        auto* chosen = &first;
        if (!first.matches(term)) {
            if (second.matches(term) ||
                (first.id && (!second.id || (recent_ & bit) == 0))) {
                chosen = &second;
            }
        }
        if (chosen == &second) recent_ |= bit;
        else recent_ &= static_cast<std::uint16_t>(~bit);
        return chosen;
    }

private:
    std::array<Entry, 32> slots_{};
    std::uint16_t recent_ = 0;
};

} // namespace triplebit::detail
