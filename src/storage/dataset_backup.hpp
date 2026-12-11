#pragma once

#include <triplebit.hpp>

namespace triplebit::detail {

enum class DatasetCopy { Backup, Restore };

// Write and sync a complete catalog and its graph snapshots inside a private directory.
// A source expectation is only used by backups from a live managed catalog.
DatasetStore::BackupResult write_dataset_copy(
    const std::filesystem::path& source, const std::filesystem::path& staging, DatasetCopy operation,
    std::optional<std::string_view> expected_version);

}  // namespace triplebit::detail
