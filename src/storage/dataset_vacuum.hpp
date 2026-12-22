#pragma once

#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <optional>
#include <set>
#include <stop_token>
#include <string>
#include <string_view>

namespace triplebit::detail {

// Missing READERS is supported for legacy catalogs, whose files cannot be vacuumed.
class DatasetReaderLock {
public:
    enum class Mode { Reader, Vacuum };
    explicit DatasetReaderLock(const std::filesystem::path& directory, Mode mode = Mode::Reader,
                               std::stop_token stop = {},
                               std::optional<std::chrono::steady_clock::time_point> write_deadline = {});
    DatasetReaderLock(DatasetReaderLock&& other) noexcept;
    ~DatasetReaderLock();
    bool present() const { return fd_ >= 0; }

    static void create(const std::filesystem::path& directory);

private:
    int fd_ = -1;
};

struct ReclaimableDatasetFiles {
    std::size_t count = 0;
    std::uintmax_t logical_bytes = 0;
    std::size_t cold_files = 0;
    std::uintmax_t cold_logical_bytes = 0;
    std::size_t cold_unverified = 0;
};

// These operations require the dataset writer lock and exclusive reader lock.
ReclaimableDatasetFiles inspect_reclaimable_dataset_files(
    int directory_fd, const std::set<std::string>& graph_ids,
    const std::set<std::string>& live, bool reclaim_cold = false);

std::size_t reclaim_dataset_files(int directory_fd,
                                  const std::set<std::string>& graph_ids, const std::set<std::string>& live,
                                  const std::function<void(std::size_t)>& on_unlinked = {},
                                  bool reclaim_cold = false);

}  // namespace triplebit::detail
