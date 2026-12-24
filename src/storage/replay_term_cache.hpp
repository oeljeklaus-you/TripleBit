#pragma once

#include <triplebit.hpp>

#include <array>
#include <cstdint>
#include <functional>
#include <stdexcept>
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
        if (managed_) {
            reset_slots();
            managed_ = false;
        }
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

    // A managed canonical writer can have a small recurrent working set
    // of base IDs plus a stream of new WAL IDs. Global LRU avoids evicting
    // repeatedly used base terms merely because their hashes collide.
    // Hashes are hints only: a hit still requires the complete lexical key.
    Entry* managed_writer_slot(std::string_view term) {
        if (term.size() > slots_.front().key.size()) return nullptr;
        if (!managed_) {
            reset_slots();
            managed_ = true;
        }
        const auto hash = std::hash<std::string_view>{}(term);
        auto& head = buckets_[hash % buckets_.size()];
        // One compact, bounded chain per hash bucket. A hash is only a
        // hint; never return an ID without comparing the full lexical key.
        for (auto node = head; node; node = hash_next_[node-1]) {
            const auto index = node-1;
            if (hashes_[index] == hash && slots_[index].matches(term)) {
                if (node != newest_) {
                    detach(node);
                    push_newest(node);
                }
                return &slots_[index];
            }
        }
        // Exact LRU order is represented by links. No scan for a victim,
        // timestamp increment or counter wrap. Index 0 is the null link;
        // slots are referred to by their one-based integer index.
        std::uint8_t node;
        if (free_) node = free_--;
        else {
            node = oldest_;
            auto* link = &buckets_[hashes_[node-1] % buckets_.size()];
            while (*link && *link != node) link = &hash_next_[*link-1];
            // The chain and list are built exclusively by this cache.
            // A victim always has exactly one chain entry.
            if (*link != node) throw std::logic_error("invalid managed replay cache chain");
            *link = hash_next_[node-1];
            detach(node);
        }
        const auto index = node-1;
        slots_[index].id = 0;
        hashes_[index] = hash;
        hash_next_[index] = head;
        head = node;
        push_newest(node);
        return &slots_[index];
    }

private:
    void reset_slots() {
        for (auto& slot : slots_) slot.id = 0;
        recent_ = 0;
        buckets_.fill(0);
        free_ = static_cast<std::uint8_t>(slots_.size());
        newest_ = oldest_ = 0;
    }
    void detach(std::uint8_t node) {
        const auto index = node-1;
        const auto newer = newer_[index], older = older_[index];
        if (newer) older_[newer-1] = older;
        else newest_ = older;
        if (older) newer_[older-1] = newer;
        else oldest_ = newer;
    }
    void push_newest(std::uint8_t node) {
        newer_[node-1] = 0;
        older_[node-1] = newest_;
        if (newest_) newer_[newest_-1] = node;
        else oldest_ = node;
        newest_ = node;
    }
    std::array<Entry, 32> slots_{};
    std::uint16_t recent_ = 0;
    std::array<std::size_t, 32> hashes_{};
    std::array<std::uint8_t, 32> buckets_{}, hash_next_{}, newer_{}, older_{};
    std::uint8_t free_ = 32, newest_ = 0, oldest_ = 0;
    bool managed_ = false;
};

} // namespace triplebit::detail
