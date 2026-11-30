#include "graph.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <fcntl.h>
#include <limits>
#include <memory>
#include <stdexcept>
#include <system_error>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

namespace triplebit::detail {
namespace {

constexpr std::string_view magic = "TRIPLEBIT";
constexpr std::string_view legacy_magic = "TRIPBIT";
constexpr std::uint8_t last_legacy_version = 3;
constexpr std::uint8_t first_triplebit_version = 3;
constexpr std::uint8_t snapshot_version = first_triplebit_version;
constexpr auto crc_table = [] {
    std::array<std::uint32_t, 256> result{};
    for (std::uint32_t i = 0; i < result.size(); ++i) {
        auto value = i;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value >> 1) ^ ((value & 1) != 0 ? 0xedb88320U : 0U);
        }
        result[i] = value;
    }
    return result;
}();

class Checksum {
public:
    void update(const void* data, std::size_t size) {
        const auto* bytes = static_cast<const std::uint8_t*>(data);
        for (std::size_t i = 0; i < size; ++i) {
            state_ = (state_ >> 8) ^ crc_table[(state_ ^ bytes[i]) & 0xffU];
        }
    }

    std::uint32_t value() const { return ~state_; }

private:
    std::uint32_t state_ = 0xffffffffU;
};

[[noreturn]] void io_error(const char* operation) {
    throw std::system_error(errno, std::generic_category(), operation);
}

[[noreturn]] void invalid(const char* reason) {
    throw std::runtime_error(std::string("invalid TripleBit snapshot: ") + reason);
}

class Descriptor {
public:
    Descriptor(int fd, const char* operation) : fd_(fd) {
        if (fd_ < 0) io_error(operation);
    }
    ~Descriptor() { if (fd_ >= 0) ::close(fd_); }
    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;
    int get() const { return fd_; }
    void release() { fd_ = -1; }

private:
    int fd_;
};

std::filesystem::path parent_of(const std::filesystem::path& path) {
    return path.has_parent_path() ? path.parent_path() : std::filesystem::path(".");
}

class SnapshotWriterLock {
public:
    explicit SnapshotWriterLock(const std::filesystem::path& path)
        : directory_(::open(parent_of(path).c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC),
                     "open snapshot directory") {
        // Lock the directory inode, which remains stable across snapshot renames.
        while (::flock(directory_.get(), LOCK_EX) != 0) {
            if (errno != EINTR) io_error("lock snapshot directory");
        }
    }

    int parent_fd() const { return directory_.get(); }

private:
    const Descriptor directory_;
};

using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;

File stream(Descriptor& fd, const char* mode) {
    File file(::fdopen(fd.get(), mode), &std::fclose);
    if (!file) io_error("fdopen");
    fd.release();
    return file;
}

class TemporaryPath {
public:
    explicit TemporaryPath(const std::filesystem::path& directory)
        : path_((directory / ".triplebit-XXXXXX").string()) {}

    ~TemporaryPath() {
        if (active_) ::unlink(path_.c_str());
    }

    int create() {
        const int fd = ::mkstemp(path_.data());
        active_ = fd >= 0;
        return fd;
    }

    void replace(const std::filesystem::path& destination) {
        if (::rename(path_.c_str(), destination.c_str()) != 0) io_error("rename snapshot");
        active_ = false;
    }

private:
    std::string path_;
    bool active_ = false;
};

class Writer {
public:
    explicit Writer(std::FILE* file) : file_(file) {}

    void bytes(const void* source, std::size_t size, bool checked = true) {
        if (size != 0 && std::fwrite(source, 1, size, file_) != size) {
            io_error("write snapshot");
        }
        if (checked) checksum_.update(source, size);
    }

    template<class UInt>
    void number(UInt value, bool checked = true) {
        std::array<std::uint8_t, sizeof(UInt)> encoded{};
        for (std::size_t i = 0; i < encoded.size(); ++i) {
            encoded[i] = static_cast<std::uint8_t>(value >> (i * 8));
        }
        bytes(encoded.data(), encoded.size(), checked);
    }

    void varint(std::uint64_t value) {
        std::array<std::uint8_t, 10> encoded{};
        std::size_t size = 0;
        while (value >= 0x80U) {
            encoded[size++] = static_cast<std::uint8_t>((value & 0x7fU) | 0x80U);
            value >>= 7;
        }
        encoded[size++] = static_cast<std::uint8_t>(value);
        bytes(encoded.data(), size);
    }

    void text(std::string_view value) {
        varint(value.size());
        bytes(value.data(), value.size());
    }

    void finish() { number(checksum_.value(), false); }

private:
    std::FILE* file_;
    Checksum checksum_;
};

class Reader {
public:
    Reader(std::FILE* file, std::uint64_t size) : file_(file), remaining_(size) {}

    void require(std::uint64_t size) const {
        if (size > remaining_) invalid("truncated payload");
    }

    void bytes(void* destination, std::size_t size, bool checked = true) {
        require(size);
        if (size != 0 && std::fread(destination, 1, size, file_) != size) {
            if (std::ferror(file_)) io_error("read snapshot");
            invalid("truncated payload");
        }
        remaining_ -= size;
        if (checked) checksum_.update(destination, size);
    }

    template<class UInt>
    UInt number(bool checked = true) {
        std::array<std::uint8_t, sizeof(UInt)> encoded{};
        bytes(encoded.data(), encoded.size(), checked);
        std::uint64_t value = 0;
        for (std::size_t i = 0; i < encoded.size(); ++i) {
            value |= std::uint64_t{encoded[i]} << (i * 8);
        }
        return static_cast<UInt>(value);
    }

    std::uint64_t varint() {
        std::uint64_t result = 0;
        for (unsigned shift = 0; shift <= 63; shift += 7) {
            const auto byte = number<std::uint8_t>();
            if (shift == 63 && byte > 1) invalid("varint overflow");
            result |= std::uint64_t{byte & 0x7fU} << shift;
            if (byte < 0x80U) {
                if (shift != 0 && byte == 0) invalid("non-canonical varint");
                return result;
            }
        }
        invalid("varint overflow");
    }

    std::string text(std::uint64_t size, std::string_view prefix = {}) {
        std::string result;
        if (size == 0 || size > result.max_size() - prefix.size()) invalid("invalid dictionary length");
        require(size);
        result.assign(prefix);
        result.resize(prefix.size() + static_cast<std::size_t>(size));
        bytes(result.data() + prefix.size(), static_cast<std::size_t>(size));
        return result;
    }

    void finish() {
        if (remaining_ != sizeof(std::uint32_t)) invalid("unexpected bytes after payload");
        if (number<std::uint32_t>(false) != checksum_.value()) invalid("checksum mismatch");
        if (std::fgetc(file_) != EOF) invalid("unexpected bytes after checksum");
        if (std::ferror(file_)) io_error("read snapshot");
    }

private:
    std::FILE* file_;
    std::uint64_t remaining_;
    Checksum checksum_;
};

}  // namespace

struct Snapshot {
    enum class Access { Query, Edit };

    static Graph read(const std::filesystem::path& path, Access access);
    static void publish(const Graph& graph, const std::filesystem::path& path, int parent_fd);
    static Store::UpdateResult edit(const std::filesystem::path& path,
                                    std::istream* deletions, std::istream* insertions);
};

Store::UpdateResult Snapshot::edit(const std::filesystem::path& path,
                                   std::istream* deletions, std::istream* insertions) {
    const auto target = std::filesystem::canonical(path);
    const SnapshotWriterLock lock(target);
    auto graph = read(target, Access::Edit);
    Store::UpdateResult result;
    if (deletions != nullptr) result.deleted = graph.apply_changes(*deletions, Store::Edit::Delete);
    if (insertions != nullptr) result.inserted = graph.apply_changes(*insertions, Store::Edit::Insert);
    if (result.deleted != 0 || result.inserted != 0) publish(graph, target, lock.parent_fd());
    return result;
}

void Snapshot::publish(const Graph& graph, const std::filesystem::path& path, int parent_fd) {
    TemporaryPath temporary(parent_of(path));
    Descriptor fd(temporary.create(), "create temporary snapshot");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(magic.data(), magic.size());
    out.number(snapshot_version);
    out.number(static_cast<Id>(graph.dictionary_.size() - 1));
    out.number(static_cast<Id>(graph.buckets_.size()));
    const auto prefix_of = [](std::string_view term) {
        if (term.front() != '<') return std::string_view{};
        const auto slash = term.rfind('/');
        if (slash == std::string_view::npos || slash + 1 == term.size()) return std::string_view{};
        return term.substr(0, slash + 1);
    };
    std::unordered_map<std::string_view, Id> prefix_ids;
    std::vector<std::string_view> prefixes;
    for (std::size_t i = 1; i < graph.dictionary_.size(); ++i) {
        const auto prefix = prefix_of(graph.dictionary_[i]);
        if (!prefix.empty() &&
            prefix_ids.try_emplace(prefix, static_cast<Id>(prefixes.size() + 1)).second) {
            prefixes.push_back(prefix);
        }
    }
    out.number(static_cast<Id>(prefixes.size()));
    for (const auto prefix : prefixes) out.text(prefix);
    for (std::size_t i = 1; i < graph.dictionary_.size(); ++i) {
        const std::string_view term = graph.dictionary_[i];
        const auto prefix = prefix_of(term);
        out.varint(prefix.empty() ? 0 : prefix_ids.at(prefix));
        out.text(term.substr(prefix.size()));
    }
    for (const auto& [predicate, bucket] : graph.buckets_) {
        out.number(predicate);
        out.number(bucket.size);
        for (const auto* direction : {&bucket.so, &bucket.os}) {
            for (const auto& block : direction->blocks) {
                out.number(static_cast<std::uint32_t>(block.bytes.size()));
                out.bytes(block.bytes.data(), block.bytes.size());
            }
        }
    }
    out.finish();
    if (std::fflush(file.get()) != 0) io_error("flush snapshot");
    if (::fsync(::fileno(file.get())) != 0) io_error("sync snapshot");
    if (std::fclose(file.release()) != 0) io_error("close snapshot");
    temporary.replace(path);
    if (::fsync(parent_fd) != 0) io_error("sync snapshot directory after rename");
}

Graph Snapshot::read(const std::filesystem::path& path, Access access) {
    const bool index = access == Access::Query;
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat snapshot");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular file");
    auto file = stream(fd, "rb");
    Reader in(file.get(), static_cast<std::uint64_t>(info.st_size));
    std::array<char, legacy_magic.size()> header{};
    in.bytes(header.data(), header.size());
    const std::string_view prefix(header.data(), header.size());
    const bool legacy = prefix == legacy_magic;
    if (!legacy) {
        if (!magic.starts_with(prefix)) invalid("unknown signature");
        std::array<char, magic.size() - legacy_magic.size()> suffix{};
        in.bytes(suffix.data(), suffix.size());
        if (std::string_view(suffix.data(), suffix.size()) != magic.substr(header.size())) {
            invalid("unknown signature");
        }
    }
    const auto version = in.number<std::uint8_t>();
    const auto first_version = legacy ? 1 : first_triplebit_version;
    const auto last_version = legacy ? last_legacy_version : snapshot_version;
    if (version < first_version || version > last_version) {
        invalid("unknown version");
    }
    const auto terms = in.number<Id>();
    const auto predicates = in.number<Id>();
    if (predicates > terms) invalid("predicate count exceeds dictionary size");
    const auto bucket_min = version == 1 ? 18U : 24U;
    const auto dictionary_min = version == 3 ? 3U : 9U;
    const auto payload_min = std::uint64_t{terms} * dictionary_min +
                             std::uint64_t{predicates} * bucket_min + 4;
    std::vector<std::string> prefixes;
    if (version == 3) {
        const auto count = in.number<Id>();
        if (count > terms) invalid("prefix count exceeds dictionary size");
        in.require(payload_min + std::uint64_t{count} * 3);
        for (std::uint64_t i = 0; i < count; ++i) {
            auto prefix = in.text(in.varint());
            if (prefix.size() < 2 || prefix.front() != '<' || prefix.back() != '/') {
                invalid("invalid dictionary prefix");
            }
            prefixes.push_back(std::move(prefix));
        }
    }
    in.require(payload_min);

    Graph graph;
    for (std::uint64_t i = 0; i < terms; ++i) {
        std::string_view prefix;
        if (version == 3) {
            const auto id = in.varint();
            if (id > prefixes.size()) invalid("dictionary prefix ID out of range");
            if (id != 0) prefix = prefixes[static_cast<std::size_t>(id - 1)];
        }
        auto term = in.text(version == 3 ? in.varint() : in.number<std::uint64_t>(), prefix);
        if (graph.intern(term) != i + 1) invalid("duplicate term in dictionary");
    }
    Id previous_predicate = 0;
    for (std::uint64_t i = 0; i < predicates; ++i) {
        const auto predicate = in.number<Id>();
        if (predicate <= previous_predicate || predicate > terms) invalid("invalid predicate order or ID");
        previous_predicate = predicate;
        const auto count = in.number<std::uint64_t>();
        if (count == 0 || count > std::vector<Pair>{}.max_size() ||
            count > std::uint64_t{terms} * terms) {
            invalid("invalid bucket row count");
        }
        const auto read_direction = [&](bool object_first, std::vector<Pair>& pairs) {
            const auto blocks = (count - 1) / Graph::block_rows + 1;
            in.require(blocks * 4);
            in.require(count <= std::numeric_limits<std::uint64_t>::max() / 2
                           ? count * 2 : std::numeric_limits<std::uint64_t>::max());
            Graph::Direction direction;
            for (std::uint64_t first = 0; first < count;) {
                Graph::Block block;
                block.object_first = object_first;
                block.size = static_cast<std::size_t>(std::min<std::uint64_t>(Graph::block_rows, count - first));
                const auto length = in.number<std::uint32_t>();
                if (length < block.size * 2 || length > block.size * 10) {
                    invalid("invalid Triple Matrix block length");
                }
                block.bytes.resize(length);
                in.bytes(block.bytes.data(), block.bytes.size());
                std::size_t offset = 0;
                for (std::size_t row = 0; row < block.size; ++row) {
                    if (row % Graph::Block::restart_interval == 0) {
                        block.restarts.push_back(static_cast<std::uint16_t>(offset));
                    }
                    const auto pair = block.decode(offset);
                    if (pair.first > terms || pair.second > terms) invalid("Triple Matrix ID out of range");
                    if (!pairs.empty() && pair <= pairs.back()) invalid("bucket rows are not strictly sorted");
                    if (row == 0) block.min_key = pair.first;
                    block.max_key = pair.first;
                    pairs.push_back(pair);
                }
                if (offset != block.bytes.size()) invalid("unexpected bytes in Triple Matrix block");
                first += block.size;
                direction.blocks.push_back(std::move(block));
            }
            direction.build_index();
            return direction;
        };
        std::vector<Pair> subjects;
        auto so = read_direction(false, subjects);
        if (version == 1) {
            graph.add_bucket(predicate, std::move(subjects), std::move(so), index);
            continue;
        }
        std::vector<Pair> objects;
        auto os = read_direction(true, objects);
        // Both directions are sorted. For a given object, SO presents its
        // subjects in the same order as its contiguous run in OS.
        std::unordered_map<Id, std::size_t> next_object_row;
        for (std::size_t row = 0; row < objects.size(); ++row) {
            if (row == 0 || objects[row].first != objects[row - 1].first) {
                next_object_row.emplace(objects[row].first, row);
            }
        }
        for (const auto& [subject, object] : subjects) {
            const auto found = next_object_row.find(object);
            if (found == next_object_row.end()) invalid("SO and OS contain different triples");
            auto& row = found->second;
            if (row >= objects.size() || objects[row] != Pair{object, subject}) {
                invalid("SO and OS contain different triples");
            }
            ++row;
        }
        if (index) {
            Graph::index_direction(predicate, subjects, graph.outgoing_);
            Graph::index_direction(predicate, objects, graph.incoming_);
        }
        graph.register_bucket(predicate, Graph::Bucket{std::move(so), std::move(os), count});
    }
    in.finish();
    if (index) graph.seal_indexes();
    return graph;
}

}  // namespace triplebit::detail

namespace triplebit {

Store Store::open(const std::filesystem::path& path) {
    using detail::Snapshot;
    return Store(std::make_shared<detail::Graph>(Snapshot::read(path, Snapshot::Access::Query)));
}

void Store::save(const std::filesystem::path& path) const {
    const detail::SnapshotWriterLock lock(path);
    detail::Snapshot::publish(*graph_, path, lock.parent_fd());
}

std::uint64_t Store::edit_snapshot(const std::filesystem::path& path, std::istream& triples, Edit edit) {
    if (edit == Edit::Delete) return detail::Snapshot::edit(path, &triples, nullptr).deleted;
    return detail::Snapshot::edit(path, nullptr, &triples).inserted;
}

Store::UpdateResult Store::update_snapshot(const std::filesystem::path& path,
                                          std::istream& deletions, std::istream& insertions) {
    return detail::Snapshot::edit(path, &deletions, &insertions);
}

}  // namespace triplebit
