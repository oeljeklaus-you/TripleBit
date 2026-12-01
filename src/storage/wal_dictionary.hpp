#pragma once

#include <triplebit.hpp>

#include <memory>
#include <memory_resource>
#include <string>
#include <string_view>
#include <vector>

namespace triplebit::detail {

// Views share the index until the next write. Term bytes are append-only.
class WalDictionary {
public:
    // Preserve the small-update budget; once spilled, index workspace stays fixed.
    static constexpr std::size_t inline_limit = 64;
    std::size_t append_workspace() const { return size() < inline_limit ? 128 : 0; }
    std::size_t size() const;
    std::size_t longest() const { return longest_; }
    Id find(std::string_view term) const;
    Id append(std::string_view term);
    void read(Id id, std::pmr::string& value) const;
    bool less(Id left, Id right) const;

private:
    struct Bytes;
    struct Entry {
        std::uint64_t offset, size, hash;
    };
    struct Index;
    Entry entry(Id id) const;
    std::vector<Entry> small_;
    std::shared_ptr<Bytes> bytes_;
    std::shared_ptr<Index> index_;
    std::size_t longest_ = 0;
};

}  // namespace triplebit::detail
