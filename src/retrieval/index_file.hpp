#pragma once

#include "rdf/rdf_value.hpp"

#include <array>
#include <cerrno>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <system_error>
#include <utility>
#include <fcntl.h>
#include <unistd.h>

namespace triplebit::index_file {
constexpr std::size_t checksum_size = 64;
constexpr std::size_t file_limit = 512 * 1024 * 1024;
constexpr std::size_t graph_workspace = 1U << 20;

inline std::string sha256(std::string_view bytes) {
    const auto value = detail::digest("SHA256", bytes, std::pmr::get_default_resource());
    if (!value || value->size() != checksum_size + 2) throw std::runtime_error("could not hash retrieval index");
    return std::string(value->data() + 1, checksum_size);
}

[[noreturn]] inline void invalid_index(std::string_view kind) {
    throw std::runtime_error("invalid persisted " + std::string(kind) + " index; rebuild it");
}

inline void append_bytes(std::string& data, std::string_view value) {
    if (value.size() > file_limit - checksum_size - data.size())
        throw std::length_error("persisted retrieval index exceeds 512 MiB");
    data.append(value);
}

inline void append_number(std::string& data, std::size_t value) {
    if (value > std::numeric_limits<std::uint32_t>::max())
        throw std::length_error("persisted index integer exceeds 32 bits");
    std::array<char, 4> raw{};
    for (unsigned i = 0; i < raw.size(); ++i) raw[i] = static_cast<char>((value >> (i * 8)) & 0xff);
    append_bytes(data, std::string_view(raw.data(), raw.size()));
}

inline void append_term(std::string& data, std::string_view term) {
    append_number(data, term.size());
    append_bytes(data, term);
}

struct IndexInput {
    std::string_view pending, kind;

    std::size_t number() {
        if (pending.size() < 4) invalid_index(kind);
        std::uint32_t value = 0;
        for (unsigned i = 0; i < 4; ++i) value |= std::uint32_t(static_cast<unsigned char>(pending[i])) << (i * 8);
        pending.remove_prefix(4);
        return value;
    }

    std::string term() {
        const auto size = number();
        if (size > pending.size()) invalid_index(kind);
        std::string result(pending.substr(0, size));
        pending.remove_prefix(size);
        return result;
    }

    std::size_t count(std::size_t minimum_record_size) {
        const auto n = number();
        if (n > pending.size() / minimum_record_size) invalid_index(kind);
        return n;
    }
};

inline std::string canonical_iri(std::string term) {
    if (term.empty()) return term;
    if (detail::rdf_value(term).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected an index graph or predicate IRI");
    auto canonical = detail::canonical_term(term);
    return canonical ? std::move(*canonical) : std::move(term);
}

[[noreturn]] inline void index_io(const char* what) {
    throw std::system_error(errno, std::generic_category(), what);
}

// Stage next to the destination, then atomically create a new name without
// changing an existing file. The directory and file are synced separately.
inline void publish_index(const std::filesystem::path& path, std::string_view bytes, std::string_view kind) {
    const auto destination = std::filesystem::absolute(path);
    const auto parent = destination.parent_path();
    auto temp = (parent / (".triplebit-" + std::string(kind) + "-XXXXXX")).string();
    const int directory = ::open(parent.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (directory < 0) index_io("open index parent");
    int output = -1;
    bool staged = false;
    try {
        output = ::mkstemp(temp.data());
        if (output < 0) index_io("stage index");
        staged = true;
        while (!bytes.empty()) {
            const auto count = ::write(output, bytes.data(), bytes.size());
            if (count < 0 && errno == EINTR) continue;
            if (count < 0) index_io("write index");
            if (count == 0) throw std::runtime_error("short write to index");
            bytes.remove_prefix(static_cast<std::size_t>(count));
        }
        if (::fsync(output) != 0) index_io("sync index");
        if (::close(std::exchange(output, -1)) != 0) index_io("close index");
        if (::link(temp.c_str(), destination.c_str()) != 0) index_io("publish new index");
        if (::unlink(temp.c_str()) != 0) index_io("remove staged index");
        staged = false;
        if (::fsync(directory) != 0) index_io("sync index directory");
    } catch (...) {
        if (output >= 0) ::close(output);
        if (staged) ::unlink(temp.c_str());
        ::close(directory);
        throw;
    }
    ::close(directory);
}
inline std::string read_verified(const std::filesystem::path& path, std::string_view magic, std::string_view kind) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file) throw std::runtime_error("could not open persisted " + std::string(kind) + " index");
    const auto size = file.tellg();
    if (size < static_cast<std::streamoff>(magic.size() + checksum_size) ||
        size > static_cast<std::streamoff>(file_limit)) invalid_index(kind);
    std::string data(static_cast<std::size_t>(size), '\0');
    file.seekg(0);
    if (!file.read(data.data(), static_cast<std::streamsize>(size))) invalid_index(kind);
    const auto content = std::string_view(data).substr(0, data.size() - checksum_size);
    if (!content.starts_with(magic) || sha256(content) != std::string_view(data).substr(content.size())) invalid_index(kind);
    data.resize(content.size());
    return data;
}

}  // namespace triplebit::index_file

