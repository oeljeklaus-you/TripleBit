#include "dataset_vacuum.hpp"
#include "recovery_test.hpp"
#include "receipt_archive.hpp"

#include <algorithm>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <fcntl.h>
#include <dirent.h>
#include <memory>
#include <limits>
#include <sys/file.h>
#include <sys/stat.h>
#include <stdexcept>
#include <system_error>
#include <thread>
#include <unistd.h>
#include <utility>
#include <vector>

namespace triplebit::detail {
namespace {

[[noreturn]] void fail(int code, const char* action) {
    throw std::system_error(code, std::generic_category(), action);
}

bool decimal(std::string_view field) {
    if (field.empty() || (field.size() > 1 && field.front() == '0')) return false;
    std::uint64_t value = 0;
    const auto end = field.data() + field.size();
    const auto number = std::from_chars(field.data(), end, value);
    return number.ec == std::errc{} && number.ptr == end;
}

bool dataset_component(std::string_view name, const std::set<std::string>& graph_ids) {
    const std::string_view temporary_prefix = ".triplebit-v5-";
    const bool temporary = name.starts_with(temporary_prefix);
    if (name.starts_with("graph-") && name.ends_with(".tb.stats")) name.remove_suffix(6);
    const bool receipt = name.starts_with("receipt-") && name.ends_with(".tbp");
    if (receipt) {
        name.remove_prefix(8);
        name.remove_suffix(4);
    } else if (name.starts_with("graph-") && name.ends_with(".tb")) {
        name.remove_prefix(6);
        name.remove_suffix(3);
    } else if (name.starts_with("delta-") && name.ends_with(".txn")) {
        name.remove_prefix(6);
        name.remove_suffix(4);
    } else if (temporary) {
        name.remove_prefix(temporary_prefix.size());
        const auto last = name.rfind('-');
        if (last == name.npos) return false;
        const auto suffix = name.substr(last + 1);
        if (suffix.size() != 6 || suffix.find_first_not_of(
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") != suffix.npos) return false;
        name = name.substr(0, last);
    } else {
        return false;
    }
    const auto first = name.find('-');
    if (first == name.npos) return false;
    const auto second = name.find('-', first + 1);
    if (second == name.npos || !graph_ids.contains(std::string(name.substr(0, second)))) return false;
    name.remove_prefix(second + 1);
    if (temporary) return name != "0" && decimal(name);  // Snapshot generation
    if (receipt) return name.size() == 64 && name.find_first_not_of("0123456789abcdef") == name.npos;
    // Commit ID (two integers) followed by the graph ordinal.
    for (int i = 0; i < 2; ++i) {
        const auto dash = name.find('-');
        if (dash == name.npos || !decimal(name.substr(0, dash))) return false;
        name.remove_prefix(dash + 1);
    }
    return decimal(name);
}

bool cold_name(std::string_view name) {
    return name.starts_with("cold-receipt-leaf-") || name.starts_with("cold-receipt-segment-") ||
           name.starts_with(".triplebit-cold-receipt-leaf-") || name.starts_with(".triplebit-cold-receipt-segment-");
}

bool same_file(const struct stat& a, const struct stat& b) {
#ifdef __APPLE__
    const auto& ac = a.st_ctimespec; const auto& bc = b.st_ctimespec;
    const auto& am = a.st_mtimespec; const auto& bm = b.st_mtimespec;
#else
    const auto& ac = a.st_ctim; const auto& bc = b.st_ctim;
    const auto& am = a.st_mtim; const auto& bm = b.st_mtim;
#endif
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino && a.st_mode == b.st_mode &&
        a.st_size == b.st_size && ac.tv_sec == bc.tv_sec && ac.tv_nsec == bc.tv_nsec &&
        am.tv_sec == bm.tv_sec && am.tv_nsec == bm.tv_nsec;
}

// Reclaim only syntactically valid, digest-matching individual objects in
// the explicitly selected managed directory. An orphan manifest can be
// detached from missing orphan leaves: its own content is verified, while
// *all* referenced live leaves were verified by the caller before cleanup.
// Unknown names, incomplete files, invalid hashes and symlinks stay untouched.
bool verified_cold_object(int directory_fd, const std::string& name, const struct stat& observed) {
    const bool manifest = name.starts_with("cold-receipt-segment-");
    const std::string_view prefix = manifest ? "cold-receipt-segment-" : "cold-receipt-leaf-";
    const std::string_view suffix = manifest ? ".tbr" : ".tbp";
    const std::string_view filename = name;
    if (!filename.starts_with(prefix) || !filename.ends_with(suffix) ||
        filename.size() != prefix.size() + index_file::checksum_size + suffix.size()) return false;
    const auto digest = filename.substr(prefix.size(), index_file::checksum_size);
    const auto limit = manifest ? receipt_archive::file_limit : receipt_page::file_limit;
    if (!receipt_page::hex(digest, index_file::checksum_size) || !S_ISREG(observed.st_mode) ||
        observed.st_size <= 0 || static_cast<std::uintmax_t>(observed.st_size) > limit) return false;
    const int fd = ::openat(directory_fd, name.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    struct Handle { int fd; ~Handle() { ::close(fd); } } handle{fd};
    struct stat opened {};
    if (::fstat(fd, &opened) != 0 || !same_file(observed, opened)) return false;
    std::string bytes(static_cast<std::size_t>(opened.st_size), '\0');
    std::size_t done = 0;
    while (done < bytes.size()) {
        const auto n = ::read(fd, bytes.data()+done, bytes.size()-done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        done += static_cast<std::size_t>(n);
    }
    struct stat after {};
    if (::fstat(fd, &after) != 0 || !same_file(opened, after)) return false;
    try {
        if (manifest) (void)receipt_archive::open_manifest(bytes,digest);
        else (void)receipt_page::open(bytes,digest);
    } catch (const std::exception&) { return false; }
    struct stat path_now {};
    return ::fstatat(directory_fd, name.c_str(), &path_now, AT_SYMLINK_NOFOLLOW) == 0 &&
           same_file(observed, path_now);
}

template <typename Visit>
std::size_t visit_reclaimable(int directory_fd, const std::set<std::string>& graph_ids,
                              const std::set<std::string>& live, bool reclaim_cold, Visit visit) {
    // Use a separate directory descriptor rather than rescan a pathname
    // that could have been replaced after its catalog was verified.
    const int scan_fd = ::openat(directory_fd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (scan_fd < 0) fail(errno, "open vacuum directory scan");
    DIR* raw = ::fdopendir(scan_fd);
    if (!raw) { const auto error = errno; ::close(scan_fd); fail(error, "open vacuum directory stream"); }
    struct CloseDir { void operator()(DIR* dir) const { ::closedir(dir); } };
    std::unique_ptr<DIR, CloseDir> dir(raw);
    std::vector<std::string> candidates;
    while (true) {
        errno = 0;
        auto* entry = ::readdir(dir.get());
        if (!entry) { if (errno) fail(errno, "read vacuum directory"); break; }
        const std::string name(entry->d_name);
        if (live.contains(name)) continue;
        if ((reclaim_cold && cold_name(name)) || dataset_component(name, graph_ids))
            candidates.push_back(name);
    }
    // Never unlink during readdir: directory implementations can otherwise
    // skip entries when the scan's directory offsets change.
    dir.reset();
    std::size_t unverified = 0;
    for(const auto& name : candidates) {
        const bool cold = reclaim_cold && cold_name(name);
        struct stat info {};
        if (::fstatat(directory_fd,name.c_str(),&info,AT_SYMLINK_NOFOLLOW) != 0) {
            if (cold) { ++unverified; continue; }
            if (errno == ENOENT) continue;
            fail(errno,"stat obsolete dataset file");
        }
        if (cold && !verified_cold_object(directory_fd,name,info)) { ++unverified; continue; }
        if (!S_ISREG(info.st_mode)) continue;
        visit(name, info, cold);
    }
    return unverified;
}

}  // namespace

void DatasetReaderLock::create(const std::filesystem::path& directory) {
    const int fd = ::open((directory / "READERS").c_str(), O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) fail(errno, "create dataset reader lock");
    const int error = ::fsync(fd) != 0 ? errno : 0;
    ::close(fd);
    if (error) fail(error, "sync dataset reader lock");
}

DatasetReaderLock::DatasetReaderLock(const std::filesystem::path& directory, Mode mode, std::stop_token stop,
                                     std::optional<std::chrono::steady_clock::time_point> write_deadline) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    const int fd = ::open((directory / "READERS").c_str(), O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 && errno == ENOENT) return;
    if (fd < 0) fail(errno, "open dataset reader lock");
    struct stat info {};
    int error = ::fstat(fd, &info) != 0 ? errno : 0;
    if (!error && !S_ISREG(info.st_mode)) error = EINVAL;
    if (!error) {
        const bool timed_reader = mode == Mode::Reader && (stop.stop_possible() || write_deadline);
        const int flags = mode == Mode::Reader ? (timed_reader ? LOCK_SH | LOCK_NB : LOCK_SH) : LOCK_EX | LOCK_NB;
        while (true) {
            if (stop.stop_requested()) {
                ::close(fd);
                throw std::runtime_error("query cancelled");
            }
            if (write_deadline && std::chrono::steady_clock::now() >= *write_deadline) {
                ::close(fd);
                throw std::runtime_error("managed write admission timed out before transaction");
            }
            if (::flock(fd, flags) == 0) break;
            error = errno;
            if (error == EINTR) {
                error = 0;
                continue;
            }
            if (timed_reader && (error == EWOULDBLOCK || error == EAGAIN)) {
                error = 0;
                const auto next = std::chrono::steady_clock::now() + std::chrono::milliseconds(2);
                std::this_thread::sleep_until(write_deadline ? std::min(next, *write_deadline) : next);
                continue;
            }
            break;
        }
    }
    if (error) {
        ::close(fd);
        if (error == EWOULDBLOCK) fail(error, "dataset vacuum busy: active reader or transaction");
        fail(error, "lock dataset readers");
    }
    fd_ = fd;
}

DatasetReaderLock::DatasetReaderLock(DatasetReaderLock&& other) noexcept : fd_(std::exchange(other.fd_, -1)) {}
DatasetReaderLock::~DatasetReaderLock() { if (fd_ >= 0) ::close(fd_); }

ReclaimableDatasetFiles inspect_reclaimable_dataset_files(
    int directory_fd, const std::set<std::string>& graph_ids,
    const std::set<std::string>& live, bool reclaim_cold) {
    ReclaimableDatasetFiles result;
    result.cold_unverified = visit_reclaimable(directory_fd, graph_ids, live, reclaim_cold,
        [&](const auto&, const struct stat& info, bool cold) {
        if (info.st_size < 0) throw std::runtime_error("invalid reclaimable component length");
        const auto size = static_cast<std::uintmax_t>(info.st_size);
        if (size > std::numeric_limits<std::uintmax_t>::max() - result.logical_bytes)
            throw std::overflow_error("reclaimable logical byte count exceeds range");
        result.logical_bytes += size;
        ++result.count;
        if (cold) { ++result.cold_files; result.cold_logical_bytes += size; }
    });
    return result;
}

std::size_t reclaim_dataset_files(int directory_fd,
                                  const std::set<std::string>& graph_ids, const std::set<std::string>& live,
                                  const std::function<void(std::size_t)>& on_unlinked,
                                  bool reclaim_cold) {
    // Make the visible HEAD durable before unlinking anything needed by its predecessor.
    if (::fsync(directory_fd) != 0) fail(errno, "sync dataset before vacuum");
    std::size_t removed = 0;
    visit_reclaimable(directory_fd, graph_ids, live, reclaim_cold,
        [&](const auto& name, const struct stat& info, bool cold) {
        // Non-cooperating external changes are unsupported, but do not unlink
        // a replaced path observed between validation and reclamation.
        struct stat path_now {};
        if (::fstatat(directory_fd,name.c_str(),&path_now,AT_SYMLINK_NOFOLLOW) != 0 ||
            !same_file(info,path_now)) {
            if (cold) return;
            throw std::runtime_error("obsolete component replaced during vacuum");
        }
        if (::unlinkat(directory_fd, name.c_str(), 0) != 0) fail(errno, "remove obsolete dataset component");
        ++removed;
        if (cold) observe_recovery_stage(RecoveryStage::DatasetColdVacuumUnlinked);
        observe_recovery_stage(RecoveryStage::DatasetVacuumUnlinked);
        // Report in batches; avoid one event per obsolete file.
        if (on_unlinked && removed % 64 == 0) on_unlinked(removed);
    });
    if (::fsync(directory_fd) != 0) fail(errno, "sync vacuumed dataset");
    return removed;
}

}  // namespace triplebit::detail
