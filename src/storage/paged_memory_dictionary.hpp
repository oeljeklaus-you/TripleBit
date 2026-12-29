#pragma once

// Experimental internal directory for immutable volatile generations.
// Every graph holds its own page-pointer spine and 64 shard pointers.  A
// private writer detaches only the append page and lexical shard it touches.
// Nothing about the persisted term sequence, IDs, or snapshot format changes.
#include <triplebit.hpp>

#include <array>
#include <functional>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace triplebit::detail {

class PagedMemoryDictionary {
    static constexpr std::size_t page_terms = 128;
    static constexpr std::size_t shard_count = 64;
    static_assert((shard_count & (shard_count - 1)) == 0);
    using Page = std::vector<std::string>;
    struct Hash {
        using is_transparent = void;
        std::size_t operator()(std::string_view text) const {
            return std::hash<std::string_view>{}(text);
        }
    };
    using Index = std::unordered_map<std::string, Id, Hash, std::equal_to<>>;
    std::vector<std::shared_ptr<Page>> pages_;
    std::array<std::shared_ptr<Index>, shard_count> shards_{};
    std::size_t size_ = 0;

    static std::size_t shard_for(std::string_view term) {
        return Hash{}(term) & (shard_count - 1);
    }

public:
    PagedMemoryDictionary() {
        auto first = std::make_shared<Page>();
        first->reserve(page_terms);
        first->emplace_back(); // ID 0 is reserved and never in the hash index.
        pages_.push_back(std::move(first));
        size_ = 1;
    }

    std::size_t size() const noexcept { return size_; }
    const std::string& term(std::size_t id) const {
        return (*pages_[id / page_terms])[id % page_terms];
    }
    Id lookup(std::string_view term) const {
        const auto& shard = shards_[shard_for(term)];
        if (!shard) return 0;
        const auto found = shard->find(term);
        return found == shard->end() ? 0 : found->second;
    }

    Id intern(const std::string& term) {
        if (const auto found = lookup(term)) return found;
        if (size_ > std::numeric_limits<Id>::max() ||
            size_ == std::numeric_limits<std::size_t>::max())
            throw std::length_error("32-bit dictionary ID space exhausted");
        const auto id = static_cast<Id>(size_);
        const auto page_index = size_ / page_terms;
        const auto shard_index = shard_for(term);
        const bool new_page = page_index == pages_.size();
        // Inspect uniqueness before making a local owning copy. Only the
        // unpublished directory is mutable. MemorySession retains its source
        // Store throughout staging, so source-owned pages/shards stay shared
        // until publication; a count of one is a private-stage allocation,
        // not a general synchronization rule for shared_ptr or weak_ptr.
        auto page = new_page ? std::make_shared<Page>() :
            (pages_[page_index].use_count() == 1 ? pages_[page_index] :
                std::make_shared<Page>(*pages_[page_index]));
        const auto& stored_shard = shards_[shard_index];
        auto shard = !stored_shard ? std::make_shared<Index>() :
            (stored_shard.use_count() == 1 ? stored_shard : std::make_shared<Index>(*stored_shard));
        // Allocate everything that can grow before installing the pair.
        // Existing pages never exceed page_terms entries; vector capacity
        // is restored to the fixed cap on a detached append page.
        page->reserve(page_terms);
        if (new_page) {
            // Geometric growth of the pointer spine, still bounded by its
            // maximum representable size. Keep the page itself private.
            if (pages_.size() == pages_.capacity()) {
                const auto capacity = pages_.capacity();
                const auto doubled = capacity <= pages_.max_size() / 2 ?
                    capacity * 2 : pages_.max_size();
                if (doubled <= capacity) throw std::length_error("volatile dictionary page spine exhausted");
                pages_.reserve(doubled);
            }
        }
        std::string value(term);
        const auto [entry, inserted] = shard->emplace(value, id);
        if (!inserted) throw std::logic_error("duplicate volatile dictionary key");
        // Keep paired lexical-to-ID and ID-to-lexical updates atomic even
        // inside a private stage. Invariant remains intact on a throw.
        try {
            page->push_back(std::move(value));
        } catch (...) {
            shard->erase(entry);
            throw;
        }
        // No allocation after this point; page spine capacity and the new
        // page's capacity were ensured above.
        if (new_page) pages_.push_back(std::move(page));
        else pages_[page_index] = std::move(page);
        shards_[shard_index] = std::move(shard);
        ++size_;
        return id;
    }
};

} // namespace triplebit::detail
