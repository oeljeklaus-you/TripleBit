#include "wal_dictionary.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <functional>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <system_error>
#include <unistd.h>

namespace triplebit::detail {
namespace {

// These anonymous files are private to the process. Only WAL batches use the persistent wire format.
class DictionaryFile {
public:
    DictionaryFile() {
        if (!file_) throw std::system_error(errno, std::generic_category(), "create WAL dictionary scratch file");
    }

    void resize(std::uint64_t size) {
        if (::ftruncate(::fileno(file_.get()), static_cast<off_t>(size)) != 0)
            throw std::system_error(errno, std::generic_category(), "size WAL dictionary index");
    }

    void write(std::uint64_t offset, const void* source, std::size_t size) {
        const auto* data = static_cast<const char*>(source);
        while (size) {
            const auto n = ::pwrite(::fileno(file_.get()), data, size, static_cast<off_t>(offset));
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "write WAL dictionary");
            offset += n;
            data += n;
            size -= static_cast<std::size_t>(n);
        }
    }

    void read(std::uint64_t offset, void* destination, std::size_t size) const {
        auto* data = static_cast<char*>(destination);
        while (size) {
            const auto n = ::pread(::fileno(file_.get()), data, size, static_cast<off_t>(offset));
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "read WAL dictionary");
            offset += n;
            data += n;
            size -= static_cast<std::size_t>(n);
        }
    }

    void copy_from(const DictionaryFile& source, std::uint64_t size) {
        std::array<char, 4096> buffer;
        for (std::uint64_t offset = 0; offset < size;) {
            const auto n = std::min<std::uint64_t>(buffer.size(), size - offset);
            source.read(offset, buffer.data(), n);
            write(offset, buffer.data(), n);
            offset += n;
        }
    }

private:
    std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};
};

}  // namespace

struct WalDictionary::Bytes {
    DictionaryFile file;
    std::mutex writer;
    std::uint64_t end = 0;

    std::uint64_t append(std::string_view term) {
        std::lock_guard guard(writer);
        if (term.size() > static_cast<std::uint64_t>(std::numeric_limits<off_t>::max()) - end)
            throw std::length_error("WAL dictionary scratch file too large");
        const auto start = end;
        file.write(end, term.data(), term.size());
        end += term.size();
        return start;
    }
};

// IDs address fixed-width records. A separate, at most 75% full table maps
// term hashes to candidate IDs; the caller verifies spelling on a hash match.
struct WalDictionary::Index {
    DictionaryFile records, slots;
    std::uint64_t capacity = 2 * inline_limit;
    std::size_t count = 0;

    Index() { slots.resize(capacity * sizeof(Id)); }
    Index(const Index& other) : capacity(other.capacity), count(other.count) {
        records.copy_from(other.records, std::uint64_t{count} * sizeof(Entry));
        slots.copy_from(other.slots, capacity * sizeof(Id));
    }

    Entry entry(Id id) const {
        if (id == 0 || id > count) throw std::out_of_range("invalid WAL term ID");
        Entry value;
        records.read(std::uint64_t{id - 1} * sizeof(value), &value, sizeof(value));
        return value;
    }

    Id slot(std::uint64_t at) const {
        Id id;
        slots.read(at * sizeof(id), &id, sizeof(id));
        return id;
    }

    void place(std::uint64_t hash, Id id) {
        auto at = hash % capacity;
        while (slot(at)) at = (at + 1) % capacity;
        slots.write(at * sizeof(id), &id, sizeof(id));
    }

    Id add(const Entry& value) {
        if (count >= std::numeric_limits<Id>::max()) throw std::length_error("too many WAL dictionary terms");
        if (count == capacity - capacity / 4) {
            DictionaryFile empty;
            empty.resize(2 * capacity * sizeof(Id));
            slots = std::move(empty);
            capacity *= 2;
            for (std::uint64_t i = 1; i <= count; ++i) {
                const auto id = static_cast<Id>(i);
                place(entry(id).hash, id);
            }
        }
        const auto id = static_cast<Id>(count + 1);
        records.write(std::uint64_t{count} * sizeof(value), &value, sizeof(value));
        place(value.hash, id);
        ++count;
        return id;
    }
};

std::size_t WalDictionary::size() const { return index_ ? index_->count : small_.size(); }

WalDictionary::Entry WalDictionary::entry(Id id) const {
    return index_ ? index_->entry(id) : small_.at(id - 1);
}

Id WalDictionary::find(std::string_view term) const {
    if (size() == 0) return 0;
    const auto hash = std::hash<std::string_view>{}(term);
    const auto matches = [&](const Entry& candidate) {
        if (candidate.hash != hash || candidate.size != term.size()) return false;
        std::array<char, 1024> buffer;
        for (std::size_t pos = 0; pos < term.size();) {
            const auto n = std::min(buffer.size(), term.size() - pos);
            bytes_->file.read(candidate.offset + pos, buffer.data(), n);
            if (std::memcmp(buffer.data(), term.data() + pos, n) != 0) return false;
            pos += n;
        }
        return true;
    };
    if (!index_) {
        for (std::size_t i = 0; i < small_.size(); ++i) {
            if (matches(small_[i])) return static_cast<Id>(i + 1);
        }
        return 0;
    }
    for (auto at = std::uint64_t{hash} % index_->capacity;; at = (at + 1) % index_->capacity) {
        const auto id = index_->slot(at);
        if (!id || matches(index_->entry(id))) return id;
    }
}

Id WalDictionary::append(std::string_view term) {
    if (!bytes_) bytes_ = std::make_shared<Bytes>();
    const Entry value{bytes_->append(term), term.size(), std::hash<std::string_view>{}(term)};
    longest_ = std::max(longest_, term.size());
    if (!index_ && small_.size() < inline_limit) {
        small_.push_back(value);
        return static_cast<Id>(small_.size());
    }
    if (!index_) {
        auto spilled = std::make_shared<Index>();
        for (const auto& item : small_) spilled->add(item);
        index_ = std::move(spilled);
        std::vector<Entry>().swap(small_);
    } else if (index_.use_count() > 1) {
        index_ = std::make_shared<Index>(*index_);
    }
    return index_->add(value);
}

void WalDictionary::read(Id id, std::pmr::string& value) const {
    const auto record = entry(id);
    value.resize(record.size);
    bytes_->file.read(record.offset, value.data(), value.size());
}

bool WalDictionary::less(Id left, Id right) const {
    const auto a = entry(left);
    const auto b = entry(right);
    const auto common = std::min(a.size, b.size);
    std::array<char, 1024> x, y;
    for (std::uint64_t pos = 0; pos < common;) {
        const auto n = std::min<std::uint64_t>(x.size(), common - pos);
        bytes_->file.read(a.offset + pos, x.data(), n);
        bytes_->file.read(b.offset + pos, y.data(), n);
        const auto order = std::memcmp(x.data(), y.data(), n);
        if (order != 0) return order < 0;
        pos += n;
    }
    return a.size < b.size;
}

}  // namespace triplebit::detail
