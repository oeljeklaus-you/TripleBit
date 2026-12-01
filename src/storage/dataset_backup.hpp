#pragma once

#include <filesystem>

namespace triplebit::detail {

enum class DatasetCopy { Backup, Restore };

// Write and sync a complete catalog and its graph snapshots inside a private directory.
void write_dataset_copy(const std::filesystem::path& source, const std::filesystem::path& staging,
                        DatasetCopy operation);

}  // namespace triplebit::detail
