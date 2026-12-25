#pragma once

#include <triplebit.hpp>

namespace triplebit::detail {

// Create an owner-only staging directory on the destination filesystem.
std::string create_private_dataset_stage(
    const std::filesystem::path& parent, std::string_view template_name);

// Atomically rename a fully staged directory to a new target. Never replace
// an existing object; callers sync the destination parent after publication.
void publish_new_dataset_directory(const std::filesystem::path& staging,
                                   const std::filesystem::path& target);

enum class DatasetCopy { Backup, Restore };

struct DatasetCopyResult {
    std::string input_id;
    std::string output_id;
    std::size_t graphs, receipt_used, receipt_limit;
};

// Write and sync a complete catalog and its graph snapshots inside a private
// directory. Match the pinned live version for backup, or the archive ID for restore.
DatasetCopyResult write_dataset_copy(
    const std::filesystem::path& source, const std::filesystem::path& staging, DatasetCopy operation,
    std::optional<std::string_view> expected_input_id, std::size_t minimum_receipt_headroom,
    std::optional<std::size_t> restore_limit, const DatasetStore::DatasetCopyObserver& progress,
    std::stop_token stop);

}  // namespace triplebit::detail
