#pragma once

#include <triplebit.hpp>

#include <array>
#include <map>
#include <memory>
#include <optional>

namespace triplebit::detail {

using Triple = std::array<Id, 3>;

// The latest insert/delete tag per triple, ordered by subject, predicate, object.
class WalChanges {
    using Small = std::map<Triple, bool>;
    struct Tree;
public:
    class Cursor {
    public:
        bool next(Triple& key, bool& inserted);
    private:
        friend class WalChanges;
        Small::const_iterator current_, end_;
        const Tree* tree_ = nullptr;
        std::uint64_t leaf_ = 0, next_leaf_ = 0;
        std::size_t slot_ = 0, count_ = 0;
        bool small_ = false;
    };

    std::size_t size() const;
    std::size_t insert_workspace() const;
    // Upper bound for a new ordered scratch index with this many unique keys.
    static constexpr std::size_t ordering_workspace(std::size_t entries) {
        return (entries < inline_limit ? entries : inline_limit) * inline_entry_workspace;
    }
    std::optional<bool> find(const Triple& key) const;
    // Return the prior tag. An identical tag leaves the value unchanged.
    std::optional<bool> set(const Triple& key, bool inserted);
    // Private initial checkpoint replay may carry a small hint for a strictly
    // increasing insert prefix. Never shared across overlays or readers.
    struct AscendingInsertHint {
        std::optional<Triple> last;
        std::uint64_t leaf = 0;
        bool active = true;
    };
    std::optional<bool> set_ascending(const Triple& key, bool inserted, AscendingInsertHint& hint);
    Cursor lower_bound(const Triple& key) const;

private:
    static constexpr std::size_t inline_limit = 64;
    static constexpr std::size_t inline_entry_workspace = 128;
    Small small_;
    std::shared_ptr<Tree> tree_;
};

}  // namespace triplebit::detail
