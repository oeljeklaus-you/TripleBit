#pragma once

#include <triplebit.hpp>

#include <memory>
#include <memory_resource>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace triplebit::detail {

// Copies retain their own ID index and share immutable byte ranges in the scratch file.
class WalDictionary {
public:
    std::size_t size() const { return entries_.size(); }
    std::size_t longest() const { return longest_; }
    Id find(std::string_view term) const;
    Id append(std::string_view term);
    void read(Id id, std::pmr::string& value) const;
    bool less(Id left, Id right) const;

private:
    struct Bytes;
    struct Entry {
        std::uint64_t offset;
        std::size_t size;
    };
    std::shared_ptr<Bytes> bytes_;
    std::vector<Entry> entries_;
    std::unordered_multimap<std::size_t, Id> hashes_;
    std::size_t longest_ = 0;
};

}  // namespace triplebit::detail
