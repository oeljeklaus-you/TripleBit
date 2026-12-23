#pragma once

#include "retrieval/index_file.hpp"
#include "triplebit.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>
#include <sys/stat.h>

namespace triplebit::detail::receipt_page {

// Immutable receipt leaf. Managed catalog callers supply the pinned catalog's
// checksum instead of trusting the leaf's own trailer.
constexpr std::string_view magic = "TBRCPT01";
constexpr std::size_t capacity = 32;
constexpr std::size_t file_limit = 8192;
constexpr std::size_t version_limit = 41;
static_assert(magic.size() + 1 + capacity * (32 + 64 + 2 * (1 + version_limit) + 16)
              + index_file::checksum_size <= file_limit);

struct Entry {
    std::string id;
    DatasetStore::RecordedWrite receipt;
};

[[noreturn]] inline void invalid() {
    throw std::runtime_error("invalid receipt leaf");
}

inline bool hex(std::string_view value, std::size_t size) {
    return value.size() == size && value.find_first_not_of("0123456789abcdef") == value.npos;
}

inline bool version(std::string_view value) {
    if (value.size() > version_limit) return false;
    const auto dash = value.find('-');
    return dash != value.npos && dash != 0 && dash + 1 < value.size() &&
        value.substr(0, dash).find_first_not_of("0123456789") == value.npos &&
        value.substr(dash + 1).find_first_not_of("0123456789") == value.npos;
}

inline void check_fields(std::string_view id, std::string_view digest, std::string_view previous,
                         std::string_view committed, std::string_view prior) {
    if (!hex(id, 32) || !hex(digest, 64) || id <= prior ||
        !version(previous) || !version(committed) || previous == committed) invalid();
}

inline void check(const Entry& row, std::string_view prior) {
    check_fields(row.id, row.receipt.digest, row.receipt.previous_version, row.receipt.committed_version, prior);
}

struct Blob {
    std::string bytes;
    std::string checksum;
};

inline Blob seal(const std::vector<Entry>& entries) {
    if (entries.empty() || entries.size() > capacity) invalid();
    std::string payload(magic);
    payload.push_back(static_cast<char>(entries.size()));
    const auto put_version = [&](std::string_view v) {
        payload.push_back(static_cast<char>(v.size()));
        payload.append(v);
    };
    const auto put_u64 = [&](std::uint64_t value) {
        for (unsigned i = 0; i < 8; ++i) payload.push_back(static_cast<char>((value >> (i * 8)) & 0xff));
    };
    std::string_view prior;
    for (const auto& row : entries) {
        check(row, prior);
        payload.append(row.id);
        payload.append(row.receipt.digest);
        put_version(row.receipt.previous_version);
        put_version(row.receipt.committed_version);
        put_u64(row.receipt.changes.deleted);
        put_u64(row.receipt.changes.inserted);
        prior = row.id;
    }
    const auto checksum = index_file::sha256(payload);
    payload.append(checksum);
    return {std::move(payload), checksum};
}

struct EntryView {
    std::string_view id, digest, previous, committed;
    Store::UpdateResult changes;
    DatasetStore::RecordedWrite receipt() const {
        return {std::string(digest), std::string(previous), std::string(committed), changes};
    }
};

// Both full materialization and point lookup share the same strict parser.
// Views remain valid only while the supplied bytes are alive.
template<class Visit> inline void scan(std::string_view bytes, std::string_view expected, Visit&& visit) {
    if (!hex(expected, index_file::checksum_size) || bytes.size() > file_limit ||
        bytes.size() < magic.size() + 1 + index_file::checksum_size) invalid();
    auto body = bytes.substr(0, bytes.size() - index_file::checksum_size);
    if (!body.starts_with(magic) || bytes.substr(body.size()) != expected ||
        index_file::sha256(body) != expected) invalid();
    body.remove_prefix(magic.size());
    const auto take = [&](std::size_t n) {
        if (n > body.size()) invalid();
        auto value = body.substr(0, n);
        body.remove_prefix(n);
        return value;
    };
    const auto get_version = [&] {
        const auto n = static_cast<unsigned char>(take(1)[0]);
        if (n > version_limit) invalid();
        return take(n);
    };
    const auto get_u64 = [&] {
        std::uint64_t value = 0;
        const auto raw = take(8);
        for (unsigned i = 0; i < 8; ++i)
            value |= std::uint64_t(static_cast<unsigned char>(raw[i])) << (i * 8);
        return value;
    };
    const auto count = static_cast<unsigned char>(take(1)[0]);
    if (count == 0 || count > capacity) invalid();
    std::string_view prior;
    for (unsigned i = 0; i < count; ++i) {
        EntryView row{take(32), take(64), get_version(), get_version(), {get_u64(), get_u64()}};
        check_fields(row.id, row.digest, row.previous, row.committed, prior);
        visit(row, i, count);
        prior = row.id;
    }
    if (!body.empty()) invalid();
}

inline std::vector<Entry> open(std::string_view bytes, std::string_view expected) {
    std::vector<Entry> entries;
    scan(bytes, expected, [&](const EntryView& row, unsigned i, unsigned count) {
        if (i == 0) entries.reserve(count);
        entries.push_back({std::string(row.id), row.receipt()});
    });
    return entries;
}

// Parent directory and name selection belong to the future catalog owner.
// All candidate files must already have passed seal() before publication.
inline std::string publish(const std::filesystem::path& path, const std::vector<Entry>& entries) {
    auto blob = seal(entries);
    index_file::publish_index(path, blob.bytes, "receipt-leaf");
    return blob.checksum;
}

template<class Read> inline auto read_leaf_bytes(const std::filesystem::path& path, Read&& read) {
    const int fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) index_file::index_io("open receipt leaf");
    struct Handle { int fd; ~Handle() { ::close(fd); } } handle{fd};
    struct stat info {};
    if (::fstat(fd, &info) != 0) index_file::index_io("stat receipt leaf");
    if (!S_ISREG(info.st_mode) || info.st_size <= 0 ||
        info.st_size > static_cast<off_t>(file_limit)) invalid();
    std::array<char, file_limit + 1> bytes{};
    std::size_t used = 0;
    while (used < bytes.size()) {
        const auto n = ::read(fd, bytes.data() + used, bytes.size() - used);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) index_file::index_io("read receipt leaf");
        if (n == 0) break;
        used += static_cast<std::size_t>(n);
    }
    if (used != static_cast<std::size_t>(info.st_size)) invalid();
    return read(std::string_view{bytes.data(), used});
}

inline std::vector<Entry> load(const std::filesystem::path& path, std::string_view checksum) {
    return read_leaf_bytes(path, [&](std::string_view bytes) { return open(bytes, checksum); });
}

// The reference parser checks checksum, every entry and catalog range.
// A validation-only caller need not allocate any owned receipt strings.
template<class Visit> inline void scan_referenced(std::string_view bytes, std::string_view checksum,
    std::size_t expected_count, std::string_view first, std::string_view last, Visit&& visit) {
    scan(bytes, checksum, [&](const EntryView& row, unsigned i, unsigned count) {
        if (count != expected_count || (i == 0 && row.id != first) ||
            (i + 1 == count && row.id != last)) invalid();
        visit(row);
    });
}

inline void verify(const std::filesystem::path& path, std::string_view checksum,
                   std::size_t expected_count, std::string_view first, std::string_view last) {
    read_leaf_bytes(path, [&](std::string_view bytes) {
        scan_referenced(bytes, checksum, expected_count, first, last, [](const EntryView&) {});
    });
}

// Only the single matching row owns strings; absence never bypasses
// validation of the entire immutable leaf.
inline std::optional<DatasetStore::RecordedWrite> lookup(
    const std::filesystem::path& path, std::string_view checksum, std::string_view id,
    std::size_t expected_count, std::string_view first, std::string_view last) {
    if (!hex(id, 32)) throw std::invalid_argument("invalid receipt ID");
    return read_leaf_bytes(path, [&](std::string_view bytes) {
        std::optional<DatasetStore::RecordedWrite> found;
        scan_referenced(bytes, checksum, expected_count, first, last, [&](const EntryView& row) {
            if (row.id == id) found = row.receipt();
        });
        return found;
    });
}

inline std::optional<DatasetStore::RecordedWrite> find(const std::vector<Entry>& entries, std::string_view id) {
    if (!hex(id, 32)) throw std::invalid_argument("invalid receipt ID");
    const auto it = std::lower_bound(entries.begin(), entries.end(), id,
        [](const Entry& entry, std::string_view key) { return entry.id < key; });
    if (it == entries.end() || it->id != id) return std::nullopt;
    return it->receipt;
}

}  // namespace triplebit::detail::receipt_page
