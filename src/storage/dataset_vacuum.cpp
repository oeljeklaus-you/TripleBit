#include "dataset_vacuum.hpp"
#include "recovery_test.hpp"

#include <algorithm>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <fcntl.h>
#include <limits>
#include <sys/file.h>
#include <sys/stat.h>
#include <stdexcept>
#include <system_error>
#include <thread>
#include <unistd.h>
#include <utility>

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

template <typename Visit>
void visit_reclaimable(const std::filesystem::path& directory, const std::set<std::string>& graph_ids,
                       const std::set<std::string>& live, Visit visit) {
    for (const auto& file : std::filesystem::directory_iterator(directory)) {
        const auto name = file.path().filename().string();
        if (live.contains(name) || !dataset_component(name, graph_ids) ||
            !std::filesystem::is_regular_file(file.symlink_status())) continue;
        visit(file, name);
    }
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
    const std::filesystem::path& directory, const std::set<std::string>& graph_ids,
    const std::set<std::string>& live) {
    ReclaimableDatasetFiles result;
    visit_reclaimable(directory, graph_ids, live, [&](const auto& file, const auto&) {
        const auto size = file.file_size();
        if (size > std::numeric_limits<std::uintmax_t>::max() - result.logical_bytes)
            throw std::overflow_error("reclaimable logical byte count exceeds range");
        result.logical_bytes += size;
        ++result.count;
    });
    return result;
}

std::size_t reclaim_dataset_files(const std::filesystem::path& directory, int directory_fd,
                                  const std::set<std::string>& graph_ids, const std::set<std::string>& live,
                                  const std::function<void(std::size_t)>& on_unlinked) {
    // Make the visible HEAD durable before unlinking anything needed by its predecessor.
    if (::fsync(directory_fd) != 0) fail(errno, "sync dataset before vacuum");
    std::size_t removed = 0;
    visit_reclaimable(directory, graph_ids, live, [&](const auto&, const auto& name) {
        if (::unlinkat(directory_fd, name.c_str(), 0) != 0) fail(errno, "remove obsolete dataset component");
        ++removed;
        observe_recovery_stage(RecoveryStage::DatasetVacuumUnlinked);
        // Report in batches; avoid one event per obsolete file.
        if (on_unlinked && removed % 64 == 0) on_unlinked(removed);
    });
    if (::fsync(directory_fd) != 0) fail(errno, "sync vacuumed dataset");
    return removed;
}

}  // namespace triplebit::detail
