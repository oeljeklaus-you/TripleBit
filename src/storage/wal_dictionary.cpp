#include "wal_dictionary.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <system_error>
#include <unistd.h>

namespace triplebit::detail {

struct WalDictionary::Bytes {
    std::unique_ptr<std::FILE, decltype(&std::fclose)> file{std::tmpfile(), &std::fclose};
    std::mutex writer;
    off_t end = 0;

    Bytes() {
        if (!file) throw std::system_error(errno, std::generic_category(), "create WAL dictionary scratch file");
    }

    std::uint64_t append(std::string_view term) {
        std::lock_guard guard(writer);
        if (term.size() > static_cast<std::uint64_t>(std::numeric_limits<off_t>::max() - end))
            throw std::length_error("WAL dictionary scratch file too large");
        const auto start = end;
        while (!term.empty()) {
            const auto n = ::pwrite(::fileno(file.get()), term.data(), term.size(), end);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "write WAL dictionary");
            end += n;
            term.remove_prefix(static_cast<std::size_t>(n));
        }
        return static_cast<std::uint64_t>(start);
    }

    void read(std::uint64_t offset, char* data, std::size_t size) const {
        while (size) {
            const auto n = ::pread(::fileno(file.get()), data, size, static_cast<off_t>(offset));
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "read WAL dictionary");
            offset += n;
            data += n;
            size -= static_cast<std::size_t>(n);
        }
    }
};

Id WalDictionary::find(std::string_view term) const {
    const auto [first, last] = hashes_.equal_range(std::hash<std::string_view>{}(term));
    for (auto it = first; it != last; ++it) {
        const auto& entry = entries_[it->second - 1];
        if (entry.size != term.size()) continue;
        std::array<char, 1024> buffer;
        std::size_t pos = 0;
        while (pos < entry.size) {
            const auto n = std::min(buffer.size(), entry.size - pos);
            bytes_->read(entry.offset + pos, buffer.data(), n);
            if (std::memcmp(buffer.data(), term.data() + pos, n) != 0) break;
            pos += n;
        }
        if (pos == entry.size) return it->second;
    }
    return 0;
}

Id WalDictionary::append(std::string_view term) {
    if (entries_.size() >= std::numeric_limits<Id>::max()) throw std::length_error("too many WAL dictionary terms");
    if (!bytes_) bytes_ = std::make_shared<Bytes>();
    entries_.push_back({bytes_->append(term), term.size()});
    const auto id = static_cast<Id>(entries_.size());
    hashes_.emplace(std::hash<std::string_view>{}(term), id);
    longest_ = std::max(longest_, term.size());
    return id;
}

void WalDictionary::read(Id id, std::pmr::string& value) const {
    const auto& entry = entries_.at(id - 1);
    value.resize(entry.size);
    bytes_->read(entry.offset, value.data(), entry.size);
}

bool WalDictionary::less(Id left, Id right) const {
    const auto& a = entries_.at(left - 1);
    const auto& b = entries_.at(right - 1);
    const auto common = std::min(a.size, b.size);
    std::array<char, 1024> x, y;
    for (std::size_t pos = 0; pos < common;) {
        const auto n = std::min(x.size(), common - pos);
        bytes_->read(a.offset + pos, x.data(), n);
        bytes_->read(b.offset + pos, y.data(), n);
        const auto order = std::memcmp(x.data(), y.data(), n);
        if (order != 0) return order < 0;
        pos += n;
    }
    return a.size < b.size;
}

}  // namespace triplebit::detail
