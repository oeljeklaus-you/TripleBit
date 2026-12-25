#include <triplebit.hpp>
#include "dataset_backup.hpp"
#include "recovery_test.hpp"

#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <system_error>
#include <utility>
#include <unistd.h>
#ifdef __linux__
#include <linux/fs.h>
#include <sys/syscall.h>
#endif

namespace triplebit::detail {

std::string create_private_dataset_stage(
    const std::filesystem::path& parent, std::string_view template_name) {
    auto staging = (parent / template_name).string();
    if (!::mkdtemp(staging.data()))
        throw std::system_error(errno, std::generic_category(), "create private dataset staging directory");
    return staging;
}

void publish_new_dataset_directory(const std::filesystem::path& staging,
                                   const std::filesystem::path& target) {
#ifdef __APPLE__
    const auto result = ::renamex_np(staging.c_str(), target.c_str(), RENAME_EXCL);
#else
    const auto result = ::syscall(SYS_renameat2, AT_FDCWD, staging.c_str(), AT_FDCWD,
                                  target.c_str(), RENAME_NOREPLACE);
#endif
    if (result != 0) throw std::system_error(errno, std::generic_category(), "publish new dataset directory");
}

}  // namespace triplebit::detail

namespace triplebit {
namespace {

namespace fs = std::filesystem;

detail::DatasetCopyResult copy_dataset(const fs::path& source, const fs::path& destination,
                                      detail::DatasetCopy operation,
                                      std::optional<std::string_view> expected_input_id = {},
                                      std::size_t minimum_receipt_headroom = 0,
                                      std::optional<std::size_t> restore_limit = {},
                                      const DatasetStore::DatasetCopyObserver& observer = {},
                                      std::stop_token stop = {}) {
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    using Phase = DatasetStore::DatasetCopyProgress::Phase;
    bool reporting = static_cast<bool>(observer);
    DatasetStore::DatasetCopyObserver notify;
    if (reporting) notify = [&](const auto& event) {
        if (!reporting) return;
        try { observer(event); }
        catch (...) { reporting = false; }
    };
    const auto input = fs::canonical(source);
    auto target = fs::absolute(destination);
    if (target.filename().empty() && target.has_relative_path()) target = target.parent_path();
    if (fs::exists(fs::symlink_status(target))) throw std::runtime_error("dataset destination already exists");
    const auto parent = fs::canonical(target.parent_path());
    target = parent / target.filename();
    const auto staging = detail::create_private_dataset_stage(parent, ".triplebit-copy-XXXXXX");
    detail::DatasetCopyResult copied{};
    try {
        copied = detail::write_dataset_copy(input, staging, operation, expected_input_id,
                                            minimum_receipt_headroom, restore_limit, notify, stop);
        check();
        if (notify) notify({Phase::Publishing, copied.graphs, copied.graphs});
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetCopyBeforePublish);
        // Last cancellation point. After entering publication, report the
        // actual rename/sync outcome, even if the deadline expires.
        check();
        detail::publish_new_dataset_directory(staging, target);
    } catch (...) {
        std::error_code ignored;
        fs::remove_all(staging, ignored);
        throw;
    }

    const int fd = ::open(parent.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd < 0) throw std::system_error(errno, std::generic_category(), "open dataset destination parent");
    const int error = ::fsync(fd) != 0 ? errno : 0;
    ::close(fd);
    if (error) throw std::system_error(error, std::generic_category(), "sync published dataset destination");
    detail::observe_recovery_stage(detail::RecoveryStage::DatasetCopyPublished);
    if (notify) notify({Phase::Complete, copied.graphs, copied.graphs});
    return copied;
}

}  // namespace

void DatasetStore::backup(const std::filesystem::path& directory, const std::filesystem::path& destination) {
    (void)backup_versioned(directory, destination);
}

DatasetStore::BackupResult DatasetStore::backup_versioned(const std::filesystem::path& directory,
                                                          const std::filesystem::path& destination,
                                                          std::optional<std::string_view> expected_version) {
    auto receipt = backup_with_archive_id(directory, destination, expected_version);
    return {std::move(receipt.source_version), receipt.graphs};
}

DatasetStore::BackupArchiveReceipt DatasetStore::backup_with_archive_id(
    const std::filesystem::path& directory, const std::filesystem::path& destination,
    std::optional<std::string_view> expected_source_version) {
    return backup_with_archive_id(directory, destination, expected_source_version, {});
}

DatasetStore::BackupArchiveReceipt DatasetStore::backup_with_archive_id(
    const std::filesystem::path& directory, const std::filesystem::path& destination,
    std::optional<std::string_view> expected_source_version, const DatasetCopyObserver& observer) {
    return backup_with_archive_id(directory, destination, expected_source_version, observer, {});
}

DatasetStore::BackupArchiveReceipt DatasetStore::backup_with_archive_id(
    const std::filesystem::path& directory, const std::filesystem::path& destination,
    std::optional<std::string_view> expected_source_version, const DatasetCopyObserver& observer,
    std::stop_token stop) {
    auto copied = copy_dataset(directory, destination, detail::DatasetCopy::Backup, expected_source_version,
                               0, {}, observer, stop);
    return {std::move(copied.input_id), std::move(copied.output_id), copied.graphs};
}

void DatasetStore::restore(const std::filesystem::path& backup, const std::filesystem::path& destination) {
    (void)restore_with_receipt(backup, destination);
}

void DatasetStore::restore_with_archive_id(const std::filesystem::path& backup,
                                           const std::filesystem::path& destination,
                                           std::string_view expected_archive_id) {
    (void)restore_with_receipt(backup, destination, expected_archive_id);
}

DatasetStore::RestoreReceipt DatasetStore::restore_with_receipt(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::optional<std::string_view> expected_archive_id) {
    return restore_with_receipt_headroom(backup, destination, 0, expected_archive_id);
}

DatasetStore::RestoreReceipt DatasetStore::restore_with_receipt_headroom(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::size_t minimum_remaining, std::optional<std::string_view> expected_archive_id) {
    return restore_with_receipt_policy(backup, destination, minimum_remaining, {}, expected_archive_id);
}

DatasetStore::RestoreReceipt DatasetStore::restore_with_receipt_policy(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
    std::optional<std::string_view> expected_archive_id) {
    return restore_with_receipt_usage(backup, destination, minimum_remaining,
                                      restore_limit, expected_archive_id).receipt;
}

DatasetStore::RestoreReceiptWithUsage DatasetStore::restore_with_receipt_usage(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
    std::optional<std::string_view> expected_archive_id) {
    return restore_with_receipt_usage(backup, destination, minimum_remaining, restore_limit,
                                      expected_archive_id, {});
}

DatasetStore::RestoreReceiptWithUsage DatasetStore::restore_with_receipt_usage(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
    std::optional<std::string_view> expected_archive_id, const DatasetCopyObserver& observer) {
    return restore_with_receipt_usage(backup, destination, minimum_remaining, restore_limit,
                                      expected_archive_id, observer, {});
}

DatasetStore::RestoreReceiptWithUsage DatasetStore::restore_with_receipt_usage(
    const std::filesystem::path& backup, const std::filesystem::path& destination,
    std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
    std::optional<std::string_view> expected_archive_id, const DatasetCopyObserver& observer,
    std::stop_token stop) {
    auto copied = copy_dataset(backup, destination, detail::DatasetCopy::Restore,
                               expected_archive_id, minimum_remaining, restore_limit, observer, stop);
    return {{std::move(copied.input_id), std::move(copied.output_id), copied.graphs},
            copied.receipt_used, copied.receipt_limit};
}

}  // namespace triplebit
