#include "disk.hpp"
#include "syntax.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <cstdio>
#include <fcntl.h>
#include <limits>
#include <memory>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <type_traits>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

namespace triplebit::detail {
namespace {

constexpr std::string_view magic = "TRIPLEBIT";
constexpr std::string_view legacy_magic = "TRIPBIT";
constexpr std::uint8_t last_legacy_version = 3;
constexpr std::uint8_t first_triplebit_version = 3;
constexpr std::uint8_t snapshot_version = 4;
constexpr std::string_view disk_footer = "TBDISK04";
constexpr std::size_t minimum_disk_budget = 65536;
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
    explicit SnapshotWriterLock(const std::filesystem::path& path, int mode = LOCK_EX)
        : directory_(::open(parent_of(path).c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC),
                     "open snapshot directory") {
        // Lock the directory inode, which remains stable across snapshot renames.
        while (::flock(directory_.get(), mode) != 0) {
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

    void finish() { number(checksum_.value(), false); }
    std::uint64_t position() const {
        const auto offset = ::ftello(file_);
        if (offset < 0) io_error("tell snapshot");
        return static_cast<std::uint64_t>(offset);
    }
    void record(const std::uint64_t* fields, std::size_t count) {
        Checksum checksum;
        for (std::size_t field = 0; field < count; ++field) {
            std::array<std::uint8_t, 8> encoded{};
            for (std::size_t i = 0; i < encoded.size(); ++i) {
                encoded[i] = static_cast<std::uint8_t>(fields[field] >> (i * 8));
            }
            checksum.update(encoded.data(), encoded.size());
            bytes(encoded.data(), encoded.size(), false);
        }
        number(checksum.value(), false);
    }

private:
    std::FILE* file_;
    Checksum checksum_;
};

class Reader {
public:
    Reader(std::FILE* file, std::uint64_t size) : file_(file), remaining_(size) {}
    void limit(std::uint64_t size) {
        require(size);
        remaining_ = size;
    }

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

    void finish(bool embedded) {
        if (remaining_ != sizeof(std::uint32_t)) invalid("unexpected bytes after payload");
        if (number<std::uint32_t>(false) != checksum_.value()) invalid("checksum mismatch");
        if (!embedded && std::fgetc(file_) != EOF) invalid("unexpected bytes after checksum");
        if (std::ferror(file_)) io_error("read snapshot");
    }

private:
    std::FILE* file_;
    std::uint64_t remaining_;
    Checksum checksum_;
};

constexpr std::string_view wal_magic = "TBWAL001";

struct JournalBatch {
    Store::Edit edit;
    std::string triples;
};

struct Journal {
    std::filesystem::path directory;
    std::string generation;
    std::map<std::uint64_t, std::filesystem::path> segments;
};

std::string snapshot_generation(const std::filesystem::path& path) {
    struct stat info {};
    if (::stat(path.c_str(), &info) != 0) io_error("stat transaction snapshot");
    if (!S_ISREG(info.st_mode)) throw std::runtime_error("transaction snapshots must be regular files");
#ifdef __APPLE__
    const auto modified = info.st_mtimespec;
#else
    const auto modified = info.st_mtim;
#endif
    return std::to_string(info.st_dev) + "-" + std::to_string(info.st_ino) + "-" +
        std::to_string(info.st_size) + "-" + std::to_string(modified.tv_sec) + "-" +
        std::to_string(modified.tv_nsec);
}

[[noreturn]] void overlay_budget() {
    throw std::runtime_error("committed WAL exceeds disk query budget; increase the budget or checkpoint");
}

Journal journal_for(const std::filesystem::path& path,
                    std::size_t catalogue_budget = std::numeric_limits<std::size_t>::max()) {
    Journal journal{path.string() + ".wal", snapshot_generation(path), {}};
    struct stat info {};
    if (::lstat(journal.directory.c_str(), &info) != 0) {
        if (errno == ENOENT) return journal;
        io_error("stat transaction journal");
    }
    if (!S_ISDIR(info.st_mode)) throw std::runtime_error("transaction journal must be a directory");
    const auto prefix = journal.generation + ".";
    for (const auto& entry : std::filesystem::directory_iterator(journal.directory)) {
        const auto name = entry.path().filename().string();
        if (!name.starts_with(prefix) || !name.ends_with(".txn")) continue;
        const std::string_view index(name.data() + prefix.size(), name.size() - prefix.size() - 4);
        std::uint64_t sequence = 0;
        const auto parsed = std::from_chars(index.data(), index.data() + index.size(), sequence);
        const auto bytes = 256 + entry.path().native().size() * 2;
        if (bytes > catalogue_budget) overlay_budget();
        catalogue_budget -= bytes;
        if (parsed.ec != std::errc{} || parsed.ptr != index.data() + index.size() || sequence == 0 ||
            !journal.segments.emplace(sequence, entry.path()).second) invalid("invalid WAL sequence");
    }
    std::uint64_t previous = 0;
    for (const auto& entry : journal.segments) {
        if (entry.first != ++previous) invalid("missing WAL transaction");
    }
    return journal;
}

void remove_segments(const Journal& journal) {
    if (journal.segments.empty()) return;
    Descriptor dir(::open(journal.directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                   "open transaction journal");
    for (const auto& entry : journal.segments) {
        if (::unlink(entry.second.c_str()) != 0) io_error("remove checkpointed WAL transaction");
    }
    if (::fsync(dir.get()) != 0) io_error("sync checkpointed WAL directory");
}

void sync_and_close(File& file) {
    if (std::fflush(file.get()) != 0) io_error("flush database file");
    if (::fsync(::fileno(file.get())) != 0) io_error("sync database file");
    if (std::fclose(file.release()) != 0) io_error("close database file");
}

void append_journal(const Journal& journal, const std::vector<JournalBatch>& batches, int parent_fd) {
    if (batches.empty()) return;
    if (::mkdir(journal.directory.c_str(), 0700) != 0 && errno != EEXIST) io_error("create transaction journal");
    Descriptor directory(::open(journal.directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                         "open transaction journal");
    // Persist the directory entry even when a previous interrupted commit created it.
    if (::fsync(parent_fd) != 0) io_error("sync transaction journal parent");
    const auto previous = journal.segments.empty() ? 0 : journal.segments.rbegin()->first;
    if (previous == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("WAL sequence exhausted");
    const auto sequence = previous + 1;
    TemporaryPath temporary(journal.directory);
    Descriptor fd(temporary.create(), "create WAL transaction");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(wal_magic.data(), wal_magic.size());
    out.number(sequence);
    out.number(static_cast<std::uint64_t>(batches.size()));
    for (const auto& batch : batches) {
        out.number<std::uint8_t>(batch.edit == Store::Edit::Insert ? 1 : 2);
        out.number(static_cast<std::uint64_t>(batch.triples.size()));
        out.bytes(batch.triples.data(), batch.triples.size());
    }
    out.finish();
    sync_and_close(file);
    temporary.replace(journal.directory / (journal.generation + "." + std::to_string(sequence) + ".txn"));
    if (::fsync(directory.get()) != 0) io_error("sync published WAL transaction");
}

}  // namespace

struct Snapshot {
    enum class Access { Query, Edit };

    static Graph read(const std::filesystem::path& path, Access access);
    static Graph recover(const std::filesystem::path& path, const Journal& journal, Access access);
    static std::uint64_t apply(Graph& graph, std::istream& input, Store::Edit edit,
                               std::vector<JournalBatch>& batches);
    static Graph open_disk(const std::filesystem::path& path, std::size_t budget, const Journal& journal);
    static void publish(const Graph& graph, const std::filesystem::path& path, int parent_fd);
    static void write_graph(const Graph& graph, Writer& out);
    static Store::UpdateResult edit(const std::filesystem::path& path,
                                    std::istream* deletions, std::istream* insertions);
};

template<class Limit, class Apply>
void replay_journal(const Journal& journal, Limit payload_limit, Apply apply) {
    for (const auto& [sequence, segment] : journal.segments) {
        Descriptor fd(::open(segment.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                      "open WAL transaction");
        struct stat info {};
        if (::fstat(fd.get(), &info) != 0) io_error("stat WAL transaction");
        if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular WAL transaction");
        auto file = stream(fd, "rb");
        Reader input(file.get(), static_cast<std::uint64_t>(info.st_size));
        std::array<char, wal_magic.size()> header{};
        input.bytes(header.data(), header.size());
        if (std::string_view(header.data(), header.size()) != wal_magic ||
            input.number<std::uint64_t>() != sequence) invalid("invalid WAL header");
        const auto batches = input.number<std::uint64_t>();
        if (batches == 0 || batches > static_cast<std::uint64_t>(info.st_size) / 10) invalid("invalid WAL batch count");
        for (std::uint64_t i = 0; i < batches; ++i) {
            const auto tag = input.number<std::uint8_t>();
            if (tag != 1 && tag != 2) invalid("unknown WAL operation");
            const auto size = input.number<std::uint64_t>();
            payload_limit(size);
            std::istringstream triples(input.text(size));
            apply(triples, tag == 1 ? Store::Edit::Insert : Store::Edit::Delete);
        }
        input.finish(false);
    }
}

Graph Snapshot::recover(const std::filesystem::path& path, const Journal& journal, Access access) {
    if (journal.segments.empty()) return read(path, access);
    auto graph = read(path, Access::Edit);
    replay_journal(journal, [](std::uint64_t) {}, [&](std::istream& triples, Store::Edit edit) {
        graph.apply_changes(triples, edit);
    });
    if (access == Access::Query) graph.rebuild_postings();
    return graph;
}

std::uint64_t Snapshot::apply(Graph& graph, std::istream& input, Store::Edit edit,
                              std::vector<JournalBatch>& batches) {
    std::ostringstream triples;
    triples.exceptions(std::ios::badbit | std::ios::failbit);
    const auto count = graph.apply_changes(input, edit, &triples);
    if (count != 0) batches.push_back({edit, std::move(triples).str()});
    return count;
}

Store::UpdateResult Snapshot::edit(const std::filesystem::path& path,
                                   std::istream* deletions, std::istream* insertions) {
    const auto target = std::filesystem::canonical(path);
    const SnapshotWriterLock lock(target);
    const auto journal = journal_for(target);
    auto graph = recover(target, journal, Access::Edit);
    std::vector<JournalBatch> batches;
    Store::UpdateResult result;
    if (deletions != nullptr) result.deleted = apply(graph, *deletions, Store::Edit::Delete, batches);
    if (insertions != nullptr) result.inserted = apply(graph, *insertions, Store::Edit::Insert, batches);
    append_journal(journal, batches, lock.parent_fd());
    return result;
}

void Snapshot::publish(const Graph& graph, const std::filesystem::path& path, int parent_fd) {
    TemporaryPath temporary(parent_of(path));
    Descriptor fd(temporary.create(), "create temporary snapshot");
    auto file = stream(fd, "wb");
    if (graph.disk_ && graph.disk_changes_.empty()) graph.disk_->copy_to(file.get());
    else {
        Writer out(file.get());
        if (graph.disk_) {
            Graph materialized;
            std::pmr::string term;
            const auto terms = graph.disk_->count(Graph::Disk::Terms) + graph.dictionary_.size() - 1;
            for (std::uint64_t i = 1; i <= terms; ++i) {
                graph.read_term(static_cast<Id>(i), term);
                if (materialized.intern(std::string(term)) != i) invalid("duplicate disk term during save");
            }
            Graph::TripleGroups groups;
            Graph::Cursor cursor;
            cursor.reset(graph, {});
            Triple triple;
            while (cursor.next(triple)) groups[triple[1]].emplace_back(triple[0], triple[2]);
            for (auto& [predicate, pairs] : groups) {
                std::sort(pairs.begin(), pairs.end());
                materialized.add_bucket(predicate, std::move(pairs), {}, false);
            }
            write_graph(materialized, out);
        } else {
            write_graph(graph, out);
        }
    }
    sync_and_close(file);
    temporary.replace(path);
    if (::fsync(parent_fd) != 0) io_error("sync snapshot directory after rename");
}

void Snapshot::write_graph(const Graph& graph, Writer& out) {
    using Disk = Graph::Disk;
    using Record = Disk::Record;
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
    std::vector<std::uint64_t> prefix_offsets{0};
    for (const auto prefix : prefixes) {
        out.varint(prefix.size());
        prefix_offsets.push_back(out.position());
        out.bytes(prefix.data(), prefix.size());
    }
    std::vector<Record> terms;
    for (std::size_t i = 1; i < graph.dictionary_.size(); ++i) {
        const std::string_view term = graph.dictionary_[i];
        const auto prefix = prefix_of(term);
        const auto prefix_id = prefix.empty() ? 0 : prefix_ids.at(prefix);
        const auto suffix = term.substr(prefix.size());
        out.varint(prefix_id);
        out.varint(suffix.size());
        Checksum checksum;
        checksum.update(term.data(), term.size());
        terms.push_back({prefix_offsets[prefix_id], prefix.size(), out.position(), suffix.size(), checksum.value()});
        out.bytes(suffix.data(), suffix.size());
    }
    std::vector<Record> buckets, chunks, outgoing, incoming;
    for (const auto& [predicate, bucket] : graph.buckets_) {
        out.number(predicate);
        out.number(bucket.size);
        buckets.push_back({predicate, bucket.size, chunks.size(), chunks.size() + bucket.so.blocks.size()});
        for (const auto* direction : {&bucket.so, &bucket.os}) {
            auto& postings = direction == &bucket.so ? outgoing : incoming;
            for (const auto& block : direction->blocks) {
                out.number(static_cast<std::uint32_t>(block.bytes.size()));
                Checksum checksum;
                checksum.update(block.bytes.data(), block.bytes.size());
                chunks.push_back({block.min_key, block.max_key, out.position(), block.bytes.size(),
                                  checksum.value(), block.size});
                out.bytes(block.bytes.data(), block.bytes.size());
                std::size_t offset = 0;
                for (std::size_t row = 0; row < block.size; ++row) {
                    const auto key = block.decode(offset).first;
                    if (postings.empty() || postings.back()[0] != key || postings.back()[1] != predicate) {
                        postings.push_back({key, predicate, 0});
                    }
                    ++postings.back()[2];
                }
            }
        }
    }
    out.finish();
    const auto base_end = out.position();
    std::vector<Id> lexical(terms.size());
    std::iota(lexical.begin(), lexical.end(), Id{1});
    std::sort(lexical.begin(), lexical.end(), [&](Id a, Id b) { return graph.dictionary_[a] < graph.dictionary_[b]; });
    std::sort(outgoing.begin(), outgoing.end());
    std::sort(incoming.begin(), incoming.end());
    std::array<std::uint64_t, 2 + 2 * Disk::TableCount> footer{base_end, graph.size()};
    const auto write_table = [&](Disk::Table table, const auto& records) {
        footer[2 + 2 * table] = out.position();
        footer[3 + 2 * table] = records.size();
        for (const auto& entry : records) {
            if constexpr (std::is_same_v<std::decay_t<decltype(entry)>, Record>) {
                out.record(entry.data(), Disk::widths[table]);
            } else {
                const std::uint64_t id = entry;
                out.record(&id, 1);
            }
        }
    };
    write_table(Disk::Terms, terms);
    write_table(Disk::Lexical, lexical);
    write_table(Disk::Buckets, buckets);
    write_table(Disk::Chunks, chunks);
    write_table(Disk::Outgoing, outgoing);
    write_table(Disk::Incoming, incoming);
    out.record(footer.data(), footer.size());
    out.bytes(disk_footer.data(), disk_footer.size(), false);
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
    if (version == 4) {
        Descriptor copy(::dup(::fileno(file.get())), "duplicate snapshot");
        Graph::Disk disk(copy.get(), static_cast<std::uint64_t>(info.st_size));
        copy.release();
        in.limit(disk.base_end - magic.size() - 1);
    }
    const auto terms = in.number<Id>();
    const auto predicates = in.number<Id>();
    if (predicates > terms) invalid("predicate count exceeds dictionary size");
    const auto bucket_min = version == 1 ? 18U : 24U;
    const auto dictionary_min = version >= 3 ? 3U : 9U;
    const auto payload_min = std::uint64_t{terms} * dictionary_min +
                             std::uint64_t{predicates} * bucket_min + 4;
    std::vector<std::string> prefixes;
    if (version >= 3) {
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
        if (version >= 3) {
            const auto id = in.varint();
            if (id > prefixes.size()) invalid("dictionary prefix ID out of range");
            if (id != 0) prefix = prefixes[static_cast<std::size_t>(id - 1)];
        }
        auto term = in.text(version >= 3 ? in.varint() : in.number<std::uint64_t>(), prefix);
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
    in.finish(version == 4);
    if (index) graph.seal_indexes();
    return graph;
}

Graph Snapshot::open_disk(const std::filesystem::path& path, std::size_t budget, const Journal& journal) {
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat snapshot");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular file");
    auto disk = std::make_shared<Graph::Disk>(fd.get(), static_cast<std::uint64_t>(info.st_size));
    fd.release();
    Graph graph;
    graph.triple_count_ = disk->triples;
    graph.disk_ = std::move(disk);
    graph.memory_budget_ = budget;
    auto remaining = budget - minimum_disk_budget;
    const auto charge = [&](std::size_t bytes) {
        if (bytes > remaining) overlay_budget();
        remaining -= bytes;
    };
    // Include the temporary segment catalogue while replay is in progress.
    for (const auto& entry : journal.segments) charge(256 + entry.second.native().size() * 2);
    const auto base_terms = graph.disk_->count(Graph::Disk::Terms);
    std::size_t batch_workspace = 0;
    replay_journal(journal, [&](std::uint64_t bytes) {
        if (bytes > remaining / 4) overlay_budget();
        batch_workspace = static_cast<std::size_t>(bytes) * 4;
        charge(batch_workspace);
    }, [&](std::istream& triples, Store::Edit edit) {
        parse_triples(triples, [&](const LexicalTriple& lexical) {
            Triple triple{};
            for (std::size_t i = 0; i < triple.size(); ++i) {
                auto id = graph.lookup(lexical[i]);
                if (id == 0) {
                    if (edit == Store::Edit::Delete) invalid("unknown WAL deletion term");
                    if (lexical[i].size() > remaining / 4 ||
                        base_terms + graph.dictionary_.size() > std::numeric_limits<Id>::max()) overlay_budget();
                    charge(256 + lexical[i].size() * 4);
                    id = static_cast<Id>(base_terms + graph.dictionary_.size());
                    graph.ids_.emplace(lexical[i], id);
                    graph.dictionary_.push_back(lexical[i]);
                }
                triple[i] = id;
            }
            const bool inserted = edit == Store::Edit::Insert;
            auto position = graph.disk_changes_.find(triple);
            if (position == graph.disk_changes_.end()) {
                charge(128);
                graph.disk_changes_.emplace(triple, inserted);
            } else {
                if (position->second == inserted) invalid("repeated effective WAL operation");
                if (position->second) --graph.disk_insertions_;
                position->second = inserted;
            }
            if (inserted) {
                if (graph.triple_count_ == std::numeric_limits<std::uint64_t>::max()) invalid("WAL triple count overflow");
                ++graph.disk_insertions_;
                ++graph.triple_count_;
            } else {
                if (graph.triple_count_ == 0) invalid("WAL triple count underflow");
                --graph.triple_count_;
            }
        });
        remaining += batch_workspace;
    });
    graph.memory_budget_ = minimum_disk_budget + remaining;
    return graph;
}

namespace {

std::uint64_t little_endian(const unsigned char* bytes, std::size_t size) {
    std::uint64_t value = 0;
    for (std::size_t i = 0; i < size; ++i) value |= std::uint64_t{bytes[i]} << (8 * i);
    return value;
}

void decode_record(const unsigned char* bytes, std::size_t count, std::uint64_t* fields) {
    Checksum checksum;
    checksum.update(bytes, count * 8);
    if (little_endian(bytes + count * 8, 4) != checksum.value()) invalid("disk index checksum mismatch");
    for (std::size_t i = 0; i < count; ++i) fields[i] = little_endian(bytes + i * 8, 8);
}

}  // namespace

Graph::Disk::Disk(int fd, std::uint64_t size) : fd_(fd), size_(size) {
    std::array<char, magic.size() + 1> header{};
    if (size_ < header.size()) invalid("truncated snapshot header");
    read(0, header.data(), header.size());
    if (!std::string_view(header.data(), header.size()).starts_with(magic) || header.back() != 4) {
        invalid("disk queries require a v4 snapshot; use triplebit pack to upgrade");
    }
    if (size_ < header.size() + footer_size) invalid("truncated disk index");
    const auto footer_offset = size_ - footer_size;
    std::array<unsigned char, footer_size> bytes{};
    read(footer_offset, bytes.data(), bytes.size());
    if (!std::equal(disk_footer.begin(), disk_footer.end(), bytes.end() - disk_footer.size())) {
        invalid("missing disk index footer");
    }
    std::array<std::uint64_t, 2 + 2 * TableCount> fields{};
    decode_record(bytes.data(), fields.size(), fields.data());
    base_end = fields[0];
    triples = fields[1];
    auto expected = fields[2];
    if (base_end < header.size() + 16 || expected != base_end || expected > footer_offset) {
        invalid("disk index starts outside snapshot");
    }
    for (std::size_t i = 0; i < TableCount; ++i) {
        auto& section = sections[i];
        section = {fields[2 + i * 2], fields[3 + i * 2]};
        const auto stride = record_size(static_cast<Table>(i));
        if (section.offset != expected || section.count > (footer_offset - expected) / stride) {
            invalid("invalid disk index section");
        }
        expected += section.count * stride;
    }
    std::array<unsigned char, 8> counts{};
    read(header.size(), counts.data(), counts.size());
    if (expected != footer_offset || count(Terms) != little_endian(counts.data(), 4) ||
        count(Buckets) != little_endian(counts.data() + 4, 4) || count(Lexical) != count(Terms) ||
        count(Buckets) > count(Terms) || (triples == 0) != (count(Buckets) == 0)) {
        invalid("inconsistent disk index counts");
    }
}

Graph::Disk::~Disk() { ::close(fd_); }

void Graph::Disk::read(std::uint64_t offset, void* buffer, std::size_t size) const {
    if (offset > size_ || size > size_ - offset) invalid("disk read outside snapshot");
    auto* bytes = static_cast<char*>(buffer);
    while (size != 0) {
        const auto n = ::pread(fd_, bytes, std::min<std::size_t>(size, 65536), static_cast<off_t>(offset));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) io_error("read disk snapshot");
        if (n == 0) invalid("truncated disk snapshot");
        bytes += n;
        offset += n;
        size -= static_cast<std::size_t>(n);
    }
}

void Graph::Disk::copy_to(std::FILE* file) const {
    std::array<char, 32768> bytes{};
    for (std::uint64_t offset = 0; offset < size_;) {
        const auto size = static_cast<std::size_t>(std::min<std::uint64_t>(bytes.size(), size_ - offset));
        read(offset, bytes.data(), size);
        if (std::fwrite(bytes.data(), 1, size, file) != size) io_error("copy disk snapshot");
        offset += size;
    }
}

Graph::Disk::Record Graph::Disk::record(Table table, std::uint64_t index) const {
    if (index >= count(table)) invalid("disk index record out of range");
    const auto stride = record_size(table);
    std::array<unsigned char, Record{}.size() * 8 + 4> bytes{};
    read(sections[table].offset + index * stride, bytes.data(), stride);
    Record result{};
    decode_record(bytes.data(), widths[table], result.data());
    return result;
}

std::uint64_t Graph::Disk::lower(Table table, std::uint64_t first, std::uint64_t last,
                                 std::size_t field, std::uint64_t value) const {
    if (first > last || last > count(table)) invalid("invalid disk index range");
    while (first < last) {
        const auto middle = first + (last - first) / 2;
        if (record(table, middle)[field] < value) first = middle + 1;
        else last = middle;
    }
    return first;
}

std::pair<std::uint64_t, std::uint64_t> Graph::Disk::postings(bool incoming, Id id) const {
    const auto table = incoming ? Incoming : Outgoing;
    const auto first = lower(table, 0, count(table), 0, id);
    return {first, lower(table, first, count(table), 0, std::uint64_t{id} + 1)};
}

std::uint64_t Graph::Disk::degree(bool incoming, Id id, Id predicate) const {
    const auto table = incoming ? Incoming : Outgoing;
    const auto [first, last] = postings(incoming, id);
    const auto index = lower(table, first, last, 1, predicate);
    if (index == last) return 0;
    const auto entry = record(table, index);
    return entry[1] == predicate ? entry[2] : 0;
}

Graph::Disk::Record Graph::Disk::bucket(Id predicate) const {
    const auto index = lower(Buckets, 0, count(Buckets), 0, predicate);
    if (index == count(Buckets)) return {};
    const auto entry = record(Buckets, index);
    return entry[0] == predicate ? entry : Record{};
}

Graph::Disk::Record Graph::Disk::term_location(Id id) const {
    if (id == 0 || id > count(Terms)) invalid("disk term ID out of range");
    const auto entry = record(Terms, id - 1);
    const auto contained = [this](std::uint64_t offset, std::uint64_t size) {
        return offset >= magic.size() + 1 && offset < base_end - 4 && size <= base_end - 4 - offset;
    };
    if ((entry[1] != 0 && (!contained(entry[0], entry[1]) || entry[0] + entry[1] > entry[2])) ||
        entry[3] == 0 || !contained(entry[2], entry[3])) invalid("invalid disk term location");
    return entry;
}

Id Graph::Disk::lookup(std::string_view term) const {
    const auto compare = [&](Id id) {
        const auto entry = term_location(id);
        std::array<char, 512> bytes{};
        Checksum checksum;
        std::uint64_t compared = 0;
        int order = 0;
        for (const auto part : {0, 2}) {
            for (std::uint64_t i = 0; i < entry[part + 1];) {
                const auto count = static_cast<std::size_t>(
                    std::min<std::uint64_t>(bytes.size(), entry[part + 1] - i));
                read(entry[part] + i, bytes.data(), count);
                checksum.update(bytes.data(), count);
                if (order == 0) order = std::string_view(bytes.data(), count).compare(term.substr(compared, count));
                compared += count;
                i += count;
            }
        }
        if (checksum.value() != entry[4]) invalid("disk term checksum mismatch");
        return order == 0 && compared < term.size() ? -1 : order;
    };
    const auto term_id = [&](std::uint64_t index) {
        const auto id = record(Lexical, index)[0];
        if (id == 0 || id > count(Terms)) invalid("invalid lexical index ID");
        return static_cast<Id>(id);
    };
    std::uint64_t first = 0, last = count(Lexical);
    while (first < last) {
        const auto middle = first + (last - first) / 2;
        if (compare(term_id(middle)) < 0) first = middle + 1;
        else last = middle;
    }
    if (first == count(Lexical)) return 0;
    const auto id = term_id(first);
    return compare(id) == 0 ? id : 0;
}

void Graph::Disk::read_term(Id id, std::pmr::string& term) const {
    const auto entry = term_location(id);
    const auto length = entry[1] + entry[3];
    if (length > term.max_size()) invalid("disk term is too large");
    term.resize(static_cast<std::size_t>(length));
    if (entry[1] != 0) read(entry[0], term.data(), static_cast<std::size_t>(entry[1]));
    read(entry[2], term.data() + entry[1], static_cast<std::size_t>(entry[3]));
    Checksum checksum;
    checksum.update(term.data(), term.size());
    if (checksum.value() != entry[4]) invalid("disk term checksum mismatch");
}

void Graph::Disk::load_block(std::uint64_t index, bool reversed, Block& block) const {
    const auto entry = record(Chunks, index);
    const auto [min, max, position, bytes, crc, rows] = entry;
    if (min == 0 || min > max || max > count(Terms) || rows == 0 || rows > block_rows ||
        bytes < rows * 2 || bytes > rows * 10 || position < magic.size() + 1 ||
        position > base_end || bytes > base_end - position) invalid("invalid disk chunk descriptor");
    block.min_key = static_cast<Id>(min);
    block.max_key = static_cast<Id>(max);
    block.size = static_cast<std::size_t>(rows);
    block.object_first = reversed;
    block.bytes.reserve(block_rows * 10);
    block.restarts.reserve(block_rows / Block::restart_interval);
    block.bytes.resize(static_cast<std::size_t>(bytes));
    read(position, block.bytes.data(), block.bytes.size());
    Checksum checksum;
    checksum.update(block.bytes.data(), block.bytes.size());
    if (checksum.value() != crc) invalid("disk chunk checksum mismatch");
    block.restarts.clear();
    std::size_t offset = 0;
    Pair previous{};
    for (std::size_t row = 0; row < block.size; ++row) {
        if (row % Block::restart_interval == 0) block.restarts.push_back(static_cast<std::uint16_t>(offset));
        const auto pair = block.decode(offset);
        if (pair.first > count(Terms) || pair.second > count(Terms) || pair <= previous ||
            (row == 0 && pair.first != min)) invalid("invalid disk chunk row");
        previous = pair;
    }
    if (offset != block.bytes.size() || previous.first != max) invalid("invalid disk chunk boundaries");
}

}  // namespace triplebit::detail

namespace triplebit {

struct Store::Transaction::State {
    std::filesystem::path target;
    std::string generation;
    std::size_t sequence;
    detail::Graph graph;
    std::vector<detail::JournalBatch> batches;
    UpdateResult result;
};

Store::Transaction::Transaction(std::unique_ptr<State> state) : state_(std::move(state)) {}
Store::Transaction::Transaction(Transaction&&) noexcept = default;
Store::Transaction& Store::Transaction::operator=(Transaction&&) noexcept = default;
Store::Transaction::~Transaction() = default;

Store::Transaction Store::begin(const std::filesystem::path& path) {
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    const auto journal = detail::journal_for(target);
    auto graph = detail::Snapshot::recover(target, journal, detail::Snapshot::Access::Edit);
    return Transaction(std::make_unique<Transaction::State>(Transaction::State{
        target, journal.generation, journal.segments.size(), std::move(graph), {}, {}}));
}

std::uint64_t Store::Transaction::apply(std::istream& triples, Edit edit) {
    if (!state_) throw std::logic_error("transaction is closed");
    try {
        const auto count = detail::Snapshot::apply(state_->graph, triples, edit, state_->batches);
        auto& total = edit == Edit::Insert ? state_->result.inserted : state_->result.deleted;
        if (count > std::numeric_limits<std::uint64_t>::max() - total) {
            throw std::length_error("transaction change count overflow");
        }
        total += count;
        return count;
    } catch (...) {
        rollback();
        throw;
    }
}

Store Store::Transaction::view() const {
    if (!state_) throw std::logic_error("transaction is closed");
    auto graph = std::make_shared<detail::Graph>(state_->graph);
    graph->rebuild_postings();
    return Store(std::move(graph));
}

Store::UpdateResult Store::Transaction::commit() {
    if (!state_) throw std::logic_error("transaction is closed");
    const auto state = std::move(state_);
    if (state->batches.empty()) return state->result;
    const detail::SnapshotWriterLock lock(state->target);
    const auto journal = detail::journal_for(state->target);
    if (journal.generation != state->generation || journal.segments.size() != state->sequence) {
        throw std::runtime_error("transaction conflict: database changed after begin");
    }
    detail::append_journal(journal, state->batches, lock.parent_fd());
    return state->result;
}

void Store::Transaction::rollback() noexcept { state_.reset(); }

Store Store::open(const std::filesystem::path& path) {
    using detail::Snapshot;
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    return Store(std::make_shared<detail::Graph>(
        Snapshot::recover(target, detail::journal_for(target), Snapshot::Access::Query)));
}

Store Store::open_disk(const std::filesystem::path& path, std::size_t memory_budget) {
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    if (memory_budget < detail::minimum_disk_budget) {
        throw std::invalid_argument("disk query budget must be at least 65536 bytes");
    }
    const auto journal = detail::journal_for(target, memory_budget - detail::minimum_disk_budget);
    return Store(std::make_shared<detail::Graph>(detail::Snapshot::open_disk(target, memory_budget, journal)));
}

void Store::checkpoint(const std::filesystem::path& path) {
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target);
    const auto journal = detail::journal_for(target);
    if (journal.segments.empty()) return;
    auto graph = detail::Snapshot::recover(target, journal, detail::Snapshot::Access::Edit);
    detail::Snapshot::publish(graph, target, lock.parent_fd());
    detail::remove_segments(journal);
}

void Store::save(const std::filesystem::path& path) const {
    const auto target = std::filesystem::weakly_canonical(detail::parent_of(path)) / path.filename();
    const detail::SnapshotWriterLock lock(target);
    std::optional<detail::Journal> journal;
    if (std::filesystem::is_regular_file(std::filesystem::symlink_status(target))) {
        journal = detail::journal_for(target);
    }
    detail::Snapshot::publish(*graph_, target, lock.parent_fd());
    if (journal) detail::remove_segments(*journal);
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
