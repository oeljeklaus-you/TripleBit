#pragma once

#include "../storage/dataset_backup.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <system_error>

namespace triplebit::detail {

// Stage privately on the destination filesystem, and rename only after the
// serializer flushes and closes successfully. This is publication, not fsync.
class ExportFile {
public:
    ExportFile(const std::filesystem::path& dataset, const std::filesystem::path& target) {
        namespace fs = std::filesystem;
        const auto leaf = target.filename();
        if (leaf.empty() || leaf == "." || leaf == "..")
            throw std::invalid_argument("expected an export file path");
        const auto parent = fs::canonical(target.has_parent_path() ? target.parent_path() : fs::path("."));
        const auto source = fs::canonical(dataset);
        const auto relative = parent.lexically_relative(source);
        if (relative.empty() || *relative.begin() != "..")
            throw std::invalid_argument("export output must be outside the source dataset or backup archive");
        target_ = parent / leaf;
        check_target();
        stage_ = triplebit::detail::create_private_dataset_stage(parent, ".triplebit-export-XXXXXX");
    }

    ~ExportFile() noexcept {
        std::error_code ignored;
        if (!stage_.empty()) {
            std::filesystem::remove(stage_ / "rdf", ignored);
            std::filesystem::remove(stage_, ignored);
        }
    }

    ExportFile(const ExportFile&) = delete;
    ExportFile& operator=(const ExportFile&) = delete;
    std::filesystem::path payload() const { return stage_ / "rdf"; }

    void publish() const {
        namespace fs = std::filesystem;
        check_target();
        fs::permissions(payload(), fs::perms::owner_read | fs::perms::owner_write);
        fs::rename(payload(), target_);
    }

private:
    void check_target() const {
        const auto status = std::filesystem::symlink_status(target_);
        if (std::filesystem::exists(status) && !std::filesystem::is_regular_file(status))
            throw std::invalid_argument("export output must be a regular file, not a directory, link or device");
    }

    std::filesystem::path target_, stage_;
};

template <typename Serialize>
void write_export(const std::filesystem::path& source, std::optional<std::string_view> output, Serialize&& serialize,
                  std::stop_token stop = {}) {
    const auto render = [&](std::ostream& out) {
        serialize(out);
        out.flush();
        if (!out) throw std::runtime_error("output write failed");
    };
    if (!output) {
        render(std::cout);
        return;
    }
    const ExportFile staged(source, *output);
    std::ofstream file(staged.payload(), std::ios::binary);
    if (!file) throw std::runtime_error("could not open export staging file");
    render(file);
    file.close();
    if (!file) throw std::runtime_error("could not close export staging file");
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    staged.publish();
}

} // namespace triplebit::detail
