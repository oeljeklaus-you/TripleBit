#include "wal_changes.hpp"
#include "scratch_index_file.hpp"

#include <algorithm>
#include <cstddef>
#include <limits>
#include <stdexcept>

namespace triplebit::detail {

// Internal separators hold the first key of their right child; only leaves
// carry user entries. Leaf links allow scans to advance without a stack.
struct WalChanges::Tree {
    struct Entry { Triple key; std::uint64_t value; };
    struct Page {
        std::uint64_t link = 0;  // leftmost child or the next leaf
        std::uint32_t count = 0;
        std::uint32_t leaf = 1;
        std::array<Entry, 31> entries{};
    };

    // After the 64 inline nodes have charged 8 KiB, a packed medium
    // overlay can live in the same retained allowance; only the large
    // case needs an anonymous scratch file. The temporary promotion
    // overlap fits in the existing 64 KiB disk scratch reserve.
    struct Flat {
        struct Entry { Triple key{}; bool value = false; };
        static constexpr std::size_t capacity = 480;
        std::array<Entry, capacity> entries{};
        std::size_t lower(const Triple& key, std::size_t count) const {
            return std::lower_bound(entries.begin(), entries.begin() + count, key,
                [](const Entry& entry, const Triple& needle) { return entry.key < needle; }) - entries.begin();
        }
    };
    std::unique_ptr<ScratchIndexFile> file;
    std::unique_ptr<Flat> flat;
    std::uint64_t root = 1, pages = 0;
    std::size_t count = 0;

    explicit Tree(bool spilled = false) {
        if (spilled) {
            file = std::make_unique<ScratchIndexFile>();
            append(Page{});
        } else flat = std::make_unique<Flat>();
    }
    Tree(const Tree& other) : root(other.root), pages(other.pages), count(other.count) {
        if (other.flat) flat = std::make_unique<Flat>(*other.flat);
        else {
            file = std::make_unique<ScratchIndexFile>();
            file->copy_from(*other.file, pages * sizeof(Page));
        }
    }
    std::optional<bool> set_flat(const Triple& key, bool inserted) {
        const auto at = flat->lower(key, count);
        if (at < count && flat->entries[at].key == key) {
            const bool previous = flat->entries[at].value;
            flat->entries[at].value = inserted;
            return previous;
        }
        if (count >= Flat::capacity) throw std::logic_error("flat WAL overlay must spill first");
        std::move_backward(flat->entries.begin() + at, flat->entries.begin() + count,
                           flat->entries.begin() + count + 1);
        flat->entries[at] = {key, inserted};
        ++count;
        return std::nullopt;
    }

    Page read(std::uint64_t id) const {
        Page page;
        file->read((id - 1) * sizeof(Page), &page, sizeof(page));
        return page;
    }
    void write(std::uint64_t id, const Page& page) {
        file->write((id - 1) * sizeof(Page), &page, sizeof(page));
    }
    std::uint64_t append(const Page& page) {
        if (pages >= static_cast<std::uint64_t>(std::numeric_limits<off_t>::max()) / sizeof(Page))
            throw std::length_error("WAL overlay scratch file too large");
        write(++pages, page);
        return pages;
    }
    static std::size_t lower(const Page& page, const Triple& key) {
        return std::lower_bound(page.entries.begin(), page.entries.begin() + page.count, key,
            [](const Entry& entry, const Triple& needle) { return entry.key < needle; }) - page.entries.begin();
    }
    static std::size_t branch(const Page& page, const Triple& key) {
        const auto i = lower(page, key);
        return i + (i < page.count && page.entries[i].key == key);
    }
    static std::uint64_t child(const Page& page, std::size_t i) {
        return i == 0 ? page.link : page.entries[i - 1].value;
    }
    static void insert(Page& page, std::size_t i, const Entry& entry) {
        std::move_backward(page.entries.begin() + i, page.entries.begin() + page.count,
                           page.entries.begin() + page.count + 1);
        page.entries[i] = entry;
        ++page.count;
    }
    std::uint64_t leaf_for(const Triple& key, Page& page) const {
        auto id = root;
        for (;;) {
            page = read(id);
            if (page.leaf) return id;
            id = child(page, branch(page, key));
        }
    }

    // Split a full child before descending, so the parent always has room.
    void split(Page& parent, std::size_t slot, std::uint64_t id, Page& left) {
        const auto middle = left.count / 2;
        const auto separator = left.entries[middle];
        const auto first = middle + (left.leaf == 0);
        Page right;
        right.leaf = left.leaf;
        right.link = left.leaf ? left.link : separator.value;
        right.count = left.count - first;
        std::copy_n(left.entries.begin() + first, right.count, right.entries.begin());
        const auto right_id = append(right);
        left.count = middle;
        if (left.leaf) left.link = right_id;
        write(id, left);
        insert(parent, slot, {separator.key, right_id});
    }

    // No dirty or cached page: read the hinted leaf and require the exact
    // previous maximum, rightmost link, valid entry count and strict order.
    // A full leaf or unusable hint must take the ordinary split/descent path.
    bool append_rightmost(std::uint64_t id, const Triple& previous, const Triple& key) {
        if (id == 0 || id > pages || !(previous < key)) return false;
        auto page = read(id);
        if (page.count > page.entries.size() || page.leaf > 1 || page.link > pages)
            throw std::runtime_error("invalid WAL scratch page");
        if (page.leaf != 1 || page.link != 0 || page.count == 0 ||
            page.count == page.entries.size() || page.entries[page.count-1].key != previous)
            return false;
        page.entries[page.count++] = {key, true};
        ++count;
        write(id, page);
        return true;
    }

    template<bool TrackRightmost = false>
    std::optional<bool> set(const Triple& key, bool inserted, std::uint64_t* rightmost = nullptr) {
        if constexpr (TrackRightmost) *rightmost = 0;
        auto id = root;
        auto page = read(id);
        if (page.count == page.entries.size()) {
            Page parent;
            parent.leaf = 0;
            parent.link = id;
            split(parent, 0, id, page);
            root = append(parent);
            id = root;
            page = parent;
        }
        while (!page.leaf) {
            auto slot = branch(page, key);
            auto next_id = child(page, slot);
            auto next = read(next_id);
            if (next.count == next.entries.size()) {
                split(page, slot, next_id, next);
                write(id, page);
                if (key >= page.entries[slot].key) {
                    next_id = page.entries[slot].value;
                    next = read(next_id);
                }
            }
            id = next_id;
            page = next;
        }
        const auto i = lower(page, key);
        if (i < page.count && page.entries[i].key == key) {
            const bool previous = page.entries[i].value != 0;
            if (previous != inserted) {
                page.entries[i].value = inserted;
                write(id, page);
            }
            return previous;
        }
        insert(page, i, {key, inserted});
        ++count;
        write(id, page);
        if constexpr (TrackRightmost) {
            // A freshly inserted known maximum on the actual rightmost
            // leaf, reached through ordinary checked descent.
            if (page.link == 0 && page.entries[page.count-1].key == key)
                *rightmost = id;
        }
        return std::nullopt;
    }
};

std::size_t WalChanges::size() const { return tree_ ? tree_->count : small_.size(); }
std::size_t WalChanges::insert_workspace() const { return size() < inline_limit ? inline_entry_workspace : 0; }

std::optional<bool> WalChanges::find(const Triple& key) const {
    if (!tree_) {
        const auto it = small_.find(key);
        if (it == small_.end()) return {};
        return it->second;
    }
    if (tree_->flat) {
        const auto i = tree_->flat->lower(key, tree_->count);
        if (i == tree_->count || tree_->flat->entries[i].key != key) return {};
        return tree_->flat->entries[i].value;
    }
    Tree::Page page;
    tree_->leaf_for(key, page);
    const auto i = Tree::lower(page, key);
    if (i == page.count || page.entries[i].key != key) return {};
    return page.entries[i].value != 0;
}

std::optional<bool> WalChanges::set(const Triple& key, bool inserted) {
    if (!tree_) {
        auto at = small_.lower_bound(key);
        if (at != small_.end() && at->first == key) {
            const auto previous = at->second;
            at->second = inserted;
            return previous;
        }
        if (small_.size() < inline_limit) {
            small_.emplace_hint(at, key, inserted);
            return std::nullopt;
        }
    }
    static_assert(sizeof(Tree::Flat) + sizeof(Tree) + 128 <= inline_limit * inline_entry_workspace);
    if (!tree_) {
        auto compact = std::make_shared<Tree>();
        for (const auto& [triple, present] : small_)
            compact->flat->entries[compact->count++] = {triple, present};
        tree_ = std::move(compact);
        small_.clear();
    }
    if (tree_->flat) {
        const auto at = tree_->flat->lower(key, tree_->count);
        const bool exists = at < tree_->count && tree_->flat->entries[at].key == key;
        if (exists && tree_->flat->entries[at].value == inserted) return inserted;
        if (exists || tree_->count < Tree::Flat::capacity) {
            if (tree_.use_count() > 1) tree_ = std::make_shared<Tree>(*tree_);
            return tree_->set_flat(key, inserted);
        }
        // Construct the full scratch tree separately. A pinned reader keeps
        // its immutable packed representation, even on a spill or error.
        auto spilled = std::make_shared<Tree>(true);
        for (std::size_t i = 0; i < tree_->count; ++i) {
            const auto& entry = tree_->flat->entries[i];
            spilled->set(entry.key, entry.value);
        }
        tree_ = std::move(spilled);
    } else if (tree_.use_count() > 1) {
        tree_ = std::make_shared<Tree>(*tree_);
    }
    return tree_->set(key, inserted);
}

std::optional<bool> WalChanges::set_ascending(const Triple& key, bool inserted,
                                               AscendingInsertHint& hint) {
    // In particular, do not assume that a hint from a copied overlay is safe.
    if (!hint.active || !inserted || (!hint.last && size() != 0) ||
        (hint.last && !(*hint.last < key)) || (tree_ && tree_.use_count() != 1)) {
        hint.active = false;
        hint.leaf = 0;
        return set(key, inserted);
    }
    std::optional<bool> prior;
    if (tree_ && !tree_->flat && hint.last) {
        if (!tree_->append_rightmost(hint.leaf, *hint.last, key))
            prior = tree_->set<true>(key, inserted, &hint.leaf);
    } else {
        hint.leaf = 0;
        prior = set(key, inserted);
    }
    // An unexpected existing key must preserve the ordinary previous-tag
    // semantics and disable this prefix optimization.
    if (prior) {
        hint.active = false;
        hint.leaf = 0;
    } else hint.last = key;
    return prior;
}

WalChanges::Cursor WalChanges::lower_bound(const Triple& key) const {
    Cursor result;
    if (!tree_) {
        result.small_ = true;
        result.current_ = small_.lower_bound(key);
        result.end_ = small_.end();
    } else {
        result.tree_ = tree_.get();
        if (tree_->flat) {
            result.slot_ = tree_->flat->lower(key, tree_->count);
            result.count_ = tree_->count;
            return result;
        }
        Tree::Page page;
        result.leaf_ = tree_->leaf_for(key, page);
        result.next_leaf_ = page.link;
        result.slot_ = Tree::lower(page, key);
        result.count_ = page.count;
    }
    return result;
}

bool WalChanges::Cursor::next(Triple& key, bool& inserted) {
    if (small_) {
        if (current_ == end_) return false;
        key = current_->first;
        inserted = current_->second;
        ++current_;
        return true;
    }
    if (!tree_) return false;
    if (tree_->flat) {
        if (slot_ == count_) return false;
        const auto& entry = tree_->flat->entries[slot_++];
        key = entry.key;
        inserted = entry.value;
        return true;
    }
    if (slot_ == count_) {
        if (!next_leaf_) return false;
        leaf_ = next_leaf_;
        const auto page = tree_->read(leaf_);
        next_leaf_ = page.link;
        count_ = page.count;
        slot_ = 0;
    }
    Tree::Entry entry;
    const auto offset = (leaf_ - 1) * sizeof(Tree::Page) + offsetof(Tree::Page, entries) + slot_ * sizeof(entry);
    tree_->file->read(offset, &entry, sizeof(entry));
    ++slot_;
    key = entry.key;
    inserted = entry.value != 0;
    return true;
}

}  // namespace triplebit::detail
