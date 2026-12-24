#pragma once

#include "storage/receipt_page.hpp"

#include <algorithm>
#include <array>
#include <functional>
#include <set>
#include <span>
#include <stop_token>

namespace triplebit::detail::receipt_archive {

namespace page = receipt_page;
namespace fs = std::filesystem;

// A bounded, immutable, content-addressed cold segment. The caller must
// durably bind its checksum in a protected catalog before it is authoritative.
// This component does not change HEAD or free active receipt capacity.
constexpr std::string_view magic = "TBRCAR01";
constexpr std::size_t max_entries = 4096;
constexpr std::size_t max_pages = (max_entries + page::capacity - 1) / page::capacity;
constexpr std::size_t ref_bytes = 32 + 32 + index_file::checksum_size + 4;
constexpr std::size_t file_limit = magic.size() + 4 + page::version_limit + 8
    + max_pages * ref_bytes + index_file::checksum_size;
constexpr std::size_t max_segments = 64; // Explicit bounded prototype; no automatic eviction.

struct Ref {
    std::string first;
    std::string last;
    std::string checksum;
    std::size_t count;
};

struct Manifest {
    std::string source_version;
    std::size_t count;
    std::vector<Ref> pages;
};

[[noreturn]] inline void invalid() {
    throw std::runtime_error("invalid cold receipt segment");
}

inline void check_stop(std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("cold receipt segment operation cancelled");
}

inline fs::path manifest_path(const fs::path& root, std::string_view checksum) {
    if (!page::hex(checksum, index_file::checksum_size)) invalid();
    return root / ("cold-receipt-segment-" + std::string(checksum) + ".tbr");
}

inline fs::path leaf_path(const fs::path& root, std::string_view checksum) {
    if (!page::hex(checksum, index_file::checksum_size)) invalid();
    return root / ("cold-receipt-leaf-" + std::string(checksum) + ".tbp");
}

inline void check_ref(std::string_view first, std::string_view last, std::string_view checksum,
                      std::size_t count, std::string_view prior, std::size_t expected) {
    if (!page::hex(first, 32) || !page::hex(last, 32) ||
        !page::hex(checksum, index_file::checksum_size) || first <= prior ||
        first > last || count != expected || ((first == last) != (count == 1))) invalid();
}

inline void check_manifest_header(std::string_view source, std::size_t count, std::size_t pages) {
    if (!page::version(source) || count == 0 || count > max_entries ||
        pages != (count + page::capacity - 1) / page::capacity) invalid();
}

inline void check_manifest(const Manifest& m) {
    check_manifest_header(m.source_version, m.count, m.pages.size());
    std::size_t total = 0;
    std::string_view prior;
    for (const auto& p : m.pages) {
        check_ref(p.first, p.last, p.checksum, p.count, prior, std::min(page::capacity, m.count - total));
        total += p.count;
        prior = p.last;
    }
    if (total != m.count) invalid();
}

inline page::Blob seal_manifest(const Manifest& m) {
    check_manifest(m);
    std::string bytes(magic);
    index_file::append_term(bytes, m.source_version);
    index_file::append_number(bytes, m.count);
    index_file::append_number(bytes, m.pages.size());
    for (const auto& p : m.pages) {
        bytes.append(p.first);
        bytes.append(p.last);
        bytes.append(p.checksum);
        index_file::append_number(bytes, p.count);
    }
    auto digest = index_file::sha256(bytes);
    bytes.append(digest);
    return {std::move(bytes), std::move(digest)};
}

struct RefView {
    std::string_view first, last, checksum;
    std::size_t count;
};

// Both materialized inspection and sparse lookup verify every manifest field.
// Views are used only while the checked buffer is alive.
template<class Header, class Visit>
inline void scan_manifest(std::string_view bytes, std::string_view expected_digest,
                          Header&& header, Visit&& visit) {
    if (!page::hex(expected_digest, index_file::checksum_size) ||
        bytes.size() > file_limit || bytes.size() < magic.size() + index_file::checksum_size)
        invalid();
    const auto body = bytes.substr(0, bytes.size() - index_file::checksum_size);
    if (!body.starts_with(magic) || bytes.substr(body.size()) != expected_digest ||
        index_file::sha256(body) != expected_digest) invalid();
    index_file::IndexInput in{body.substr(magic.size()), "cold receipt manifest"};
    const auto take = [&](std::size_t length) {
        if (length > in.pending.size()) invalid();
        auto value = in.pending.substr(0, length);
        in.pending.remove_prefix(length);
        return value;
    };
    const auto source = take(in.number());
    const auto count = in.number();
    const auto n = in.count(ref_bytes);
    if (n > max_pages || in.pending.size() != n * ref_bytes) invalid();
    check_manifest_header(source, count, n);
    header(source, count, n);
    std::size_t total = 0;
    std::string_view prior;
    for (std::size_t i = 0; i < n; ++i) {
        const RefView p{take(32), take(32), take(index_file::checksum_size), in.number()};
        check_ref(p.first, p.last, p.checksum, p.count, prior, std::min(page::capacity, count - total));
        visit(p);
        total += p.count;
        prior = p.last;
    }
    if (total != count || !in.pending.empty()) invalid();
}

inline Manifest open_manifest(std::string_view bytes, std::string_view expected_digest) {
    Manifest m{};
    scan_manifest(bytes, expected_digest,
        [&](std::string_view source, std::size_t count, std::size_t n) {
            m.source_version = source; m.count = count; m.pages.reserve(n);
        }, [&](const RefView& p) {
            m.pages.push_back({std::string(p.first), std::string(p.last), std::string(p.checksum), p.count});
        });
    return m;
}

template<class Read>
inline auto read_open_manifest(int fd, Read&& read) {
    if (fd < 0) index_file::index_io("open cold receipt manifest");
    struct Handle { int fd; ~Handle() { ::close(fd); } } handle{fd};
    struct stat info {};
    if (::fstat(fd, &info) != 0) index_file::index_io("stat cold receipt manifest");
    if (!S_ISREG(info.st_mode) || info.st_size <= 0 ||
        info.st_size > static_cast<off_t>(file_limit)) invalid();
    std::array<char, file_limit + 1> bytes;
    std::size_t used = 0;
    while (used < bytes.size()) {
        const auto n = ::read(fd, bytes.data() + used, bytes.size() - used);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) index_file::index_io("read cold receipt manifest");
        if (n == 0) break;
        used += static_cast<std::size_t>(n);
    }
    if (used != static_cast<std::size_t>(info.st_size)) invalid();
    return read(std::string_view(bytes.data(), used));
}

template<class Read>
inline auto read_manifest_bytes(const fs::path& root, std::string_view digest, Read&& read) {
    auto path = manifest_path(root, digest);
    return read_open_manifest(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                              std::forward<Read>(read));
}

template<class Read>
inline auto read_manifest_at(int root_fd, std::string_view digest, Read&& read) {
    if (!page::hex(digest, index_file::checksum_size)) invalid();
    constexpr std::string_view prefix = "cold-receipt-segment-", suffix = ".tbr";
    std::array<char, prefix.size() + index_file::checksum_size + suffix.size() + 1> file{};
    std::copy(prefix.begin(), prefix.end(), file.begin());
    std::copy(digest.begin(), digest.end(), file.begin() + prefix.size());
    std::copy(suffix.begin(), suffix.end(), file.begin() + prefix.size() + digest.size());
    return read_open_manifest(::openat(root_fd, file.data(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                              std::forward<Read>(read));
}

inline Manifest read_manifest(const fs::path& root, std::string_view digest) {
    return read_manifest_bytes(root, digest, [&](std::string_view bytes) {
        return open_manifest(bytes, digest);
    });
}

inline std::vector<page::Entry> read_leaf(const fs::path& root, const Ref& ref) {
    auto rows = page::load(leaf_path(root, ref.checksum), ref.checksum);
    if (rows.size() != ref.count || rows.front().id != ref.first || rows.back().id != ref.last)
        invalid();
    return rows;
}

// Only a cooperating, immutable segment store is supported. A file from
// an interrupted prior stage can be reused after its expected digest and
// structure are verified. Never replace a previously published name.
inline void create_or_reuse(const fs::path& path, std::string_view bytes, std::string_view kind) {
    try {
        index_file::publish_index(path, bytes, kind);
    } catch (const std::system_error& e) {
        if (e.code() != std::error_code(EEXIST, std::generic_category())) throw;
        // The caller reopens and verifies the content-addressed object below.
    }
}

inline void sync_root(const fs::path& root) {
    const int fd = ::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd < 0) index_file::index_io("open cold receipt directory");
    const auto result = ::fsync(fd);
    const auto saved = errno;
    ::close(fd);
    if (result != 0) { errno = saved; index_file::index_io("sync cold receipt directory"); }
}

// Stage an exact, already sorted bounded set. Pass the pinned live version;
// it is bound into the segment digest but is not independently authenticated
// until the managed catalog records that digest. Failed stages can leave
// unreferenced immutable objects, not a published catalog change.
inline std::string stage(const fs::path& root, std::string_view source_version,
                         std::span<const page::Entry> rows, std::stop_token stop = {},
                         const std::function<void(std::size_t)>& after_leaf = {}) {
    check_stop(stop);
    if (rows.empty() || rows.size() > max_entries || !page::version(source_version)) invalid();
    Manifest manifest{std::string(source_version), rows.size(), {}};
    std::string_view prior;
    for (const auto& row : rows) {
        check_stop(stop);
        page::check(row, prior);
        prior = row.id;
    }
    for (std::size_t start = 0; start < rows.size(); start += page::capacity) {
        check_stop(stop);
        const auto chunk = rows.subspan(start, std::min(page::capacity, rows.size() - start));
        std::vector<page::Entry> entries(chunk.begin(), chunk.end());
        const auto blob = page::seal(entries);
        Ref ref{entries.front().id, entries.back().id, blob.checksum, entries.size()};
        create_or_reuse(leaf_path(root, ref.checksum), blob.bytes, "cold-receipt-leaf");
        (void)read_leaf(root, ref);
        manifest.pages.push_back(std::move(ref));
        if (after_leaf) after_leaf(manifest.pages.size());
    }
    // Persist reused leaf directory entries before linking the manifest.
    sync_root(root);
    check_stop(stop);
    const auto blob = seal_manifest(manifest);
    create_or_reuse(manifest_path(root, blob.checksum), blob.bytes, "cold-receipt-segment");
    (void)read_manifest(root, blob.checksum);
    sync_root(root);
    return blob.checksum;
}

inline bool equal(const DatasetStore::RecordedWrite& a, const DatasetStore::RecordedWrite& b) {
    return a.digest == b.digest && a.previous_version == b.previous_version &&
        a.committed_version == b.committed_version && a.changes.deleted == b.changes.deleted &&
        a.changes.inserted == b.changes.inserted;
}

// Point lookup checks every manifest reference before opening its selected
// leaf. Do not materialize unrelated references or return early on a hit:
// malformed later references must still fail closed.
inline std::optional<DatasetStore::RecordedWrite> lookup_manifest(
    const fs::path& root, std::string_view bytes, std::string_view digest, std::string_view id) {
    std::optional<RefView> selected;
    scan_manifest(bytes, digest, [](std::string_view, std::size_t, std::size_t) {},
        [&](const RefView& p) {
            if (p.first <= id && id <= p.last) selected = p;
        });
    if (!selected) return std::nullopt;
    const auto& p = *selected;
    return page::lookup(leaf_path(root, p.checksum), p.checksum, id, p.count, p.first, p.last);
}

inline std::optional<DatasetStore::RecordedWrite> lookup(
    const fs::path& root, std::string_view digest, std::string_view id) {
    if (!page::hex(id, 32)) invalid();
    return read_manifest_bytes(root, digest, [&](std::string_view bytes) {
        return lookup_manifest(root, bytes, digest, id);
    });
}

inline void verify_exact(const fs::path& root, std::string_view digest,
                         std::string_view source_version, std::span<const page::Entry> expected,
                         std::stop_token stop = {}) {
    check_stop(stop);
    const auto m = read_manifest(root, digest);
    if (m.source_version != source_version || m.count != expected.size()) invalid();
    std::size_t i = 0;
    for (const auto& ref : m.pages) {
        check_stop(stop);
        for (const auto& row : read_leaf(root, ref)) {
            if (row.id != expected[i].id || !equal(row.receipt, expected[i].receipt)) invalid();
            ++i;
        }
    }
    if (i != expected.size()) invalid();
    check_stop(stop);
}

// Exact 128-bit request IDs are already canonical lower-case hex. Keep a
// packed, bounded vector for a global disjointness proof, rather than one
// heap-allocated tree node and string per ID. No lossy hash or probabilistic
// membership is used. Growth and sorting are local only; cancellation
// cannot publish a partial proof.
class VerifiedIds {
    using Id = std::array<unsigned char, 16>;
    std::vector<Id> ids_;
    std::size_t limit_;
public:
    explicit VerifiedIds(std::size_t limit) : limit_(limit) {
        ids_.reserve(std::min<std::size_t>(limit, 4096));
    }
    std::size_t size() const { return ids_.size(); }
    void add(std::string_view id) {
        if (id.size() != 32 || ids_.size() >= limit_) invalid();
        const auto nibble = [](char c) -> unsigned {
            if (c >= '0' && c <= '9') return static_cast<unsigned>(c - '0');
            if (c >= 'a' && c <= 'f') return static_cast<unsigned>(c - 'a' + 10);
            invalid();
        };
        Id packed{};
        for (std::size_t i = 0; i < packed.size(); ++i)
            packed[i] = static_cast<unsigned char>((nibble(id[2*i]) << 4) | nibble(id[2*i+1]));
        if (ids_.size() == ids_.capacity())
            ids_.reserve(std::min(limit_, std::max<std::size_t>(1, ids_.capacity()*2)));
        ids_.push_back(packed);
    }
    bool unique(std::stop_token stop = {}) {
        check_stop(stop);
        std::sort(ids_.begin(), ids_.end(), [&](const Id& a, const Id& b) {
            check_stop(stop);
            return a < b;
        });
        for (std::size_t i = 1; i < ids_.size(); ++i) {
            check_stop(stop);
            if (ids_[i-1] == ids_[i]) return false;
        }
        check_stop(stop);
        return true;
    }
};

// Admission-time full integrity and uniqueness proof for a bounded set of
// candidate segments. Unlike a point lookup, this reads every leaf, so a
// missing or corrupt unrelated leaf also fails closed. A future catalog
// publisher must compare the exact current version again under its lock.
inline std::size_t verify_disjoint(const fs::path& root, std::span<const std::string> digests,
                                   std::stop_token stop = {}) {
    check_stop(stop);
    if (digests.size() > max_segments) invalid();
    std::set<std::string_view> seen_segments;
    VerifiedIds seen_ids(digests.size() * max_entries);
    for (const auto& digest : digests) {
        check_stop(stop);
        if (!seen_segments.insert(digest).second) invalid();
        const auto m = read_manifest(root, digest);
        for (const auto& ref : m.pages) {
            check_stop(stop);
            for (const auto& row : read_leaf(root, ref)) seen_ids.add(row.id);
        }
    }
    if (!seen_ids.unique(stop)) invalid();
    check_stop(stop);
    return seen_ids.size();
}

// Candidate multi-generation lookup. Never select one of two bindings for
// the same ID, even if they have identical digests. This does not replace a
// future admission-time global disjointness and backup/restore check.
inline std::optional<DatasetStore::RecordedWrite> lookup_segments(
    const fs::path& root, std::span<const std::string> digests, std::string_view id) {
    if (!page::hex(id, 32) || digests.size() > max_segments) invalid();
    if (digests.empty()) return std::nullopt;
    if (digests.size() == 1) return lookup(root, digests.front(), id);
    // Validate the bounded reference set without allocating tree nodes.
    // Keep the original scan order and still re-open and verify *every*
    // manifest on each call. The directory handle only avoids repeated
    // parent path resolution; it is never a cross-call trust cache.
    std::array<std::string_view, max_segments> seen;
    std::copy(digests.begin(), digests.end(), seen.begin());
    const auto end = seen.begin() + digests.size();
    std::sort(seen.begin(), end);
    if (std::adjacent_find(seen.begin(), end) != end) invalid();
    const int root_fd = ::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (root_fd < 0) index_file::index_io("open cold receipt directory");
    struct Handle { int fd; ~Handle() { ::close(fd); } } handle{root_fd};
    std::optional<DatasetStore::RecordedWrite> result;
    for (const auto& digest : digests) {
        auto found = read_manifest_at(root_fd, digest, [&](std::string_view bytes) {
            return lookup_manifest(root, bytes, digest, id);
        });
        if (found) {
            if (result) invalid();
            result = std::move(found);
        }
    }
    return result;
}

} // namespace triplebit::detail::receipt_archive
