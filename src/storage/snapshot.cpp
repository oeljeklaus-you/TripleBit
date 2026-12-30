#include "disk.hpp"
#include "checksum.hpp"
#include "dataset_backup.hpp"
#include "dataset_vacuum.hpp"
#include "common/external_sort.hpp"
#include "query/algebra.hpp"
#include "recovery_test.hpp"
#include "checkpoint_diagnostic.hpp"
#include "checkpoint_order.hpp"
#include "managed_write_probe.hpp"
#include "replay_term_cache.hpp"
#include "memory_session.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
#include "memory_generation.hpp"
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
#include "apc_owner_reference.hpp"
#endif
#include "receipt_page.hpp"
#include "catalog_identity.hpp"
#include "receipt_archive.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/iri_reference.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <iterator>
#include <limits>
#include <memory>
#include <numeric>
#include <random>
#include <sstream>
#include <span>
#include <stdexcept>
#include <system_error>
#include <tuple>
#include <type_traits>
#include <thread>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#else
#include <openssl/evp.h>
#endif

namespace triplebit::detail {
namespace {

constexpr std::string_view magic = "TRIPLEBIT";
constexpr std::string_view legacy_magic = "TRIPBIT";
constexpr std::uint8_t last_legacy_version = 3;
constexpr std::uint8_t first_triplebit_version = 3;
constexpr std::uint8_t snapshot_version = 5;
constexpr std::size_t identity_bytes = 28;
constexpr std::uint64_t backup_flag = std::uint64_t{1} << 63;
constexpr std::string_view disk_footer = "TBDISK04";
constexpr std::size_t minimum_disk_budget = 65536;
constexpr std::size_t verified_replay_workspace = 32 * 1024 * 1024;
constexpr std::size_t minimum_build_budget = 128 * 1024;

[[noreturn]] void io_error(const char* operation) {
    throw std::system_error(errno, std::generic_category(), operation);
}

[[noreturn]] void invalid(const char* reason) {
    throw std::runtime_error(std::string("invalid TripleBit snapshot: ") + reason);
}

void check_read_stop(const std::stop_token& stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
}

class Descriptor {
public:
    Descriptor(int fd, const char* operation) : fd_(fd) {
        if (fd_ < 0) io_error(operation);
    }
    ~Descriptor() { if (fd_ >= 0) ::close(fd_); }
    Descriptor(Descriptor&& other) noexcept : fd_(std::exchange(other.fd_, -1)) {}
    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;
    int get() const { return fd_; }
    void release() { fd_ = -1; }

private:
    int fd_;
};

void check_recorded_storage_reserve(const std::filesystem::path& root, std::uint64_t minimum) {
    if (minimum == 0) return;
    const int fd = ::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) throw RecordedStorageProbeUnavailable();
    Descriptor directory(fd, "open storage capacity directory");
    struct statvfs info {};
    if (::fstatvfs(directory.get(), &info) != 0 || info.f_frsize == 0 ||
        info.f_bavail > info.f_blocks)
        throw RecordedStorageProbeUnavailable();
    // Compare whole available blocks against ceil(minimum / fragment size)
    // without multiplying potentially overflowing filesystem counters.
    const auto required = minimum / info.f_frsize + (minimum % info.f_frsize != 0);
    if (info.f_bavail < required) throw RecordedStorageReserve();
}

std::filesystem::path parent_of(const std::filesystem::path& path) {
    return path.has_parent_path() ? path.parent_path() : std::filesystem::path(".");
}

using CheckpointClock = std::chrono::steady_clock;

CheckpointClock::time_point checkpoint_mark(const Store::CheckpointTiming* timing) {
    return timing ? CheckpointClock::now() : CheckpointClock::time_point{};
}

std::uint64_t checkpoint_elapsed(CheckpointClock::time_point from, CheckpointClock::time_point to) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(to - from).count();
}

using AdmissionDeadline = std::optional<std::chrono::steady_clock::time_point>;

AdmissionDeadline write_admission_deadline(std::chrono::milliseconds timeout) {
    using Clock = std::chrono::steady_clock;
    if (timeout.count() <= 0) return {};
    const auto start = Clock::now();
    const auto remaining = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::time_point::max() - start);
    return start + std::min(timeout, remaining);
}

void check_write_admission(const AdmissionDeadline& deadline) {
    if (deadline && std::chrono::steady_clock::now() >= *deadline)
        throw std::runtime_error("managed write admission timed out before transaction");
}

class SnapshotWriterLock {
public:
    enum class Wait { Block, Try };
    SnapshotWriterLock(const std::filesystem::path& path, Wait wait)
        : SnapshotWriterLock(path, LOCK_EX, {}, {}, wait) {}

    explicit SnapshotWriterLock(const std::filesystem::path& path, int mode = LOCK_EX,
                                AdmissionDeadline deadline = {}, std::stop_token stop = {},
                                Wait wait = Wait::Block)
        : directory_(::open(parent_of(path).c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC),
                     "open snapshot directory") {
        // Lock the directory inode, which remains stable across snapshot renames.
        if (wait == Wait::Try) {
            while (::flock(directory_.get(), mode | LOCK_NB) != 0) {
                if (errno == EINTR) continue;
                if (errno != EWOULDBLOCK && errno != EAGAIN) io_error("lock snapshot directory");
                locked_ = false;
                break;
            }
            return;
        }
        if (!deadline && !stop.stop_possible()) {
            change_mode(mode);
            return;
        }
        for (;;) {
            check_read_stop(stop);
            check_write_admission(deadline);
            if (::flock(directory_.get(), mode | LOCK_NB) == 0) {
                check_read_stop(stop);
                check_write_admission(deadline);
                return;
            }
            if (errno == EINTR) continue;
            if (errno != EWOULDBLOCK && errno != EAGAIN) io_error("lock snapshot directory");
            const auto next = std::chrono::steady_clock::now() + std::chrono::milliseconds(2);
            std::this_thread::sleep_until(deadline ? std::min(next, *deadline) : next);
        }
    }

    // The OS may drop the existing lock before granting the new one.
    // Callers changing modes must revalidate what was captured earlier.
    void change_mode(int mode) const {
        while (::flock(directory_.get(), mode) != 0) {
            if (errno != EINTR) io_error("lock snapshot directory");
        }
    }

    int parent_fd() const { return directory_.get(); }
    bool locked() const { return locked_; }

private:
    const Descriptor directory_;
    bool locked_ = true;
};

// Independent of the snapshot publication lock and reader/vacuum pin.
// Transactions acquire the shared gate before reading HEAD. The opt-in WAL
// compactor takes it exclusively only at publication, and never queues.
class DatasetWriteAdmission {
public:
    using Clock = std::chrono::steady_clock;
    enum class Mode { Shared, TryExclusive, Coordinated };
    explicit DatasetWriteAdmission(const std::filesystem::path& root, Mode kind = Mode::Shared,
                                   std::optional<Clock::time_point> deadline = std::nullopt)
        : fd_(::open((root / (kind == Mode::Coordinated ? "HTTP-WRITER" : "WRITERS")).c_str(),
                     O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK, 0600),
              "open managed write admission") {
        struct stat info {};
        if (::fstat(fd_.get(), &info) != 0) io_error("stat managed write admission");
        if (!S_ISREG(info.st_mode))
            throw std::runtime_error("managed write admission is not a regular file");
        const bool try_exclusive = kind == Mode::TryExclusive;
        const int mode = (kind == Mode::Shared ? LOCK_SH : LOCK_EX) | ((try_exclusive || deadline) ? LOCK_NB : 0);
        for (;;) {
            if (deadline && Clock::now() >= *deadline)
                throw std::runtime_error("managed write admission timed out before transaction");
            if (::flock(fd_.get(), mode) == 0) {
                if (deadline && Clock::now() >= *deadline)
                    throw std::runtime_error("managed write admission timed out before transaction");
                locked_ = true;
                return;
            }
            if (errno == EINTR) continue;
            if (errno != EWOULDBLOCK && errno != EAGAIN)
                io_error("lock managed write admission");
            if (try_exclusive) return;
            if (!deadline) io_error("lock managed write admission");
            std::this_thread::sleep_until(std::min(*deadline, Clock::now() + std::chrono::milliseconds(2)));
        }
    }

    bool locked() const { return locked_; }

private:
    Descriptor fd_;
    bool locked_ = false;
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
    explicit TemporaryPath(const std::filesystem::path& directory, std::string_view generation = {})
        : path_((directory / (generation.empty() ? ".triplebit-XXXXXX" :
                              ".triplebit-" + std::string(generation) + "-XXXXXX")).string()) {}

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

    void publish_new(const std::filesystem::path& destination) {
        if (::link(path_.c_str(), destination.c_str()) != 0) io_error("publish new snapshot");
        if (::unlink(path_.c_str()) != 0) io_error("remove temporary snapshot link");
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
    void record(const std::uint64_t* fields, std::size_t count, bool checked = false) {
        Checksum checksum;
        for (std::size_t field = 0; field < count; ++field) {
            std::array<std::uint8_t, 8> encoded{};
            for (std::size_t i = 0; i < encoded.size(); ++i) {
                encoded[i] = static_cast<std::uint8_t>(fields[field] >> (i * 8));
            }
            checksum.update(encoded.data(), encoded.size());
            bytes(encoded.data(), encoded.size(), checked);
        }
        number(checksum.value(), checked);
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

    std::uint64_t position() const { return position_; }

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
        position_ += size;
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
    std::uint64_t position_ = 0;
    Checksum checksum_;
};

// Expose exactly one WAL batch to the parser while preserving the segment checksum.
class WalBatchBuffer final : public std::streambuf {
public:
    WalBatchBuffer(Reader& reader, std::uint64_t size, std::stop_token stop)
        : reader_(reader), remaining_(size), stop_(stop) {
        if (size == 0) invalid("empty WAL batch");
        reader_.require(size);
    }

protected:
    int_type underflow() override {
        if (stop_.stop_possible()) observe_recovery_stage(RecoveryStage::WalReplayPayloadRefill);
        check_read_stop(stop_);
        if (remaining_ == 0) return traits_type::eof();
        const auto count = static_cast<std::size_t>(std::min<std::uint64_t>(remaining_, buffer_.size()));
        reader_.bytes(buffer_.data(), count);
        check_read_stop(stop_);
        remaining_ -= count;
        setg(buffer_.data(), buffer_.data(), buffer_.data() + count);
        return traits_type::to_int_type(*gptr());
    }

private:
    Reader& reader_;
    std::uint64_t remaining_;
    std::stop_token stop_;
    std::array<char, 4096> buffer_;
};

void write_snapshot_header(Writer& out, std::uint64_t high, std::uint64_t low,
                           std::uint64_t version, Id terms, Id predicates) {
    out.bytes(magic.data(), magic.size());
    out.number(snapshot_version);
    const std::array fields{high, low, version};
    out.record(fields.data(), fields.size(), true);
    out.number(terms);
    out.number(predicates);
}

// The sequential payload precedes its indexes. Spool records as their
// offsets become known, then append them to the published snapshot.
class IndexSpool {
public:
    explicit IndexSpool(std::size_t width) : file_(std::tmpfile(), &std::fclose),
        writer_(file_.get()), width_(width) {
        if (!file_) io_error("create snapshot index scratch file");
    }

    void append(const std::array<std::uint64_t, 6>& record) {
        writer_.record(record.data(), width_);
        ++count_;
    }

    std::uint64_t size() const { return count_; }

    void append_to(Writer& output, std::stop_token stop = {}) {
        if (::fseeko(file_.get(), 0, SEEK_SET) != 0) io_error("rewind snapshot index");
        std::array<char, 4096> buffer;
        auto remaining = count_ * (width_ * 8 + 4);
        while (remaining != 0) {
            check_read_stop(stop);
            const auto length = std::min<std::uint64_t>(remaining, buffer.size());
            if (std::fread(buffer.data(), 1, length, file_.get()) != length) {
                if (std::ferror(file_.get())) io_error("read snapshot index");
                throw std::runtime_error("truncated snapshot index scratch file");
            }
            output.bytes(buffer.data(), length, false);
            remaining -= length;
        }
    }

private:
    File file_;
    Writer writer_;
    std::size_t width_;
    std::uint64_t count_ = 0;
};

// Private scratch storage for bulk construction and staged WAL batches.
class ScratchFile {
public:
    ScratchFile() : file_(std::tmpfile(), &std::fclose) {
        if (!file_) io_error("create scratch file");
    }

    off_t position() const {
        const auto result = ::ftello(file_.get());
        if (result < 0) io_error("tell scratch file");
        return result;
    }

    void seek(off_t offset) {
        if (::fseeko(file_.get(), offset, SEEK_SET) != 0) io_error("seek scratch file");
    }

    void rewind() { seek(0); }

    void write(const void* data, std::size_t size) {
        if (std::fwrite(data, 1, size, file_.get()) != size) io_error("write scratch file");
    }

    void read(void* data, std::size_t size) {
        if (std::fread(data, 1, size, file_.get()) != size) {
            if (std::ferror(file_.get())) io_error("read scratch file");
            throw std::runtime_error("truncated scratch file");
        }
    }

    template<class Record>
    void append(const Record& record) { write(&record, sizeof(record)); }

    template<class Record>
    Record next() {
        Record record{};
        read(&record, sizeof(record));
        return record;
    }

private:
    File file_;
};

// Numeric scratch keys use a fixed-width record rather than text encoding.
SortRow bulk_key(const Triple& key, Budget& memory, std::uint64_t ordinal = 0) {
    return {Text(reinterpret_cast<const char*>(key.data()), sizeof(Id) * key.size(), &memory), ordinal};
}

Triple bulk_key(const SortRow& row) {
    Triple key{};
    std::memcpy(key.data(), row.data.data(), sizeof(Id) * key.size());
    return key;
}

struct CheckpointChange {
    Triple triple;
    int delta;
};

// Each pass consumes the same records in a different index order. Small
// changes use a vector; larger passes use fixed-width records in a scratch file.
class CheckpointChanges {
public:
    CheckpointChanges(std::size_t capacity, bool spill) {
        if (spill) file_.emplace();
        else rows_.reserve(capacity);
    }

    void append(const CheckpointChange& change) {
        if (file_) {
            file_->append(change);
            proof_.observe(change.triple);  // Only successful appends extend the proof.
        } else rows_.push_back(change);
        ++size_;
    }

    std::size_t size() const { return size_; }

    CheckpointChange at(std::size_t i) {
        if (!file_) return rows_.at(i);
        if (i >= size_) throw std::out_of_range("checkpoint change index");
        if (i < first_ || i - first_ >= cached_) {
            first_ = i - i % cache_.size();
            cached_ = std::min(cache_.size(), size_ - first_);
            if (first_ > static_cast<std::uint64_t>(std::numeric_limits<off_t>::max()) / sizeof(CheckpointChange))
                throw std::length_error("checkpoint scratch file too large");
            file_->seek(static_cast<off_t>(first_ * sizeof(CheckpointChange)));
            file_->read(cache_.data(), cached_ * sizeof(CheckpointChange));
        }
        return cache_[i - first_];
    }

    bool proves_order(const Triple& columns) const noexcept {
        return file_.has_value() && size_ > 1 && proof_.proves(columns);
    }

    void sort(Triple columns, std::size_t workspace, std::stop_token stop = {}) {
        check_read_stop(stop);
        const auto key = [&](const Triple& t) { return checkpoint_order_key(t, columns); };
        if (!file_) {
            std::sort(rows_.begin(), rows_.end(), [&](const auto& a, const auto& b) {
                return key(a.triple) < key(b.triple);
            });
            check_read_stop(stop);
            return;
        }
        if (proves_order(columns)) {
            if (auto* trace = active_checkpoint_diagnostic) ++trace->spill_sorts_skipped;
            return;
        }
        Budget memory(workspace, nullptr);
        SortBuffer sorter(memory, workspace, true, std::nullopt, [&](const SortRow& a, const SortRow& b) {
            return key(bulk_key(a)) < key(bulk_key(b));
        }, {}, {}, stop);
        file_->rewind();
        for (std::size_t i = 0; i < size_; ++i) {
            check_read_stop(stop);
            const auto change = file_->next<CheckpointChange>();
            auto row = bulk_key(change.triple, memory, change.delta > 0);
            sorter.add(row);
        }
        ScratchFile sorted;
        CheckpointOrderProof replacement;
        std::size_t emitted = 0;
        sorter.finish([&](const SortRow& row) {
            const CheckpointChange change{bulk_key(row), row.ordinal ? 1 : -1};
            if (emitted == size_) invalid("checkpoint scratch sort count overflow");
            sorted.append(change);
            replacement.observe(change.triple);
            ++emitted;
            return false;
        });
        if (emitted != size_) invalid("checkpoint scratch sort count mismatch");
        check_read_stop(stop);
        // The old proof and cache are retained until the complete sorted
        // scratch stream has been written and its cardinality verified.
        file_ = std::move(sorted);
        proof_ = replacement;
        cached_ = 0;
        if (auto* trace = active_checkpoint_diagnostic) ++trace->spill_sorts_performed;
    }

private:
    std::vector<CheckpointChange> rows_;
    std::optional<ScratchFile> file_;
    std::array<CheckpointChange, 64> cache_;
    std::size_t size_ = 0, first_ = 0, cached_ = 0;
    CheckpointOrderProof proof_;
};

// Two spool proofs, one temporary replacement proof, one emitted count and
// one selected spool reference fit within the existing 64 KiB disk reserve.
static_assert(3 * sizeof(CheckpointOrderProof) + sizeof(std::size_t) + sizeof(CheckpointChanges*) <= 64);

constexpr std::string_view legacy_wal_magic = "TBWAL001";
constexpr std::string_view wal_magic = "TBWAL002";
constexpr std::string_view head_magic = "TBHEAD01";

struct Identity {
    std::uint64_t high, low, version;
    bool backup() const { return (version & backup_flag) != 0; }
    bool operator==(const Identity&) const = default;
};

void decode_record(const unsigned char* bytes, std::size_t count, std::uint64_t* fields);

Identity decode_identity(const unsigned char* bytes) {
    std::array<std::uint64_t, 3> fields{};
    decode_record(bytes, fields.size(), fields.data());
    if ((fields[0] == 0 && fields[1] == 0) || fields[2] == 0) invalid("invalid database identity");
    return {fields[0], fields[1], fields[2]};
}

Identity new_identity() {
    std::random_device random;
    std::uniform_int_distribution<std::uint64_t> number;
    Identity result{number(random), number(random), 1};
    if (result.high == 0 && result.low == 0) result.low = 1;
    return result;
}

struct JournalBatch {
    Store::Edit edit;
    std::string triples;
    std::shared_ptr<ScratchFile> spool{};
    off_t offset = 0;
    std::uint64_t length = 0;

    void write_payload(Writer& out) const {
        if (!spool) {
            out.number(static_cast<std::uint64_t>(triples.size()));
            out.bytes(triples.data(), triples.size());
            return;
        }
        out.number(length);
        spool->seek(offset);
        std::array<char, 4096> buffer;
        auto remaining = length;
        while (remaining) {
            const auto size = static_cast<std::size_t>(std::min<std::uint64_t>(remaining, buffer.size()));
            spool->read(buffer.data(), size);
            out.bytes(buffer.data(), size);
            remaining -= size;
        }
    }
};

struct Journal {
    std::filesystem::path directory;
    std::string generation;
    std::optional<Identity> identity;
    std::map<std::uint64_t, std::filesystem::path> segments;
};

std::optional<Identity> snapshot_identity(const std::filesystem::path& path) {
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot identity");
    auto file = stream(fd, "rb");
    std::array<char, magic.size() + 1> header{};
    if (std::fread(header.data(), 1, header.size(), file.get()) != header.size()) return std::nullopt;
    if (!std::string_view(header.data(), header.size()).starts_with(magic) || header.back() != 5) return std::nullopt;
    std::array<unsigned char, identity_bytes> identity{};
    if (std::fread(identity.data(), 1, identity.size(), file.get()) != identity.size()) invalid("truncated database identity");
    return decode_identity(identity.data());
}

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

// Prefix fingerprints are read under the same shared lock as the committed
// head. Include ctime, not only mtime, so a rewritten segment whose mtime was
// restored is not mistaken for the previously verified file.
std::optional<std::array<std::uint64_t, 7>> regular_component_fingerprint(const struct stat& info) {
    if (!S_ISREG(info.st_mode) || info.st_size < 0) return std::nullopt;
#ifdef __APPLE__
    const auto modified = info.st_mtimespec, changed = info.st_ctimespec;
#else
    const auto modified = info.st_mtim, changed = info.st_ctim;
#endif
    return std::array<std::uint64_t, 7>{static_cast<std::uint64_t>(info.st_dev),
        static_cast<std::uint64_t>(info.st_ino), static_cast<std::uint64_t>(info.st_size),
        static_cast<std::uint64_t>(modified.tv_sec), static_cast<std::uint64_t>(modified.tv_nsec),
        static_cast<std::uint64_t>(changed.tv_sec), static_cast<std::uint64_t>(changed.tv_nsec)};
}

std::optional<std::array<std::uint64_t, 7>> wal_fingerprint(const std::filesystem::path& path) {
    struct stat info {};
    if (::lstat(path.c_str(), &info) != 0) return std::nullopt;
    return regular_component_fingerprint(info);
}

std::uint64_t journal_head(const Journal& journal) {
    const auto path = journal.directory / (journal.generation + ".head");
    const int handle = ::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (handle < 0 && errno == ENOENT) return 0;
    Descriptor fd(handle, "open WAL head");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat WAL head");
    if (!S_ISREG(info.st_mode) || info.st_size != 44) invalid("invalid WAL head size");
    auto file = stream(fd, "rb");
    Reader input(file.get(), info.st_size);
    std::array<char, head_magic.size()> header{};
    input.bytes(header.data(), header.size());
    const auto expected = *journal.identity;
    if (std::string_view(header.data(), header.size()) != head_magic ||
        input.number<std::uint64_t>() != expected.high || input.number<std::uint64_t>() != expected.low ||
        input.number<std::uint64_t>() != expected.version) invalid("WAL head belongs to a different snapshot");
    const auto sequence = input.number<std::uint64_t>();
    input.finish(false);
    if (sequence == 0) invalid("invalid WAL committed sequence");
    return sequence;
}

class OverlayBudgetExceeded : public std::runtime_error {
public:
    OverlayBudgetExceeded() : std::runtime_error(
        "committed WAL exceeds disk query budget; increase the budget or checkpoint") {}
};

[[noreturn]] void overlay_budget() {
    throw OverlayBudgetExceeded();
}

std::size_t catalogue_bytes(const std::filesystem::path& path) {
    return 256 + path.native().size() * 2;
}

[[noreturn]] void write_budget() {
    throw std::runtime_error("disk write memory budget exceeded; increase the budget or checkpoint");
}

void charge_write(std::size_t& remaining, std::size_t bytes) {
    if (bytes > remaining) write_budget();
    remaining -= bytes;
}

std::string identity_generation(const Identity& id) {
    return "v5-" + std::to_string(id.high) + "-" + std::to_string(id.low) + "-" + std::to_string(id.version);
}

Journal journal_for(const std::filesystem::path& path,
                    std::size_t catalogue_budget = std::numeric_limits<std::size_t>::max()) {
    Journal journal;
    journal.directory = path.string() + ".wal";
    journal.identity = snapshot_identity(path);
    if (journal.identity) {
        journal.generation = identity_generation(*journal.identity);
    } else journal.generation = snapshot_generation(path);
    struct stat info {};
    if (::lstat(journal.directory.c_str(), &info) != 0) {
        if (errno == ENOENT) return journal;
        io_error("stat transaction journal");
    }
    if (!S_ISDIR(info.st_mode)) throw std::runtime_error("transaction journal must be a directory");
    const auto head = journal.identity ? journal_head(journal) : std::numeric_limits<std::uint64_t>::max();
    const auto prefix = journal.generation + ".";
    for (const auto& entry : std::filesystem::directory_iterator(journal.directory)) {
        const auto name = entry.path().filename().string();
        if (!name.starts_with(prefix) || !name.ends_with(".txn")) continue;
        if (name.size() <= prefix.size() + 4) invalid("invalid WAL sequence");
        const std::string_view index(name.data() + prefix.size(), name.size() - prefix.size() - 4);
        std::uint64_t sequence = 0;
        const auto parsed = std::from_chars(index.data(), index.data() + index.size(), sequence);
        if (parsed.ec != std::errc{} || parsed.ptr != index.data() + index.size() || sequence == 0) {
            invalid("invalid WAL sequence");
        }
        if (sequence > head) continue;  // Segment was staged but the commit head was not published.
        const auto bytes = catalogue_bytes(entry.path());
        if (bytes > catalogue_budget) overlay_budget();
        catalogue_budget -= bytes;
        if (!journal.segments.emplace(sequence, entry.path()).second) invalid("invalid WAL sequence");
    }
    std::uint64_t previous = 0;
    for (const auto& entry : journal.segments) {
        if (entry.first != ++previous) invalid("missing WAL transaction");
    }
    if (journal.identity && previous != head) invalid("missing WAL transaction referenced by commit head");
    return journal;
}

void remove_segments(const Journal& journal) {
    if (journal.segments.empty()) return;
    Descriptor dir(::open(journal.directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                   "open transaction journal");
    for (const auto& entry : journal.segments) {
        if (::unlink(entry.second.c_str()) != 0) io_error("remove checkpointed WAL transaction");
    }
    if (journal.identity && ::unlink((journal.directory / (journal.generation + ".head")).c_str()) != 0) {
        io_error("remove checkpointed WAL head");
    }
    if (::fsync(dir.get()) != 0) io_error("sync checkpointed WAL directory");
}

// The active generation is eligible only when it has no committed segments.
void prune_wal(const std::filesystem::path& directory, const Identity& current,
               bool active_is_uncommitted, const auto& before_unlink) {
    const auto prefix = "v5-" + std::to_string(current.high) + "-" + std::to_string(current.low) + "-";
    const auto positive = [](std::string_view text) {
        std::uint64_t value = 0;
        if (text.empty() || text.front() == '0') return std::uint64_t{0};
        const auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
        return parsed.ec == std::errc{} && parsed.ptr == text.data() + text.size() ? value : 0;
    };
    const int handle = ::open(directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (handle < 0 && errno == ENOENT) return;
    Descriptor dir(handle, "open checkpointed WAL directory");
    bool removing = false;
    for (const auto& entry : std::filesystem::directory_iterator(directory)) {
        const auto filename = entry.path().filename().string();
        std::string_view name = filename;
        if (!name.starts_with(prefix)) continue;
        name.remove_prefix(prefix.size());
        const auto dot = name.find('.');
        if (dot == std::string_view::npos) continue;
        const auto version = positive(name.substr(0, dot));
        if (version == 0 || version > current.version) continue;
        const auto suffix = name.substr(dot + 1);
        const bool segment = suffix.ends_with(".txn") && positive(suffix.substr(0, suffix.size() - 4)) != 0;
        const bool retired = version < current.version;
        const bool reclaim = (retired && suffix == "head") || ((retired || active_is_uncommitted) && segment);
        if (!reclaim || !std::filesystem::is_regular_file(entry.symlink_status())) continue;
        if (!removing) {
            before_unlink();
            removing = true;
        }
        if (::unlinkat(dir.get(), filename.c_str(), 0) != 0) io_error("remove checkpointed WAL entry");
    }
    if (removing && ::fsync(dir.get()) != 0) io_error("sync checkpointed WAL directory");
}

void sync_and_close(File& file) {
    if (std::fflush(file.get()) != 0) io_error("flush database file");
    if (::fsync(::fileno(file.get())) != 0) io_error("sync database file");
    if (std::fclose(file.release()) != 0) io_error("close database file");
}

void stage_segment(TemporaryPath& temporary, std::string_view generation,
                   std::uint64_t sequence, const std::vector<JournalBatch>& batches) {
    Descriptor fd(temporary.create(), "create WAL transaction");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(wal_magic.data(), wal_magic.size());
    out.number(static_cast<std::uint64_t>(generation.size()));
    out.bytes(generation.data(), generation.size());
    out.number(sequence);
    out.number(static_cast<std::uint64_t>(batches.size()));
    for (const auto& batch : batches) {
        out.number<std::uint8_t>(batch.edit == Store::Edit::Insert ? 1 : 2);
        batch.write_payload(out);
    }
    out.finish();
    sync_and_close(file);
}

void publish_segment(const std::filesystem::path& path, std::string_view generation,
                     std::uint64_t sequence, const std::vector<JournalBatch>& batches, bool create_only = false) {
    TemporaryPath temporary(parent_of(path), create_only ? generation : std::string_view{});
    stage_segment(temporary, generation, sequence, batches);
    if (create_only) temporary.publish_new(path);
    else temporary.replace(path);
}

void publish_wal_head(const Journal& journal, int directory_fd, std::uint64_t sequence, bool create_only = false) {
    TemporaryPath head(journal.directory);
    Descriptor head_fd(head.create(), "create WAL head");
    auto file = stream(head_fd, "wb");
    Writer out(file.get());
    out.bytes(head_magic.data(), head_magic.size());
    const auto identity = *journal.identity;
    out.number(identity.high);
    out.number(identity.low);
    out.number(identity.version);
    out.number(sequence);
    out.finish();
    sync_and_close(file);
    const auto target = journal.directory / (journal.generation + ".head");
    if (create_only) head.publish_new(target);
    else head.replace(target);
    if (::fsync(directory_fd) != 0) io_error("sync committed WAL head");
}

void append_journal(const Journal& journal, const std::vector<JournalBatch>& batches, int parent_fd) {
    if (batches.empty()) return;
    if (journal.identity && journal.identity->backup()) throw std::runtime_error("restore the backup before writing");
    if (::mkdir(journal.directory.c_str(), 0700) != 0 && errno != EEXIST) io_error("create transaction journal");
    Descriptor directory(::open(journal.directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                         "open transaction journal");
    // Persist the directory entry even when a previous interrupted commit created it.
    if (::fsync(parent_fd) != 0) io_error("sync transaction journal parent");
    const auto previous = journal.segments.empty() ? 0 : journal.segments.rbegin()->first;
    if (previous == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("WAL sequence exhausted");
    const auto sequence = previous + 1;
    publish_segment(journal.directory / (journal.generation + "." + std::to_string(sequence) + ".txn"),
                    journal.generation, sequence, batches);
    if (::fsync(directory.get()) != 0) io_error("sync published WAL transaction");
    if (journal.identity) {
        observe_recovery_stage(RecoveryStage::WalSegmentSynced);
        publish_wal_head(journal, directory.get(), sequence);
        observe_recovery_stage(RecoveryStage::WalHeadSynced);
    }
}

}  // namespace

// Immutable inputs opened under the standalone snapshot lock. WAL
// files may be unlinked and the base may be replaced while these FDs live.
using PinnedWal = std::vector<std::pair<Descriptor, std::uint64_t>>;

struct Snapshot {
    enum class Access { Query, Edit };
    enum class ReplayInput { Stream, BufferedCanonical, BufferedLargeCanonical };

    static std::shared_ptr<Graph> query_copy(const Graph& source) {
        auto graph = std::make_shared<Graph>(source);
        if (!graph->on_disk()) graph->rebuild_postings();
        return graph;
    }

    static void expose_dataset_blanks(Graph& graph, const DatasetBlanks& blanks) {
        // Indexed views keep physical labels in their immutable dictionaries;
        // disk lexical reads/lookups translate only the labels they use.
        if (!graph.on_disk()) graph.translate_blanks([&](auto label) { return blanks.visible(label); });
        graph.visible_blanks_ = blanks;
    }

    static std::string unused_blank_escape(const Graph& graph) {
        // New blanks introduced later through the N-Triples API escape this prefix.
        for (;;) {
            const auto id = new_identity();
            const auto marker = "tb" + std::to_string(id.high) + "-" + std::to_string(id.low) + "_";
            const auto prefix = "_:" + marker;
            if (std::none_of(graph.dictionary_view().begin(), graph.dictionary_view().end(),
                             [&](const auto& term) { return term.starts_with(prefix); })) return marker;
        }
    }

    // Check the physical dictionary encoding without allocating the visible
    // label. Local labels beginning with the reserved escape are stored as
    // escape + l + label; nonlocal global labels as escape + g + label.
    // A global label in this graph's own origin must use local encoding,
    // otherwise two physical IDs can map to the same visible blank.
    static void verify_physical_blank(const DatasetBlanks& blanks, std::string_view term) {
        if (blanks.escape.empty() || !term.starts_with("_:")) return;
        auto label = term.substr(2);
        if (!label.starts_with(blanks.escape)) return;
        label.remove_prefix(blanks.escape.size());
        if (label.starts_with('g')) {
            const auto global = label.substr(1);
            if (!global.empty() && !global.starts_with(blanks.origin)) return;
        } else if (label.starts_with('l') && label.substr(1).starts_with(blanks.escape)) {
            return;
        }
        throw std::runtime_error("invalid encoded dataset blank node");
    }

    static void verify_dataset_blanks(const Graph& graph, const DatasetBlanks& blanks, std::stop_token stop) {
        if (blanks.escape.empty()) return;
        for (const auto& term : graph.dictionary_view()) {
            check_read_stop(stop);
            verify_physical_blank(blanks, term);
        }
    }

    static std::optional<Graph> dataset_physical_copy(const Graph& source, DatasetBlanks& blanks) {
        if (!source.visible_blanks_) return {};
        auto graph = source;
        blanks = *source.visible_blanks_;
        graph.translate_blanks([&](auto label) { return blanks.storage(label); });
        graph.visible_blanks_.reset();
        return graph;
    }

    static std::size_t analyze(const std::filesystem::path& path);
    static std::size_t save_statistics(const std::filesystem::path& target, const Graph& graph,
                                       const Journal& journal, int parent_fd, std::string_view temporary_tag = {},
                                       std::stop_token stop = {});
    static std::size_t stage_statistics(const Graph& graph, const Journal& journal, TemporaryPath& temp,
                                        std::stop_token stop = {});
    static std::size_t collect_disk_wal_statistics(const Graph& graph, ScratchFile& spool, std::stop_token stop);
    static void load_statistics(Graph& graph, const std::filesystem::path& path, const Journal& journal);
    static Graph read(const std::filesystem::path& path, Access access, std::stop_token stop = {});
    static Graph read(Descriptor& fd, Access access, std::stop_token stop = {});
    static Graph recover(const std::filesystem::path& path, const Journal& journal, Access access,
                         std::stop_token stop = {});
    static Graph replay(Graph graph, const Journal& journal, Access access, PinnedWal* pins = nullptr,
                        std::stop_token stop = {});
    static Graph verified(const std::filesystem::path& path, bool standalone);
    static void verify_index(const std::filesystem::path& path, const Graph& graph, std::stop_token stop = {});
    static std::optional<std::uint64_t> verify_static_index(const std::filesystem::path& path, std::stop_token stop,
                                                            const DatasetBlanks* blanks = nullptr,
                                                            std::shared_ptr<Graph::Disk>* verified_disk = nullptr);
    static bool copy_verified_static(const std::filesystem::path& source, Identity source_identity,
                                     const DatasetBlanks& blanks, const std::filesystem::path& destination,
                                     Identity destination_identity, int parent_fd, std::stop_token stop);
    static bool copy_verified_wal(const std::filesystem::path& source, const Journal& journal,
                                  const DatasetBlanks& blanks, const std::filesystem::path& destination,
                                  Identity destination_identity, int parent_fd, std::stop_token stop);
    static void verify_base_checksum(const Graph& graph, std::stop_token stop = {});
    static std::uint64_t apply(Graph& graph, std::istream& input, Store::Edit edit,
                               std::vector<JournalBatch>& batches) {
        return apply_encoded(graph, input, edit, batches, {});
    }
    static std::uint64_t apply_encoded(Graph& graph, std::istream& input, Store::Edit edit,
                                       std::vector<JournalBatch>& batches, const Graph::BlankEncoder& encode);
    static std::uint64_t apply_disk_encoded(Graph& graph, std::istream& input, Store::Edit edit,
                                            std::vector<JournalBatch>& batches, const Graph::BlankEncoder& encode,
                                            bool compacted_input = false);
    static Id add_disk_term(Graph& graph, const std::string& term);
    static void apply_overlay(Graph& graph, const Triple& triple, bool inserted, const auto& charge,
                              WalChanges::AscendingInsertHint* hint = nullptr);
    static std::shared_ptr<Graph::Disk> open_disk_layout(const std::filesystem::path& path);
    static std::shared_ptr<Graph::Disk> open_disk_layout(Descriptor& fd);
    static Graph open_disk(const std::filesystem::path& path, std::size_t budget, const Journal& journal,
                           std::stop_token stop = {}, ReplayInput replay_input = ReplayInput::Stream,
                           bool paired_writer_cache = false);
    static Graph open_disk(std::shared_ptr<Graph::Disk> disk, std::size_t budget, const Journal& journal,
                           std::stop_token stop, PinnedWal* pins = nullptr, ReplayInput replay_input = ReplayInput::Stream,
                           bool paired_writer_cache = false);
    static void replay_disk_suffix(Graph& graph, const Journal& journal, std::size_t skip = 0,
                                   std::stop_token stop = {}, PinnedWal* pins = nullptr, ReplayInput replay_input = ReplayInput::Stream,
                                   bool paired_writer_cache = false, bool verify_set_effects = false,
                                   const DatasetBlanks* verify_blanks = nullptr);
    using VerifiedDisk = std::shared_ptr<Graph::Disk>;
    static void require_verified_live_base(const std::filesystem::path& path,
        const VerifiedDisk& disk, Identity identity, std::uint64_t checked_base_count,
        const std::array<std::uint64_t, 7>& stamp, std::stop_token stop);
    static std::uint64_t verify_live_wal_count(const std::filesystem::path& path,
        const std::shared_ptr<Graph::Disk>& disk, std::size_t budget, const Journal& journal,
        std::uint64_t checked_base_count, const std::array<std::uint64_t, 7>& stamp,
        std::stop_token stop, const DatasetBlanks* blanks);
    static void replay_managed_disk_suffix(Graph& graph, const Journal& journal, std::size_t skip,
                                           std::stop_token stop, PinnedWal& pins) {
        // Managed disk dictionaries retain physical labels. Disable the
        // visible-label lookup translation for native WAL replay and expose
        // the unchanged catalog namespace again only after success.
        graph.visible_blanks_.reset();
        replay_disk_suffix(graph, journal, skip, stop, &pins, ReplayInput::BufferedCanonical);
    }
    static Graph open_disk_writer(const std::filesystem::path& path, std::size_t budget, const Journal& journal,
                                  bool managed = false);
    static void reserve_disk_write(Graph& graph, const Journal& journal);
    static void publish(const Graph& graph, const std::filesystem::path& path, int parent_fd,
                        Identity identity = new_identity(), bool create_only = false,
                        bool bounded_checkpoint = false, Store::CheckpointTiming* timing = nullptr);
    static void stage_snapshot(const Graph& graph, TemporaryPath& temporary, Identity identity,
                               bool bounded_checkpoint, Store::CheckpointTiming* timing, std::stop_token stop = {});
    static void publish_staged(TemporaryPath& temporary, const std::filesystem::path& path, int parent_fd,
                               bool create_only, Store::CheckpointTiming* timing);
    static void write_graph(const Graph& graph, Writer& out, Identity identity);
    static void write_chunk(Writer& out, IndexSpool& chunks, const std::vector<Pair>& pairs, bool reversed);
    static std::uint64_t write_bulk(std::istream& input, Writer& out, Identity identity, std::size_t budget);
    static void write_checkpoint(const Graph& graph, Writer& out, Identity identity, std::stop_token stop = {});
    static std::vector<JournalBatch> stage_net_wal(const Graph& graph, std::uint64_t& bytes_left,
                                                  std::stop_token stop);
    static Store::UpdateResult edit(const std::filesystem::path& path,
                                    std::istream* deletions, std::istream* insertions,
                                    std::size_t memory_budget = 0);
};

struct WalHeader {
    bool canonical;
    std::uint64_t batches;
};

std::pair<Descriptor, std::uint64_t> pin_wal_segment(const std::filesystem::path& segment) {
    Descriptor fd(::open(segment.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                  "open WAL transaction");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat WAL transaction");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular WAL transaction");
    return {std::move(fd), static_cast<std::uint64_t>(info.st_size)};
}

std::pair<File, std::uint64_t> open_wal_segment(const std::filesystem::path& segment) {
    auto [fd, size] = pin_wal_segment(segment);
    return {stream(fd, "rb"), size};
}

WalHeader read_wal_header(Reader& input, std::uint64_t size, const Journal& journal, std::uint64_t sequence) {
    std::array<char, wal_magic.size()> header{};
    input.bytes(header.data(), header.size());
    const std::string_view type(header.data(), header.size());
    const bool canonical = type == wal_magic;
    if ((journal.identity && !canonical) || (!canonical && type != legacy_wal_magic)) invalid("invalid WAL header");
    if (canonical && (input.number<std::uint64_t>() != journal.generation.size() ||
                      input.text(journal.generation.size()) != journal.generation)) {
        invalid("WAL transaction belongs to a different snapshot");
    }
    if (input.number<std::uint64_t>() != sequence) invalid("invalid WAL sequence");
    const auto batches = input.number<std::uint64_t>();
    if (batches == 0 || batches > size / 10) invalid("invalid WAL batch count");
    return {canonical, batches};
}

// Rebind immutable suffixes to the staged base. Canonical WAL batches
// contain lexical RDF only, so concatenating them preserves their edit order.
void rebind_segments(const std::filesystem::path& root, const Journal& journal,
                             std::span<const std::string> sources, std::uint64_t old_sequence,
                             const std::filesystem::path& destination, std::string_view generation,
                             std::uint64_t sequence, std::uint64_t& remaining) {
    std::uint64_t batches = 0;
    // Keep the original fast path for one source. For a grouped suffix the
    // bounded header pass establishes the final batch count before writing.
    const auto checked = [&](Reader& input, std::uint64_t size, std::uint64_t seq) {
        const auto header = read_wal_header(input, size, journal, seq);
        if (!header.canonical) invalid("rebound WAL tail must be canonical");
        return header.batches;
    };
    const auto account = [&](std::uint64_t size) {
        if (size > remaining) invalid("WAL tail changed during rebinding");
        remaining -= size;
    };
    if (sources.size() > 1) {
        auto allowance = remaining;
        for (std::size_t i = 0; i < sources.size(); ++i) {
            auto [file, size] = open_wal_segment(root / sources[i]);
            if (size > allowance) invalid("WAL tail changed during rebinding");
            allowance -= size;
            Reader input(file.get(), size);
            batches += checked(input, size, old_sequence + i);
        }
    }
    auto [first, first_size] = open_wal_segment(root / sources.front());
    account(first_size);
    Reader first_input(first.get(), first_size);
    const auto first_batches = checked(first_input, first_size, old_sequence);
    if (sources.size() == 1) batches = first_batches;

    TemporaryPath temporary(parent_of(destination), generation);
    Descriptor fd(temporary.create(), "create rebased managed WAL transaction");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(wal_magic.data(), wal_magic.size());
    out.number(static_cast<std::uint64_t>(generation.size()));
    out.bytes(generation.data(), generation.size());
    out.number(sequence);
    out.number(batches);
    std::array<char, 8192> buffer{};
    const auto copy_batches = [&](Reader& input, std::uint64_t count) {
        for (std::uint64_t i = 0; i < count; ++i) {
            const auto tag = input.number<std::uint8_t>();
            if (tag != 1 && tag != 2) invalid("unknown WAL operation");
            auto length = input.number<std::uint64_t>();
            if (length == 0) invalid("empty WAL batch");
            input.require(length);
            out.number(tag);
            out.number(length);
            while (length > 0) {
                const auto part = static_cast<std::size_t>(std::min<std::uint64_t>(length, buffer.size()));
                input.bytes(buffer.data(), part);
                out.bytes(buffer.data(), part);
                length -= part;
            }
        }
        input.finish(false);
    };
    if (first_batches > batches) invalid("managed WAL batch count changed during publication");
    copy_batches(first_input, first_batches);
    auto copied = first_batches;
    for (std::size_t i = 1; i < sources.size(); ++i) {
        auto [original, size] = open_wal_segment(root / sources[i]);
        account(size);
        Reader input(original.get(), size);
        const auto count = checked(input, size, old_sequence + i);
        if (count > batches - copied) invalid("managed WAL batch count changed during publication");
        copy_batches(input, count);
        copied += count;
    }
    if (copied != batches) invalid("managed WAL batch count changed during publication");
    out.finish();
    sync_and_close(file);
    temporary.publish_new(destination);
}

template<class Apply>
void replay_journal(const Journal& journal, Apply apply, std::stop_token stop = {},
                    PinnedWal* pins = nullptr, std::size_t skip = 0) {
    if (skip > journal.segments.size() || (pins && pins->size() != journal.segments.size() - skip))
        invalid("pinned WAL catalog differs");
    std::size_t ordinal = 0;
    auto first = journal.segments.begin();
    std::advance(first, skip);
    for (; first != journal.segments.end(); ++first) {
        const auto& [sequence, segment] = *first;
        check_read_stop(stop);
        auto [fd, bytes] = pins ? std::move((*pins)[ordinal++]) : pin_wal_segment(segment);
        auto file = stream(fd, "rb");
        Reader input(file.get(), bytes);
        const auto [canonical, batches] = read_wal_header(input, bytes, journal, sequence);
        for (std::uint64_t i = 0; i < batches; ++i) {
            check_read_stop(stop);
            const auto tag = input.number<std::uint8_t>();
            if (tag != 1 && tag != 2) invalid("unknown WAL operation");
            const auto size = input.number<std::uint64_t>();
            WalBatchBuffer buffer(input, size, stop);
            std::istream triples(&buffer);
            triples.exceptions(std::ios::badbit);
            apply(triples, tag == 1 ? Store::Edit::Insert : Store::Edit::Delete, canonical, size);
        }
        input.finish(false);
    }
}

// The statistics sidecar is advisory. Its generation and committed WAL sequence
// must describe precisely the graph captured under the same directory lock.
constexpr std::string_view stats_magic = "TBSTATS1";
constexpr std::size_t stats_record_bytes = 7 * sizeof(Id) + sizeof(std::uint64_t);

std::size_t Snapshot::analyze(const std::filesystem::path& path) {
    const auto target = std::filesystem::canonical(path);
    const SnapshotWriterLock lock(target, LOCK_SH);
    const auto journal = journal_for(target);
    const auto graph = recover(target, journal, Access::Query);
    return save_statistics(target, graph, journal, lock.parent_fd());
}

std::size_t Snapshot::save_statistics(const std::filesystem::path& target, const Graph& graph,
                                      const Journal& journal, int parent_fd, std::string_view temporary_tag,
                                      std::stop_token stop) {
    TemporaryPath temp(parent_of(target), temporary_tag);
    const auto count = stage_statistics(graph, journal, temp, stop);
    observe_recovery_stage(RecoveryStage::DatasetStatisticsBeforePublish);
    check_read_stop(stop);
    temp.replace(target.string() + ".stats");
    if (::fsync(parent_fd) != 0) io_error("sync predicate statistics");
    return count;
}

std::size_t Snapshot::collect_disk_wal_statistics(const Graph& graph, ScratchFile& spool,
                                                    std::stop_token stop) {
    // The disk cursor appends WAL insertions after the sorted base. Build two
    // private, spilling indexes in base order. When workspace covers both
    // indexes, fold final WAL tags directly into the merge (including
    // cancelled delete/reinsert and insert/delete tags). With less spare
    // workspace probe the base first so net-zero changes consume no entries.
    using Disk = Graph::Disk;
    const auto& disk = *graph.disk_;
    Graph base;
    base.disk_ = graph.disk_;
    base.triple_count_ = disk.triples;
    Graph::Cursor probe;
    WalChanges so, os;
    auto remaining = graph.memory_budget_ - minimum_disk_budget;
    const bool direct = WalChanges::ordering_workspace(graph.disk_changes_.size()) <= remaining / 2;
    const auto add = [&](WalChanges& order, const Triple& key, bool inserted) {
        const auto bytes = order.insert_workspace();
        if (bytes > remaining) throw std::runtime_error("disk statistics overlay ordering workspace exceeded");
        remaining -= bytes;
        if (order.set(key, inserted).has_value()) invalid("duplicate disk statistics overlay key");
    };
    auto changes = graph.disk_changes_.lower_bound({});
    Triple triple{};
    bool inserted = false;
    while (changes.next(triple, inserted)) {
        check_read_stop(stop);
        if (!direct) {
            observe_recovery_stage(RecoveryStage::DatasetStatisticsOverlayProbe);
            probe.reset(base, triple);
            Triple found{};
            if (probe.next(found) == inserted) continue;
        }
        add(so, {triple[1], triple[0], triple[2]}, inserted);
        add(os, {triple[1], triple[2], triple[0]}, inserted);
    }
    // Release the probe block before opening both streaming input lanes.
    probe = Graph::Cursor{};
    check_read_stop(stop);

    struct Lane {
        Graph::Cursor base;
        WalChanges::Cursor changes;
        std::optional<Triple> raw, change;
        Triple previous_raw{}, previous_change{};
        bool inserted = false, reversed = false;
        std::uint64_t bucket = 0, bucket_rows = 0, base_rows = 0, operations = 0;
    };
    Lane subjects, objects;
    subjects.base.reset(base, {}, false);
    subjects.changes = so.lower_bound({});
    objects.base.reset(base, {}, true);
    objects.changes = os.lower_bound({});
    objects.reversed = true;
    const auto check_work = [&](Lane& lane) {
        if (lane.operations++ % Graph::block_rows == 0) {
            observe_recovery_stage(RecoveryStage::DatasetStatisticsCollectBlock);
            check_read_stop(stop);
        }
    };
    const auto next_base = [&](Lane& lane) {
        check_work(lane);
        Triple row{};
        if (!lane.base.next(row)) {
            if (lane.bucket_rows != 0 || lane.bucket != disk.count(Disk::Buckets) ||
                lane.base_rows != disk.triples) invalid("disk statistics base row count mismatch");
            lane.raw.reset();
            return;
        }
        const Triple key = lane.reversed ? Triple{row[1], row[2], row[0]} : Triple{row[1], row[0], row[2]};
        if (key <= lane.previous_raw || key[0] == 0 || key[1] == 0 || key[2] == 0)
            invalid("disk statistics base order mismatch");
        if (key[0] != lane.previous_raw[0]) {
            if (lane.bucket_rows != 0 || lane.bucket == disk.count(Disk::Buckets))
                invalid("disk statistics base bucket mismatch");
            const auto desc = disk.record(Disk::Buckets, lane.bucket++);
            if (desc[0] != key[0] || desc[1] == 0 || desc[1] > disk.triples - lane.base_rows)
                invalid("disk statistics base bucket mismatch");
            lane.bucket_rows = desc[1];
        }
        if (lane.bucket_rows == 0 || lane.base_rows == disk.triples)
            invalid("disk statistics base bucket row count mismatch");
        --lane.bucket_rows;
        ++lane.base_rows;
        lane.previous_raw = key;
        lane.raw = key;
    };
    const auto next_change = [&](Lane& lane) {
        check_work(lane);
        Triple key{};
        if (!lane.changes.next(key, lane.inserted)) {
            lane.change.reset();
            return;
        }
        if (key <= lane.previous_change) invalid("disk statistics overlay order mismatch");
        lane.previous_change = key;
        lane.change = key;
    };
    const auto next_row = [&](Lane& lane) -> std::optional<Triple> {
        while (lane.raw || lane.change) {
            if (!lane.change || (lane.raw && *lane.raw < *lane.change)) {
                const auto result = lane.raw;
                next_base(lane);
                return result;
            }
            if (!lane.raw || *lane.change < *lane.raw) {
                const auto result = lane.change;
                const bool present = lane.inserted;
                if (!direct && !present) invalid("disk statistics deletion not found in base");
                next_change(lane);
                if (present) return result;
                continue; // An insertion subsequently deleted, absent in both views.
            }
            const auto result = lane.raw;
            const bool present = lane.inserted;
            if (!direct && present) invalid("disk statistics insertion already present in base");
            next_base(lane);
            next_change(lane);
            if (present) return result; // A deleted and reinserted base row.
        }
        return std::nullopt;
    };
    for (auto* lane : {&subjects, &objects}) {
        next_base(*lane);
        next_change(*lane);
    }
    auto subject = next_row(subjects), object = next_row(objects);
    const auto summarize = [&](Lane& lane, std::optional<Triple>& row, Id predicate) {
        Graph::EndpointStats stats;
        Pair previous{};
        Id frequency = 0;
        std::uint64_t count = 0;
        while (row && (*row)[0] == predicate) {
            const Pair pair{(*row)[1], (*row)[2]};
            if (pair <= previous || pair.first == 0 || pair.second == 0)
                invalid("disk statistics merged row order mismatch");
            if (pair.first != previous.first) {
                if (stats.distinct == std::numeric_limits<Id>::max()) invalid("disk statistics distinct count overflow");
                ++stats.distinct;
                frequency = 0;
            }
            if (frequency == std::numeric_limits<Id>::max()) invalid("disk statistics frequency overflow");
            if (++frequency > stats.peak) {
                stats.mode = pair.first;
                stats.peak = frequency;
            }
            if (count == graph.size()) invalid("disk statistics row count overflow");
            ++count;
            previous = pair;
            row = next_row(lane);
        }
        return std::pair{stats, count};
    };
    std::uint64_t rows = 0;
    std::size_t predicates = 0;
    // Spool fixed-size records privately to learn the exact live predicate
    // count before writing the checksummed statistics header.
    while (subject || object) {
        check_read_stop(stop);
        if (!subject || !object || (*subject)[0] != (*object)[0])
            invalid("disk statistics directions disagree on predicate");
        const auto predicate = (*subject)[0];
        const auto [s, srows] = summarize(subjects, subject, predicate);
        const auto [o, orows] = summarize(objects, object, predicate);
        if (srows != orows || srows == 0 || srows > graph.size() - rows)
            invalid("disk statistics directions disagree on row count");
        if (predicates == std::numeric_limits<std::size_t>::max() ||
            predicates >= static_cast<std::uint64_t>(std::numeric_limits<off_t>::max()) / sizeof(Graph::PredicateStats))
            invalid("disk statistics predicate count overflow");
        ++predicates;
        rows += srows;
        spool.append(Graph::PredicateStats{predicate, srows, s, o});
    }
    if (rows != graph.size()) invalid("disk statistics graph row count mismatch");
    spool.rewind();
    check_read_stop(stop);
    return predicates;
}

std::size_t Snapshot::stage_statistics(const Graph& graph, const Journal& journal, TemporaryPath& temp,
                                       std::stop_token stop) {
    // A compacted disk graph has two ordered base indexes. Stream their
    // endpoint runs together instead of materializing a per-predicate vector.
    std::optional<ScratchFile> live;
    std::uint64_t live_count = 0;
    if (graph.on_disk() && (!journal.segments.empty() || graph.disk_changes_.size() != 0)) {
        live.emplace();
        live_count = collect_disk_wal_statistics(graph, *live, stop);
    }
    const auto statistics = graph.on_disk() ? std::vector<Graph::PredicateStats>{} :
                                             graph.collect_statistics(stop);
    const auto count = live ? live_count : graph.on_disk() ? graph.disk_->count(Graph::Disk::Buckets) :
                                        static_cast<std::uint64_t>(statistics.size());
    if (count > std::numeric_limits<std::size_t>::max() || count > graph.size())
        invalid("invalid statistics predicate count");
    check_read_stop(stop);
    Descriptor fd(temp.create(), "create predicate statistics");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(stats_magic.data(), stats_magic.size());
    out.varint(journal.generation.size());
    out.bytes(journal.generation.data(), journal.generation.size());
    out.number<std::uint64_t>(journal.segments.size());
    out.number<std::uint64_t>(count);
    const auto write = [&](const Graph::PredicateStats& entry) {
        check_read_stop(stop);
        out.number(entry.predicate);
        out.number(entry.rows);
        for (const auto end : {entry.subjects, entry.objects}) {
            out.number(end.distinct);
            out.number(end.mode);
            out.number(end.peak);
        }
    };
    if (live) {
        for (std::uint64_t i = 0; i < count; ++i) {
            check_read_stop(stop);
            write(live->next<Graph::PredicateStats>());
        }
    } else if (graph.on_disk()) {
        Graph::Cursor subjects, objects;
        subjects.reset(graph, {}, false);
        objects.reset(graph, {}, true);
        const auto summarize = [&](Graph::Cursor& cursor, Id predicate, std::uint64_t rows, bool reversed) {
            Graph::EndpointStats stats;
            Pair previous{};
            Id frequency = 0;
            for (std::uint64_t i = 0; i < rows; ++i) {
                if (i % Graph::block_rows == 0) {
                    observe_recovery_stage(RecoveryStage::DatasetStatisticsCollectBlock);
                    check_read_stop(stop);
                }
                Triple row{};
                if (!cursor.next(row) || row[1] != predicate)
                    invalid("disk statistics predicate row count mismatch");
                const Pair pair = reversed ? Pair{row[2], row[0]} : Pair{row[0], row[2]};
                if (pair.first == 0 || pair.second == 0 || pair <= previous)
                    invalid("disk statistics endpoint order mismatch");
                if (pair.first != previous.first) {
                    if (stats.distinct == std::numeric_limits<Id>::max())
                        invalid("disk statistics distinct count overflow");
                    ++stats.distinct;
                    frequency = 0;
                }
                if (frequency == std::numeric_limits<Id>::max())
                    invalid("disk statistics frequency overflow");
                if (++frequency > stats.peak) {
                    stats.mode = pair.first;
                    stats.peak = frequency;
                }
                previous = pair;
            }
            return stats;
        };
        Id previous = 0;
        std::uint64_t rows = 0;
        for (std::uint64_t i = 0; i < count; ++i) {
            check_read_stop(stop);
            const auto bucket = graph.disk_->record(Graph::Disk::Buckets, i);
            if (bucket[0] <= previous || bucket[0] > std::numeric_limits<Id>::max() ||
                bucket[1] == 0 || bucket[1] > graph.size() - rows)
                invalid("invalid disk statistics bucket");
            const auto predicate = static_cast<Id>(bucket[0]);
            write({predicate, bucket[1], summarize(subjects, predicate, bucket[1], false),
                   summarize(objects, predicate, bucket[1], true)});
            previous = predicate;
            rows += bucket[1];
        }
        Triple extra{};
        if (rows != graph.size() || subjects.next(extra) || objects.next(extra))
            invalid("disk statistics graph row count mismatch");
    } else {
        for (const auto& entry : statistics) write(entry);
    }
    out.finish();
    sync_and_close(file);
    check_read_stop(stop);
    return static_cast<std::size_t>(count);
}

void Snapshot::load_statistics(Graph& graph, const std::filesystem::path& path, const Journal& journal) {
    const int raw = ::open((path.string() + ".stats").c_str(), O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (raw < 0) return;
    Descriptor fd(raw, "open predicate statistics");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0 || !S_ISREG(info.st_mode) || info.st_size < 0) return;
    try {
        auto file = stream(fd, "rb");
        Reader input(file.get(), static_cast<std::uint64_t>(info.st_size));
        if (input.text(stats_magic.size()) != stats_magic || input.varint() != journal.generation.size() ||
            input.text(journal.generation.size()) != journal.generation ||
            input.number<std::uint64_t>() != journal.segments.size()) return;
        const auto count = input.number<std::uint64_t>();
        if (count > graph.size() || count > std::vector<Graph::PredicateStats>{}.max_size() ||
            count > static_cast<std::uint64_t>(info.st_size) / stats_record_bytes) return;
        if (graph.on_disk()) {
            const auto allowance = std::min(graph.memory_budget_ / 16, graph.memory_budget_ - minimum_disk_budget);
            if (count > allowance / sizeof(Graph::PredicateStats)) return;
        }
        std::vector<Graph::PredicateStats> entries;
        entries.reserve(count);
        std::uint64_t rows = 0;
        for (std::uint64_t i = 0; i < count; ++i) {
            Graph::PredicateStats entry{input.number<Id>(), input.number<std::uint64_t>(), {}, {}};
            if (entry.predicate == 0 || (!entries.empty() && entry.predicate <= entries.back().predicate) ||
                entry.rows == 0 || entry.rows > graph.size() - rows) return;
            for (auto* end : {&entry.subjects, &entry.objects}) {
                *end = {input.number<Id>(), input.number<Id>(), input.number<Id>()};
                if (end->distinct == 0 || end->distinct > entry.rows || end->mode == 0 ||
                    end->peak == 0 || end->peak > entry.rows - end->distinct + 1) return;
            }
            rows += entry.rows;
            entries.push_back(entry);
        }
        input.finish(false);
        if (rows != graph.size()) return;
        if (graph.on_disk()) graph.memory_budget_ -= entries.capacity() * sizeof(Graph::PredicateStats);
        graph.statistics_ = std::move(entries);
    } catch (const std::runtime_error&) {
        // A damaged or unreadable optional cache must not make the database unavailable.
    }
}

Graph Snapshot::recover(const std::filesystem::path& path, const Journal& journal, Access access,
                        std::stop_token stop) {
    if (journal.segments.empty() && journal.identity) return read(path, access, stop);
    return replay(read(path, Access::Edit, stop), journal, access, nullptr, stop);
}

Graph Snapshot::replay(Graph graph, const Journal& journal, Access access, PinnedWal* pins,
                       std::stop_token stop) {
    // Eager recovery used to decompress and re-encode a large predicate
    // bucket once per tiny WAL batch. Across consecutive small canonical
    // batches, keep only the final tag for each resolved triple, and merge
    // each affected base bucket once. Dictionary IDs are still assigned by
    // read_triples in original batch order. Legacy and large batches use
    // the original application path after draining pending canonical tags.
    // This is eager (not budgeted disk) recovery; bound the extra tag map
    // and fall back at the limit rather than retain an unbounded history.
    constexpr std::size_t max_pending = 16384;
    constexpr std::uint64_t max_folded_batch_bytes = 64 * 1024;
    std::map<Id, std::map<Pair, bool>> pending;
    std::size_t pending_count = 0;
    const auto drain = [&] {
        for (const auto& [predicate, tags] : pending) {
            check_read_stop(stop);
            const auto current = graph.buckets_.find(predicate);
            std::vector<Pair> merged;
            const auto original_size = current == graph.buckets_.end() ? 0 : current->second.size;
            if (original_size > merged.max_size() - tags.size()) throw std::length_error("WAL bucket too large");
            merged.reserve(static_cast<std::size_t>(original_size) + tags.size());
            auto patch = tags.begin();
            bool changed = false;
            if (current != graph.buckets_.end()) {
                std::size_t checked = 0;
                for (const auto& block : current->second.so.blocks) {
                    std::size_t offset = 0;
                    for (std::size_t row = 0; row < block.size; ++row) {
                        if ((checked++ & 4095u) == 0) check_read_stop(stop);
                        const auto pair = block.decode(offset);
                        while (patch != tags.end() && patch->first < pair) {
                            if (patch->second) {
                                merged.push_back(patch->first);
                                changed = true;
                            }
                            ++patch;
                        }
                        if (patch != tags.end() && patch->first == pair) {
                            if (patch->second) merged.push_back(pair);
                            else changed = true;
                            ++patch;
                        } else merged.push_back(pair);
                    }
                }
            }
            for (; patch != tags.end(); ++patch) {
                if (patch->second) {
                    merged.push_back(patch->first);
                    changed = true;
                }
            }
            if (!changed) continue;
            const auto remaining = graph.triple_count_ - original_size;
            if (merged.size() > std::numeric_limits<std::uint64_t>::max() - remaining)
                throw std::length_error("triple count overflow");
            graph.triple_count_ = remaining + merged.size();
            if (merged.empty()) graph.buckets_.erase(current);
            else graph.buckets_.insert_or_assign(predicate, Graph::make_bucket(merged, {}));
        }
        pending.clear();
        pending_count = 0;
    };
    replay_journal(journal, [&](std::istream& triples, Store::Edit edit, bool canonical, std::uint64_t bytes) {
        if (canonical) graph.normalize_terms();
        else if (graph.canonical_terms_) invalid("legacy WAL transaction follows canonical transaction");
        if (!canonical || journal.segments.size() < 2 || bytes > max_folded_batch_bytes) {
            drain();
            graph.apply_changes(triples, edit);
            return;
        }
        const auto groups = graph.read_triples(triples, edit);
        for (const auto& [predicate, pairs] : groups) {
            for (const auto& pair : pairs) {
                if (pending_count == max_pending) drain();
                if (pending[predicate].insert_or_assign(pair, edit == Store::Edit::Insert).second)
                    ++pending_count;
            }
        }
    }, stop, pins);
    check_read_stop(stop);
    drain();
    graph.normalize_terms();
    check_read_stop(stop);
    if (access == Access::Query) graph.rebuild_postings();
    check_read_stop(stop);
    return graph;
}

Graph Snapshot::verified(const std::filesystem::path& path, bool standalone) {
    const auto target = std::filesystem::canonical(path);
    const SnapshotWriterLock lock(target, LOCK_SH);
    const auto journal = journal_for(target);
    if (standalone && (!journal.identity || !journal.identity->backup() || !journal.segments.empty())) {
        throw std::runtime_error("restore requires a portable backup created by triplebit backup");
    }
    auto graph = read(target, Access::Query);
    verify_index(target, graph);
    return replay(std::move(graph), journal, Access::Edit);
}

void Snapshot::verify_index(const std::filesystem::path& path, const Graph& graph, std::stop_token stop) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (graph.frozen_endpoints_) throw std::logic_error("snapshot verification requires recovered inline postings");
#endif
    check_read_stop(stop);
    const auto check_batch = [&](std::uint64_t index) {
        if (index % 256 == 0 && stop.stop_possible()) {
            observe_recovery_stage(RecoveryStage::SnapshotIndexVerifyBatch);
            check_read_stop(stop);
        }
    };
    using Disk = Graph::Disk;
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot for verification");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat snapshot for verification");
    std::array<char, magic.size() + 1> header{};
    ssize_t length;
    do { length = ::pread(fd.get(), header.data(), header.size(), 0); } while (length < 0 && errno == EINTR);
    if (length < 0) io_error("read snapshot for verification");
    if (length != static_cast<ssize_t>(header.size())) invalid("truncated verification header");
    if (!std::string_view(header.data(), header.size()).starts_with(magic) || header.back() < 4) return;
    Disk disk(fd.get(), static_cast<std::uint64_t>(info.st_size));
    fd.release();
    if (disk.triples != graph.size()) invalid("disk index triple count differs from snapshot");
    // These are complete ascending table walks under an immutable snapshot
    // pin. Read a fixed page of records at a time, but decode and check each
    // individual CRC and compare all fields exactly as the sparse path did.
    // Never retain verification results between calls or skip cancellation.
    std::array<unsigned char, 4096> record_page{};
    auto buffered_table = Disk::TableCount;
    std::uint64_t first_record = 0, end_record = 0;
    const auto scan_record = [&](Disk::Table table, std::uint64_t index) {
        if (index >= disk.count(table)) invalid("disk index record out of range");
        const auto stride = Disk::record_size(table);
        if (table != buffered_table || index < first_record || index >= end_record) {
            buffered_table = table;
            first_record = index;
            end_record = index + std::min<std::uint64_t>(record_page.size() / stride, disk.count(table) - index);
            disk.read(disk.sections[table].offset + index * stride, record_page.data(), (end_record - index) * stride);
        }
        Disk::Record entry{};
        decode_record(record_page.data() + (index - first_record) * stride, Disk::widths[table], entry.data());
        return entry;
    };
    Graph::TermPages term_pages;
    Disk::VerificationTermPayloadPages term_payloads;
    std::pmr::string lexical;
    for (std::uint64_t id = 1; id <= disk.count(Disk::Terms); ++id) {
        check_batch(id - 1);
        disk.read_term(static_cast<Id>(id), lexical, std::numeric_limits<std::size_t>::max(),
                       &term_pages, &term_payloads);
        if (lexical != graph.term(static_cast<Id>(id))) invalid("disk term differs from snapshot");
    }
    std::optional<std::string_view> previous;
    for (std::uint64_t i = 0; i < disk.count(Disk::Lexical); ++i) {
        check_batch(i);
        const auto id = scan_record(Disk::Lexical, i)[0];
        if (id == 0 || id > disk.count(Disk::Terms)) invalid("lexical index term is outside dictionary");
        const auto term = graph.term(static_cast<Id>(id));
        if (previous && *previous >= term) invalid("lexical index is not strictly sorted");
        previous = term;
    }
    std::uint64_t bucket_index = 0, chunk_index = 0;
    Graph::Block actual;
    for (const auto& [predicate, bucket] : graph.buckets_) {
        check_batch(bucket_index);
        const auto entry = scan_record(Disk::Buckets, bucket_index++);
        if (entry[0] != predicate || entry[1] != bucket.size || entry[2] != chunk_index ||
            entry[3] != chunk_index + bucket.so.blocks.size()) invalid("disk bucket differs from snapshot");
        for (const auto* direction : {&bucket.so, &bucket.os}) {
            for (const auto& expected : direction->blocks) {
                check_batch(chunk_index);
                disk.load_block(chunk_index++, expected.object_first, actual);
                if (actual.size != expected.size || actual.bytes != expected.bytes) {
                    invalid("disk chunk differs from snapshot");
                }
            }
        }
    }
    if (bucket_index != disk.count(Disk::Buckets) || chunk_index != disk.count(Disk::Chunks)) {
        invalid("unexpected disk buckets or chunks");
    }
    const auto verify_postings = [&](Disk::Table table, const Graph::Postings& postings) {
        std::vector<Id> ids;
        ids.reserve(postings.size());
        for (const auto& [id, posting] : postings) {
            check_batch(ids.size());
            ids.push_back(id);
        }
        std::sort(ids.begin(), ids.end());
        check_read_stop(stop);
        std::uint64_t row = 0;
        for (const auto id : ids) {
            const auto& posting = postings.at(id);
            Graph::Posting::Iterator cursor;
            while (const auto predicate = cursor.next(posting)) {
                check_batch(row);
                const auto entry = scan_record(table, row++);
                if (entry[0] != id || entry[1] != predicate || entry[2] != posting.degree(predicate)) {
                    invalid("disk posting differs from snapshot");
                }
            }
        }
        if (row != disk.count(table)) invalid("unexpected disk postings");
    };
    verify_postings(Disk::Outgoing, graph.outgoing_);
    verify_postings(Disk::Incoming, graph.incoming_);
    check_read_stop(stop);
}

// Managed verification of immutable v5 bases with no WAL need not construct an
// eager graph. The sequential payload is authoritative: compare every index
// record with its decoded values, and prove SO/OS and posting coverage exactly.
// Unsupported versions or exceptional lexical sizes use the old eager path;
// a failed checksum/semantic proof is never converted to successful fallback.
std::optional<std::uint64_t> Snapshot::verify_static_index(const std::filesystem::path& path,
                                                          std::stop_token stop, const DatasetBlanks* blanks,
                                                          std::shared_ptr<Graph::Disk>* verified_disk) {
    using Disk = Graph::Disk;
    check_read_stop(stop);
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open static snapshot verification");
    struct stat info{};
    if (::fstat(fd.get(), &info) != 0) io_error("stat static snapshot verification");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular file");
    auto file = stream(fd, "rb");
    Reader in(file.get(), static_cast<std::uint64_t>(info.st_size));
    std::array<char, magic.size() + 1> header{};
    // The managed writer uses v5; retain the original compatibility path.
    if (static_cast<std::uint64_t>(info.st_size) < header.size()) return {};
    in.bytes(header.data(), header.size());
    if (!std::string_view(header.data(), header.size()).starts_with(magic) || header.back() != 5) return {};
    Descriptor copy(::dup(::fileno(file.get())), "duplicate verification snapshot");
    // A copy can retain the very descriptor whose complete proof passed.
    // Ordinary verification still discards the view on return.
    auto disk_owner = std::make_shared<Disk>(copy.get(), static_cast<std::uint64_t>(info.st_size));
    copy.release();
    const auto& disk = *disk_owner;
    in.limit(disk.base_end - header.size());
    std::array<unsigned char, identity_bytes> identity{};
    in.bytes(identity.data(), identity.size());
    decode_identity(identity.data());
    const auto terms = in.number<Id>(), predicates = in.number<Id>();
    if (predicates > terms || disk.count(Disk::Terms) != terms || disk.count(Disk::Buckets) != predicates)
        invalid("inconsistent verification dictionary counts");

    // Independent pages prevent a walk of one table from evicting another.
    struct Page {
        std::array<unsigned char, 4096> bytes{};
        std::uint64_t first = 0, end = 0;
    };
    std::array<Page, Disk::TableCount> pages{};
    const auto record = [&](Disk::Table table, std::uint64_t index) {
        if (index >= disk.count(table)) invalid("disk index record out of range");
        const auto stride = Disk::record_size(table);
        auto& page = pages[table];
        if (index < page.first || index >= page.end) {
            page.first = index;
            page.end = index + std::min<std::uint64_t>(page.bytes.size() / stride, disk.count(table) - index);
            disk.read(disk.sections[table].offset + index * stride, page.bytes.data(), (page.end - index) * stride);
        }
        Disk::Record value{};
        decode_record(page.bytes.data() + (index - page.first) * stride, Disk::widths[table], value.data());
        return value;
    };
    const auto check_batch = [&](std::uint64_t row) {
        if (row % 256 == 0 && stop.stop_possible())
            observe_recovery_stage(RecoveryStage::SnapshotIndexVerifyBatch);
        check_read_stop(stop);
    };
    constexpr std::size_t max_lexical = 1024 * 1024;
    struct Prefix { std::uint64_t position, length; };
    const auto prefix_count = in.number<Id>();
    if (prefix_count > terms) invalid("prefix count exceeds dictionary size");
    const auto payload_min = std::uint64_t{terms} * 3 + std::uint64_t{predicates} * 24 + 4;
    in.require(payload_min + std::uint64_t{prefix_count} * 3);
    std::optional<ScratchFile> prefixes;
    if (prefix_count) prefixes.emplace();
    for (std::uint64_t i = 0; i < prefix_count; ++i) {
        check_read_stop(stop);
        const auto length = in.varint();
        if (length > max_lexical) return {};
        const auto position = in.position();
        auto prefix = in.text(length);
        if (prefix.size() < 2 || prefix.front() != '<' || prefix.back() != '/')
            invalid("invalid dictionary prefix");
        prefixes->append(Prefix{position, length});
    }
    in.require(payload_min);
    std::uint64_t cached_id = 0;
    Prefix cached{};
    std::string cached_prefix;
    if (terms && stop.stop_possible()) observe_recovery_stage(RecoveryStage::EagerSnapshotDictionary);
    for (std::uint64_t i = 0; i < terms; ++i) {
        check_batch(i);
        const auto prefix_id = in.varint(), suffix_length = in.varint();
        if (prefix_id > prefix_count) invalid("dictionary prefix ID out of range");
        if (prefix_id != cached_id) {
            cached_id = prefix_id;
            cached = {};
            cached_prefix.clear();
            if (prefix_id) {
                prefixes->seek(static_cast<off_t>((prefix_id - 1) * sizeof(Prefix)));
                cached = prefixes->next<Prefix>();
                cached_prefix.resize(static_cast<std::size_t>(cached.length));
                disk.read(cached.position, cached_prefix.data(), cached_prefix.size());
            }
        }
        if (suffix_length > max_lexical - cached_prefix.size()) return {};
        const auto position = in.position();
        const auto term = in.text(suffix_length, cached_prefix);
        if (canonical_term(term)) invalid("v5 dictionary term is not canonical");
        // The graph's physical storage labels are interpreted using the
        // pinned catalog. Check that invariant in this existing pass.
        if (blanks) verify_physical_blank(*blanks, term);
        Checksum crc;
        crc.update(term.data(), term.size());
        const Disk::Record expected{cached.position, cached.length, position, suffix_length, crc.value(), 0};
        if (record(Disk::Terms, i) != expected) invalid("disk term differs from sequential snapshot");
    }
    prefixes.reset();
    // There are exactly as many lexical IDs as dictionary entries. Strict
    // sortedness proves uniqueness and complete coverage without a term map.
    Graph::TermPages term_pages;
    Disk::VerificationTermPayloadPages term_payloads;
    std::pmr::string lexical, previous_term;
    for (std::uint64_t i = 0; i < disk.count(Disk::Lexical); ++i) {
        check_batch(i);
        const auto id = record(Disk::Lexical, i)[0];
        if (!id || id > terms) invalid("lexical index term is outside dictionary");
        disk.read_term(static_cast<Id>(id), lexical, max_lexical, &term_pages, &term_payloads);
        if (i && previous_term >= lexical) invalid("lexical index is not strictly sorted");
        previous_term.swap(lexical);
    }

    constexpr std::size_t posting_workspace = 12 * 1024 * 1024;
    constexpr std::size_t reverse_workspace = 16 * 1024 * 1024;
    const RowCompare order = [](const SortRow& a, const SortRow& b) { return bulk_key(a) < bulk_key(b); };
    Budget posting_memory(posting_workspace, nullptr);
    SortBuffer postings(posting_memory, posting_workspace, true, std::nullopt, order, {}, {}, stop);
    std::uint64_t chunk = 0, total = 0;
    Id last_predicate = 0;
    for (std::uint64_t b = 0; b < predicates; ++b) {
        check_batch(b);
        const auto predicate = in.number<Id>();
        const auto count = in.number<std::uint64_t>();
        if (predicate <= last_predicate || predicate > terms || count == 0 ||
            count > std::uint64_t{terms} * terms || count > disk.triples - total)
            invalid("invalid predicate order or bucket row count");
        last_predicate = predicate;
        const auto blocks = (count - 1) / Graph::block_rows + 1;
        if (record(Disk::Buckets, b) != Disk::Record{predicate, count, chunk, chunk + blocks, 0, 0})
            invalid("disk bucket differs from snapshot");

        // Prefer a small swapped-pair vector, or a dense bitmap when the
        // dictionary is compact. For wide large predicates use exact external
        // sort with finite memory and an anonymous scratch file.
        const auto dense_words = (std::uint64_t{terms} * terms + 63) / 64;
        constexpr std::uint64_t small_limit = 65536;
        const bool small = count <= small_limit;
        const bool dense = !small && dense_words <= reverse_workspace / sizeof(std::uint64_t);
        std::vector<Pair> swapped;
        std::vector<std::uint64_t> bitmap;
        if (small) swapped.reserve(static_cast<std::size_t>(count));
        if (dense) bitmap.resize(static_cast<std::size_t>(dense_words));
        Budget reverse_memory(reverse_workspace, nullptr);
        std::optional<SortBuffer> sorter;
        std::optional<ScratchFile> sorted;
        if (!small && !dense) {
            sorter.emplace(reverse_memory, reverse_workspace, true, std::nullopt, order, RowCompare{}, std::nullopt, stop);
            sorted.emplace();
        }
        const auto bit = [&](Pair pair, bool remove) {
            const auto index = std::uint64_t{pair.first - 1} * terms + pair.second - 1;
            auto& word = bitmap[static_cast<std::size_t>(index / 64)];
            const auto mask = std::uint64_t{1} << (index % 64);
            if (((word & mask) != 0) != remove) invalid("SO and OS contain different triples");
            if (remove) word &= ~mask;
            else word |= mask;
        };
        std::size_t compared = 0;
        const auto lane = [&](bool object_first) {
            Pair previous{};
            Id endpoint = 0;
            std::uint64_t degree = 0;
            const auto add_posting = [&] {
                if (!degree) return;
                auto row = bulk_key({static_cast<Id>(object_first), endpoint, predicate}, posting_memory, degree);
                postings.add(row);
            };
            Graph::Block block;
            block.object_first = object_first;
            for (std::uint64_t first = 0; first < count;) {
                check_read_stop(stop);
                const auto rows = std::min<std::uint64_t>(Graph::block_rows, count - first);
                const auto length = in.number<std::uint32_t>();
                if (length < rows * 2 || length > rows * 10) invalid("invalid Triple Matrix block length");
                const auto position = in.position();
                block.bytes.resize(length);
                block.size = static_cast<std::size_t>(rows);
                in.bytes(block.bytes.data(), block.bytes.size());
                Checksum crc;
                crc.update(block.bytes.data(), block.bytes.size());
                std::size_t offset = 0;
                Id min = 0, max = 0;
                for (std::size_t i = 0; i < block.size; ++i) {
                    const auto pair = block.decode(offset);
                    if (pair.first > terms || pair.second > terms || pair <= previous)
                        invalid("bucket rows are not strictly sorted or ID out of range");
                    if (!i) min = pair.first;
                    max = pair.first;
                    previous = pair;
                    if (pair.first != endpoint) {
                        add_posting();
                        endpoint = pair.first;
                        degree = 0;
                    }
                    ++degree;
                    if (!object_first) {
                        const Pair reverse{pair.second, pair.first};
                        if (small) swapped.push_back(reverse);
                        else if (dense) bit(reverse, false);
                        else {
                            auto row = bulk_key({0, reverse.first, reverse.second}, reverse_memory);
                            sorter->add(row);
                        }
                    } else if (small) {
                        if (compared >= swapped.size() || swapped[compared++] != pair)
                            invalid("SO and OS contain different triples");
                    } else if (dense) {
                        bit(pair, true);
                    } else {
                        const auto expected = sorted->next<Triple>();
                        if (expected[1] != pair.first || expected[2] != pair.second)
                            invalid("SO and OS contain different triples");
                    }
                }
                if (offset != block.bytes.size()) invalid("unexpected bytes in Triple Matrix block");
                if (record(Disk::Chunks, chunk++) != Disk::Record{min, max, position, length, crc.value(), rows})
                    invalid("disk chunk differs from snapshot");
                first += rows;
            }
            add_posting();
        };
        lane(false);
        check_read_stop(stop);
        if (small) std::sort(swapped.begin(), swapped.end());
        else if (!dense) {
            sorter->finish([&](const SortRow& row) {
                sorted->append(bulk_key(row));
                return false;
            });
            sorted->rewind();
        }
        check_read_stop(stop);
        lane(true);
        // Equal length, strict uniqueness and successful exact membership
        // for every OS row prove no unmatched SO entries remain.
        if (small && compared != swapped.size()) invalid("SO and OS contain different triples");
        total += count;
    }
    check_read_stop(stop);
    in.finish(true);
    if (chunk != disk.count(Disk::Chunks) || total != disk.triples)
        invalid("unexpected disk buckets, chunks or triple count");
    std::array<std::uint64_t, 2> checked{};
    postings.finish([&](const SortRow& row) {
        const auto key = bulk_key(row);
        const auto table = key[0] ? Disk::Incoming : Disk::Outgoing;
        const auto position = checked[key[0]]++;
        check_batch(position);
        if (record(table, position) != Disk::Record{key[1], key[2], row.ordinal, 0, 0, 0})
            invalid("disk posting differs from snapshot");
        return false;
    });
    if (checked[0] != disk.count(Disk::Outgoing) || checked[1] != disk.count(Disk::Incoming))
        invalid("unexpected disk postings");
    check_read_stop(stop);
    if (verified_disk) *verified_disk = std::move(disk_owner);
    return total;
}

bool Snapshot::copy_verified_static(const std::filesystem::path& source, Identity source_identity,
                                    const DatasetBlanks& blanks, const std::filesystem::path& destination,
                                    Identity destination_identity, int parent_fd, std::stop_token stop) {
    std::shared_ptr<Graph::Disk> checked;
    // A null result denotes the existing unsupported/oversized lexical
    // compatibility path, never a failed integrity proof.
    if (!verify_static_index(source, stop, blanks.escape.empty() ? nullptr : &blanks, &checked))
        return false;
    const auto& disk = *checked;

    // Preserve the exact physical dictionary/index bytes. V5 identity
    // records have fixed width; changing only this record and the enclosing
    // sequential CRC leaves every indexed offset and row identity unchanged.
    // Work from the verified FD while the caller retains its catalog pin.
    constexpr auto prefix_bytes = magic.size() + 1;
    std::array<unsigned char, prefix_bytes + identity_bytes> header{};
    disk.read(0, header.data(), header.size());
    if (std::string_view(reinterpret_cast<const char*>(header.data()), magic.size()) != magic ||
        header[magic.size()] != snapshot_version ||
        decode_identity(header.data() + prefix_bytes) != source_identity)
        invalid("verified static copy identity changed");

    TemporaryPath temporary(parent_of(destination), identity_generation(destination_identity));
    Descriptor fd(temporary.create(), "create verified snapshot copy");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(header.data(), prefix_bytes);
    const std::array fields{destination_identity.high, destination_identity.low, destination_identity.version};
    out.record(fields.data(), fields.size(), true);
    Checksum source_crc;
    source_crc.update(header.data(), header.size());
    std::array<unsigned char, 65536> buffer{};
    const auto copy_payload = [&](std::uint64_t first, std::uint64_t end) {
        while (first < end) {
            check_read_stop(stop);
            const auto length = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), end - first));
            disk.read(first, buffer.data(), length);
            source_crc.update(buffer.data(), length);
            out.bytes(buffer.data(), length);
            first += length;
        }
    };
    // The full verifier already checked these bytes; checking the old CRC
    // again during copying prevents re-signing a changed sequential payload.
    copy_payload(header.size(), disk.base_end - 4);
    std::array<unsigned char, 4> stored_crc{};
    disk.read(disk.base_end - stored_crc.size(), stored_crc.data(), stored_crc.size());
    for (std::size_t i = 0; i < stored_crc.size(); ++i)
        if (stored_crc[i] != static_cast<unsigned char>(source_crc.value() >> (8 * i)))
            invalid("verified static copy source checksum changed");
    out.finish();
    if (out.position() != disk.base_end) invalid("verified static copy payload length changed");

    // Every immutable index row and footer was validated against the
    // sequential graph. Keep offsets and records verbatim, checking their
    // CRCs once more as the bytes are transferred on the pinned descriptor.
    using Disk = Graph::Disk;
    for (std::size_t t = 0; t < Disk::TableCount; ++t) {
        const auto table = static_cast<Disk::Table>(t);
        const auto& section = disk.sections[table];
        if (out.position() != section.offset) invalid("verified static copy index offset changed");
        const auto stride = Disk::record_size(table);
        for (std::uint64_t first = 0; first < section.count;) {
            check_read_stop(stop);
            const auto rows = std::min<std::uint64_t>(buffer.size() / stride, section.count - first);
            const auto length = static_cast<std::size_t>(rows * stride);
            disk.read(section.offset + first * stride, buffer.data(), length);
            for (std::uint64_t row = 0; row < rows; ++row) {
                Disk::Record ignored{};
                decode_record(buffer.data() + row * stride, Disk::widths[table], ignored.data());
            }
            out.bytes(buffer.data(), length, false);
            first += rows;
        }
    }
    if (out.position() != disk.size_ - Disk::footer_size) invalid("verified static copy footer offset changed");
    disk.read(out.position(), buffer.data(), Disk::footer_size);
    std::array<std::uint64_t, 2 + 2 * Disk::TableCount> footer{};
    decode_record(buffer.data(), footer.size(), footer.data());
    if (footer[0] != disk.base_end || footer[1] != disk.triples ||
        std::string_view(reinterpret_cast<const char*>(buffer.data()) + Disk::footer_size - disk_footer.size(),
                         disk_footer.size()) != disk_footer)
        invalid("verified static copy footer changed");
    for (std::size_t t = 0; t < Disk::TableCount; ++t)
        if (footer[2 + 2 * t] != disk.sections[t].offset || footer[3 + 2 * t] != disk.sections[t].count)
            invalid("verified static copy footer table changed");
    out.bytes(buffer.data(), Disk::footer_size, false);
    if (out.position() != disk.size_) invalid("verified static copy index length changed");
    check_read_stop(stop);
    sync_and_close(file);
    check_read_stop(stop);
    publish_staged(temporary, destination, parent_fd, true, nullptr);
    return true;
}

std::uint64_t Snapshot::apply_encoded(Graph& graph, std::istream& input, Store::Edit edit,
                              std::vector<JournalBatch>& batches, const Graph::BlankEncoder& encode) {
    std::ostringstream triples;
    triples.exceptions(std::ios::badbit | std::ios::failbit);
    const auto count = graph.apply_changes(input, edit, &triples, encode);
    if (count != 0) batches.push_back({edit, std::move(triples).str()});
    return count;
}

Store::UpdateResult Snapshot::edit(const std::filesystem::path& path,
                                   std::istream* deletions, std::istream* insertions,
                                   std::size_t memory_budget) {
    const auto target = std::filesystem::canonical(path);
    if (memory_budget != 0 && memory_budget < minimum_disk_budget) {
        throw std::invalid_argument("disk write budget must be at least 65536 bytes");
    }
    const auto apply_and_publish = [&](Graph& graph, const Journal& journal, const SnapshotWriterLock& lock) {
        std::vector<JournalBatch> batches;
        const auto apply_batch = [&](std::istream& input, Store::Edit edit) {
            return memory_budget == 0 ? apply(graph, input, edit, batches) :
                apply_disk_encoded(graph, input, edit, batches, {}, journal.segments.empty());
        };
        Store::UpdateResult result;
        if (deletions != nullptr) result.deleted = apply_batch(*deletions, Store::Edit::Delete);
        if (insertions != nullptr) result.inserted = apply_batch(*insertions, Store::Edit::Insert);
        append_journal(journal, batches, lock.parent_fd());
        return result;
    };

    // The replay inputs are immutable while pinned, even if a checkpoint
    // replaces the base and unlinks its WAL. Keep caller streams untouched
    // until validation so a racing writer does not require rewinding input.
    constexpr std::size_t max_pins = 64;
    constexpr std::size_t pin_workspace = 4 * 1024;
    static_assert(max_pins * sizeof(PinnedWal::value_type) <= pin_workspace);
    if (memory_budget >= 1024 * 1024) {
        Journal captured;
        std::string generation;
        std::optional<Descriptor> base;
        PinnedWal pins;
        {
            const SnapshotWriterLock lock(target, LOCK_SH);
            const auto identity = snapshot_identity(target);
            const auto directory = target.string() + ".wal";
            if (identity && !identity->backup() &&
                std::filesystem::is_directory(std::filesystem::symlink_status(directory))) {
                const Journal expected{directory, identity_generation(*identity), identity, {}};
                const auto sequence = journal_head(expected);
                if (sequence != 0 && sequence <= max_pins) {
                    captured = journal_for(target, memory_budget - minimum_disk_budget);
                    try {
                        generation = snapshot_generation(target);
                        base.emplace(::open(target.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "pin edit snapshot");
                        pins.reserve(captured.segments.size());
                        for (const auto& entry : captured.segments) pins.push_back(pin_wal_segment(entry.second));
                    } catch (const std::system_error& error) {
                        if (error.code() != std::errc::too_many_files_open &&
                            error.code() != std::errc::too_many_files_open_in_system) throw;
                        base.reset();
                    }
                }
            }
        }
        if (base) {
            observe_recovery_stage(RecoveryStage::EditInputPinned);
            std::optional<Graph> prepared;
            try {
                prepared.emplace(open_disk(open_disk_layout(*base), memory_budget - pin_workspace,
                                           captured, {}, &pins));
            } catch (const std::runtime_error&) {
                // A reduced-workspace or stale-generation error is not a
                // write result. Reopen the current view with the original
                // budget. Genuine current corruption is still reported.
            }
            PinnedWal{}.swap(pins);
            if (prepared) {
                prepared->memory_budget_ += pin_workspace;
                const SnapshotWriterLock lock(target);
                if (snapshot_identity(target) == captured.identity &&
                    snapshot_generation(target) == generation &&
                    journal_head(captured) == captured.segments.rbegin()->first) {
                    reserve_disk_write(*prepared, captured);
                    return apply_and_publish(*prepared, captured, lock);
                }
            }
        }
    }

    // One competing publication, too many pins, or a reduced-workspace
    // miss retains the original serialized path and progress guarantee.
    const SnapshotWriterLock lock(target);
    const auto journal = memory_budget == 0 ? journal_for(target) :
        journal_for(target, memory_budget - minimum_disk_budget);
    auto graph = memory_budget == 0 ? recover(target, journal, Access::Edit) :
        open_disk_writer(target, memory_budget, journal);
    return apply_and_publish(graph, journal, lock);
}

void Snapshot::publish(const Graph& graph, const std::filesystem::path& path, int parent_fd,
                       Identity identity, bool create_only, bool bounded_checkpoint, Store::CheckpointTiming* timing) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    graph.reject_apc_read_mutation();
#endif
    TemporaryPath temporary(parent_of(path), create_only ? identity_generation(identity) : std::string{});
    stage_snapshot(graph, temporary, identity, bounded_checkpoint, timing);
    publish_staged(temporary, path, parent_fd, create_only, timing);
}

void Snapshot::stage_snapshot(const Graph& graph, TemporaryPath& temporary, Identity identity,
                              bool bounded_checkpoint, Store::CheckpointTiming* timing, std::stop_token stop) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    graph.reject_apc_read_mutation();
#endif
    checkpoint_phase(CheckpointDiagnosticPhase::EncodeSetup);
    const auto begin = checkpoint_mark(timing);
    Descriptor fd(temporary.create(), "create temporary snapshot");
    auto file = stream(fd, "wb");
    {
        Writer out(file.get());
        if (bounded_checkpoint) {
            write_checkpoint(graph, out, identity, stop);
        } else if (graph.disk_) {
            Graph materialized;
            std::pmr::string term;
            const auto terms = graph.disk_->count(Graph::Disk::Terms) + graph.wal_terms_.size();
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
            write_graph(materialized, out, identity);
        } else {
            write_graph(graph, out, identity);
        }
    }
    const auto encoded = checkpoint_mark(timing);
    if (timing) timing->encode_ns += checkpoint_elapsed(begin, encoded);
    checkpoint_phase(CheckpointDiagnosticPhase::SnapshotSync);
    sync_and_close(file);
    if (timing) timing->snapshot_sync_ns += checkpoint_elapsed(encoded, CheckpointClock::now());
}

void Snapshot::publish_staged(TemporaryPath& temporary, const std::filesystem::path& path, int parent_fd,
                              bool create_only, Store::CheckpointTiming* timing) {
    const auto synced = checkpoint_mark(timing);
    observe_recovery_stage(RecoveryStage::SnapshotBeforeReplace);
    if (create_only) temporary.publish_new(path);
    else temporary.replace(path);
    if (::fsync(parent_fd) != 0) io_error("sync snapshot directory after rename");
    if (timing) {
        timing->publish_ns += checkpoint_elapsed(synced, CheckpointClock::now());
        timing->wrote_snapshot = true;
    }
}

void Snapshot::write_graph(const Graph& graph, Writer& out, Identity identity) {
    using Disk = Graph::Disk;
    using Record = Disk::Record;
    write_snapshot_header(out, identity.high, identity.low, identity.version,
                          static_cast<Id>(graph.dictionary_view().size() - 1), static_cast<Id>(graph.buckets_.size()));
    const auto prefix_of = [](std::string_view term) {
        if (term.front() != '<') return std::string_view{};
        const auto slash = term.rfind('/');
        if (slash == std::string_view::npos || slash + 1 == term.size()) return std::string_view{};
        return term.substr(0, slash + 1);
    };
    std::unordered_map<std::string_view, Id> prefix_ids;
    std::vector<std::string_view> prefixes;
    for (std::size_t i = 1; i < graph.dictionary_view().size(); ++i) {
        const auto prefix = prefix_of(graph.dictionary_view()[i]);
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
    for (std::size_t i = 1; i < graph.dictionary_view().size(); ++i) {
        const std::string_view term = graph.dictionary_view()[i];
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
    std::sort(lexical.begin(), lexical.end(), [&](Id a, Id b) { return graph.dictionary_view()[a] < graph.dictionary_view()[b]; });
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

void Snapshot::write_chunk(Writer& out, IndexSpool& chunks, const std::vector<Pair>& pairs, bool reversed) {
    const auto direction = Graph::encode(pairs, reversed);
    const auto& block = direction.blocks.front();
    Checksum crc;
    crc.update(block.bytes.data(), block.bytes.size());
    out.number(static_cast<std::uint32_t>(block.bytes.size()));
    chunks.append({block.min_key, block.max_key, out.position(), block.bytes.size(), crc.value(), block.size});
    out.bytes(block.bytes.data(), block.bytes.size());
}

std::uint64_t Snapshot::write_bulk(std::istream& input, Writer& out, Identity identity, std::size_t budget) {
    using Disk = Graph::Disk;
    // Fixed workspace covers one encoded block, file buffers and merge cursors.
    constexpr std::size_t fixed_workspace = 96 * 1024;
    const auto available = budget - fixed_workspace;
    const auto parser_workspace = available / 4;
    const auto sort_workspace = available - parser_workspace;
    Budget memory(sort_workspace, nullptr);
    ScratchFile dictionary, forward, reverse, counts;
    Id term_count = 0, predicate_count = 0;
    std::uint64_t triple_count = 0;
    // Sort term occurrences by RDF identity, then restore their input order
    // after assigning IDs. Every consecutive three IDs form an input triple.
    {
        SortBuffer occurrences(memory, sort_workspace, true, std::nullopt,
            [](const SortRow& a, const SortRow& b) { return a.data < b.data; }, {}, {}, {});
        SortBuffer ids(memory, sort_workspace, true, std::nullopt,
            [](const SortRow& a, const SortRow& b) { return a.ordinal < b.ordinal; }, {}, {}, {});
        std::uint64_t ordinal = 0;
        parse_triples(input, [&](const LexicalTriple& triple) {
            if (ordinal > std::numeric_limits<std::uint64_t>::max() - triple.size()) {
                throw std::length_error("too many input triples");
            }
            for (const auto& term : triple) {
                const auto canonical = canonical_term(term);
                SortRow record{Text(canonical ? *canonical : term, &memory), ordinal++};
                occurrences.add(record);
            }
        }, parser_workspace / 32);
        Text previous(&memory);
        occurrences.finish([&](const SortRow& record) {
            if (previous != record.data) {
                if (term_count == std::numeric_limits<Id>::max()) throw std::length_error("too many RDF terms");
                ++term_count;
                previous = record.data;
                dictionary.append(previous.size());
                dictionary.write(previous.data(), previous.size());
            }
            SortRow id{Text(reinterpret_cast<const char*>(&term_count), sizeof(term_count), &memory), record.ordinal};
            ids.add(id);
            return false;
        });

        const RowCompare order = [](const SortRow& a, const SortRow& b) { return bulk_key(a) < bulk_key(b); };
        const RowCompare equal = [](const SortRow& a, const SortRow& b) { return a.data == b.data; };
        SortBuffer so(memory, sort_workspace, true, std::nullopt, order, equal, {}, {});
        SortBuffer os(memory, sort_workspace, true, std::nullopt, order, equal, {}, {});
        Triple triple{};
        ids.finish([&](const SortRow& record) {
            const auto position = record.ordinal % triple.size();
            std::memcpy(&triple[position], record.data.data(), sizeof(Id));
            if (position == 2) {
                auto first = bulk_key({triple[1], triple[0], triple[2]}, memory);
                auto second = bulk_key({triple[1], triple[2], triple[0]}, memory);
                so.add(first);
                os.add(second);
            }
            return false;
        });
        Id predicate = 0;
        std::uint64_t count = 0;
        so.finish([&](const SortRow& record) {
            const auto key = bulk_key(record);
            if (predicate != key[0]) {
                if (predicate) {
                    counts.append(predicate);
                    counts.append(count);
                }
                predicate = key[0];
                count = 0;
                ++predicate_count;
            }
            ++count;
            ++triple_count;
            forward.append(key);
            return false;
        });
        if (predicate) {
            counts.append(predicate);
            counts.append(count);
        }
        os.finish([&](const SortRow& record) {
            reverse.append(bulk_key(record));
            return false;
        });
    }
    dictionary.rewind();
    counts.rewind();
    forward.rewind();
    reverse.rewind();

    IndexSpool terms(Disk::widths[Disk::Terms]), buckets(Disk::widths[Disk::Buckets]), chunks(Disk::widths[Disk::Chunks]);
    IndexSpool outgoing(Disk::widths[Disk::Outgoing]), incoming(Disk::widths[Disk::Incoming]);
    write_snapshot_header(out, identity.high, identity.low, identity.version, term_count, predicate_count);
    out.number<Id>(0);  // Terms use the full canonical spelling without prefix compression.
    {
        Text term(&memory);
        for (std::uint64_t i = 0; i < term_count; ++i) {
            term.resize(dictionary.next<std::size_t>());
            dictionary.read(term.data(), term.size());
            out.varint(0);
            out.varint(term.size());
            Checksum crc;
            crc.update(term.data(), term.size());
            terms.append({0, 0, out.position(), term.size(), crc.value()});
            out.bytes(term.data(), term.size());
        }
    }
    // Each sorted lane yields one posting per (endpoint, predicate). Order
    // them by endpoint for the outgoing and incoming lookup tables.
    SortBuffer postings(memory, sort_workspace, true, std::nullopt,
        [](const SortRow& a, const SortRow& b) { return bulk_key(a) < bulk_key(b); }, {}, {}, {});
    std::vector<Pair> pairs;
    pairs.reserve(Graph::block_rows);
    const auto write_lane = [&](ScratchFile& lane, Id predicate, std::uint64_t count, bool reversed) {
        Id endpoint = 0;
        std::uint64_t degree = 0;
        const auto post = [&] {
            if (degree == 0) return;
            auto record = bulk_key({static_cast<Id>(reversed), endpoint, predicate}, memory, degree);
            postings.add(record);
        };
        for (std::uint64_t i = 0; i < count; ++i) {
            const auto key = lane.next<Triple>();
            if (key[0] != predicate) throw std::runtime_error("bulk build lane mismatch");
            if (key[1] != endpoint) {
                post();
                endpoint = key[1];
                degree = 0;
            }
            ++degree;
            pairs.emplace_back(key[1], key[2]);
            if (pairs.size() == Graph::block_rows || i + 1 == count) {
                write_chunk(out, chunks, pairs, reversed);
                pairs.clear();
            }
        }
        post();
    };
    for (std::uint64_t i = 0; i < predicate_count; ++i) {
        const auto predicate = counts.next<Id>();
        const auto count = counts.next<std::uint64_t>();
        out.number(predicate);
        out.number(count);
        buckets.append({predicate, count, chunks.size(), chunks.size() + (count - 1) / Graph::block_rows + 1});
        write_lane(forward, predicate, count, false);
        write_lane(reverse, predicate, count, true);
    }
    postings.finish([&](const SortRow& record) {
        const auto key = bulk_key(record);
        (key[0] == 0 ? outgoing : incoming).append({key[1], key[2], record.ordinal});
        return false;
    });
    out.finish();
    std::array<std::uint64_t, 2 + 2 * Disk::TableCount> footer{out.position(), triple_count};
    const auto table = [&](Disk::Table index, IndexSpool& records) {
        footer[2 + 2 * index] = out.position();
        footer[3 + 2 * index] = records.size();
        records.append_to(out);
    };
    table(Disk::Terms, terms);
    footer[2 + 2 * Disk::Lexical] = out.position();
    footer[3 + 2 * Disk::Lexical] = term_count;
    for (std::uint64_t id = 1; id <= term_count; ++id) out.record(&id, 1);
    table(Disk::Buckets, buckets);
    table(Disk::Chunks, chunks);
    table(Disk::Outgoing, outgoing);
    table(Disk::Incoming, incoming);
    out.record(footer.data(), footer.size());
    out.bytes(disk_footer.data(), disk_footer.size(), false);
    return triple_count;
}

void Snapshot::verify_base_checksum(const Graph& graph, std::stop_token stop) {
    const auto& disk = *graph.disk_;
    Checksum checksum;
    std::array<char, 4096> buffer;
    std::array<unsigned char, 4> expected{};
    const auto end = disk.base_end - expected.size();
    for (std::uint64_t offset = 0; offset < end;) {
        check_read_stop(stop);
        const auto size = std::min<std::uint64_t>(buffer.size(), end - offset);
        disk.read(offset, buffer.data(), size);
        checksum.update(buffer.data(), size);
        offset += size;
    }
    disk.read(end, expected.data(), expected.size());
    for (std::size_t i = 0; i < expected.size(); ++i) {
        if (expected[i] != static_cast<unsigned char>(checksum.value() >> (i * 8))) {
            invalid("checkpoint base checksum mismatch");
        }
    }
}

class WalNetBudgetExceeded : public std::runtime_error {
public:
    WalNetBudgetExceeded() : std::runtime_error("managed WAL compaction output exceeds 1 MiB; run a full checkpoint") {}
};

std::vector<JournalBatch> Snapshot::stage_net_wal(const Graph& graph, std::uint64_t& bytes_left,
                                                  std::stop_token stop) {
    check_read_stop(stop);
    // Retain physical blank-node spellings; dataset-visible aliases are a
    // reader concern and are not present on this internal disk graph.
    if (!graph.disk_ || graph.visible_blanks_) invalid("expected an internal disk graph for WAL compaction");
    Graph base;
    base.disk_ = graph.disk_;
    base.triple_count_ = graph.disk_->triples;
    Graph::Cursor cursor;
    const auto spare = graph.memory_budget_ - minimum_disk_budget;
    Budget scratch(spare, nullptr);
    std::pmr::string term(&scratch);
    std::shared_ptr<ScratchFile> spool;
    std::vector<JournalBatch> batches;
    std::uint64_t deleted = 0, inserted = 0;

    const auto append = [&](const char* data, std::size_t count) {
        if (count > bytes_left)
            throw WalNetBudgetExceeded();
        bytes_left -= count;
        spool->write(data, count);
    };
    // Match each last operation against the unchanged base. A triple that
    // returned to its base state needs no WAL entry.
    for (const auto edit : {Store::Edit::Delete, Store::Edit::Insert}) {
        auto changes = graph.disk_changes_.lower_bound({});
        Triple triple{};
        bool present;
        off_t start = 0;
        auto& count = edit == Store::Edit::Delete ? deleted : inserted;
        while (changes.next(triple, present)) {
            check_read_stop(stop);
            if (present != (edit == Store::Edit::Insert)) continue;
            bool base_present = false;
            if (std::all_of(triple.begin(), triple.end(), [&](Id id) { return id <= base.disk_->count(Graph::Disk::Terms); })) {
                cursor.reset(base, triple);
                Triple found{};
                base_present = cursor.next(found);
            }
            if (present == base_present) continue;
            if (count == 0) {
                if (!spool) spool = std::make_shared<ScratchFile>();
                start = spool->position();
            }
            for (std::size_t i = 0; i < triple.size(); ++i) {
                if (i != 0) append(" ", 1);
                graph.read_term(triple[i], term);
                append(term.data(), term.size());
            }
            append(" .\n", 3);
            ++count;
        }
        if (count != 0) batches.push_back({edit, {}, spool, start,
            static_cast<std::uint64_t>(spool->position() - start)});
    }
    if (deleted > base.triple_count_ || graph.size() < inserted ||
        base.triple_count_ - deleted != graph.size() - inserted)
        invalid("managed WAL compaction did not reconcile graph cardinality");
    return batches;
}

class CheckpointBudgetExceeded final : public std::runtime_error {
public:
    CheckpointBudgetExceeded() : std::runtime_error("disk checkpoint memory budget exceeded") {}
};

void Snapshot::write_checkpoint(const Graph& graph, Writer& out, Identity identity, std::stop_token stop) {
    using Disk = Graph::Disk;
    using Record = Disk::Record;

    const auto& disk = *graph.disk_;
    auto remaining = graph.memory_budget_ - minimum_disk_budget;
    const auto charge = [&](std::size_t count, std::size_t bytes) {
        if (count > remaining / bytes) throw CheckpointBudgetExceeded();
        remaining -= count * bytes;
    };
    const auto new_terms = graph.wal_terms_.size();
    if (new_terms) charge(1, graph.wal_terms_.longest() + 1);
    const auto capacity = graph.disk_changes_.size();
    const auto spill = capacity > remaining / (2 * sizeof(CheckpointChange));
    auto* diagnostic = active_checkpoint_diagnostic;
    if (diagnostic && spill) ++diagnostic->spill_graphs;
    if (!spill) charge(capacity, 2 * sizeof(CheckpointChange));

    // Validate the old sequential payload before using its dictionary and indexes.
    checkpoint_phase(CheckpointDiagnosticPhase::BaseChecksum);
    verify_base_checksum(graph, stop);
    check_read_stop(stop);
    // One shared fixed-size buffer from the disk working reserve. Only
    // sequential checkpoint scans use it; sparse probes retain record().
    std::array<unsigned char, 4096> bytes;
    auto buffered_table = Disk::TableCount;
    std::uint64_t first_record = 0, end_record = 0;
    const auto scan_record = [&](Disk::Table table, std::uint64_t index) {
        if (index >= disk.count(table)) invalid("disk index record out of range");
        const auto stride = Disk::record_size(table);
        if (table != buffered_table || index < first_record || index >= end_record) {
            check_read_stop(stop);
            buffered_table = table;
            first_record = index;
            end_record = index + std::min<std::uint64_t>(bytes.size() / stride, disk.count(table) - index);
            disk.read(disk.sections[table].offset + index * stride, bytes.data(), (end_record - index) * stride);
        }
        Record entry{};
        decode_record(bytes.data() + (index - first_record) * stride, Disk::widths[table], entry.data());
        return entry;
    };
    const auto read_range = [&](std::uint64_t first, std::uint64_t end, const auto& consume) {
        while (first < end) {
            check_read_stop(stop);
            const auto size = std::min<std::uint64_t>(bytes.size(), end - first);
            disk.read(first, bytes.data(), size);
            consume(reinterpret_cast<const char*>(bytes.data()), size);
            first += size;
        }
    };

    const auto quantity = [](std::uint64_t before, std::int64_t delta) {
        if (delta < 0) {
            if (static_cast<std::uint64_t>(-delta) > before) invalid("checkpoint count underflow");
            return before - static_cast<std::uint64_t>(-delta);
        }
        if (static_cast<std::uint64_t>(delta) > std::numeric_limits<std::uint64_t>::max() - before) {
            invalid("checkpoint count overflow");
        }
        return before + static_cast<std::uint64_t>(delta);
    };
    Graph base;
    base.disk_ = graph.disk_;
    base.triple_count_ = disk.triples;
    Graph::Cursor cursor;
    checkpoint_phase(CheckpointDiagnosticPhase::CollectChanges);
    CheckpointChanges changes(capacity, spill), reverse(capacity, spill);
    auto pending = graph.disk_changes_.lower_bound({});
    Triple triple{};
    bool inserted;
    while (pending.next(triple, inserted)) {
        check_read_stop(stop);
        cursor.reset(base, triple);
        Triple found{};
        const auto unchanged = cursor.next(found) == inserted;
        if (diagnostic) ++diagnostic->examined_changes;
        if (unchanged) continue;
        CheckpointChange change{triple, inserted ? 1 : -1};
        changes.append(change);
        reverse.append(change);
        if (diagnostic) ++diagnostic->effective_changes;
    }
    checkpoint_phase(CheckpointDiagnosticPhase::SortSO);
    changes.sort({1, 0, 2}, remaining, stop);
    checkpoint_phase(CheckpointDiagnosticPhase::SortOS);
    reverse.sort({1, 2, 0}, remaining, stop);
    checkpoint_phase(CheckpointDiagnosticPhase::PredicateCounts);
    const auto group = [&](std::size_t first, Id predicate) {
        std::int64_t delta = 0;
        while (first < changes.size()) {
            check_read_stop(stop);
            const auto change = changes.at(first);
            if (change.triple[1] != predicate) break;
            delta += change.delta;
            ++first;
        }
        return std::pair{first, delta};
    };
    auto predicates = disk.count(Disk::Buckets);
    for (std::size_t i = 0; i < changes.size();) {
        check_read_stop(stop);
        const auto predicate = changes.at(i).triple[1];
        const auto [end, delta] = group(i, predicate);
        const auto before = disk.bucket(predicate)[1];
        const auto after = quantity(before, delta);
        predicates = quantity(predicates, int(after != 0) - int(before != 0));
        i = end;
    }
    const auto base_terms = disk.count(Disk::Terms);
    const auto term_count = base_terms + new_terms;
    if (predicates > term_count || term_count > std::numeric_limits<Id>::max()) invalid("checkpoint dictionary counts");
    checkpoint_phase(CheckpointDiagnosticPhase::Dictionary);
    write_snapshot_header(out, identity.high, identity.low, identity.version,
                          static_cast<Id>(term_count), static_cast<Id>(predicates));
    const auto dictionary_start = out.position();
    auto dictionary_end = dictionary_start + sizeof(Id);  // Prefix count in an empty dictionary.
    if (base_terms != 0) {
        const auto last = disk.term_location(static_cast<Id>(base_terms));
        dictionary_end = last[2] + last[3];
    }
    if (dictionary_end < dictionary_start + sizeof(Id) || dictionary_end > disk.base_end - 4) {
        invalid("checkpoint dictionary range");
    }
    read_range(dictionary_start, dictionary_end, [&](const char* data, std::size_t size) { out.bytes(data, size); });
    IndexSpool terms(Disk::widths[Disk::Terms]), buckets(Disk::widths[Disk::Buckets]), chunks(Disk::widths[Disk::Chunks]);
    for (std::uint64_t i = 0; i < base_terms; ++i) {
        const auto record = scan_record(Disk::Terms, i);
        if (record[2] < dictionary_start || record[2] >= dictionary_end ||
            record[3] == 0 || record[3] > dictionary_end - record[2] ||
            (record[1] != 0 && (record[0] < dictionary_start || record[0] > record[2] ||
                                record[1] > record[2] - record[0]))) {
            invalid("checkpoint dictionary index range");
        }
        terms.append(record);  // v5 header size and base dictionary offsets have not changed.
    }
    for (std::size_t i = 1; i <= new_terms; ++i) {
        check_read_stop(stop);
        std::pmr::string term;
        graph.wal_terms_.read(static_cast<Id>(i), term);
        out.varint(0);
        out.varint(term.size());
        Checksum checksum;
        checksum.update(term.data(), term.size());
        terms.append({0, 0, out.position(), term.size(), checksum.value()});
        out.bytes(term.data(), term.size());
    }

    checkpoint_phase(CheckpointDiagnosticPhase::MatrixMerge);
    std::vector<Pair> pairs;
    pairs.reserve(Graph::block_rows);
    bool merge_observed = false;
    const auto write_lane = [&](Id predicate, std::uint64_t count, std::size_t first, std::size_t end, bool reversed) {
        const auto flush = [&] {
            check_read_stop(stop);
            write_chunk(out, chunks, pairs, reversed);
            pairs.clear();
            if (!merge_observed && stop.stop_possible()) {
                merge_observed = true;
                observe_recovery_stage(RecoveryStage::DatasetCopyWalCheckpoint);
                check_read_stop(stop);
            }
        };
        cursor.reset(base, {0, predicate, 0}, reversed);
        Triple triple{};
        const auto as_pair = [&](const Triple& value) {
            return reversed ? Pair{value[2], value[0]} : Pair{value[0], value[2]};
        };
        bool existing = cursor.next(triple);
        std::uint64_t emitted = 0;
        Pair previous{};
        const auto emit = [&](Pair pair) {
            if (pair <= previous || emitted == count) invalid("invalid checkpoint bucket order or count");
            previous = pair;
            pairs.push_back(pair);
            ++emitted;
            if (pairs.size() == Graph::block_rows) flush();
        };
        auto& lane = reversed ? reverse : changes;
        while (existing || first < end) {
            const auto change = first < end ? lane.at(first) : CheckpointChange{};
            if (first == end || (existing && as_pair(triple) < as_pair(change.triple))) {
                emit(as_pair(triple));
                existing = cursor.next(triple);
                continue;
            }
            const auto pair = as_pair(change.triple);
            ++first;
            if (existing && as_pair(triple) == pair) {
                if (change.delta != -1) invalid("checkpoint insertion already exists");
                existing = cursor.next(triple);
            } else {
                if (change.delta != 1) invalid("checkpoint deletion is missing");
                emit(pair);
            }
        }
        if (emitted != count) invalid("checkpoint bucket count mismatch");
        if (!pairs.empty()) flush();
    };

    std::uint64_t bucket_index = 0;
    const auto read_bucket = [&] {
        return bucket_index < disk.count(Disk::Buckets) ? disk.record(Disk::Buckets, bucket_index) : Record{};
    };
    auto record = read_bucket();
    Id previous_predicate = 0;
    std::uint64_t total = 0;
    for (std::size_t first = 0; bucket_index < disk.count(Disk::Buckets) || first < changes.size();) {
        check_read_stop(stop);
        const auto next = first < changes.size() ? changes.at(first).triple[1] : std::numeric_limits<Id>::max();
        if (bucket_index < disk.count(Disk::Buckets) && (record[0] == 0 || record[0] > base_terms ||
            record[1] == 0 || record[1] > disk.triples)) invalid("invalid checkpoint input bucket");
        const Id predicate = bucket_index < disk.count(Disk::Buckets)
            ? static_cast<Id>(std::min<std::uint64_t>(record[0], next)) : next;
        if (predicate <= previous_predicate) invalid("checkpoint predicates are out of order");
        previous_predicate = predicate;
        const auto before = record[0] == predicate ? record[1] : 0;
        const auto [end, delta] = group(first, predicate);
        const auto count = quantity(before, delta);
        if (count != 0) {
            if (count > graph.size() - total) invalid("checkpoint triple count overflow");
            total += count;
            out.number(predicate);
            out.number(count);
            buckets.append({predicate, count, chunks.size(), chunks.size() + (count - 1) / Graph::block_rows + 1});
        }
        // Also check removed buckets in both directions.
        write_lane(predicate, count, first, end, false);
        write_lane(predicate, count, first, end, true);
        if (before != 0) {
            ++bucket_index;
            record = read_bucket();
        }
        first = end;
    }
    if (total != graph.size() || buckets.size() != predicates) invalid("checkpoint graph count mismatch");
    out.finish();
    const auto base_end = out.position();
    std::array<std::uint64_t, 2 + 2 * Disk::TableCount> footer{base_end, total};
    const auto table = [&](Disk::Table index, const auto& write) {
        footer[2 + 2 * index] = out.position();
        footer[3 + 2 * index] = write();
    };
    checkpoint_phase(CheckpointDiagnosticPhase::TermIndex);
    table(Disk::Terms, [&] { terms.append_to(out, stop); return terms.size(); });
    checkpoint_phase(CheckpointDiagnosticPhase::LexicalIndex);
    table(Disk::Lexical, [&] {
        Budget memory(remaining, nullptr);
        SortBuffer lexical(memory, remaining, true, std::nullopt, [&](const SortRow& a, const SortRow& b) {
            return graph.wal_terms_.less(static_cast<Id>(a.ordinal), static_cast<Id>(b.ordinal));
        }, {}, {}, stop);
        for (std::uint64_t i = 1; i <= new_terms; ++i) {
            check_read_stop(stop);
            // A run stores only the local ID, even if a spelling is larger than the sort workspace.
            SortRow row{Text(&memory), i};
            lexical.add(row);
        }
        std::uint64_t next_base = 0;
        const auto copy_base = [&](std::uint64_t end) {
            if (end < next_base || end > base_terms) invalid("invalid checkpoint lexical merge order");
            while (next_base < end) {
                const auto id = scan_record(Disk::Lexical, next_base++)[0];
                if (id == 0 || id > base_terms) invalid("checkpoint lexical index ID");
                out.record(&id, 1);
            }
        };
        lexical.finish([&](const SortRow& row) {
            std::pmr::string term;
            graph.wal_terms_.read(static_cast<Id>(row.ordinal), term);
            const auto [position, present] = disk.lexical_position(term);
            if (present != 0) invalid("duplicate checkpoint term");
            copy_base(position);
            const std::uint64_t id = base_terms + row.ordinal;
            out.record(&id, 1);
            return false;
        });
        copy_base(base_terms);
        return term_count;
    });
    checkpoint_phase(CheckpointDiagnosticPhase::BucketChunkIndexes);
    table(Disk::Buckets, [&] { buckets.append_to(out, stop); return buckets.size(); });
    table(Disk::Chunks, [&] { chunks.append_to(out, stop); return chunks.size(); });

    const auto postings = [&](Disk::Table index, std::size_t endpoint) {
        const auto key = [&](const CheckpointChange& change) { return Pair{change.triple[endpoint], change.triple[1]}; };
        checkpoint_phase(endpoint == 0 ? CheckpointDiagnosticPhase::OutgoingSort :
                                         CheckpointDiagnosticPhase::IncomingSort);
        check_read_stop(stop);
        const auto columns = endpoint == 0 ? Triple{0, 1, 2} : Triple{2, 1, 0};
        // Reverse was produced from the same exact stream of effective
        // changes. Its matrix order (POS) may also strictly prove OPS.
        // Never reuse a vector, unproven order or different cardinality.
        const bool reuse = endpoint == 2 && reverse.size() == changes.size() && reverse.proves_order(columns);
        auto& posting_changes = reuse ? reverse : changes;
        if (reuse) {
            if (diagnostic) {
                ++diagnostic->spill_sorts_skipped;
                ++diagnostic->spill_reverse_reused;
            }
        } else posting_changes.sort(columns, remaining, stop);
        checkpoint_phase(endpoint == 0 ? CheckpointDiagnosticPhase::OutgoingMerge :
                                         CheckpointDiagnosticPhase::IncomingMerge);
        const Pair sentinel{0, 0};
        auto read = [&](std::uint64_t i) { return i < disk.count(index) ? scan_record(index, i) : Record{}; };
        auto previous = sentinel;
        std::uint64_t records = 0, degrees = 0, i = 0;
        auto existing = read(i);
        for (std::size_t fresh = 0; i < disk.count(index) || fresh < posting_changes.size();) {
            if (i < disk.count(index) && (existing[0] == 0 || existing[0] > base_terms || existing[1] == 0 ||
                existing[1] > base_terms || existing[2] == 0 || existing[2] > base_terms)) invalid("checkpoint input posting");
            const Pair old{static_cast<Id>(existing[0]), static_cast<Id>(existing[1])};
            const Pair current = old == sentinel ? key(posting_changes.at(fresh)) :
                fresh == posting_changes.size() ? old : std::min(old, key(posting_changes.at(fresh)));
            if (current <= previous) invalid("checkpoint postings are out of order");
            previous = current;
            const auto before = current == old ? existing[2] : 0;
            std::int64_t delta = 0;
            while (fresh < posting_changes.size()) {
                check_read_stop(stop);
                const auto change = posting_changes.at(fresh);
                if (key(change) != current) break;
                delta += change.delta;
                ++fresh;
            }
            const auto degree = quantity(before, delta);
            if (degree != 0) {
                if (degree > term_count || degree > total - degrees) invalid("invalid checkpoint degree");
                const std::array<std::uint64_t, 3> fields{current.first, current.second, degree};
                out.record(fields.data(), fields.size());
                ++records;
                degrees += degree;
            }
            if (current == old) existing = read(++i);
        }
        if (degrees != total) invalid("checkpoint posting count mismatch");
        return records;
    };
    table(Disk::Outgoing, [&] { return postings(Disk::Outgoing, 0); });
    table(Disk::Incoming, [&] { return postings(Disk::Incoming, 2); });
    checkpoint_phase(CheckpointDiagnosticPhase::Footer);
    out.record(footer.data(), footer.size());
    out.bytes(disk_footer.data(), disk_footer.size(), false);
    check_read_stop(stop);
}

bool Snapshot::copy_verified_wal(const std::filesystem::path& source, const Journal& journal,
                                const DatasetBlanks& blanks, const std::filesystem::path& destination,
                                Identity destination_identity, int parent_fd, std::stop_token stop) {
    std::shared_ptr<Graph::Disk> checked;
    const auto* physical = blanks.escape.empty() ? nullptr : &blanks;
    const auto count = verify_static_index(source, stop, physical, &checked);
    if (!count) return false;
    // Like a static copy, use the verified FD, not a reopened snapshot
    // pathname. The caller holds its original managed reader pin across
    // the entire replay and private publication.
    constexpr auto prefix_bytes = magic.size() + 1;
    std::array<unsigned char, prefix_bytes + identity_bytes> header{};
    checked->read(0, header.data(), header.size());
    if (std::string_view(reinterpret_cast<const char*>(header.data()), magic.size()) != magic ||
        header[magic.size()] != snapshot_version || !journal.identity || journal.segments.empty() ||
        decode_identity(header.data() + prefix_bytes) != *journal.identity || checked->triples != *count)
        invalid("verified WAL copy base identity changed");
    Graph graph;
    graph.triple_count_ = *count;
    graph.disk_ = std::move(checked);
    graph.memory_budget_ = verified_replay_workspace;
    // A committed WAL tag need not be an effective set change, even in
    // a valid-CRC segment. Replay exact set effects and new physical
    // blank spellings, never expose dataset-visible labels to checkpoint.
    replay_disk_suffix(graph, journal, 0, stop, nullptr, ReplayInput::Stream, false, true, physical);
    check_read_stop(stop);

    TemporaryPath temporary(parent_of(destination), identity_generation(destination_identity));
    try {
        stage_snapshot(graph, temporary, destination_identity, true, nullptr, stop);
    } catch (const CheckpointBudgetExceeded&) {
        // A genuine bounded checkpoint capacity miss, unlike malformed
        // input, I/O or general allocation failure, retains compatibility.
        check_read_stop(stop);
        return false;
    } catch (const BudgetExceeded&) {
        check_read_stop(stop);
        return false;
    }
    check_read_stop(stop);
    publish_staged(temporary, destination, parent_fd, true, nullptr);
    return true;
}

Graph Snapshot::read(const std::filesystem::path& path, Access access, std::stop_token stop) {
    check_read_stop(stop);
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot");
    return read(fd, access, stop);
}

Graph Snapshot::read(Descriptor& fd, Access access, std::stop_token stop) {
    check_read_stop(stop);
    const bool index = access == Access::Query;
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
    if (version >= 4) {
        Descriptor copy(::dup(::fileno(file.get())), "duplicate snapshot");
        Graph::Disk disk(copy.get(), static_cast<std::uint64_t>(info.st_size));
        copy.release();
        in.limit(disk.base_end - magic.size() - 1);
    }
    if (version == 5) {
        std::array<unsigned char, identity_bytes> identity{};
        in.bytes(identity.data(), identity.size());
        decode_identity(identity.data());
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
            if (i % 256 == 0) check_read_stop(stop);
            auto prefix = in.text(in.varint());
            if (prefix.size() < 2 || prefix.front() != '<' || prefix.back() != '/') {
                invalid("invalid dictionary prefix");
            }
            prefixes.push_back(std::move(prefix));
        }
    }
    in.require(payload_min);

    Graph graph;
    graph.canonical_terms_ = version == 5;
    if (terms && stop.stop_possible()) observe_recovery_stage(RecoveryStage::EagerSnapshotDictionary);
    for (std::uint64_t i = 0; i < terms; ++i) {
        if (i % 256 == 0) check_read_stop(stop);
        std::string_view prefix;
        if (version >= 3) {
            const auto id = in.varint();
            if (id > prefixes.size()) invalid("dictionary prefix ID out of range");
            if (id != 0) prefix = prefixes[static_cast<std::size_t>(id - 1)];
        }
        auto term = in.text(version >= 3 ? in.varint() : in.number<std::uint64_t>(), prefix);
        if (graph.canonical_terms_ && canonical_term(term)) invalid("v5 dictionary term is not canonical");
        if (graph.intern(term) != i + 1) invalid("duplicate term in dictionary");
    }
    Id previous_predicate = 0;
    for (std::uint64_t i = 0; i < predicates; ++i) {
        check_read_stop(stop);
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
                check_read_stop(stop);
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
            if (row % 256 == 0) check_read_stop(stop);
            if (row == 0 || objects[row].first != objects[row - 1].first) {
                next_object_row.emplace(objects[row].first, row);
            }
        }
        for (std::size_t i = 0; i < subjects.size(); ++i) {
            if (i % 256 == 0) check_read_stop(stop);
            const auto& [subject, object] = subjects[i];
            const auto found = next_object_row.find(object);
            if (found == next_object_row.end()) invalid("SO and OS contain different triples");
            auto& row = found->second;
            if (row >= objects.size() || objects[row] != Pair{object, subject}) {
                invalid("SO and OS contain different triples");
            }
            ++row;
        }
        check_read_stop(stop);
        if (index) {
            Graph::index_direction(predicate, subjects, graph.outgoing_);
            check_read_stop(stop);
            Graph::index_direction(predicate, objects, graph.incoming_);
        }
        graph.register_bucket(predicate, Graph::Bucket{std::move(so), std::move(os), count});
    }
    check_read_stop(stop);
    in.finish(version >= 4);
    if (index) graph.seal_indexes();
    check_read_stop(stop);
    return graph;
}

Id Snapshot::add_disk_term(Graph& graph, const std::string& term) {
    const auto base = graph.disk_->count(Graph::Disk::Terms);
    if (base + graph.wal_terms_.size() >= std::numeric_limits<Id>::max())
        throw std::length_error("32-bit dictionary ID space exhausted");
    return static_cast<Id>(base + graph.wal_terms_.append(term));
}

void Snapshot::apply_overlay(Graph& graph, const Triple& triple, bool inserted, const auto& charge,
                             WalChanges::AscendingInsertHint* hint) {
    // Only a new inline entry needs to be charged ahead of allocation.
    // A spilled tree resolves and applies the tag in a single descent.
    const auto workspace = graph.disk_changes_.insert_workspace();
    if (workspace != 0 && !graph.disk_changes_.find(triple)) charge(workspace);
    const auto previous = hint ? graph.disk_changes_.set_ascending(triple, inserted, *hint) :
                                 graph.disk_changes_.set(triple, inserted);
    if (previous) {
        if (*previous == inserted) invalid("repeated effective WAL operation");
        if (*previous) --graph.disk_insertions_;
    }
    if (inserted) {
        if (graph.triple_count_ == std::numeric_limits<std::uint64_t>::max()) invalid("WAL triple count overflow");
        ++graph.disk_insertions_;
        ++graph.triple_count_;
    } else {
        if (graph.triple_count_ == 0) invalid("WAL triple count underflow");
        --graph.triple_count_;
    }
    // Fixed <= 4 KiB of the existing per-disk-view 64 KiB reserve.
    // A copied query view can never observe mutations to this summary.
    if (!graph.overlay_estimates_) graph.overlay_estimates_ = std::make_shared<OverlayEstimates>();
    else if (graph.overlay_estimates_.use_count() != 1)
        graph.overlay_estimates_ = std::make_shared<OverlayEstimates>(*graph.overlay_estimates_);
    graph.overlay_estimates_->change(triple[0], triple[1], triple[2], inserted);
}

Graph Snapshot::open_disk_writer(const std::filesystem::path& path, std::size_t budget, const Journal& journal,
                                 bool managed) {
    if (!journal.identity) throw std::runtime_error("disk writes require an indexed v5 snapshot; use triplebit pack");
    if (journal.identity->backup()) throw std::runtime_error("restore the backup before writing");
    // Managed writers may retain two colliding canonical terms in the same
    // replay-local set; their stream parser, reservation and durability
    // protocol are unchanged. Standalone writers retain direct placement.
    auto graph = open_disk(path, budget, journal, {}, ReplayInput::Stream, managed);
    reserve_disk_write(graph, journal);
    return graph;
}

void Snapshot::reserve_disk_write(Graph& graph, const Journal& journal) {
    const auto previous = journal.segments.empty() ? 0 : journal.segments.rbegin()->first;
    if (previous == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("WAL sequence exhausted");
    const auto segment = journal.directory / (journal.generation + "." + std::to_string(previous + 1) + ".txn");
    auto remaining = graph.memory_budget_ - minimum_disk_budget;
    charge_write(remaining, catalogue_bytes(segment));
    graph.memory_budget_ = minimum_disk_budget + remaining;
}

std::uint64_t Snapshot::apply_disk_encoded(Graph& graph, std::istream& input, Store::Edit edit,
                                           std::vector<JournalBatch>& batches, const Graph::BlankEncoder& encode,
                                           bool compacted_input) {
    const bool inserted = edit == Store::Edit::Insert;
    auto remaining = graph.memory_budget_ - minimum_disk_budget;
    // Allow for lexer strings, canonicalization and temporary copies of one triple.
    const auto parser_workspace = remaining / 4;
    remaining -= parser_workspace;
    const auto charge = [&](std::size_t bytes) { charge_write(remaining, bytes); };
    Graph::Cursor cursor;
    auto spool = batches.empty() ? nullptr : batches.front().spool;
    off_t start = 0;
    std::uint64_t changed = 0;
    // IDs in a writable disk view are append-only. Cache exact successful
    // lookups within this batch (after canonical/blank encoding), never
    // misses; a later row may allocate a previously missing term.
    // Leave the first few rows of a small transaction on the original path.
    constexpr unsigned cache_warmup = 8;
    unsigned observed = 0;
    static_assert(sizeof(ReplayTermCache) + sizeof(Graph::Disk::LexicalProbes) <= 8192);
    std::optional<ReplayTermCache> resolved;
    // Cache immutable lexical index midpoints for new/unique terms as well.
    // The fixed scratch reserve is shared in size with the existing replay
    // cache; every retained record is verified on first access in this batch.
    std::optional<Graph::Disk::LexicalProbes> probes;
    const auto lookup = [&](std::string_view term) {
        if (!probes || !graph.canonical_terms_ || graph.visible_blanks_) return graph.lookup(term);
        // Match Graph::lookup's canonicalization, and look in the append-only
        // local dictionary first. Cached base midpoints never cache a miss.
        const auto normalized = canonical_term(term);
        if (normalized) term = *normalized;
        if (const auto local = graph.wal_terms_.find(term))
            return static_cast<Id>(graph.disk_->count(Graph::Disk::Terms) + local);
        return graph.disk_->lexical_position(term, &*probes).second;
    };
    const auto remember = [&](std::string_view term, Id id) {
        if (!resolved || !id) return;
        if (auto* slot = resolved->slot(term, true)) {
            std::copy(term.begin(), term.end(), slot->key.begin());
            slot->length = term.size();
            slot->id = id;
        }
    };
    const auto resolve = [&](std::string_view term) {
        if (resolved) {
            if (auto* slot = resolved->slot(term, true)) {
                if (slot->matches(term)) {
                    observe_recovery_stage(RecoveryStage::DiskWriteTermCacheHit);
                    return slot->id;
                }
                observe_recovery_stage(RecoveryStage::DiskWriteTermCacheMiss);
                const auto id = lookup(term);
                if (id) {
                    std::copy(term.begin(), term.end(), slot->key.begin());
                    slot->length = term.size();
                    slot->id = id;
                }
                return id;
            }
        }
        return lookup(term);
    };
    parse_triples(input, [&](const LexicalTriple& lexical) {
        if (!resolved && observed++ == cache_warmup) {
            resolved.emplace();
            // Pending changes in this transaction do not invalidate base
            // dictionary probes. For a transaction that started with live
            // WAL, retain the ordinary lookup path: its different workload
            // did not show a reliable large-write performance gain.
            if (compacted_input) {
                probes.emplace();
                observe_recovery_stage(RecoveryStage::DiskWriteLexicalCacheEnabled);
            }
        }
        std::array<std::optional<std::string>, 3> canonical;
        std::array<const std::string*, 3> terms{};
        Triple triple{};
        for (std::size_t i = 0; i < triple.size(); ++i) {
            if (encode && lexical[i].starts_with("_:"))
                canonical[i] = encode(std::string_view(lexical[i]).substr(2));
            else
                canonical[i] = canonical_term(lexical[i]);
            terms[i] = canonical[i] ? &*canonical[i] : &lexical[i];
            triple[i] = resolve(*terms[i]);
            if (!triple[i] && !inserted) return;
        }
        bool present = false;
        if (std::find(triple.begin(), triple.end(), 0) == triple.end()) {
            const auto pending = graph.disk_changes_.find(triple);
            if (pending) present = *pending;
            else {
                cursor.reset(graph, triple);
                Triple found{};
                present = cursor.next(found);
            }
        }
        if (present == inserted) return;

        if (!changed) {
            charge(2 * sizeof(JournalBatch));
            if (!spool) {
                charge(8192);
                spool = std::make_shared<ScratchFile>();
            }
            start = spool->position();
        }
        for (std::size_t i = 0; i < triple.size(); ++i) {
            const auto& term = *terms[i];
            if (triple[i] == 0) {
                // A repeated term in this triple may just have been allocated.
                const auto local = graph.wal_terms_.find(term);
                if (local) triple[i] = static_cast<Id>(graph.disk_->count(Graph::Disk::Terms) + local);
                else {
                    charge(graph.wal_terms_.append_workspace());
                    triple[i] = add_disk_term(graph, term);
                }
                remember(term, triple[i]);
            }
            if (i != 0) spool->write(" ", 1);
            spool->write(term.data(), term.size());
        }
        spool->write(" .\n", 3);
        apply_overlay(graph, triple, inserted, charge);
        ++changed;
    }, parser_workspace / 64);
    if (changed != 0) {
        const auto bytes = static_cast<std::uint64_t>(spool->position() - start);
        batches.push_back({edit, {}, std::move(spool), start, bytes});
    }
    graph.memory_budget_ = minimum_disk_budget + remaining + parser_workspace;
    return changed;
}

std::shared_ptr<Graph::Disk> Snapshot::open_disk_layout(const std::filesystem::path& path) {
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "open snapshot");
    return open_disk_layout(fd);
}

std::shared_ptr<Graph::Disk> Snapshot::open_disk_layout(Descriptor& fd) {
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat snapshot");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular file");
    auto disk = std::make_shared<Graph::Disk>(fd.get(), static_cast<std::uint64_t>(info.st_size));
    fd.release();
    return disk;
}

Graph Snapshot::open_disk(const std::filesystem::path& path, std::size_t budget, const Journal& journal,
                          std::stop_token stop, ReplayInput replay_input, bool paired_writer_cache) {
    check_read_stop(stop);
    return open_disk(open_disk_layout(path), budget, journal, stop, nullptr, replay_input, paired_writer_cache);
}

Graph Snapshot::open_disk(std::shared_ptr<Graph::Disk> disk, std::size_t budget, const Journal& journal,
                          std::stop_token stop, PinnedWal* pins, ReplayInput replay_input, bool paired_writer_cache) {
    check_read_stop(stop);
    if (!journal.identity) {
        // A v4 dictionary may encode aliases as different IDs. Check it
        // without materializing the graph so compatible v4 files remain usable.
        std::pmr::string term;
        const auto max_term = budget / 16;
        for (std::uint64_t id = 1; id <= disk->count(Graph::Disk::Terms); ++id) {
            check_read_stop(stop);
            disk->read_term(static_cast<Id>(id), term, max_term);
            if (canonical_term(term)) invalid("v4 term aliases require triplebit pack before disk queries");
        }
    }
    Graph graph;
    graph.triple_count_ = disk->triples;
    graph.disk_ = std::move(disk);
    graph.memory_budget_ = budget;
    replay_disk_suffix(graph, journal, 0, stop, pins, replay_input, paired_writer_cache);
    return graph;
}

void Snapshot::require_verified_live_base(const std::filesystem::path& path,
    const std::shared_ptr<Graph::Disk>& disk, Identity identity, std::uint64_t checked_base_count,
    const std::array<std::uint64_t, 7>& stamp, std::stop_token stop) {
    check_read_stop(stop);
    if (!disk) invalid("missing verified live WAL base");
    struct stat info {};
    if (::fstat(disk->fd_, &info) != 0) io_error("stat verified live WAL base");
    if (regular_component_fingerprint(info) != stamp || wal_fingerprint(path) != stamp)
        invalid("verified live WAL base component changed");
    constexpr auto prefix_bytes = magic.size() + 1;
    std::array<unsigned char, prefix_bytes + identity_bytes> header{};
    disk->read(0, header.data(), header.size());
    if (std::string_view(reinterpret_cast<const char*>(header.data()), magic.size()) != magic ||
        header[magic.size()] != snapshot_version ||
        decode_identity(header.data() + prefix_bytes) != identity || disk->triples != checked_base_count)
        invalid("verified live WAL base identity or count changed");
    check_read_stop(stop);
}

std::uint64_t Snapshot::verify_live_wal_count(const std::filesystem::path& path,
    const std::shared_ptr<Graph::Disk>& disk, std::size_t budget, const Journal& journal,
    std::uint64_t checked_base_count, const std::array<std::uint64_t, 7>& stamp,
    std::stop_token stop, const DatasetBlanks* blanks) {
    check_read_stop(stop);
    if (!journal.identity) invalid("missing verified live WAL base identity");
    require_verified_live_base(path, disk, *journal.identity, checked_base_count, stamp, stop);
    Graph graph;
    graph.triple_count_ = checked_base_count;
    // Replay from the exact descriptor whose full static proof passed.
    // The managed reader pin excludes normal component retirement.
    graph.disk_ = disk;
    graph.memory_budget_ = budget;
    // This proof applies the same set union/difference semantics as the
    // eager verifier, including duplicate insertions and absent deletions.
    // Ordinary disk readers and writers keep their original fast path.
    replay_disk_suffix(graph, journal, 0, stop, nullptr, ReplayInput::Stream, false, true, blanks);
    require_verified_live_base(path, disk, *journal.identity, checked_base_count, stamp, stop);
    return graph.size();
}

void Snapshot::replay_disk_suffix(Graph& graph, const Journal& journal, std::size_t skip,
                                  std::stop_token stop, PinnedWal* pins, ReplayInput replay_input,
                                  bool paired_writer_cache, bool verify_set_effects,
                                  const DatasetBlanks* verify_blanks) {
    // A reused graph has already charged its verified prefix.
    if (skip > journal.segments.size()) invalid("invalid disk replay range");
    auto remaining = graph.memory_budget_ - minimum_disk_budget;
    const auto charge = [&](std::size_t bytes) {
        if (bytes > remaining) overlay_budget();
        remaining -= bytes;
    };
    // Include the temporary segment catalogue while replay is in progress.
    auto first = journal.segments.begin();
    std::advance(first, skip);
    for (; first != journal.segments.end(); ++first) {
        check_read_stop(stop);
        charge(catalogue_bytes(first->second));
    }
    // A replay repeatedly resolves predicates and endpoint terms. IDs never
    // change during one replay; only newly allocated IDs are appended. Keep
    // a small, exact, replay-local cache of successful lookups. Cache misses
    // and long terms use the original checked lookup path.
    // This fixed scratch fits inside the existing 64 KiB replay reserve; it
    // must not consume any of the caller's dynamic overlay/lexer allowance.
    static_assert(sizeof(ReplayTermCache) + sizeof(Graph::Disk::LexicalProbes) <= 8192);
    std::optional<ReplayTermCache> resolved;
    std::optional<Graph::Disk::LexicalProbes> probes;
    if (journal.segments.size() >= 2) {
        resolved.emplace();
        probes.emplace();
    }
    std::optional<Graph::Cursor> verifier;
    if (verify_set_effects) verifier.emplace();
    // Only a full bounded checkpoint starts a private ascending prefix.
    // Other replay entry points, validation and existing overlays are unchanged.
    auto* diagnostic = active_checkpoint_diagnostic;
    static_assert(sizeof(WalChanges::AscendingInsertHint) <= 64);
    WalChanges::AscendingInsertHint ascending;
    ascending.active = replay_input == ReplayInput::BufferedLargeCanonical &&
                       skip == 0 && graph.disk_changes_.size() == 0 && !verify_set_effects;
    replay_journal(journal, [&](std::istream& triples, Store::Edit edit, bool canonical_batch, std::uint64_t batch_bytes) {
        // Even a single published segment can contain a large ingest batch.
        // Enable the same replay-local scratch for such managed canonical
        // batches, without extra metadata reads or charging a larger budget.
        constexpr std::uint64_t cache_warmup_bytes = 8 * 1024;
        // Full bounded checkpoints can encounter large canonical LOAD batches.
        // Use the already checked buffered input only for those batches; keep
        // small and legacy input on the existing stream parser. All batch
        // length, checksum, generation, sequence and workspace checks are shared.
        constexpr std::uint64_t checkpoint_large_batch_bytes = 16 * 1024 * 1024;
        const bool buffered_batch = canonical_batch &&
            (replay_input == ReplayInput::BufferedCanonical ||
             (replay_input == ReplayInput::BufferedLargeCanonical && batch_bytes >= checkpoint_large_batch_bytes));
        constexpr std::uint64_t checkpoint_ascending_batch_bytes = 8 * 1024 * 1024;
        if (!canonical_batch || batch_bytes < checkpoint_ascending_batch_bytes ||
            edit != Store::Edit::Insert) {
            ascending.active = false;
            ascending.leaf = 0;
        }
        if (!resolved && buffered_batch && batch_bytes >= cache_warmup_bytes) {
            resolved.emplace();
            probes.emplace();
        }
        const auto apply = [&](const LexicalTriple& lexical) {
            // Each token was bounded before allocation. Keep its workspace
            // reserved while inserting persistent dictionary and overlay records.
            const auto lexical_workspace = 4 * (lexical[0].size() + lexical[1].size() + lexical[2].size());
            charge(lexical_workspace);
            Triple triple{};
            for (std::size_t i = 0; i < triple.size(); ++i) {
                const auto canonical = canonical_term(lexical[i]);
                if (canonical && !canonical_batch) invalid("legacy WAL term aliases require triplebit pack before disk queries");
                const auto& term = canonical ? *canonical : lexical[i];
                auto* slot = !resolved ? nullptr : (paired_writer_cache && canonical_batch ?
                    resolved->managed_writer_slot(term) : resolved->slot(term, buffered_batch));
                if (slot && slot->matches(term)) {
                    triple[i] = slot->id;
                    continue;
                }
                auto lookup = [&] {
                    if (!probes) return graph.lookup(term);
                    // WAL is replayed in physical ID space using canonical
                    // lexical spellings, before exposing dataset blank labels.
                    if (const auto local = graph.wal_terms_.find(term))
                        return static_cast<Id>(graph.disk_->count(Graph::Disk::Terms) + local);
                    return graph.disk_->lexical_position(term, &*probes).second;
                };
                auto id = lookup();
                if (id == 0) {
                    if (edit == Store::Edit::Delete) {
                        if (!verifier) invalid("unknown WAL deletion term");
                        // Eager read_triples ignores deletions containing an
                        // unbound term. It does not intern the missing ID.
                        remaining += lexical_workspace;
                        return;
                    }
                    // The immutable base dictionary has already been
                    // checked. Verify new physical WAL terms at admission
                    // without rereading the base or altering replay IDs.
                    if (verify_blanks) verify_physical_blank(*verify_blanks, term);
                    charge(graph.wal_terms_.append_workspace());
                    id = add_disk_term(graph, term);
                }
                if (slot) {
                    std::copy(term.begin(), term.end(), slot->key.begin());
                    slot->length = term.size();
                    slot->id = id;
                }
                triple[i] = id;
            }
            const bool inserted = edit == Store::Edit::Insert;
            if (verifier) {
                // A WAL record is not itself proof of an effective change.
                // The first tag must be compared with the validated base;
                // subsequent operations compare with the exact pending state.
                bool present;
                if (const auto pending = graph.disk_changes_.find(triple)) present = *pending;
                else {
                    verifier->reset(graph, triple);
                    Triple found{};
                    present = verifier->next(found);
                }
                if (present == inserted) {
                    remaining += lexical_workspace;
                    return;
                }
            }
            apply_overlay(graph, triple, inserted, charge, ascending.active ? &ascending : nullptr);
            if (diagnostic) ++diagnostic->replay_operations;
            remaining += lexical_workspace;
        };
        const auto budget = [&] {
            check_read_stop(stop);
            return remaining / 4;
        };
        try {
            if (buffered_batch)
                parse_buffered_wal_triples(*triples.rdbuf(), apply, budget);
            else
                parse_triples(triples, apply, std::numeric_limits<std::size_t>::max(), budget);
        } catch (const InputTermBudgetExceeded&) {
            // This is a read of previously committed WAL, not a new write.
            // Never conflate exhausted replay workspace with invalid data.
            overlay_budget();
        }
    }, stop, pins, skip);
    check_read_stop(stop);
    graph.memory_budget_ = minimum_disk_budget + remaining;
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
    if (!std::string_view(header.data(), header.size()).starts_with(magic) ||
        (header.back() != 4 && header.back() != 5)) {
        invalid("expected indexed disk snapshot");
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
    const auto count_offset = header.size() + (header.back() == 5 ? identity_bytes : 0);
    if (base_end < count_offset + 16 || expected != base_end || expected > footer_offset) {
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
    read(count_offset, counts.data(), counts.size());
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

std::uint64_t Graph::Disk::degree(bool incoming, Id id, Id predicate, DegreeCache::Prefix* prefix) const {
    const auto table = incoming ? Incoming : Outgoing;
    // All indexed writers emit one record per (endpoint, predicate) in
    // lexicographic order. A known predicate needs one exact probe, not the
    // endpoint's full posting interval followed by a second search.
    std::uint64_t first = 0, last = count(table);
    // Only the owning immutable Graph's join-local cache can supply a
    // prefix, and it is specific to this posting direction. The usual
    // record() CRC check happens on every previously unseen tree node;
    // comparisons against checked records take exactly the same branches.
    // Continue the ordinary binary search after the first five levels.
    if (prefix) {
        std::size_t node = 0;
        while (first < last && node < prefix->nodes) {
            const auto middle = first + (last - first) / 2;
            auto& entry = prefix->records[node];
            const auto bit = std::uint32_t{1} << node;
            if ((prefix->valid & bit) == 0) {
                const auto checked = record(table, middle);
                std::copy_n(checked.begin(), entry.size(), entry.begin());
                prefix->valid |= bit;
                observe_recovery_stage(RecoveryStage::DiskDegreeUpperRead);
            } else {
                observe_recovery_stage(RecoveryStage::DiskDegreeUpperReuse);
            }
            if (entry[0] == id && entry[1] == predicate) return entry[2];
            const bool right = entry[0] < id || (entry[0] == id && entry[1] < predicate);
            if (right) first = middle + 1;
            else last = middle;
            node = 2 * node + 1 + right;
        }
    }
    while (first < last) {
        const auto middle = first + (last - first) / 2;
        const auto entry = record(table, middle);
        if (entry[0] == id && entry[1] == predicate) return entry[2];
        if (entry[0] < id || (entry[0] == id && entry[1] < predicate)) first = middle + 1;
        else last = middle;
    }
    return 0;
}

Graph::Disk::Record Graph::Disk::bucket(Id predicate) const {
    const auto index = lower(Buckets, 0, count(Buckets), 0, predicate);
    if (index == count(Buckets)) return {};
    const auto entry = record(Buckets, index);
    return entry[0] == predicate ? entry : Record{};
}

Graph::Disk::Record Graph::Disk::term_location(Id id, TermPages* pages) const {
    if (id == 0 || id > count(Terms)) invalid("disk term ID out of range");
    Record entry{};
    if (pages) {
        static_assert(TermPages::stride == record_size(Terms));
        const auto index = std::uint64_t{id} - 1;
        const auto first = index / TermPages::rows * TermPages::rows;
        auto& page = pages->pages[(first / TermPages::rows) % pages->pages.size()];
        if (page.owner != this || page.first != first) {
            page.owner = nullptr;
            const auto length = std::min<std::uint64_t>(TermPages::rows, count(Terms) - first);
            read(sections[Terms].offset + first * TermPages::stride, page.bytes.data(),
                 static_cast<std::size_t>(length) * TermPages::stride);
            page.first = first;
            page.count = static_cast<std::size_t>(length);
            page.owner = this;
        }
        if (index - page.first >= page.count) invalid("disk term page index out of range");
        // Read-ahead never trusts unconsulted records: decode_record validates
        // the individual consulted record's CRC before using its offsets.
        decode_record(page.bytes.data() + (index - page.first) * TermPages::stride,
                      widths[Terms], entry.data());
    } else entry = record(Terms, id - 1);
    const auto contained = [this](std::uint64_t offset, std::uint64_t size) {
        return offset >= magic.size() + 1 && offset < base_end - 4 && size <= base_end - 4 - offset;
    };
    if ((entry[1] != 0 && (!contained(entry[0], entry[1]) || entry[0] + entry[1] > entry[2])) ||
        entry[3] == 0 || !contained(entry[2], entry[3])) invalid("invalid disk term location");
    return entry;
}

Id Graph::Disk::lookup(std::string_view term) const {
    return lexical_position(term).second;
}

std::pair<std::uint64_t, Id> Graph::Disk::lexical_position(std::string_view term) const {
    return lexical_position(term, nullptr);
}

std::pair<std::uint64_t, Id> Graph::Disk::lexical_position(std::string_view term, LexicalProbes* cache) const {
    const auto term_id = [&](std::uint64_t index) {
        const auto id = record(Lexical, index)[0];
        if (id == 0 || id > count(Terms)) invalid("invalid lexical index ID");
        return static_cast<Id>(id);
    };
    const auto compare = [&](std::uint64_t index) -> std::pair<int, Id> {
        auto* remembered = cache ? &cache->entries[index % cache->entries.size()] : nullptr;
        if (remembered && remembered->index == index) {
            observe_recovery_stage(RecoveryStage::DiskLexicalProbeReuse);
            return {std::string_view(remembered->text.data(), remembered->length).compare(term), remembered->id};
        }
        const auto id = term_id(index);
        const auto entry = term_location(id);
        const auto fits = remembered && entry[1] + entry[3] <= remembered->text.size();
        if (fits) remembered->index = std::numeric_limits<std::uint64_t>::max();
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
                if (fits) std::memcpy(remembered->text.data() + compared, bytes.data(), count);
                if (order == 0) order = std::string_view(bytes.data(), count).compare(term.substr(compared, count));
                compared += count;
                i += count;
            }
        }
        if (checksum.value() != entry[4]) invalid("disk term checksum mismatch");
        if (fits) {
            remembered->index = index;
            remembered->id = id;
            remembered->length = static_cast<std::size_t>(compared);
        }
        return {order == 0 && compared < term.size() ? -1 : order, id};
    };
    std::uint64_t first = 0, last = count(Lexical);
    while (first < last) {
        const auto middle = first + (last - first) / 2;
        if (compare(middle).first < 0) first = middle + 1;
        else last = middle;
    }
    if (first == count(Lexical)) return {first, 0};
    const auto [order, id] = compare(first);
    return {first, order == 0 ? id : 0};
}

void Graph::Disk::read_verification_payload(VerificationTermPayloadPages::Page& page, std::uint64_t offset,
                                             char* out, std::size_t length) const {
    // term_location has already validated the whole requested range against
    // the sequential payload. Read-ahead may touch other bytes, but never
    // uses them as a substitute for validating the next individual term.
    while (length != 0) {
        const auto first = offset / page.bytes.size() * page.bytes.size();
        if (page.first != first) {
            page.first = std::numeric_limits<std::uint64_t>::max();
            page.count = static_cast<std::size_t>(std::min<std::uint64_t>(page.bytes.size(), base_end - 4 - first));
            read(first, page.bytes.data(), page.count);
            page.first = first;
        }
        const auto begin = static_cast<std::size_t>(offset - first);
        if (begin >= page.count) invalid("disk term payload page index out of range");
        const auto take = std::min(length, page.count - begin);
        std::memcpy(out, page.bytes.data() + begin, take);
        out += take;
        offset += take;
        length -= take;
    }
}

void Graph::Disk::read_term(Id id, std::pmr::string& term, std::size_t max_bytes, TermPages* pages) const {
    read_term(id, term, max_bytes, pages, nullptr);
}

void Graph::Disk::read_term(Id id, std::pmr::string& term, std::size_t max_bytes, TermPages* pages,
                            VerificationTermPayloadPages* payloads) const {
    const auto entry = term_location(id, pages);
    const auto length = entry[1] + entry[3];
    if (length > max_bytes) invalid("v4 dictionary check exceeds its memory reserve; use triplebit pack to upgrade");
    if (length > term.max_size()) invalid("disk term is too large");
    term.resize(static_cast<std::size_t>(length));
    if (payloads) {
        if (entry[1] != 0) read_verification_payload(payloads->prefix, entry[0], term.data(), static_cast<std::size_t>(entry[1]));
        read_verification_payload(payloads->suffix, entry[2], term.data() + entry[1], static_cast<std::size_t>(entry[3]));
    } else {
        if (entry[1] != 0) read(entry[0], term.data(), static_cast<std::size_t>(entry[1]));
        read(entry[2], term.data() + entry[1], static_cast<std::size_t>(entry[3]));
    }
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

namespace {

constexpr std::string_view legacy_dataset_magic = "TBDSET01";
constexpr std::string_view dataset_v2_magic = "TBDSET02";
constexpr std::string_view dataset_magic = "TBDSET03";
constexpr std::string_view legacy_backup_magic = "TBDBAK01";
constexpr std::string_view dataset_backup_magic = "TBDBAK02";
constexpr std::string_view receipt_dataset_magic = "TBDSET04";
constexpr std::string_view paged_receipt_dataset_magic = "TBDSET05";
constexpr std::string_view quota_receipt_dataset_magic = "TBDSET06";
constexpr std::string_view receipt_backup_magic = "TBDBAK03";
constexpr std::string_view large_receipt_backup_magic = "TBDBAK04";
constexpr std::string_view fenced_receipt_dataset_magic = "TBDSET07";
constexpr std::string_view fenced_receipt_backup_magic = "TBDBAK05";
constexpr std::string_view cold_receipt_dataset_magic = "TBDSET08";
constexpr std::string_view cold_receipt_backup_magic = "TBDBAK06";
constexpr std::size_t legacy_receipt_limit = 1024;
constexpr std::size_t max_persisted_receipts = 4096;
constexpr std::size_t default_receipt_limit = legacy_receipt_limit;
constexpr std::size_t expanded_receipt_limit = 4096;

std::size_t checked_receipt_limit(std::size_t limit) {
    if (limit != default_receipt_limit && limit != expanded_receipt_limit)
        throw std::invalid_argument("write receipt limit must be 1024 or 4096");
    return limit;
}
static_assert(expanded_receipt_limit <= max_persisted_receipts);

bool fixed_lower_hex(std::string_view value, std::size_t size) {
    return value.size() == size && value.find_first_not_of("0123456789abcdef") == value.npos;
}

std::string graph_name(std::string_view name) {
    if (name.empty()) return {};
    if (name.size() < 3 || !name.starts_with('<') || !name.ends_with('>') ||
        name.find_first_of(" <>\t\r\n", 1) != name.size() - 1) {
        throw std::invalid_argument("expected a named graph IRI in angle brackets");
    }
    if (auto canonical = canonical_term(name)) return std::move(*canonical);
    return std::string(name);
}

std::string graph_id(const Identity& identity) {
    return std::to_string(identity.high) + "-" + std::to_string(identity.low);
}

struct DatasetGraph {
    std::string base;
    Identity identity;
    std::vector<std::string> segments;
    DatasetBlanks blanks{"d" + graph_id(identity) + "_", {}};
};

bool same_dataset_graph(const DatasetGraph& a, const DatasetGraph& b) {
    return a.identity == b.identity && a.base == b.base && a.segments == b.segments &&
           a.blanks.origin == b.blanks.origin && a.blanks.escape == b.blanks.escape;
}

struct ReceiptRef {
    std::string first, last, checksum;
    std::size_t count;
};

struct DatasetHead {
    std::string id;
    std::map<std::string, DatasetGraph> graphs;
    bool vacuumable = true;
    using Receipts = std::map<std::string, DatasetStore::RecordedWrite, std::less<>>;
    Receipts receipts{};
    std::vector<ReceiptRef> receipt_pages{};
    std::size_t paged_count = 0;
    std::size_t receipt_limit = default_receipt_limit;
    bool require_fenced_receipts = false;
    std::vector<std::string> cold_segments{};

    std::size_t receipt_count() const { return receipt_pages.empty() ? receipts.size() : paged_count; }

    std::string component_stem(const Identity& graph, std::size_t ordinal) const {
        const auto commit = id + "-" + std::to_string(ordinal);
        return vacuumable ? graph_id(graph) + "-" + commit : commit;
    }
};

// A graph first written before HEAD publication, or removed by a later
// generation, may have no live catalog entry when vacuum next runs.
using GraphOwners = std::set<std::pair<std::uint64_t, std::uint64_t>>;
constexpr std::string_view owner_magic = "TBOWNER1";

GraphOwners read_graph_owners(const std::filesystem::path& root, const Identity& anchor) {
    const int raw = ::open((root / "GRAPH-OWNERS").c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (raw < 0 && errno == ENOENT) return {};
    Descriptor fd(raw, "open dataset graph ownership file");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat dataset graph ownership file");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("invalid dataset graph ownership file");
    auto file = stream(fd, "rb");
    Reader input(file.get(), static_cast<std::uint64_t>(info.st_size));
    if (input.text(owner_magic.size()) != owner_magic || input.number<std::uint64_t>() != anchor.high ||
        input.number<std::uint64_t>() != anchor.low) invalid("mismatched dataset graph ownership file");
    GraphOwners owners;
    const auto count = input.varint();
    if (!count) invalid("empty dataset graph ownership file");
    for (std::uint64_t i = 0; i < count; ++i) {
        const auto high = input.number<std::uint64_t>();
        const auto low = input.number<std::uint64_t>();
        if ((!high && !low) || !owners.emplace(high, low).second) invalid("invalid recorded graph identity");
    }
    input.finish(false);
    return owners;
}

void remember_graph_owners(const std::filesystem::path& root, int directory, const Identity& anchor,
                           const GraphOwners& additional) {
    if (additional.empty()) return;
    auto owners = read_graph_owners(root, anchor);
    const auto before = owners.size();
    owners.insert(additional.begin(), additional.end());
    if (owners.size() == before) return;
    TemporaryPath temp(root, identity_generation(anchor));
    Descriptor fd(temp.create(), "create dataset graph ownership file");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    out.bytes(owner_magic.data(), owner_magic.size());
    out.number(anchor.high);
    out.number(anchor.low);
    out.varint(owners.size());
    for (const auto& [high, low] : owners) {
        out.number(high);
        out.number(low);
    }
    out.finish();
    sync_and_close(file);
    temp.replace(root / "GRAPH-OWNERS");
    if (::fsync(directory) != 0) io_error("sync dataset graph ownership file");
}

std::string dataset_id() {
    const auto identity = new_identity();
    return std::to_string(identity.high) + "-" + std::to_string(identity.low);
}

// Catalog/backup IDs are opaque externally, but the on-disk format always
// serializes a nonzero 128-bit identity as two canonical uint64 decimals.
// Reject malformed identities before comparing version fences or reporting
// successful verification, even when the catalog CRC itself is valid.
std::string read_dataset_id(Reader& input) {
    const auto size = input.varint();
    if (size < 3 || size > 41) invalid("invalid dataset catalog identity");
    auto id = input.text(size);
    if (!valid_catalog_identity(id)) invalid("invalid dataset catalog identity");
    return id;
}

std::string checked_filename(Reader& input, std::string_view prefix, std::string_view suffix) {
    auto name = input.text(input.varint());
    if (!name.starts_with(prefix) || !name.ends_with(suffix) ||
        name.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-.") != std::string::npos) {
        invalid("invalid dataset filename");
    }
    return name;
}

DatasetHead read_dataset_head(const std::filesystem::path& path, std::string_view magic = dataset_magic,
                              std::stop_token stop = {}) {
    check_read_stop(stop);
    Descriptor fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK), "open dataset head");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) io_error("stat dataset head");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) invalid("expected a regular dataset head");
    auto file = stream(fd, "rb");
    Reader input(file.get(), static_cast<std::uint64_t>(info.st_size));
    const auto format = input.text(magic.size());
    const bool large_backup = magic == dataset_backup_magic && format == large_receipt_backup_magic;
    const bool cold_backup = magic == dataset_backup_magic && format == cold_receipt_backup_magic;
    const bool cold_live = magic == dataset_magic && format == cold_receipt_dataset_magic;
    const bool fenced_backup = cold_backup || (magic == dataset_backup_magic && format == fenced_receipt_backup_magic);
    const bool fenced_live = cold_live || (magic == dataset_magic && format == fenced_receipt_dataset_magic);
    const bool has_receipts = large_backup || fenced_backup ||
        format == (magic == dataset_magic ? receipt_dataset_magic : receipt_backup_magic);
    const bool has_explicit_quota = fenced_live || (magic == dataset_magic && format == quota_receipt_dataset_magic);
    const bool paged = has_explicit_quota || (magic == dataset_magic && format == paged_receipt_dataset_magic);
    const bool current = format == magic || has_receipts || paged;
    const bool v2 = magic == dataset_magic && format == dataset_v2_magic;
    const bool v1 = magic == dataset_magic ? format == legacy_dataset_magic : format == legacy_backup_magic;
    if (!current && !v2 && !v1) invalid("invalid dataset head");
    const unsigned vacuumable = current ? input.number<std::uint8_t>() : static_cast<unsigned>(v2);
    if (vacuumable > 1) invalid("invalid dataset head flags");
    DatasetHead head{read_dataset_id(input), {}, vacuumable != 0};
    head.require_fenced_receipts = fenced_backup || fenced_live;
    const auto graphs = input.varint();
    for (std::uint64_t i = 0; i < graphs; ++i) {
        check_read_stop(stop);
        const auto size = input.varint();
        auto name = size == 0 ? std::string{} : input.text(size);
        if (graph_name(name) != name) invalid("noncanonical dataset graph name");
        DatasetGraph graph{checked_filename(input, "graph-", ".tb"),
                           {input.number<std::uint64_t>(), input.number<std::uint64_t>(),
                            input.number<std::uint64_t>()}, {}};
        if (current) {
            graph.blanks.origin = input.text(input.varint());
            if (const auto size = input.varint()) graph.blanks.escape = input.text(size);
            const auto valid = [](const std::string& scope, std::string_view prefix) {
                if (!scope.starts_with(prefix) || !scope.ends_with('_')) return false;
                auto body = std::string_view(scope).substr(prefix.size());
                body.remove_suffix(1);
                const auto dash = body.find('-');
                return dash != body.npos && dash && dash + 1 < body.size() &&
                    body.substr(0, dash).find_first_not_of("0123456789") == body.npos &&
                    body.substr(dash + 1).find_first_not_of("0123456789") == body.npos;
            };
            if (!valid(graph.blanks.origin, "d") || (!graph.blanks.escape.empty() && !valid(graph.blanks.escape, "tb")))
                invalid("invalid dataset blank namespace");
        }
        const auto segments = input.varint();
        for (std::uint64_t j = 0; j < segments; ++j) {
            check_read_stop(stop);
            graph.segments.push_back(checked_filename(input, "delta-", ".txn"));
        }
        if (!head.graphs.emplace(std::move(name), std::move(graph)).second) invalid("duplicate dataset graph");
    }
    if (!head.graphs.contains("")) invalid("missing default graph in dataset head");
    if (has_receipts) {
        const auto count = input.varint();
        if ((!fenced_backup && count == 0) ||
            count > ((large_backup || fenced_backup) ? max_persisted_receipts : legacy_receipt_limit) ||
            (large_backup && count <= legacy_receipt_limit)) invalid("invalid dataset receipt count");
        const auto version = [&] {
            const auto size = input.varint();
            if (size < 3 || size > receipt_page::version_limit) invalid("invalid dataset receipt version");
            auto value = input.text(size);
            if (!valid_catalog_identity(value)) invalid("invalid dataset receipt version");
            return value;
        };
        for (std::uint64_t i = 0; i < count; ++i) {
            check_read_stop(stop);
            auto id = input.text(32);
            auto digest = input.text(64);
            if (!fixed_lower_hex(id, 32) || !fixed_lower_hex(digest, 64)) invalid("invalid dataset receipt key");
            auto previous = version();
            auto committed = version();
            // Every recorded commit, including a no-op, publishes a fresh
            // catalog ID. Inline portable/legacy receipts must observe the
            // same invariant enforced by immutable receipt leaves.
            if (previous == committed) invalid("dataset receipt versions must differ");
            const auto deleted = input.varint();
            const auto inserted = input.varint();
            if (!head.receipts.emplace(std::move(id), DatasetStore::RecordedWrite{
                    std::move(digest), std::move(previous), std::move(committed), {deleted, inserted}}).second)
                invalid("duplicate dataset receipt");
        }
    }
    if (paged) {
        if (!head.vacuumable) invalid("paged receipts require a reader lock");
        if (has_explicit_quota) {
            const auto quota = input.varint();
            if (quota != expanded_receipt_limit && (!fenced_live || quota != default_receipt_limit))
                invalid("unsupported dataset receipt quota");
            head.receipt_limit = static_cast<std::size_t>(quota);
        }
        const auto total = input.varint();
        const auto pages = input.varint();
        if ((!has_explicit_quota && total == 0) || total > max_persisted_receipts ||
            (pages == 0) != (total == 0) || pages > total)
            invalid("invalid paged receipt counts");
        for (std::uint64_t i = 0; i < pages; ++i) {
            check_read_stop(stop);
            ReceiptRef ref{input.text(32), input.text(32), input.text(index_file::checksum_size), 0};
            const auto count = input.varint();
            if (!fixed_lower_hex(ref.first, 32) || !fixed_lower_hex(ref.last, 32) ||
                !fixed_lower_hex(ref.checksum, index_file::checksum_size) || ref.first > ref.last ||
                count == 0 || count > receipt_page::capacity || count > total - head.paged_count ||
                (count == 1) != (ref.first == ref.last) ||
                (!head.receipt_pages.empty() && head.receipt_pages.back().last >= ref.first))
                invalid("invalid paged receipt range");
            ref.count = static_cast<std::size_t>(count);
            head.paged_count += ref.count;
            head.receipt_pages.push_back(std::move(ref));
        }
        if (head.paged_count != total) invalid("inconsistent paged receipt total");
    }
    if (cold_live || cold_backup) {
        if (head.vacuumable != cold_live) invalid("invalid cold receipt catalog flags");
        const auto count = input.varint();
        if (!count || count > receipt_archive::max_segments) invalid("invalid cold receipt segment count");
        std::set<std::string> unique;
        for (std::uint64_t i = 0; i < count; ++i) {
            check_read_stop(stop);
            auto digest = input.text(index_file::checksum_size);
            if (!fixed_lower_hex(digest, index_file::checksum_size) || !unique.insert(digest).second)
                invalid("invalid cold receipt segment reference");
            head.cold_segments.push_back(std::move(digest));
        }
    }
    input.finish(false);
    return head;
}

std::string receipt_filename(const DatasetHead& head, std::string_view checksum) {
    return "receipt-" + graph_id(head.graphs.at("").identity) + "-" + std::string(checksum) + ".tbp";
}

std::vector<receipt_page::Entry> load_receipt_page(const std::filesystem::path& root, const DatasetHead& head,
                                                   const ReceiptRef& ref) {
    auto rows = receipt_page::load(root / receipt_filename(head, ref.checksum), ref.checksum);
    if (rows.size() != ref.count || rows.front().id != ref.first || rows.back().id != ref.last)
        invalid("receipt page does not match catalog range");
    return rows;
}

void verify_receipt_page(const std::filesystem::path& root, const DatasetHead& head,
                         const ReceiptRef& ref) {
    receipt_page::verify(root / receipt_filename(head, ref.checksum), ref.checksum,
                         ref.count, ref.first, ref.last);
}

auto lower_receipt_page(const DatasetHead& head, std::string_view id) {
    return std::lower_bound(head.receipt_pages.begin(), head.receipt_pages.end(), id,
        [](const ReceiptRef& ref, std::string_view key) { return ref.last < key; });
}

std::optional<DatasetStore::RecordedWrite> lookup_receipt(const std::filesystem::path& root,
                                                          const DatasetHead& head, std::string_view id) {
    observe_recovery_stage(RecoveryStage::DatasetReceiptLookup);
    std::optional<DatasetStore::RecordedWrite> active;
    if (head.receipt_pages.empty()) {
        const auto found = head.receipts.find(id);
        if (found != head.receipts.end()) active = found->second;
    } else {
        const auto page = lower_receipt_page(head, id);
        if (page != head.receipt_pages.end() && page->first <= id)
            active = receipt_page::lookup(root / receipt_filename(head, page->checksum), page->checksum,
                                          id, page->count, page->first, page->last);
    }
    if (!head.cold_segments.empty()) {
        auto archived = receipt_archive::lookup_segments(root, head.cold_segments, id);
        if (active && archived) invalid("duplicate active and cold receipt");
        if (!active) active = std::move(archived);
    }
    observe_recovery_stage(RecoveryStage::DatasetReceiptLookupComplete);
    return active;
}

// Full integrity checks are required for backup, restore, explicit verification
// and vacuum. Point lookups validate every manifest and any relevant leaf.
std::size_t verify_all_receipts(const std::filesystem::path& root, const DatasetHead& head,
                                std::stop_token stop = {}) {
    receipt_archive::VerifiedIds ids(head.receipt_count() + head.cold_segments.size() * receipt_archive::max_entries);
    for (const auto& [id, value] : head.receipts) ids.add(id);
    for (const auto& ref : head.receipt_pages) {
        check_read_stop(stop);
        for (const auto& row : load_receipt_page(root, head, ref)) ids.add(row.id);
    }
    std::size_t archived_count = 0;
    for (const auto& digest : head.cold_segments) {
        check_read_stop(stop);
        const auto manifest = receipt_archive::read_manifest(root, digest);
        archived_count += manifest.count;
        for (const auto& ref : manifest.pages) {
            check_read_stop(stop);
            for (const auto& row : receipt_archive::read_leaf(root, ref)) ids.add(row.id);
        }
    }
    check_read_stop(stop);
    if (!ids.unique(stop)) invalid("duplicate active or cold receipt");
    if (ids.size() != head.receipt_count() + archived_count)
        invalid("inconsistent verified receipt count");
    return archived_count;
}

void copy_cold_receipts(const std::filesystem::path& source, const std::filesystem::path& target,
                        const DatasetHead& head, std::stop_token stop) {
    for (const auto& digest : head.cold_segments) {
        check_read_stop(stop);
        const auto manifest = receipt_archive::read_manifest(source, digest);
        std::vector<receipt_page::Entry> rows;
        rows.reserve(manifest.count);
        for (const auto& ref : manifest.pages) {
            check_read_stop(stop);
            auto entries = receipt_archive::read_leaf(source, ref);
            for (auto& entry : entries) rows.push_back(std::move(entry));
        }
        if (receipt_archive::stage(target, manifest.source_version, rows, stop) != digest)
            invalid("cold receipt copy identity mismatch");
    }
}

ReceiptRef stage_receipt_page(const std::filesystem::path& root, const DatasetHead& head,
                              const std::vector<receipt_page::Entry>& rows) {
    const auto blob = receipt_page::seal(rows);
    const auto path = root / receipt_filename(head, blob.checksum);
    if (std::filesystem::symlink_status(path).type() == std::filesystem::file_type::not_found) {
        TemporaryPath temp(root, identity_generation(head.graphs.at("").identity));
        Descriptor fd(temp.create(), "stage managed receipt page");
        auto file = stream(fd, "wb");
        Writer out(file.get());
        out.bytes(blob.bytes.data(), blob.bytes.size(), false);
        sync_and_close(file);
        temp.publish_new(path);
        // The commit's directory fsync binds the link before catalog publication.
    }
    ReceiptRef ref{rows.front().id, rows.back().id, blob.checksum, rows.size()};
    // A prior interrupted attempt can leave the content-addressed file behind.
    // Never adopt a corrupt or substituted file.
    verify_receipt_page(root, head, ref);
    return ref;
}

void page_inline_receipts(const std::filesystem::path& root, DatasetHead& head) {
    if (!head.vacuumable || !head.receipt_pages.empty() || head.paged_count != 0)
        throw std::logic_error("invalid inline receipt migration");
    std::vector<receipt_page::Entry> rows;
    for (const auto& [key, value] : head.receipts) {
        rows.push_back({key, value});
        if (rows.size() == receipt_page::capacity) {
            head.receipt_pages.push_back(stage_receipt_page(root, head, rows));
            rows.clear();
        }
    }
    if (!rows.empty()) head.receipt_pages.push_back(stage_receipt_page(root, head, rows));
    head.paged_count = head.receipts.size();
    head.receipts.clear();
}

void add_recorded_write(const std::filesystem::path& root, DatasetHead& head, std::string_view id,
                        const DatasetStore::RecordedWrite& write) {
    if (!head.vacuumable) {
        head.receipts.emplace(std::string(id), write);
        return;
    }
    if (head.receipt_pages.empty()) {
        head.receipts.emplace(std::string(id), write);
        page_inline_receipts(root, head);
        return;
    }

    auto target = lower_receipt_page(head, id);
    if (target == head.receipt_pages.end()) {
        // A new greatest ID cannot belong to an existing full trailing
        // page. Keep that immutable page instead of rewriting it into
        // two half-full pages. Still verify its bytes/range before staging
        // the new page; a missing or corrupt tail must fail closed just
        // as it would on the ordinary split path.
        if (head.receipt_pages.back().count == receipt_page::capacity) {
            verify_receipt_page(root, head, head.receipt_pages.back());
            auto appended = stage_receipt_page(root, head, {{std::string(id), write}});
            head.receipt_pages.push_back(std::move(appended));
            ++head.paged_count;
            return;
        }
        --target;
    }
    const auto offset = target - head.receipt_pages.begin();
    auto rows = load_receipt_page(root, head, *target);
    rows.insert(std::lower_bound(rows.begin(), rows.end(), id,
        [](const receipt_page::Entry& row, std::string_view key) { return row.id < key; }),
        {std::string(id), write});
    if (rows.size() <= receipt_page::capacity) {
        head.receipt_pages[offset] = stage_receipt_page(root, head, rows);
    } else {
        const auto split = rows.begin() + rows.size() / 2;
        auto left = stage_receipt_page(root, head, {rows.begin(), split});
        auto right = stage_receipt_page(root, head, {split, rows.end()});
        head.receipt_pages[offset] = std::move(left);
        head.receipt_pages.insert(head.receipt_pages.begin() + offset + 1, std::move(right));
    }
    ++head.paged_count;
}

DatasetHead read_pinned_dataset(const std::filesystem::path& directory, const DatasetReaderLock& lock,
                                std::stop_token stop = {}) {
    auto head = read_dataset_head(directory / "HEAD", dataset_magic, stop);
    if (head.vacuumable && !lock.present()) invalid("missing dataset reader lock");
    return head;
}

void stage_dataset_head(TemporaryPath& temporary, const DatasetHead& head, std::string_view magic) {
    Descriptor fd(temporary.create(), "create dataset head");
    auto file = stream(fd, "wb");
    Writer out(file.get());
    const auto text = [&](std::string_view value) {
        out.varint(value.size());
        out.bytes(value.data(), value.size());
    };
    const bool fenced_live = head.require_fenced_receipts && magic == dataset_magic;
    const bool fenced_backup = head.require_fenced_receipts && magic == dataset_backup_magic;
    const bool cold = !head.cold_segments.empty();
    if (cold && (!head.require_fenced_receipts || head.cold_segments.size() > receipt_archive::max_segments))
        throw std::logic_error("invalid cold receipt catalog target");
    const bool has_explicit_quota = fenced_live || head.receipt_limit != default_receipt_limit;
    if (fenced_backup) {
        if (head.vacuumable || !head.receipt_pages.empty() || head.receipts.size() > max_persisted_receipts)
            throw std::logic_error("invalid fenced backup target");
        magic = cold ? cold_receipt_backup_magic : fenced_receipt_backup_magic;
    } else if (fenced_live || has_explicit_quota || !head.receipt_pages.empty()) {
        if (magic != dataset_magic || !head.vacuumable || !head.receipts.empty())
            throw std::logic_error("invalid paged catalog target");
        magic = fenced_live ? (cold ? cold_receipt_dataset_magic : fenced_receipt_dataset_magic) :
            (has_explicit_quota ? quota_receipt_dataset_magic : paged_receipt_dataset_magic);
    } else if (!head.receipts.empty()) {
        const auto count = head.receipts.size();
        if (count > max_persisted_receipts || (magic == dataset_magic && count > legacy_receipt_limit))
            throw std::logic_error("invalid inline receipt publication count");
        magic = magic == dataset_magic ? receipt_dataset_magic :
                (count > legacy_receipt_limit ? large_receipt_backup_magic : receipt_backup_magic);
    }
    out.bytes(magic.data(), magic.size());
    out.number(static_cast<std::uint8_t>(head.vacuumable));
    text(head.id);
    out.varint(head.graphs.size());
    for (const auto& [name, graph] : head.graphs) {
        text(name);
        text(graph.base);
        out.number(graph.identity.high);
        out.number(graph.identity.low);
        out.number(graph.identity.version);
        text(graph.blanks.origin);
        text(graph.blanks.escape);
        out.varint(graph.segments.size());
        for (const auto& segment : graph.segments) text(segment);
    }
    if (fenced_backup || !head.receipts.empty()) {
        out.varint(head.receipts.size());
        for (const auto& [id, entry] : head.receipts) {
            out.bytes(id.data(), id.size());
            out.bytes(entry.digest.data(), entry.digest.size());
            text(entry.previous_version);
            text(entry.committed_version);
            out.varint(entry.changes.deleted);
            out.varint(entry.changes.inserted);
        }
    }
    if (has_explicit_quota || !head.receipt_pages.empty()) {
        if (has_explicit_quota) out.varint(head.receipt_limit);
        out.varint(head.paged_count);
        out.varint(head.receipt_pages.size());
        for (const auto& ref : head.receipt_pages) {
            out.bytes(ref.first.data(), ref.first.size());
            out.bytes(ref.last.data(), ref.last.size());
            out.bytes(ref.checksum.data(), ref.checksum.size());
            out.varint(ref.count);
        }
    }
    if (cold) {
        out.varint(head.cold_segments.size());
        std::set<std::string> unique;
        for (const auto& digest : head.cold_segments) {
            if (!fixed_lower_hex(digest, index_file::checksum_size) || !unique.insert(digest).second)
                throw std::logic_error("invalid cold receipt reference");
            out.bytes(digest.data(), digest.size());
        }
    }
    out.finish();
    sync_and_close(file);
}

void publish_staged_dataset_head(TemporaryPath& temporary, const std::filesystem::path& path,
                                 int directory, bool create_only = false) {
    observe_recovery_stage(RecoveryStage::DatasetBeforePublish);
    if (create_only) temporary.publish_new(path);
    else temporary.replace(path);
    if (::fsync(directory) != 0) io_error("sync published dataset head");
    observe_recovery_stage(RecoveryStage::DatasetPublished);
}

void publish_dataset_head(const std::filesystem::path& path, const DatasetHead& head, int directory,
                          bool create_only = false, std::string_view magic = dataset_magic) {
    TemporaryPath temporary(parent_of(path), head.vacuumable ? identity_generation(head.graphs.at("").identity)
                                                            : std::string{});
    stage_dataset_head(temporary, head, magic);
    publish_staged_dataset_head(temporary, path, directory, create_only);
}

std::filesystem::path dataset_base(const std::filesystem::path& root, const DatasetGraph& entry) {
    const auto base = root / entry.base;
    if (!std::filesystem::is_regular_file(std::filesystem::symlink_status(base)) ||
        snapshot_identity(base) != entry.identity) invalid("missing or replaced dataset graph snapshot");
    return base;
}

void check_dataset_graph_metadata(const std::filesystem::path& root, const DatasetGraph& entry, std::stop_token stop) {
    check_read_stop(stop);
    if (entry.identity.backup()) invalid("unexpected backup snapshot in managed dataset");
    Snapshot::open_disk_layout(dataset_base(root, entry));
    check_read_stop(stop);
    const Journal journal{root, identity_generation(entry.identity), entry.identity, {}};
    std::uint64_t sequence = 0;
    for (const auto& segment : entry.segments) {
        check_read_stop(stop);
        auto [file, size] = open_wal_segment(root / segment);
        Reader input(file.get(), size);
        read_wal_header(input, size, journal, ++sequence);
        observe_recovery_stage(RecoveryStage::DatasetHealthWalHeader);
        check_read_stop(stop);
    }
}

Journal dataset_journal(const std::filesystem::path& root, const DatasetGraph& entry, std::size_t graph_workspace,
                        std::stop_token stop = {}) {
    const auto& id = entry.identity;
    Journal journal{root, identity_generation(id), id, {}};
    auto remaining = graph_workspace ? graph_workspace - minimum_disk_budget : std::numeric_limits<std::size_t>::max();
    for (std::size_t i = 0; i < entry.segments.size(); ++i) {
        check_read_stop(stop);
        auto path = root / entry.segments[i];
        const auto bytes = catalogue_bytes(path);
        if (bytes > remaining) overlay_budget();
        remaining -= bytes;
        journal.segments.emplace(i + 1, std::move(path));
    }
    return journal;
}

// A base filename scopes the cache to that immutable base. Each published
// WAL append has a unique final component name and retains its predecessors.
void scope_dataset_statistics(Journal& journal, const DatasetGraph& entry) {
    journal.generation = "managed:" + journal.generation;
    if (!entry.segments.empty()) journal.generation += ":" + entry.segments.back();
}

Graph open_versioned_disk_view(const std::filesystem::path& root, const DatasetGraph& entry,
                               std::size_t workspace, std::stop_token stop) {
    check_read_stop(stop);
    const auto path = dataset_base(root, entry);
    auto journal = dataset_journal(root, entry, workspace, stop);
    // The pinned managed reader consumes exact-length batches checked by
    // replay_journal. Standalone opens and the writer keep the stream parser.
    auto graph = Snapshot::open_disk(path, workspace, journal, stop, Snapshot::ReplayInput::BufferedCanonical);
    scope_dataset_statistics(journal, entry);
    Snapshot::load_statistics(graph, path, journal);
    Snapshot::expose_dataset_blanks(graph, entry.blanks);
    return graph;
}

Graph open_dataset_graph(const std::filesystem::path& root, const DatasetGraph& entry, Snapshot::Access access,
                         std::size_t graph_workspace = 0, std::stop_token stop = {},
                         Snapshot::ReplayInput replay_input = Snapshot::ReplayInput::Stream) {
    check_read_stop(stop);
    const auto base = dataset_base(root, entry);
    auto journal = dataset_journal(root, entry, graph_workspace, stop);
    if (graph_workspace) return Snapshot::open_disk(base, graph_workspace, journal, stop, replay_input);
    auto graph = Snapshot::recover(base, journal, access, stop);
    if (access == Snapshot::Access::Query) {
        scope_dataset_statistics(journal, entry);
        Snapshot::load_statistics(graph, base, journal);
    }
    return graph;
}

std::size_t save_dataset_graph_statistics(const std::filesystem::path& root, const DatasetGraph& entry,
                                          bool vacuumable, int parent_fd, std::stop_token stop = {}) {
    check_read_stop(stop);
    const auto base = dataset_base(root, entry);
    auto journal = dataset_journal(root, entry, 0, stop);
    const auto graph = Snapshot::recover(base, journal, Snapshot::Access::Query, stop);
    scope_dataset_statistics(journal, entry);
    return Snapshot::save_statistics(
        base, graph, journal, parent_fd,
        vacuumable ? identity_generation(entry.identity) : std::string{}, stop);
}

Graph verified_dataset_graph(const std::filesystem::path& root, const DatasetGraph& entry, std::stop_token stop = {}) {
    check_read_stop(stop);
    const auto base = dataset_base(root, entry);
    auto graph = Snapshot::read(base, Snapshot::Access::Query, stop);
    Snapshot::verify_index(base, graph, stop);
    if (!entry.segments.empty()) {
        graph = Snapshot::replay(std::move(graph), dataset_journal(root, entry, 0, stop), Snapshot::Access::Edit,
                                 nullptr, stop);
    }
    Snapshot::verify_dataset_blanks(graph, entry.blanks, stop);
    check_read_stop(stop);
    return graph;
}

// Verification callers needing only a count do not materialize the immutable
// v5 base. Active WAL is replayed with exact set semantics and bounded overlay
// workspace after the complete base proof. Compatibility stays eager for
// unsupported snapshots, large terms or genuinely exhausted overlay budget.
std::uint64_t verified_dataset_graph_count(const std::filesystem::path& root, const DatasetGraph& entry,
                                          std::stop_token stop = {}) {
    const auto base = dataset_base(root, entry);
    const auto* blanks = entry.blanks.escape.empty() ? nullptr : &entry.blanks;
    if (entry.segments.empty()) {
        // Keep static-only and compatibility verification unchanged.
        if (const auto result = Snapshot::verify_static_index(base, stop, blanks)) return *result;
        return verified_dataset_graph(root, entry, stop).size();
    }
    // A successful static proof must be bound to the component used for
    // active WAL replay. The pathname stamp is captured before the proof;
    // retain the exact checked descriptor and fail closed on replacement,
    // rather than reopening and validating only the row count.
    const auto stamp = wal_fingerprint(base);
    if (!stamp) invalid("verified live WAL base component changed");
    Snapshot::VerifiedDisk checked;
    if (const auto result = Snapshot::verify_static_index(base, stop, blanks, &checked)) {
        Snapshot::require_verified_live_base(base, checked, entry.identity, *result, *stamp, stop);
        try {
            auto journal = dataset_journal(root, entry, verified_replay_workspace, stop);
            return Snapshot::verify_live_wal_count(base, checked, verified_replay_workspace, journal,
                                                  *result, *stamp, stop, blanks);
        } catch (const OverlayBudgetExceeded&) {
            // Capacity is not corruption. Fall back only on this explicit
            // resource condition, retaining the process address-space cap.
            // A changed component is not a valid budget fallback: keep
            // the proven descriptor/stamp until the exact eager proof ends.
            check_read_stop(stop);
            Snapshot::require_verified_live_base(base, checked, entry.identity, *result, *stamp, stop);
            const auto count = verified_dataset_graph(root, entry, stop).size();
            Snapshot::require_verified_live_base(base, checked, entry.identity, *result, *stamp, stop);
            return count;
        }
    }
    return verified_dataset_graph(root, entry, stop).size();
}

}  // namespace

DatasetHead read_dataset_backup(const std::filesystem::path& root,
                                std::optional<std::string_view> expected_archive_id = {},
                                std::stop_token stop = {}) {
    auto head = read_dataset_head(root / "BACKUP", dataset_backup_magic, stop);
    if (expected_archive_id && *expected_archive_id != head.id)
        throw StaleDatasetVersion("backup archive ID does not match");
    for (const auto& [name, entry] : head.graphs) {
        check_read_stop(stop);
        if (!entry.identity.backup() || !entry.segments.empty()) {
            invalid("expected a backup graph snapshot without WAL");
        }
    }
    return head;
}

DatasetCopyResult write_dataset_copy(
    const std::filesystem::path& source, const std::filesystem::path& staging, DatasetCopy operation,
    std::optional<std::string_view> expected_input_id, std::size_t minimum_receipt_headroom,
    std::optional<std::size_t> restore_limit, const DatasetStore::DatasetCopyObserver& progress, std::stop_token stop) {
    using Phase = DatasetStore::DatasetCopyProgress::Phase;
    const bool restore = operation == DatasetCopy::Restore;
    const auto selected_limit = checked_receipt_limit(restore_limit.value_or(default_receipt_limit));
    std::optional<DatasetReaderLock> reader;
    check_read_stop(stop);
    if (!restore) reader.emplace(source, DatasetReaderLock::Mode::Reader, stop);
    auto input = restore ? read_dataset_backup(source, expected_input_id, stop)
                         : read_pinned_dataset(source, *reader, stop);
    // Compare inside the live reader pin, before opening any graph. Restore
    // checks the same immutable archive catalog it will use to read graphs.
    if (!restore && expected_input_id && *expected_input_id != input.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for backup");
    if (restore && minimum_receipt_headroom != 0) {
        const auto used = input.receipt_count();
        const auto remaining = used < selected_limit ? selected_limit - used : 0;
        if (remaining < minimum_receipt_headroom) {
            throw std::runtime_error("insufficient write receipt headroom after restore: " +
                std::to_string(remaining) + " available, " + std::to_string(minimum_receipt_headroom) + " required");
        }
    }
    verify_all_receipts(source, input, stop);
    const auto total = input.graphs.size();
    if (progress) progress({Phase::Started, 0, total});
    check_read_stop(stop);
    const Descriptor dir(::open(staging.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC), "open dataset staging directory");
    for (const auto& ref : input.receipt_pages) {
        check_read_stop(stop);
        for (auto& row : load_receipt_page(source, input, ref))
            input.receipts.emplace(std::move(row.id), std::move(row.receipt));
    }
    DatasetHead output{dataset_id(), {}, restore, std::move(input.receipts)};
    output.require_fenced_receipts = input.require_fenced_receipts;
    output.cold_segments = input.cold_segments;
    copy_cold_receipts(source, staging, input, stop);
    if (restore) {
        DatasetReaderLock::create(staging);
        const DatasetWriteAdmission admission(staging);
    }
    for (const auto& [name, entry] : input.graphs) {
        if (!restore && entry.identity.backup()) invalid("unexpected backup snapshot in managed dataset");
        auto identity = new_identity();
        if (!restore) identity.version |= backup_flag;
        const auto filename = "graph-" + output.component_stem(identity, output.graphs.size()) + ".tb";
        // Verified WAL-free v5 copies stream exact physical bytes; active
        // WAL uses the same bounded proof plus exact set replay and private
        // checkpoint merge. Unsupported formats and explicit workspace
        // misses retain eager compatibility, not failed integrity checks.
        const auto base = dataset_base(source, entry);
        bool copied = false;
        if (entry.segments.empty()) {
            copied = Snapshot::copy_verified_static(base, entry.identity, entry.blanks,
                                                    staging / filename, identity, dir.get(), stop);
        } else {
            try {
                auto journal = dataset_journal(source, entry, verified_replay_workspace, stop);
                copied = Snapshot::copy_verified_wal(base, journal, entry.blanks,
                                                    staging / filename, identity, dir.get(), stop);
            } catch (const OverlayBudgetExceeded&) {
                check_read_stop(stop);
            }
        }
        if (!copied) {
            auto graph = verified_dataset_graph(source, entry, stop);
            Snapshot::publish(graph, staging / filename, dir.get(), identity, true);
        }
        output.graphs.emplace(name, DatasetGraph{filename, identity, {}, entry.blanks});
        if (progress) progress({Phase::GraphCopied, output.graphs.size(), total});
        check_read_stop(stop);
    }
    if (restore) {
        output.receipt_limit = selected_limit;
        if (!output.receipts.empty() &&
            (output.require_fenced_receipts || output.receipts.size() > legacy_receipt_limit ||
             selected_limit != default_receipt_limit)) {
            page_inline_receipts(staging, output);
            if (::fsync(dir.get()) != 0) io_error("sync restored receipt pages");
        }
        publish_dataset_head(staging / "HEAD", output, dir.get(), true);
    } else {
        publish_dataset_head(staging / "BACKUP", output, dir.get(), true, dataset_backup_magic);
    }
    return {std::move(input.id), std::move(output.id), output.graphs.size(),
            output.receipt_count(), output.receipt_limit};
}

}  // namespace triplebit::detail

namespace triplebit {

struct DatasetStore::Transaction::State {
    struct GraphChange {
        detail::Graph graph;
        std::vector<detail::JournalBatch> batches;
        std::unique_ptr<detail::TemporaryPath> staged_segment;
    };

    std::filesystem::path root;
    detail::DatasetReaderLock reader;
    std::optional<detail::DatasetWriteAdmission> coordination;
    detail::DatasetWriteAdmission admission;
    detail::DatasetHead head;
    std::map<std::string, GraphChange> changes;
    Store::UpdateResult result;
    detail::GraphOwners retired;
    bool graph_edits = false;
    std::size_t graph_workspace = 0;
    bool require_expected_version = false;
    bool recorded_fence_checked = false;
    // Absence in this pinned catalog, established by the complete recorded
    // request path before applying updates; never certifies a later HEAD.
    std::string recorded_absence_checked;

    void create_graph(const std::string& name) {
        head.graphs.emplace(name, detail::DatasetGraph{"", detail::new_identity(), {}});
        changes.try_emplace(name);
    }
};

void DatasetStore::create(const std::filesystem::path& directory, const Dataset& initial) {
    namespace fs = std::filesystem;
    auto target = fs::absolute(directory);
    if (target.filename().empty() && target.has_relative_path()) target = target.parent_path();
    if (fs::exists(fs::symlink_status(target)))
        throw std::system_error(EEXIST, std::generic_category(), "create dataset directory");
    const auto parent_path = fs::canonical(detail::parent_of(target));
    target = parent_path / target.filename();
    const detail::Descriptor parent(::open(parent_path.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC),
                                    "open dataset parent");

    // The final path is absent until all initial graphs, permanent locks
    // and HEAD are durable in an owner-only sibling stage. As for backup
    // and restore, a crash may leave a private stage but cannot obstruct
    // another attempt at the same destination.
    const fs::path root = detail::create_private_dataset_stage(parent_path, ".triplebit-create-XXXXXX");
    bool published = false;
    try {
        const auto path = root / "HEAD";
        const detail::SnapshotWriterLock lock(path);
        detail::DatasetReaderLock::create(root);
        const detail::DatasetWriteAdmission admission(root);
        detail::DatasetHead head{detail::dataset_id(), {}};
        const auto add = [&](const std::string& name, const Store& store) {
            const auto identity = detail::new_identity();
            const auto filename = "graph-" + head.component_stem(identity, head.graphs.size()) + ".tb";
            detail::DatasetGraph entry{filename, identity, {}};
            auto physical = detail::Snapshot::dataset_physical_copy(*store.graph_, entry.blanks);
            detail::Snapshot::publish(physical ? *physical : *store.graph_, root / filename, lock.parent_fd(), identity, true);
            head.graphs.emplace(name, std::move(entry));
        };
        add({}, initial.default_);
        for (const auto& [name, store] : initial.named_) add(name, store);
        detail::publish_dataset_head(path, head, lock.parent_fd(), true);
        // Same no-replacement publish boundary used for backup/restore.
        // An independent creator may win the name while we stage.
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetCopyBeforePublish);
        detail::publish_new_dataset_directory(root, target);
        published = true;
        if (::fsync(parent.get()) != 0) detail::io_error("sync published dataset parent");
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetCopyPublished);
    } catch (...) {
        if (!published) {
            std::error_code ignored;
            fs::remove_all(root, ignored);
        }
        // A sync failure after rename has an uncertain durability outcome.
        // Never delete an already visible final dataset in that case.
        throw;
    }
}

Dataset DatasetStore::open(const std::filesystem::path& directory) {
    return begin(directory).view();
}

Dataset DatasetStore::open_at(const std::filesystem::path& directory, std::string_view expected_version) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    return open_eager(directory, expected_version, {});
}

Dataset DatasetStore::open_eager(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version,
    std::stop_token stop) {
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty dataset version");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && head.id != *expected_version) throw StaleDatasetVersion();
    const auto open_graph = [&](const detail::DatasetGraph& entry) {
        detail::check_read_stop(stop);
        auto view = std::make_shared<detail::Graph>(
            detail::open_dataset_graph(root, entry, detail::Snapshot::Access::Query, 0, stop));
        detail::Snapshot::expose_dataset_blanks(*view, entry.blanks);
        detail::check_read_stop(stop);
        return Store(std::move(view));
    };
    Dataset result(open_graph(head.graphs.at("")));
    for (const auto& [name, entry] : head.graphs)
        if (!name.empty()) result.add_graph(name, open_graph(entry));
    return result;
}

Store DatasetStore::open_graph(const std::filesystem::path& directory, std::string_view graph,
                               std::size_t graph_workspace) {
    return open_graph(directory, graph, graph_workspace, std::nullopt);
}

Store DatasetStore::open_graph(const std::filesystem::path& directory, std::string_view graph,
                               std::size_t graph_workspace, std::optional<std::string_view> expected_version,
                               std::stop_token stop) {
    if (graph_workspace && stop.stop_possible())
        return open_versioned_disk_graph(directory, graph, graph_workspace, expected_version, stop).first;
    detail::check_read_stop(stop);
    const auto name = detail::graph_name(graph);
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for export");
    const auto entry = head.graphs.find(name);
    if (entry == head.graphs.end()) throw std::invalid_argument("unknown dataset graph: " + name);
    // Keep the reader pin until this graph owns its base and replayed WAL.
    auto view = std::make_shared<detail::Graph>(
        detail::open_dataset_graph(root, entry->second, detail::Snapshot::Access::Query, graph_workspace, stop));
    detail::Snapshot::expose_dataset_blanks(*view, entry->second.blanks);
    detail::check_read_stop(stop);
    return Store(std::move(view));
}

Dataset DatasetStore::open_disk(const std::filesystem::path& directory, std::size_t graph_workspace) {
    return open_disk(directory, graph_workspace, {});
}

Dataset DatasetStore::open_disk(const std::filesystem::path& directory, std::size_t graph_workspace,
                                std::stop_token stop) {
    return open_versioned_disk(directory, graph_workspace, {}, stop).first;
}

std::pair<Dataset, std::string> DatasetStore::open_versioned_disk(
    const std::filesystem::path& directory, std::size_t graph_workspace,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    if (graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion();
    const auto open_graph = [&](const detail::DatasetGraph& entry) {
        return Store(std::make_shared<detail::Graph>(detail::open_versioned_disk_view(root, entry, graph_workspace, stop)));
    };
    Dataset result(open_graph(head.graphs.at("")));
    for (const auto& [name, entry] : head.graphs) {
        if (!name.empty()) result.add_graph(name, open_graph(entry));
    }
    // The view owns open base index descriptors and all replayed WAL state.
    // Vacuum may safely reclaim an old generation after this short pin.
    detail::check_read_stop(stop);
    return {std::move(result), std::move(head.id)};
}

void DatasetStore::visit_versioned_disk_graphs(
    const std::filesystem::path& directory, std::size_t graph_workspace,
    std::string_view expected_version, const std::function<void(std::string_view, const Store&)>& visit, std::stop_token stop) {
    if (graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version != head.id) throw StaleDatasetVersion();
    for (const auto& [name, entry] : head.graphs) {
        detail::check_read_stop(stop);
        const Store graph(std::make_shared<detail::Graph>(
            detail::open_versioned_disk_view(root, entry, graph_workspace, stop)));
        visit(name, graph);
    }
    detail::check_read_stop(stop);
}

std::pair<Store, std::string> DatasetStore::open_versioned_disk_graph(
    const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    if (graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id) throw StaleDatasetVersion();
    const auto entry = head.graphs.find(detail::graph_name(graph));
    if (entry == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    // Release the reader pin only after the selected base and replay state are owned.
    auto view = std::make_shared<detail::Graph>(
        detail::open_versioned_disk_view(root, entry->second, graph_workspace, stop));
    detail::check_read_stop(stop);
    return {Store(std::move(view)), std::move(head.id)};
}

std::pair<Dataset, std::string> DatasetStore::open_versioned_disk_named_scope(
    const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    return open_versioned_disk_query_scope(directory, {graph}, false, graph_workspace, expected_version, stop);
}

std::pair<Dataset, std::string> DatasetStore::open_versioned_disk_query_scope(
    const std::filesystem::path& directory, const std::vector<std::string_view>& named,
    bool include_default, std::size_t graph_workspace,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    if (graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    if (named.empty() || named.size() > 16)
        throw std::invalid_argument("expected 1..16 constant named graph IRIs");
    std::set<std::string> names;
    for (const auto graph : named) {
        const auto name = detail::graph_name(graph);
        if (name.empty() || detail::iri_scheme(std::string_view(name).substr(1, name.size() - 2)).empty())
            throw std::invalid_argument("expected an absolute named graph IRI");
        names.insert(name);
    }
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id) throw StaleDatasetVersion();
    const auto open = [&](const detail::DatasetGraph& entry) {
        detail::check_read_stop(stop);
        auto view = std::make_shared<detail::Graph>(
            detail::open_versioned_disk_view(root, entry, graph_workspace, stop));
        return Store(std::move(view));
    };
    Dataset result(include_default ? open(head.graphs.at("")) : Store{});
    // Do not shortcut a missing graph: other required views still need to
    // fail closed if damaged. Missing names have ordinary GRAPH semantics.
    for (const auto& name : names) {
        const auto entry = head.graphs.find(name);
        if (entry != head.graphs.end()) result.add_graph(entry->first, open(entry->second));
    }
    detail::check_read_stop(stop);
    return {std::move(result), std::move(head.id)};
}

namespace {
using ComponentStamp = std::array<std::uint64_t, 7>;

// Take a stamp from the actual pinned descriptor, not a path that could
// have been replaced between open and validation.
ComponentStamp descriptor_stamp(int fd) {
    struct stat info {};
    if (::fstat(fd, &info) != 0) detail::io_error("stat cached read component");
    if (!S_ISREG(info.st_mode) || info.st_size < 0) detail::invalid("expected regular cached read component");
#ifdef __APPLE__
    const auto modified = info.st_mtimespec, changed = info.st_ctimespec;
#else
    const auto modified = info.st_mtim, changed = info.st_ctim;
#endif
    return {static_cast<std::uint64_t>(info.st_dev), static_cast<std::uint64_t>(info.st_ino),
        static_cast<std::uint64_t>(info.st_size), static_cast<std::uint64_t>(modified.tv_sec),
        static_cast<std::uint64_t>(modified.tv_nsec), static_cast<std::uint64_t>(changed.tv_sec),
        static_cast<std::uint64_t>(changed.tv_nsec)};
}

void require_component_stamp(const std::filesystem::path& path, const ComponentStamp& stamp) {
    if (detail::wal_fingerprint(path) != stamp) detail::invalid("cached read component changed");
}

// A bounded streaming hash chain across the raw bytes of the actual
// graph or WAL component. Fixed chunk boundaries and the exact length in its stamp bind
// the full payload, without materializing a whole segment. pread does
// not consume the descriptor used for the checked replay on a miss.
std::string component_content_digest(int fd, std::uint64_t length, std::stop_token stop) {
    // Only an in-process cache fingerprint, never a persisted format.
    // Stream standard SHA-256 over every byte instead of allocating a new
    // digest context and a hexadecimal digest for each 8 KiB block.
    std::array<unsigned char, 32> digest{};
#ifdef __APPLE__
    CC_SHA256_CTX context{};
    if (CC_SHA256_Init(&context) != 1) throw std::runtime_error("could not initialize component hash");
#else
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> context(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!context || EVP_DigestInit_ex(context.get(), EVP_sha256(), nullptr) != 1)
        throw std::runtime_error("could not initialize component hash");
#endif
    std::array<char, 8192> buffer{};
    std::uint64_t offset = 0;
    while (offset < length) {
        detail::check_read_stop(stop);
        const auto bytes = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), length - offset));
        std::size_t done = 0;
        while (done < bytes) {
            const auto n = ::pread(fd, buffer.data() + done, bytes - done, static_cast<off_t>(offset + done));
            if (n < 0 && errno == EINTR) { detail::check_read_stop(stop); continue; }
            if (n < 0) detail::io_error("read cached component bytes");
            if (n == 0) detail::invalid("truncated cached component");
            done += static_cast<std::size_t>(n);
        }
#ifdef __APPLE__
        if (CC_SHA256_Update(&context, buffer.data(), static_cast<CC_LONG>(bytes)) != 1)
            throw std::runtime_error("could not hash cached component");
#else
        if (EVP_DigestUpdate(context.get(), buffer.data(), bytes) != 1)
            throw std::runtime_error("could not hash cached component");
#endif
        offset += bytes;
    }
    detail::check_read_stop(stop);
#ifdef __APPLE__
    if (CC_SHA256_Final(digest.data(), &context) != 1)
        throw std::runtime_error("could not finish component hash");
#else
    unsigned size = 0;
    if (EVP_DigestFinal_ex(context.get(), digest.data(), &size) != 1 || size != digest.size())
        throw std::runtime_error("could not finish component hash");
#endif
    return std::string(reinterpret_cast<const char*>(digest.data()), digest.size());
}

struct CachedWalMark {
    ComponentStamp stamp;
    std::string digest;
    bool operator==(const CachedWalMark&) const = default;
};

CachedWalMark verify_wal_mark(const std::filesystem::path& path, int fd, std::uint64_t size, std::stop_token stop) {
    const auto stamp = descriptor_stamp(fd);
    if (stamp[2] != size) detail::invalid("cached WAL size changed");
    auto digest = component_content_digest(fd, size, stop);
    if (descriptor_stamp(fd) != stamp) detail::invalid("cached WAL payload changed");
    require_component_stamp(path, stamp);
    return {stamp, std::move(digest)};
}
} // namespace

struct DatasetStore::DefaultReadCache::State {
    std::filesystem::path root;
    std::string version, name;
    detail::DatasetGraph entry;
    std::size_t workspace;
    ComponentStamp base;
    std::string base_digest;
    std::vector<std::uint64_t> layout;
    std::vector<CachedWalMark> wal;
    Store store;
};

DatasetStore::DefaultReadCache::DefaultReadCache() = default;
DatasetStore::DefaultReadCache::~DefaultReadCache() = default;
void DatasetStore::DefaultReadCache::reset() { state_.reset(); }

std::pair<Store, std::string> DatasetStore::open_cached_default_disk(
    const std::filesystem::path& directory, std::size_t workspace,
    DefaultReadCache& cache, std::optional<std::string_view> expected_version, std::stop_token stop) {
    auto [store, version] = open_cached_graph_disk(directory, "", workspace, cache, expected_version, stop);
    if (!store) throw std::runtime_error("managed default graph is absent");
    return {std::move(*store), std::move(version)};
}

std::pair<Dataset, std::string> DatasetStore::open_cached_named_disk_scope(
    const std::filesystem::path& directory, std::string_view graph, std::size_t workspace,
    DefaultReadCache& cache, std::optional<std::string_view> expected_version, std::stop_token stop) {
    try {
        const auto name = detail::graph_name(graph);
        if (name.empty() || detail::iri_scheme(std::string_view(name).substr(1, name.size()-2)).empty())
            throw std::invalid_argument("expected an absolute named graph IRI");
        auto [store, version] = open_cached_graph_disk(directory, name, workspace, cache, expected_version, stop);
        Dataset dataset(Store{});
        if (store) dataset.add_graph(name, std::move(*store));
        return {std::move(dataset), std::move(version)};
    } catch (...) {
        cache.reset();
        throw;
    }
}

std::pair<std::optional<Store>, std::string> DatasetStore::open_cached_graph_disk(
    const std::filesystem::path& directory, std::string_view name, std::size_t workspace,
    DefaultReadCache& cache, std::optional<std::string_view> expected_version, std::stop_token stop) {
    // One optional verified graph cache, never a second source of truth.
    // No lock survives this call, and only one graph identity is retained.
    try {
        if (workspace < detail::minimum_disk_budget)
            throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
        detail::check_read_stop(stop);
        const auto root = std::filesystem::canonical(directory);
        const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
        auto head = detail::read_pinned_dataset(root, reader, stop);
        if (expected_version && *expected_version != head.id) throw StaleDatasetVersion();
        const auto found = head.graphs.find(std::string(name));
        if (found == head.graphs.end()) {
            cache.reset();
            detail::check_read_stop(stop);
            return {std::nullopt, head.id};
        }
        const auto& entry = found->second;
        const auto fresh = [&]() {
            cache.reset();
            auto view = std::make_shared<detail::Graph>(detail::open_versioned_disk_view(root, entry, workspace, stop));
            detail::check_read_stop(stop);
            return std::pair<std::optional<Store>, std::string>{Store(std::move(view)), head.id};
        };
        constexpr std::size_t max_segments = 64, max_name_bytes = 8192;
        constexpr std::uint64_t max_payload_bytes = 16 * 1024 * 1024;
        constexpr std::uint64_t max_base_bytes = 64 * 1024 * 1024;
        const auto path = detail::dataset_base(root, entry);
        const auto stats_path = std::filesystem::path(path.string() + ".stats");
        // Statistics can change independently of HEAD. The initial cache
        // slice declines such views instead of caching advisory sidecars.
        const auto has_stats = [&] {
            return std::filesystem::symlink_status(stats_path).type() != std::filesystem::file_type::not_found;
        };
        if (workspace < 1024 * 1024 || entry.segments.empty() || entry.segments.size() > max_segments || has_stats())
            return fresh();
        std::size_t names = name.size() + entry.base.size() + entry.blanks.origin.size() + entry.blanks.escape.size();
        for (const auto& segment : entry.segments) {
            if (segment.size() > max_name_bytes || names > max_name_bytes - segment.size()) return fresh();
            names += segment.size();
        }
        if (names > max_name_bytes) return fresh();
        detail::Descriptor base_fd(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                                   "pin cached base");
        const auto base_stamp = descriptor_stamp(base_fd.get());
        require_component_stamp(path, base_stamp);
        if (base_stamp[2] > max_base_bytes) return fresh();
        auto base_digest = component_content_digest(base_fd.get(), base_stamp[2], stop);
        if (descriptor_stamp(base_fd.get()) != base_stamp)
            detail::invalid("cached base payload changed");
        require_component_stamp(path, base_stamp);
        std::array<unsigned char, detail::magic.size() + 1 + detail::identity_bytes> header{};
        std::size_t read = 0;
        while (read < header.size()) {
            detail::check_read_stop(stop);
            const auto n = ::pread(base_fd.get(), header.data() + read, header.size() - read, static_cast<off_t>(read));
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) detail::io_error("read cached base identity");
            if (n == 0) detail::invalid("truncated cached base identity");
            read += static_cast<std::size_t>(n);
        }
        if (!std::equal(detail::magic.begin(), detail::magic.end(), header.begin()) ||
            header[detail::magic.size()] != 5 ||
            detail::decode_identity(header.data() + detail::magic.size() + 1) != entry.identity)
            detail::invalid("cached base identity differs from catalog");
        auto disk = detail::Snapshot::open_disk_layout(base_fd);
        // The newly opened base checks header/footer and layout CRCs even
        // on a cache hit. An unchanged view still reads base data and
        // individual record/chunk CRCs from its owned immutable descriptor.
        std::vector<std::uint64_t> layout{disk->triples, disk->base_end};
        for (const auto& section : disk->sections) {
            layout.push_back(section.offset);
            layout.push_back(section.count);
        }
        require_component_stamp(path, base_stamp);
        auto journal = detail::dataset_journal(root, entry, workspace, stop);
        detail::PinnedWal pins;
        std::vector<CachedWalMark> marks;
        pins.reserve(entry.segments.size());
        marks.reserve(entry.segments.size());
        std::uint64_t total = 0;
        for (const auto& segment : entry.segments) {
            detail::check_read_stop(stop);
            const auto wal = root / segment;
            auto pinned = detail::pin_wal_segment(wal);
            if (pinned.second > max_payload_bytes - total) {
                pins.clear();
                disk.reset();
                return fresh();
            }
            total += pinned.second;
            marks.push_back(verify_wal_mark(wal, pinned.first.get(), pinned.second, stop));
            pins.push_back(std::move(pinned));
        }
        if (has_stats()) {
            pins.clear();
            disk.reset();
            return fresh();
        }
        require_component_stamp(path, base_stamp);
        for (std::size_t i = 0; i < entry.segments.size(); ++i) {
            detail::check_read_stop(stop);
            require_component_stamp(root / entry.segments[i], marks[i].stamp);
        }
        if (const auto& previous = cache.state_;
            previous && previous->root == root && previous->name == name &&
            previous->workspace == workspace && detail::same_dataset_graph(previous->entry, entry) &&
            previous->base == base_stamp && previous->base_digest == base_digest &&
            previous->layout == layout && previous->wal == marks) {
            detail::check_read_stop(stop);
            // A single independently verified graph view (including
            // DEFAULT) may survive unrelated catalog publication.
            // The reader pin and expected-version check above still apply.
            // Advance only the cache's catalog token, not the retained Store.
            previous->version = head.id;
            return {previous->store, head.id};
        }
        // Only a strict append to the identical physical graph can extend
        // the overlay. Both old component names and raw contents must match.
        // If a caller retained the prior Store, preserve its immutable view.
        const auto& previous = cache.state_;
        const bool extend = previous && previous->store.graph_.use_count() == 1 &&
            previous->root == root && previous->name == name && previous->version != head.id &&
            previous->workspace == workspace && previous->entry.base == entry.base &&
            previous->entry.identity == entry.identity &&
            previous->entry.blanks.origin == entry.blanks.origin &&
            previous->entry.blanks.escape == entry.blanks.escape &&
            previous->base == base_stamp && previous->base_digest == base_digest &&
            previous->layout == layout && previous->wal.size() == previous->entry.segments.size() &&
            previous->wal.size() < marks.size() &&
            std::equal(previous->entry.segments.begin(), previous->entry.segments.end(), entry.segments.begin()) &&
            std::equal(previous->wal.begin(), previous->wal.end(), marks.begin());
        std::shared_ptr<detail::Graph> graph;
        if (extend) {
            const auto skip = previous->wal.size();
            graph = std::const_pointer_cast<detail::Graph>(std::move(previous->store.graph_));
            cache.reset(); // No half-replayed Store can survive any failure.
            detail::PinnedWal suffix;
            suffix.reserve(pins.size() - skip);
            for (std::size_t i = skip; i < pins.size(); ++i) suffix.push_back(std::move(pins[i]));
            pins.clear();
            disk.reset();
            detail::observe_recovery_stage(detail::RecoveryStage::ManagedDefaultReplaySuffix);
            detail::Snapshot::replay_managed_disk_suffix(*graph, journal, skip, stop, suffix);
        } else {
            cache.reset();
            graph = std::make_shared<detail::Graph>(
                detail::Snapshot::open_disk(std::move(disk), workspace, journal, stop, &pins,
                                           detail::Snapshot::ReplayInput::BufferedCanonical));
        }
        // Hashing and native CRC-checked replay use the same pinned inputs.
        // Recheck all raw bytes before admission, including the old prefix.
        detail::Snapshot::expose_dataset_blanks(*graph, entry.blanks);
        require_component_stamp(path, base_stamp);
        detail::Descriptor verify_base(::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK),
                                       "recheck cached base");
        if (descriptor_stamp(verify_base.get()) != base_stamp ||
            component_content_digest(verify_base.get(), base_stamp[2], stop) != base_digest ||
            descriptor_stamp(verify_base.get()) != base_stamp)
            detail::invalid("cached base changed during replay");
        require_component_stamp(path, base_stamp);
        for (std::size_t i = 0; i < entry.segments.size(); ++i) {
            const auto wal = root / entry.segments[i];
            auto pinned = detail::pin_wal_segment(wal);
            if (verify_wal_mark(wal, pinned.first.get(), pinned.second, stop) != marks[i])
                detail::invalid("cached WAL changed during replay");
        }
        if (has_stats()) {
            graph.reset();
            return fresh();
        }
        require_component_stamp(path, base_stamp);
        for (std::size_t i = 0; i < entry.segments.size(); ++i) {
            detail::check_read_stop(stop);
            require_component_stamp(root / entry.segments[i], marks[i].stamp);
        }
        detail::check_read_stop(stop);
        Store store(std::move(graph));
        cache.state_ = std::make_unique<DefaultReadCache::State>(
            DefaultReadCache::State{root, head.id, std::string(name), entry, workspace, base_stamp,
                                    std::move(base_digest), std::move(layout), std::move(marks), store});
        return {std::move(store), head.id};
    } catch (...) {
        cache.reset();
        throw;
    }
}

Dataset DatasetStore::open_protocol_sources(const std::filesystem::path& directory,
                                             const std::vector<std::string>& defaults,
                                             const std::vector<std::string>& named,
                                             std::size_t graph_workspace, std::stop_token stop) {
    constexpr std::size_t max_sources = 16;
    if ((defaults.empty() && named.empty()) || defaults.size() > max_sources ||
        named.size() > max_sources - defaults.size())
        throw std::invalid_argument("expected 1..16 protocol dataset graph selectors");
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    std::set<std::string_view> names(defaults.begin(), defaults.end());
    names.insert(named.begin(), named.end());
    std::vector<decltype(head.graphs.begin())> selected;
    selected.reserve(names.size());
    // Verify every selector before opening any RDF payload. A graph used in
    // both roles is still opened once, with the same blank identity mapping.
    for (const auto name : names) {
        const auto entry = head.graphs.find(std::string(name));
        if (name.empty() || entry == head.graphs.end())
            throw std::invalid_argument("unregistered protocol dataset graph");
        selected.push_back(entry);
    }
    Dataset result(Store{});
    for (const auto entry : selected) {
        detail::check_read_stop(stop);
        auto view = [&] {
            if (graph_workspace)
                return detail::open_versioned_disk_view(root, entry->second, graph_workspace, stop);
            auto graph = detail::open_dataset_graph(root, entry->second, detail::Snapshot::Access::Query, 0, stop);
            detail::Snapshot::expose_dataset_blanks(graph, entry->second.blanks);
            return graph;
        }();
        result.add_graph(entry->first, Store(std::make_shared<detail::Graph>(std::move(view))));
    }
    detail::check_read_stop(stop);
    return result;
}

DatasetStore::GraphValidation DatasetStore::validate_graph(
    const std::filesystem::path& directory, std::string_view data_graph, std::string_view shapes_graph,
    std::size_t graph_workspace, std::optional<std::string_view> expected_version) {
    return validate_graph(directory, data_graph, shapes_graph, graph_workspace, expected_version, {});
}

DatasetStore::GraphValidation DatasetStore::validate_graph(
    const std::filesystem::path& directory, std::string_view data_graph, std::string_view shapes_graph,
    std::size_t graph_workspace, std::optional<std::string_view> expected_version, std::stop_token stop) {
    detail::check_read_stop(stop);
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    const auto data_name = detail::graph_name(data_graph), shapes_name = detail::graph_name(shapes_graph);
    if (shapes_name.empty() || data_name == shapes_name)
        throw std::invalid_argument("SHACL requires a separate named shapes graph");
    auto [scoped, version] = [&]() -> std::pair<Dataset, std::string> {
        const auto root = std::filesystem::canonical(directory);
        const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
        auto head = detail::read_pinned_dataset(root, reader, stop);
        if (expected_version && *expected_version != head.id)
            throw StaleDatasetVersion("dataset changed; choose a current version for SHACL validation");
        const auto data = head.graphs.find(data_name), shapes = head.graphs.find(shapes_name);
        if (data == head.graphs.end() || shapes == head.graphs.end())
            throw std::invalid_argument("SHACL data or shapes graph does not exist");
        const auto open = [&](const detail::DatasetGraph& entry) {
            auto graph = [&] {
                if (graph_workspace) return detail::open_versioned_disk_view(root, entry, graph_workspace, stop);
                auto eager = detail::open_dataset_graph(root, entry, detail::Snapshot::Access::Query, 0, stop);
                detail::Snapshot::expose_dataset_blanks(eager, entry.blanks);
                return eager;
            }();
            return Store(std::make_shared<detail::Graph>(std::move(graph)));
        };
        // Keep both independent WAL views alive after releasing the pin.
        // Neither validation nor the shapes graph can read unrelated graphs.
        auto data_view = open(data->second);
        Dataset result(data_name.empty() ? std::move(data_view) : Store{});
        if (!data_name.empty()) result.add_graph(data_name, std::move(data_view));
        result.add_graph(shapes_name, open(shapes->second));
        return {std::move(result), std::move(head.id)};
    }();
    auto violations = validate_shacl(scoped, data_name, shapes_name, stop);
    detail::check_read_stop(stop);
    return {std::move(version), std::move(violations)};
}

std::optional<DatasetStore::RecordedWrite> DatasetStore::recorded_write(
    const std::filesystem::path& directory, std::string_view request_id) {
    return recorded_write(directory, request_id, {});
}

std::optional<DatasetStore::RecordedWrite> DatasetStore::recorded_write(
    const std::filesystem::path& directory, std::string_view request_id, std::stop_token stop) {
    if (!detail::fixed_lower_hex(request_id, 32)) throw std::invalid_argument("invalid write request ID");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const detail::SnapshotWriterLock lock(root / "HEAD", LOCK_SH, {}, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    detail::check_read_stop(stop);
    auto result = detail::lookup_receipt(root, head, request_id);
    detail::check_read_stop(stop);
    return result;
}

DatasetStore::RecordedWrite DatasetStore::update_recorded(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::chrono::milliseconds admission_timeout) {
    return update_recorded_impl(directory, request, request_id, digest, {}, admission_timeout, 0);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::chrono::milliseconds admission_timeout, std::size_t prefer_disk_data) {
    return update_recorded_impl(directory, request, request_id, digest, {}, admission_timeout, prefer_disk_data);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded_at(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::string_view expected_version, std::chrono::milliseconds admission_timeout) {
    return update_recorded_at(directory, request, request_id, digest, expected_version, admission_timeout, 0);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded_at(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::string_view expected_version, std::chrono::milliseconds admission_timeout,
    std::size_t prefer_disk_data) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    return update_recorded_impl(directory, request, request_id, digest, expected_version, admission_timeout,
                                prefer_disk_data);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded_with_reserve(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::string_view expected_version, std::chrono::milliseconds admission_timeout,
    std::size_t prefer_disk_data, std::uint64_t minimum_available_bytes) {
    return update_recorded_impl(directory, request, request_id, digest, expected_version, admission_timeout,
                                prefer_disk_data, minimum_available_bytes);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded_validated_at(
    const std::filesystem::path& directory, std::string_view request,
    std::string_view request_id, std::string_view expected_version,
    std::string_view data_graph, std::string_view shapes_graph,
    std::chrono::milliseconds admission_timeout, std::uint64_t minimum_available_bytes) {
    if (request.empty() || request.size() > 1024 * 1024)
        throw std::invalid_argument("guarded recorded request must be 1..1048576 bytes");
    if (expected_version.empty() || expected_version.size() > 41)
        throw std::invalid_argument("guarded recorded write requires the original catalog version");
    const auto named = [](std::string_view graph) {
        return !graph.empty() && graph.size() <= 65536 &&
            detail::rdf_value(graph).kind == detail::RdfKind::Iri;
    };
    if ((!data_graph.empty() && !named(data_graph)) || !named(shapes_graph) || data_graph == shapes_graph)
        throw std::invalid_argument("SHACL requires a separate named shapes graph");
    // A trusted local caller does not supply a digest for this operation.
    // Length-prefix all fields to avoid ambiguity, and bind the guard and
    // original review version so an unguarded receipt cannot be reused.
    std::string envelope("TripleBit:guarded-recorded:v1");
    for (const auto field : {expected_version, data_graph, shapes_graph, request})
        index_file::append_term(envelope, field);
    const auto fingerprint = index_file::sha256(envelope);
    std::istringstream input{std::string(request)};
    return update_recorded_impl(directory, input, request_id, fingerprint, expected_version,
                                admission_timeout, 0, minimum_available_bytes,
                                std::pair{data_graph, shapes_graph});
}

DatasetStore::RecordedWrite DatasetStore::append_ground_recorded_at(
    const std::filesystem::path& directory, std::string_view request, std::string_view graph,
    std::string_view request_id, std::string_view expected_version, std::size_t graph_workspace,
    std::chrono::milliseconds admission_timeout, std::uint64_t minimum_available_bytes) {
    constexpr std::size_t request_limit = 64 * 1024, canonical_limit = 256 * 1024;
    if (request.empty() || request.size() > request_limit || graph_workspace < detail::minimum_disk_budget)
        throw RecordedGroundAppendInvalid();
    if (expected_version.empty() || expected_version.size() > 41)
        throw std::invalid_argument("recorded ground append requires the original catalog version");
    if (graph.empty() || graph.size() > 2050 || detail::rdf_value(graph).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("recorded ground append requires a named graph IRI");
    const auto name = detail::graph_name(graph);
    if (name.empty() || detail::iri_scheme(std::string_view(name).substr(1, name.size() - 2)).empty())
        throw std::invalid_argument("recorded ground append requires an absolute named graph IRI");
    if (!detail::fixed_lower_hex(request_id, 32)) throw std::invalid_argument("invalid write request ID");
    // Never interpolate graph or request into SPARQL. Parse the complete RDF
    // batch, reject blanks and bound normalized bytes before opening a writer.
    std::string canonical;
    try {
        std::istringstream input{std::string(request)};
        const auto batch = Store::build(input);
        Query triples;
        triples.projection = {"s", "p", "o"};
        triples.patterns.push_back({{true, "s"}, {true, "p"}, {true, "o"}});
        batch.select(triples, [&](const Store::Row& row) {
            if (row[0].starts_with("_:") || row[2].starts_with("_:"))
                throw std::invalid_argument("blank nodes are not allowed in recorded ground append");
            const auto length = row[0].size() + row[1].size() + row[2].size() + 5;
            if (length > canonical_limit - canonical.size())
                throw std::length_error("normalized recorded ground append exceeds its workspace");
            canonical.append(row[0]).append(" ").append(row[1]).append(" ").append(row[2]).append(" .\n");
        });
    } catch (const std::exception&) {
        throw RecordedGroundAppendInvalid();
    }
    std::string envelope("TripleBit:ground-append-recorded:v1");
    for (const auto field : {expected_version, graph, request})
        index_file::append_term(envelope, field);
    const auto fingerprint = index_file::sha256(envelope);
    std::istringstream input{std::move(canonical)};
    return update_recorded_impl(directory, input, request_id, fingerprint, expected_version,
                                admission_timeout, graph_workspace, minimum_available_bytes, {}, name);
}

DatasetStore::RecordedWrite DatasetStore::update_recorded_impl(
    const std::filesystem::path& directory, std::istream& request, std::string_view request_id,
    std::string_view digest, std::string_view expected_version, std::chrono::milliseconds admission_timeout,
    std::size_t prefer_disk_data, std::uint64_t minimum_available_bytes,
    std::optional<std::pair<std::string_view, std::string_view>> validation,
    std::string_view append_graph) {
    if (prefer_disk_data && prefer_disk_data < detail::minimum_disk_budget)
        throw std::invalid_argument("disk data write workspace must be at least 65536 bytes");
    const auto deadline = detail::write_admission_deadline(admission_timeout);
    if (!detail::fixed_lower_hex(request_id, 32) || !detail::fixed_lower_hex(digest, 64))
        throw std::invalid_argument("invalid write request ID or digest");
    const auto verify = [&](const std::optional<RecordedWrite>& prior) {
        if (prior && prior->digest != digest)
            throw RecordedWriteIdConflict();
        return prior;
    };
    // Keep replay independent of the writer gate; release both read locks
    // before trying to join the coordinated writer queue for a fresh request.
    {
        const auto root = std::filesystem::canonical(directory);
        const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, {}, deadline);
        const detail::SnapshotWriterLock lock(root / "HEAD", LOCK_SH, deadline);
        const auto head = detail::read_pinned_dataset(root, reader);
        const auto prior = detail::lookup_receipt(root, head, request_id);
        detail::check_write_admission(deadline);
        if (const auto saved = verify(prior)) return *saved;
    }
    auto tx = begin_with_mode(directory, false, append_graph.empty() ? 0 : prefer_disk_data, {}, deadline, true);
    // The pinned transaction view keeps receipt pages safe from vacuum.
    // A participant may have recorded the request while this writer queued.
    const auto prior = detail::lookup_receipt(tx.state_->root, tx.state_->head, request_id);
    detail::check_write_admission(deadline);
    if (const auto saved = verify(prior)) return *saved;
    tx.state_->recorded_absence_checked = request_id;
    if (!expected_version.empty() && expected_version != tx.state_->head.id)
        throw StaleDatasetVersion("recorded write catalog version is stale");
    if (tx.state_->head.require_fenced_receipts && expected_version.empty())
        throw std::invalid_argument("recorded writes require the original catalog version");
    tx.state_->recorded_fence_checked = !expected_version.empty();
    if (minimum_available_bytes) {
        detail::check_recorded_storage_reserve(tx.state_->root, minimum_available_bytes);
        detail::check_write_admission(deadline);
    }
    // The coordinated transaction already pinned the authoritative catalog
    // and ruled out replay. Do not parse or replay graph payloads for a fresh
    // request that cannot acquire a receipt in that catalog. The publication
    // path still checks capacity against the current catalog under HEAD.
    if (tx.state_->head.receipt_count() >= tx.state_->head.receipt_limit)
        throw RecordedReceiptCapacity();
    if (append_graph.empty()) tx.apply_sparql_impl(request, {}, {}, {}, prefer_disk_data);
    else {
        // apply() checks the named graph in the exact pinned catalog, and
        // never creates it. A fresh receipt cannot cross a catalog change.
        if (!tx.state_->head.graphs.contains(std::string(append_graph)))
            throw RecordedAppendGraphUnavailable();
        tx.apply(append_graph, request, Store::Edit::Insert);
    }
    if (validation) {
        const auto [data, shapes] = *validation;
        tx.validate_staged(data, shapes);
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetValidated);
    }
    if (validation || !append_graph.empty()) {
        // A guarded or bound append must not merge changes across a catalog
        // revision. Preserve the typed stale result on a publication race.
        // Atomic graph + receipt publication uses the exact-catalog path.
        tx.state_->require_expected_version = true;
        RecordedWrite result{std::string(digest), {}, {}, {}};
        tx.commit_impl(true, nullptr, request_id, &result);
        return result;
    }
    return tx.commit_recorded(request_id, digest);
}

DatasetStore::WriteReceiptUsage DatasetStore::write_receipt_usage(const std::filesystem::path& directory) {
    return write_receipt_usage(directory, {});
}

DatasetStore::WriteReceiptUsage DatasetStore::write_receipt_usage(const std::filesystem::path& directory,
                                                                 std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const detail::SnapshotWriterLock lock(root / "HEAD", LOCK_SH, {}, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    detail::check_read_stop(stop);
    return {head.id, head.receipt_count(), head.receipt_limit};
}

DatasetStore::ActiveReceiptPage DatasetStore::list_active_receipts(
    const std::filesystem::path& directory, std::size_t limit,
    std::optional<std::string_view> after, std::optional<std::string_view> expected_version,
    std::stop_token stop) {
    if (limit < 1 || limit > 100) throw std::invalid_argument("active receipt page limit must be 1..100");
    if (after && !detail::fixed_lower_hex(*after, 32))
        throw std::invalid_argument("invalid receipt cursor");
    if ((after && !expected_version) || (expected_version && expected_version->empty()))
        throw std::invalid_argument("receipt cursor requires a nonempty expected catalog version");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && head.id != *expected_version)
        throw StaleDatasetVersion("active receipt listing version is stale");
    ActiveReceiptPage page{{head.id, head.receipt_count(), head.receipt_limit}, {}, {}};
    page.entries.reserve(limit + 1);
    const auto collect = [&](std::string_view id, const RecordedWrite& receipt) {
        if (after && id <= *after) return;
        if (page.entries.size() < limit + 1) page.entries.push_back({std::string(id), receipt});
    };
    // The immutable catalog references and reader pin protect active leaves.
    // Check every traversed page, including the one-item lookahead; no need
    // to read historical segments or unrelated graph payloads.
    if (head.receipt_pages.empty()) {
        auto row = after ? head.receipts.upper_bound(*after) : head.receipts.begin();
        for (; row != head.receipts.end() && page.entries.size() <= limit; ++row) {
            detail::check_read_stop(stop);
            collect(row->first, row->second);
        }
    } else {
        auto ref = after ? detail::lower_receipt_page(head, *after) : head.receipt_pages.begin();
        for (; ref != head.receipt_pages.end() && page.entries.size() <= limit; ++ref) {
            detail::check_read_stop(stop);
            if (after && ref->last <= *after) continue;
            for (const auto& row : detail::load_receipt_page(root, head, *ref)) {
                collect(row.id, row.receipt);
                if (page.entries.size() > limit) break;
            }
        }
    }
    detail::check_read_stop(stop);
    if (page.entries.size() > limit) {
        page.entries.pop_back();
        page.next_after = page.entries.back().request_id;
    }
    return page;
}

DatasetStore::WriteReceiptPolicy DatasetStore::write_receipt_policy(const std::filesystem::path& directory) {
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    const auto head = detail::read_pinned_dataset(root, reader);
    return {{head.id, head.receipt_count(), head.receipt_limit}, head.require_fenced_receipts};
}

DatasetStore::WriteReceiptPolicy DatasetStore::enable_fenced_receipts(
    const std::filesystem::path& directory, std::string_view expected_version) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    const auto path = root / "HEAD";
    const detail::SnapshotWriterLock lock(path);
    auto head = detail::read_pinned_dataset(root, reader);
    if (head.id != expected_version) throw StaleDatasetVersion("receipt policy version is stale");
    if (head.require_fenced_receipts)
        return {{head.id, head.receipt_count(), head.receipt_limit}, true};
    if (!head.vacuumable || !reader.present()) throw std::runtime_error("fenced receipts require a permanent reader lock");
    for (const auto& ref : head.receipt_pages) detail::verify_receipt_page(root, head, ref);
    if (!head.receipts.empty()) {
        detail::page_inline_receipts(root, head);
        if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync receipt pages before changing policy");
    }
    head.require_fenced_receipts = true;
    head.id = detail::dataset_id();
    detail::publish_dataset_head(path, head, lock.parent_fd());
    return {{head.id, head.receipt_count(), head.receipt_limit}, true};
}

DatasetStore::WriteReceiptRotationPreflight DatasetStore::preflight_write_receipt_rotation(
    const std::filesystem::path& directory, std::string_view expected_version, std::stop_token stop) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (head.id != expected_version) throw StaleDatasetVersion("receipt rotation preflight version is stale");
    // Receipt pages are immutable and protected by the reader pin; do not
    // hold the publication lock across file reads. A writer can still publish
    // a new HEAD. This report always describes the version we actually opened.
    // Full verification already reads every active leaf, checks its
    // reference and rejects duplicate active/cold IDs. Counting the pinned
    // references does not require a second complete pass over active leaves.
    detail::verify_all_receipts(root, head, stop);
    detail::check_read_stop(stop);
    return {{head.id, head.receipt_count(), head.receipt_limit}, head.receipt_pages.size(), head.receipts.size(),
            head.vacuumable && reader.present()};
}

std::optional<DatasetStore::RecordedWrite> DatasetStore::backup_recorded_write(
    const std::filesystem::path& backup, std::string_view expected_archive_id,
    std::string_view request_id, std::stop_token stop) {
    if (expected_archive_id.empty()) throw std::invalid_argument("expected a nonempty archive ID");
    if (!detail::fixed_lower_hex(request_id, 32)) throw std::invalid_argument("invalid write request ID");
    const auto root = std::filesystem::canonical(backup);
    const auto head = detail::read_dataset_backup(root, expected_archive_id, stop);
    auto result = detail::lookup_receipt(root, head, request_id);
    detail::check_read_stop(stop);
    return result;
}

namespace {

namespace cold = detail::receipt_archive;

bool path_contains(const std::filesystem::path& parent, const std::filesystem::path& child) {
    return std::mismatch(parent.begin(), parent.end(), child.begin(), child.end()).first == parent.end();
}

// The stage store is separate from both catalogs. Never create a candidate
// inside a managed dataset/backup, or adopt an unrelated existing directory.
// Cooperating operators own these private directories; do not support
// concurrent external directory replacement or arbitrary symlink trees.
std::filesystem::path receipt_candidate_directory(const std::filesystem::path& requested,
    const std::filesystem::path& live, const std::filesystem::path& archive, bool create) {
    namespace fs = std::filesystem;
    if (requested.empty()) throw std::invalid_argument("expected a receipt candidate directory");
    auto absolute = fs::absolute(requested).lexically_normal();
    if (absolute.filename().empty()) absolute = absolute.parent_path();
    if (absolute.filename().empty()) throw std::invalid_argument("expected a private receipt candidate subdirectory");
    const auto parent = fs::canonical(absolute.parent_path());
    const auto candidate = parent / absolute.filename();
    const auto type = fs::symlink_status(candidate).type();
    if (type != fs::file_type::not_found && type != fs::file_type::directory)
        throw std::invalid_argument("receipt candidate must be a private directory, not a link or file");
    if (path_contains(live, candidate) || path_contains(candidate, live) ||
        path_contains(archive, candidate) || path_contains(candidate, archive))
        throw std::invalid_argument("receipt candidate directory must be separate from both catalogs");
    if (type == fs::file_type::not_found) {
        if (!create) throw std::runtime_error("receipt candidate directory does not exist");
        if (::mkdir(candidate.c_str(), 0700) != 0) detail::io_error("create private receipt candidate");
        cold::sync_root(parent);
    }
    struct stat info {};
    if (::lstat(candidate.c_str(), &info) != 0) detail::io_error("stat receipt candidate");
    if (!S_ISDIR(info.st_mode) || (info.st_mode & 077) != 0 || info.st_uid != ::geteuid())
        throw std::invalid_argument("receipt candidate directory must be private and operator owned");
    const auto object_name = [](std::string_view name, std::string_view prefix, std::string_view suffix) {
        return name.starts_with(prefix) && name.ends_with(suffix) &&
            name.size() == prefix.size() + index_file::checksum_size + suffix.size() &&
            detail::fixed_lower_hex(name.substr(prefix.size(), index_file::checksum_size),
                                    index_file::checksum_size);
    };
    for (const auto& file : fs::directory_iterator(candidate)) {
        auto name = file.path().filename().string();
        // Interrupted publication may leave an inert temporary file. Accept
        // only our own reserved prefix and never interpret it as authority.
        if (file.symlink_status().type() != fs::file_type::regular ||
            !(object_name(name, "cold-receipt-leaf-", ".tbp") ||
              object_name(name, "cold-receipt-segment-", ".tbr") ||
              name.starts_with(".triplebit-cold-receipt-leaf-") ||
              name.starts_with(".triplebit-cold-receipt-segment-")))
            throw std::invalid_argument("receipt candidate contains unrelated or nonregular files");
    }
    return candidate;
}

DatasetStore::WriteReceiptSegmentPreparation compare_receipt_archive(
    const std::filesystem::path& directory, std::string_view expected_version,
    const std::filesystem::path& backup, std::string_view expected_archive_id,
    const std::optional<std::filesystem::path>& candidate,
    std::optional<std::string_view> expected_segment_id, std::stop_token stop,
    DatasetStore::WriteReceiptRotation* rotation = nullptr) {
    if (rotation && (!candidate || !expected_segment_id))
        throw std::invalid_argument("receipt rotation requires an exact candidate");
    if (expected_version.empty() || expected_archive_id.empty())
        throw std::invalid_argument("expected a nonempty dataset version and archive ID");
    if (expected_segment_id && !detail::fixed_lower_hex(*expected_segment_id, index_file::checksum_size))
        throw std::invalid_argument("invalid expected cold receipt segment ID");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::Descriptor root_fd(::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                                     "pin receipt rotation directory");
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto live = detail::read_pinned_dataset(root, reader, stop);
    if (live.id != expected_version) throw StaleDatasetVersion("receipt archive preflight version is stale");
    if (!live.require_fenced_receipts || !reader.present())
        throw std::runtime_error("receipt archive preflight requires protected live catalog");
    if (rotation && live.cold_segments.size() >= cold::max_segments)
        throw std::length_error("cold receipt segment limit reached");
    const auto archive_root = std::filesystem::canonical(backup);
    // Use the same parsed archive for receipt matching and component checks.
    const auto archive = detail::read_dataset_backup(archive_root, expected_archive_id, stop);
    if (!archive.require_fenced_receipts)
        throw std::runtime_error("receipt archive preflight requires protected backup");
    if (archive.cold_segments != live.cold_segments)
        throw std::runtime_error("archive cold receipt set differs from pinned catalog");
    detail::verify_all_receipts(root, live, stop);
    detail::verify_all_receipts(archive_root, archive, stop);
    if (archive.receipt_count() != live.receipt_count())
        throw std::runtime_error("archive receipt count differs from pinned catalog");
    std::size_t matched = 0;
    std::vector<detail::receipt_page::Entry> rows;
    if (candidate) rows.reserve(live.receipt_count());
    const auto match = [&](std::string_view id, const DatasetStore::RecordedWrite& value) {
        detail::check_read_stop(stop);
        const auto found = archive.receipts.find(id);
        if (found == archive.receipts.end() || !cold::equal(found->second, value))
            throw std::runtime_error("archive receipt content differs from pinned catalog");
        ++matched;
        if (candidate) rows.push_back({std::string(id), value});
    };
    for (const auto& [id, value] : live.receipts) match(id, value);
    for (const auto& ref : live.receipt_pages) {
        detail::check_read_stop(stop);
        for (const auto& row : detail::load_receipt_page(root, live, ref)) match(row.id, row.receipt);
    }
    if (matched != live.receipt_count())
        throw std::runtime_error("incomplete receipt archive comparison");
    for (const auto& [name, graph] : archive.graphs)
        (void)detail::verified_dataset_graph_count(archive_root, graph, stop);
    detail::check_read_stop(stop);
    DatasetStore::WriteReceiptSegmentPreparation report{
        {{live.id, live.receipt_count(), live.receipt_limit}, archive.id, archive.graphs.size(), matched}, {}};
    if (candidate) {
        if (rows.empty()) throw std::invalid_argument("no receipts to stage or verify");
        // Unlike the pure read-only preflight, a candidate operation rejects
        // if a newer catalog was observed before or after materialization.
        const auto require_current = [&] {
            if (detail::read_pinned_dataset(root, reader, stop).id != expected_version)
                throw StaleDatasetVersion("receipt segment candidate version is stale");
        };
        require_current();
        const auto destination = receipt_candidate_directory(*candidate, root, archive_root, !expected_segment_id);
        report.segment_id = expected_segment_id ? std::string(*expected_segment_id)
            : cold::stage(destination, live.id, rows, stop);
        cold::verify_exact(destination, report.segment_id, live.id, rows, stop);
        require_current();
        if (rotation) {
            // Never trust an external candidate path as managed authority.
            // Reproduce the verified segment from pinned active rows inside
            // this root; stage is immutable and fsyncs leaves and manifest.
            const auto staged = cold::stage(root, live.id, rows, stop);
            if (staged != report.segment_id) detail::invalid("managed cold receipt identity mismatch");
            detail::observe_recovery_stage(detail::RecoveryStage::DatasetReceiptSegmentStaged);
            detail::check_read_stop(stop);
            const auto path = root / "HEAD";
            const detail::SnapshotWriterLock lock(path, LOCK_EX, {}, stop);
            struct stat original_root {}, locked_root {};
            if (::fstat(root_fd.get(), &original_root) != 0 ||
                ::fstat(lock.parent_fd(), &locked_root) != 0)
                detail::io_error("stat receipt rotation directory");
            if (original_root.st_dev != locked_root.st_dev || original_root.st_ino != locked_root.st_ino)
                throw std::runtime_error("receipt rotation directory was replaced");
            auto current = detail::read_pinned_dataset(root, reader, stop);
            if (current.id != expected_version)
                throw StaleDatasetVersion("receipt rotation version is stale");
            // Recheck under the publication lock. The reader pin protects old
            // active pages from vacuum; existing cold files are never reclaimed.
            if (!current.require_fenced_receipts || !current.vacuumable ||
                current.cold_segments.size() >= cold::max_segments ||
                current.receipt_count() != rows.size())
                detail::invalid("invalid receipt rotation catalog");
            detail::verify_all_receipts(root, current, stop);
            cold::verify_exact(root, staged, current.id, rows, stop);
            current.cold_segments.push_back(staged);
            current.receipts.clear();
            current.receipt_pages.clear();
            current.paged_count = 0;
            detail::verify_all_receipts(root, current, stop);
            const auto previous = current.id;
            current.id = detail::dataset_id();
            // Construct the outcome before publication; do not consult a
            // potentially newer HEAD, including when a caller loses a reply.
            DatasetStore::WriteReceiptRotation result{previous,
                {current.id, current.receipt_count(), current.receipt_limit},
                staged, rows.size(), current.cold_segments.size()};
            detail::check_read_stop(stop);
            detail::publish_dataset_head(path, current, lock.parent_fd());
            *rotation = std::move(result);
            return report; // No cancellation check after a committed rotation.
        }
    }
    detail::check_read_stop(stop);
    return report;
}

} // namespace

DatasetStore::WriteReceiptArchivePreflight DatasetStore::preflight_write_receipt_archive(
    const std::filesystem::path& directory, std::string_view expected_version,
    const std::filesystem::path& backup, std::string_view expected_archive_id, std::stop_token stop) {
    return compare_receipt_archive(directory, expected_version, backup, expected_archive_id, {}, {}, stop).preflight;
}

DatasetStore::WriteReceiptSegmentPreparation DatasetStore::stage_write_receipt_segment(
    const std::filesystem::path& directory, std::string_view expected_version,
    const std::filesystem::path& backup, std::string_view expected_archive_id,
    const std::filesystem::path& candidate, std::stop_token stop) {
    return compare_receipt_archive(directory, expected_version, backup, expected_archive_id, candidate, {}, stop);
}

DatasetStore::WriteReceiptSegmentPreparation DatasetStore::verify_write_receipt_segment(
    const std::filesystem::path& directory, std::string_view expected_version,
    const std::filesystem::path& backup, std::string_view expected_archive_id,
    const std::filesystem::path& candidate, std::string_view expected_segment_id, std::stop_token stop) {
    return compare_receipt_archive(directory, expected_version, backup, expected_archive_id,
                                   candidate, expected_segment_id, stop);
}

DatasetStore::WriteReceiptRotation DatasetStore::rotate_write_receipts(
    const std::filesystem::path& directory, std::string_view expected_version,
    const std::filesystem::path& backup, std::string_view expected_archive_id,
    const std::filesystem::path& candidate, std::string_view expected_segment_id, std::stop_token stop) {
    WriteReceiptRotation result{};
    compare_receipt_archive(directory, expected_version, backup, expected_archive_id,
                            candidate, expected_segment_id, stop, &result);
    return result;
}

namespace {
DatasetStore::WriteReceiptSegmentStatus pinned_receipt_segment_status(
    const std::filesystem::path& directory, std::optional<std::string_view> expected, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected && head.id != *expected)
        throw StaleDatasetVersion("receipt segment status version is stale");
    const auto archived = detail::verify_all_receipts(root, head, stop);
    detail::check_read_stop(stop);
    return {{head.id, head.receipt_count(), head.receipt_limit}, head.cold_segments,
            detail::receipt_archive::max_segments, archived, detail::receipt_archive::max_entries};
}
} // namespace

DatasetStore::WriteReceiptSegmentStatus DatasetStore::write_receipt_segment_status(
    const std::filesystem::path& directory, std::stop_token stop) {
    return pinned_receipt_segment_status(directory, std::nullopt, stop);
}

DatasetStore::WriteReceiptSegmentStatus DatasetStore::write_receipt_segment_status_at(
    const std::filesystem::path& directory, std::string_view expected_version, std::stop_token stop) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    return pinned_receipt_segment_status(directory, expected_version, stop);
}

DatasetStore::WriteReceiptSegmentCompaction DatasetStore::compact_write_receipt_segments(
    const std::filesystem::path& directory, std::string_view expected_version, std::stop_token stop) {
    namespace cold = detail::receipt_archive;
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::Descriptor root_fd(::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                                     "pin receipt compaction directory");
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto initial = detail::read_pinned_dataset(root, reader, stop);
    if (initial.id != expected_version) throw StaleDatasetVersion("receipt compaction version is stale");
    if (!initial.require_fenced_receipts || !initial.vacuumable || !reader.present())
        throw std::runtime_error("receipt compaction requires protected live catalog");
    detail::verify_all_receipts(root, initial, stop);

    // Smallest-first deterministic packing: each new segment is bounded by
    // the same 4096-row format. Full segments remain unchanged. No global
    // unbounded receipt vector is needed, even when all 64 segments are full.
    struct Source { std::string id; std::size_t count; };
    struct Group {
        std::vector<Source> sources;
        std::size_t count = 0;
        std::string output;
    };
    std::vector<Source> sorted;
    for (const auto& digest : initial.cold_segments) {
        detail::check_read_stop(stop);
        sorted.push_back({digest, cold::read_manifest(root, digest).count});
    }
    std::sort(sorted.begin(), sorted.end(), [](const Source& lhs, const Source& rhs) {
        return std::tie(lhs.count, lhs.id) < std::tie(rhs.count, rhs.id);
    });
    std::vector<Group> groups;
    for (auto& source : sorted) {
        if (groups.empty() || groups.back().count + source.count > cold::max_entries) groups.emplace_back();
        auto& group = groups.back();
        group.count += source.count;
        group.sources.push_back(std::move(source));
    }
    const auto before = initial.cold_segments.size();
    const bool changed = groups.size() < before;
    const auto read_rows = [&](const Group& group) {
        std::vector<detail::receipt_page::Entry> rows;
        rows.reserve(group.count);
        for (const auto& source : group.sources) {
            detail::check_read_stop(stop);
            const auto manifest = cold::read_manifest(root, source.id);
            if (manifest.count != source.count) detail::invalid("changed cold receipt source count");
            for (const auto& ref : manifest.pages) {
                detail::check_read_stop(stop);
                for (auto& row : cold::read_leaf(root, ref)) rows.push_back(std::move(row));
            }
        }
        if (rows.size() != group.count) detail::invalid("incomplete receipt compaction group");
        std::sort(rows.begin(), rows.end(), [](const auto& lhs, const auto& rhs) { return lhs.id < rhs.id; });
        for (std::size_t i = 1; i < rows.size(); ++i)
            if (rows[i-1].id == rows[i].id) detail::invalid("duplicate cold receipt in compaction group");
        return rows;
    };
    std::size_t merged = 0;
    if (changed) {
        for (auto& group : groups) {
            if (group.sources.size() == 1) {
                group.output = group.sources.front().id; continue;
            }
            auto rows = read_rows(group);
            group.output = cold::stage(root, initial.id, rows, stop);
            cold::verify_exact(root, group.output, initial.id, rows, stop);
            merged += rows.size();
        }
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetReceiptCompactionStaged);
    }

    // A competing writer can publish while groups are staged; these immutable
    // files are inert until HEAD references them. Never edit or remove old files.
    detail::check_read_stop(stop);
    const auto path = root / "HEAD";
    const detail::SnapshotWriterLock lock(path, LOCK_EX, {}, stop);
    struct stat original_root {}, locked_root {};
    if (::fstat(root_fd.get(), &original_root) != 0 ||
        ::fstat(lock.parent_fd(), &locked_root) != 0) detail::io_error("stat receipt compaction directory");
    if (original_root.st_dev != locked_root.st_dev || original_root.st_ino != locked_root.st_ino)
        throw std::runtime_error("receipt compaction directory was replaced");
    auto current = detail::read_pinned_dataset(root, reader, stop);
    if (current.id != expected_version) throw StaleDatasetVersion("receipt compaction version is stale");
    if (current.cold_segments != initial.cold_segments || current.receipt_count() != initial.receipt_count())
        detail::invalid("receipt compaction source catalog mismatch");
    detail::verify_all_receipts(root, current, stop);
    if (!changed)
        return {current.id, {current.id, current.receipt_count(), current.receipt_limit}, before, before, 0};

    std::vector<std::string> replacements;
    replacements.reserve(groups.size());
    for (const auto& group : groups) {
        detail::check_read_stop(stop);
        if (group.sources.size() > 1) {
            const auto rows = read_rows(group);
            cold::verify_exact(root, group.output, current.id, rows, stop);
        }
        replacements.push_back(group.output);
    }
    current.cold_segments = std::move(replacements);
    detail::verify_all_receipts(root, current, stop);
    const auto previous = current.id;
    current.id = detail::dataset_id();
    WriteReceiptSegmentCompaction result{previous,
        {current.id, current.receipt_count(), current.receipt_limit}, before, current.cold_segments.size(), merged};
    detail::check_read_stop(stop);
    detail::publish_dataset_head(path, current, lock.parent_fd());
    return result;
}

namespace {

DatasetStore::WriteReceiptUsage set_write_receipt_limit_impl(
    const std::filesystem::path& directory, std::size_t limit,
    std::optional<std::string_view> expected_version) {
    detail::checked_receipt_limit(limit);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    const auto path = root / "HEAD";
    const detail::SnapshotWriterLock lock(path);
    auto head = detail::read_pinned_dataset(root, reader);
    // This exact HEAD is observed while holding the same publication lock
    // as recorded writes. A stale request must not accept even a same-limit
    // no-op or stage receipt pages.
    if (expected_version && head.id != *expected_version)
        throw StaleDatasetVersion("receipt quota version is stale");
    if (head.receipt_limit == limit) return {head.id, head.receipt_count(), head.receipt_limit};
    if (!head.vacuumable) throw std::runtime_error("changing receipt quota requires a permanent reader lock");
    if (!head.receipts.empty()) {
        detail::page_inline_receipts(root, head);
        if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync receipt pages before changing quota");
    }
    head.receipt_limit = limit;
    head.id = detail::dataset_id();
    detail::publish_dataset_head(path, head, lock.parent_fd());
    return {head.id, head.receipt_count(), head.receipt_limit};
}


} // namespace

DatasetStore::WriteReceiptUsage DatasetStore::set_write_receipt_limit(
    const std::filesystem::path& directory, std::size_t limit) {
    return set_write_receipt_limit_impl(directory, limit, std::nullopt);
}

DatasetStore::WriteReceiptUsage DatasetStore::set_write_receipt_limit_at(
    const std::filesystem::path& directory, std::size_t limit, std::string_view expected_version) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty receipt quota catalog version");
    return set_write_receipt_limit_impl(directory, limit, expected_version);
}

std::string DatasetStore::committed_version(const std::filesystem::path& directory) {
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    return detail::read_pinned_dataset(root, reader).id;
}

DatasetStore::RetrievalChanges DatasetStore::retrieval_changes(
    const std::filesystem::path& directory, std::string_view graph, std::string_view predicate,
    std::string_view prior, std::optional<std::string_view> version) {
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    const auto head = detail::read_pinned_dataset(root, reader);
    if (version && *version != head.id) throw StaleDatasetVersion("dataset changed while preparing the index");
    const auto entry = head.graphs.find(detail::graph_name(graph));
    if (entry == head.graphs.end()) throw std::invalid_argument("index graph no longer exists; rebuild the index");
    const auto& source = entry->second;
    RetrievalChanges result{head.id, source.base + '\n' + detail::identity_generation(source.identity) + '\n' +
                                     source.blanks.origin + '\n' + source.blanks.escape + '\n', {}};
    std::size_t covered = 0;
    bool matching = prior.empty() || result.coverage == prior;
    for (std::size_t i = 0; i < source.segments.size(); ++i) {
        result.coverage += source.segments[i] + '\n';
        if (!matching && result.coverage == prior) {
            matching = true;
            covered = i + 1;
        }
    }
    if (prior.empty()) return result;
    if (!matching) throw StaleDatasetVersion("committed index WAL prefix changed; rebuild the index");

    detail::Journal tail{root, detail::identity_generation(source.identity), source.identity, {}};
    std::size_t remaining_bytes = 8U << 20;
    for (auto i = covered; i < source.segments.size(); ++i) {
        const auto path = root / source.segments[i];
        const auto size = detail::catalogue_bytes(path);
        if (size > remaining_bytes) throw std::length_error("index refresh WAL suffix exceeds 8 MiB; rebuild the index");
        remaining_bytes -= size;
        tail.segments.emplace(i + 1, path);
    }
    std::set<std::string> dirty;
    detail::replay_journal(tail, [&](std::istream& input, Store::Edit, bool, std::uint64_t) {
        detail::parse_triples(input, [&](const detail::LexicalTriple& triple) {
            if (!predicate.empty() && triple[1] != predicate) return;
            if (triple[0].starts_with("_:"))
                throw StaleDatasetVersion("changed blank-node subject requires an index rebuild");
            dirty.insert(triple[0]);
            if (dirty.size() > 10000) throw std::length_error("index refresh exceeds 10000 subjects; rebuild the index");
        });
    });
    result.subjects.assign(dirty.begin(), dirty.end());
    return result;
}

std::vector<std::string> DatasetStore::list_graphs(const std::filesystem::path& directory) {
    return list_graphs(directory, {});
}

std::vector<std::string> DatasetStore::list_graphs(const std::filesystem::path& directory, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto head = detail::read_pinned_dataset(root, reader, stop);
    std::vector<std::string> names;
    names.reserve(head.graphs.size());
    for (const auto& [name, entry] : head.graphs) {
        detail::check_read_stop(stop);
        names.push_back(name);
    }
    detail::check_read_stop(stop);
    return names;
}

DatasetStore::GraphPage DatasetStore::list_graph_page(const std::filesystem::path& directory,
                                                        std::size_t offset, std::size_t limit,
                                                        std::optional<std::string_view> expected_version) {
    return list_graph_page(directory, offset, limit, expected_version, {});
}

DatasetStore::GraphPage DatasetStore::list_graph_page(const std::filesystem::path& directory,
    std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version, std::stop_token stop) {
    return list_graph_page_impl(directory, offset, limit, expected_version, nullptr, nullptr, stop);
}

DatasetStore::GraphWalPage DatasetStore::list_graph_wal_page(const std::filesystem::path& directory,
    std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version) {
    return list_graph_wal_page(directory, offset, limit, expected_version, {});
}

DatasetStore::GraphWalPage DatasetStore::list_graph_wal_page(const std::filesystem::path& directory,
    std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version, std::stop_token stop) {
    GraphWalPage result;
    result.page = list_graph_page_impl(directory, offset, limit, expected_version, &result.wal_segments, nullptr, stop);
    return result;
}

DatasetStore::GraphWalSizePage DatasetStore::list_graph_wal_size_page(
    const std::filesystem::path& directory, std::size_t offset, std::size_t limit,
    std::optional<std::string_view> expected_version) {
    return list_graph_wal_size_page(directory, offset, limit, expected_version, {});
}

DatasetStore::GraphWalSizePage DatasetStore::list_graph_wal_size_page(
    const std::filesystem::path& directory, std::size_t offset, std::size_t limit,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    GraphWalSizePage result;
    result.catalog.page = list_graph_page_impl(directory, offset, limit, expected_version,
                                               &result.catalog.wal_segments, &result.wal_logical_bytes, stop);
    return result;
}

DatasetStore::GraphPage DatasetStore::list_graph_page_impl(const std::filesystem::path& directory,
    std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version,
    std::vector<std::size_t>* wal_segments, std::vector<std::uint64_t>* wal_bytes, std::stop_token stop) {
    detail::check_read_stop(stop);
    if (limit == 0 || limit > max_graph_page)
        throw std::invalid_argument("graph page limit must be 1..100");
    if (offset != 0 && !expected_version)
        throw std::invalid_argument("graph page offset requires a dataset version");
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; restart graph listing");
    GraphPage page{std::move(head.id), {}, {}};
    detail::check_read_stop(stop);
    if (offset >= head.graphs.size()) return page;
    const auto count = std::min(limit, head.graphs.size() - offset);
    auto it = head.graphs.begin();
    for (std::size_t skipped = 0; skipped < offset; ++skipped, ++it)
        if (skipped % 1024 == 0) detail::check_read_stop(stop);
    page.names.reserve(count);
    if (wal_segments) wal_segments->reserve(count);
    std::optional<detail::Descriptor> directory_fd;
    if (wal_bytes) {
        wal_bytes->reserve(count);
        directory_fd.emplace(::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC), "open dataset directory");
    }
    for (std::size_t n = 0; n < count; ++n, ++it) {
        detail::check_read_stop(stop);
        page.names.push_back(it->first);
        if (wal_segments) wal_segments->push_back(it->second.segments.size());
        if (wal_bytes) {
            std::uint64_t total = 0;
            for (const auto& name : it->second.segments) {
                detail::check_read_stop(stop);
                struct stat info{};
                if (::fstatat(directory_fd->get(), name.c_str(), &info, AT_SYMLINK_NOFOLLOW) != 0)
                    detail::io_error("stat active WAL segment");
                if (!S_ISREG(info.st_mode) || info.st_size < 0)
                    throw std::runtime_error("active WAL segment must be a regular file");
                const auto size = static_cast<std::uint64_t>(info.st_size);
                if (size > std::numeric_limits<std::uint64_t>::max() - total)
                    throw std::runtime_error("active WAL byte count overflow");
                total += size;
                detail::observe_recovery_stage(detail::RecoveryStage::DatasetGraphListWalStat);
                detail::check_read_stop(stop);
            }
            wal_bytes->push_back(total);
        }
    }
    if (it != head.graphs.end()) page.next_offset = offset + count;
    detail::check_read_stop(stop);
    return page;
}

std::vector<DatasetStore::GraphInfo> DatasetStore::info(const std::filesystem::path& directory) {
    return info_versioned(directory).graphs;
}

DatasetStore::VersionedInfo DatasetStore::info_versioned(const std::filesystem::path& directory,
    std::optional<std::string_view> expected_version, std::size_t graph_workspace) {
    return info_versioned(directory, expected_version, graph_workspace, {});
}

DatasetStore::VersionedInfo DatasetStore::info_versioned(const std::filesystem::path& directory,
    std::optional<std::string_view> expected_version, std::size_t graph_workspace, std::stop_token stop) {
    detail::check_read_stop(stop);
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for dataset info");
    std::vector<GraphInfo> graphs;
    graphs.reserve(head.graphs.size());
    for (const auto& [name, entry] : head.graphs) {
        detail::check_read_stop(stop);
        // A count needs exact replay but not freshly built query postings
        // or a previously cached advisory statistics sidecar.
        const auto graph = detail::open_dataset_graph(root, entry, detail::Snapshot::Access::Edit, graph_workspace, stop);
        graphs.push_back({name, graph.size(), entry.segments.size()});
    }
    detail::check_read_stop(stop);
    return {std::move(head.id), std::move(graphs)};
}

DatasetStore::ScopedGraphInfo DatasetStore::info_graph(const std::filesystem::path& directory,
    std::string_view graph, std::optional<std::string_view> expected_version, std::size_t graph_workspace) {
    return info_graph(directory, graph, expected_version, graph_workspace, {});
}

DatasetStore::ScopedGraphInfo DatasetStore::info_graph(const std::filesystem::path& directory,
    std::string_view graph, std::optional<std::string_view> expected_version, std::size_t graph_workspace,
    std::stop_token stop) {
    detail::check_read_stop(stop);
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph read workspace must be at least 65536 bytes");
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for graph info");
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    // Count the selected graph with its committed WAL; catalog listing alone
    // cannot supply a post-replay triple count.
    const auto& [name, entry] = *found;
    const auto view = detail::open_dataset_graph(root, entry, detail::Snapshot::Access::Edit, graph_workspace, stop);
    detail::check_read_stop(stop);
    return {std::move(head.id), {name, view.size(), entry.segments.size()}};
}

DatasetStore::Health DatasetStore::health(const std::filesystem::path& directory) {
    return health_versioned(directory).counts;
}

DatasetStore::VersionedHealth DatasetStore::health_versioned(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version) {
    return health_versioned(directory, expected_version, {});
}

DatasetStore::VersionedHealth DatasetStore::health_versioned(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version, std::stop_token stop) {
    return health_with_receipt_usage(directory, expected_version, stop).health;
}

DatasetStore::HealthReceiptUsage DatasetStore::health_with_receipt_usage(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version, std::stop_token stop) {
    return health_with_receipt_headroom(directory, expected_version, stop).active;
}

DatasetStore::HealthReceiptHeadroom DatasetStore::health_with_receipt_headroom(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for dataset health");
    Health result{head.graphs.size(), head.graphs.size() - 1, 0};
    for (const auto& [name, entry] : head.graphs) {
        detail::check_dataset_graph_metadata(root, entry, stop);
        if (entry.segments.size() > std::numeric_limits<std::size_t>::max() - result.wal_segments) {
            throw std::length_error("dataset WAL segment count overflow");
        }
        result.wal_segments += entry.segments.size();
    }
    detail::check_read_stop(stop);
    return {{{head.id, result}, {std::move(head.id), head.receipt_count(), head.receipt_limit}},
            head.cold_segments.size(), detail::receipt_archive::max_segments};
}

DatasetStore::GraphHealth DatasetStore::health_graph(const std::filesystem::path& directory,
                                                     std::string_view graph,
                                                     std::optional<std::string_view> expected_version) {
    return health_graph(directory, graph, expected_version, {});
}

DatasetStore::GraphHealth DatasetStore::health_graph(const std::filesystem::path& directory,
    std::string_view graph, std::optional<std::string_view> expected_version, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for graph health");
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    const auto& [name, entry] = *found;
    // Exactly the whole-dataset probe's checks, limited to the selected graph.
    // Keep the pin across header verification; no payloads or WAL rows are replayed.
    detail::check_dataset_graph_metadata(root, entry, stop);
    detail::check_read_stop(stop);
    return {std::move(head.id), name, entry.segments.size()};
}

std::size_t DatasetStore::analyze(const std::filesystem::path& directory) {
    const auto root = std::filesystem::canonical(directory);
    // Serialize publication against writers and maintenance while calculating
    // from a single catalog. Already-captured readers do not take this lock.
    const detail::SnapshotWriterLock lock(root / "HEAD", LOCK_SH);
    const detail::DatasetReaderLock reader(root);
    const auto head = detail::read_pinned_dataset(root, reader);
    std::size_t total = 0;
    for (const auto& [name, entry] : head.graphs) {
        const auto count = detail::save_dataset_graph_statistics(root, entry, head.vacuumable, lock.parent_fd());
        if (count > std::numeric_limits<std::size_t>::max() - total)
            throw std::length_error("dataset predicate statistics count overflow");
        total += count;
    }
    return total;
}

DatasetStore::AnalyzeGraphResult DatasetStore::analyze_graph(const std::filesystem::path& directory,
                                                                 std::string_view graph,
                                                                 std::optional<std::string_view> expected_version) {
    return analyze_graph(directory, graph, expected_version, {});
}

DatasetStore::AnalyzeGraphResult DatasetStore::analyze_graph(const std::filesystem::path& directory,
    std::string_view graph, std::optional<std::string_view> expected_version, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    // Keep the same lock order as whole-dataset analyze: the catalog cannot
    // change between computing the statistics and publishing the sidecar.
    const detail::SnapshotWriterLock lock(root / "HEAD", LOCK_SH, {}, stop);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for analysis");
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    const auto count = detail::save_dataset_graph_statistics(root, found->second, head.vacuumable, lock.parent_fd(), stop);
    return {std::move(head.id), count};
}

std::optional<DatasetStore::AnalyzeGraphResult> DatasetStore::analyze_graph_yielding(
    const std::filesystem::path& directory, std::string_view graph,
    std::optional<std::string_view> expected_version) {
    return analyze_graph_yielding(directory, graph, expected_version, {});
}

std::optional<DatasetStore::AnalyzeGraphResult> DatasetStore::analyze_graph_yielding(
    const std::filesystem::path& directory, std::string_view graph,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    return analyze_graph_yielding(directory, graph, expected_version, 0, stop);
}

std::optional<DatasetStore::AnalyzeGraphResult> DatasetStore::analyze_graph_yielding(
    const std::filesystem::path& directory, std::string_view graph,
    std::optional<std::string_view> expected_version, std::size_t graph_workspace, std::stop_token stop) {
    detail::check_read_stop(stop);
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("managed graph statistics workspace must be at least 65536 bytes");
    const auto root = std::filesystem::canonical(directory);
    // Protect the immutable input generation against reclamation, but allow
    // ordinary catalog writers while preparing and syncing statistics.
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for analysis");
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    const auto& entry = found->second;
    const auto base = detail::dataset_base(root, entry);
    auto journal = detail::dataset_journal(root, entry, graph_workspace, stop);
    const auto view = graph_workspace ? detail::Snapshot::open_disk(base, graph_workspace, journal, stop) :
        detail::Snapshot::recover(base, journal, detail::Snapshot::Access::Query, stop);
    detail::scope_dataset_statistics(journal, entry);
    detail::TemporaryPath staged(root, head.vacuumable ? detail::identity_generation(entry.identity) : std::string{});
    const auto count = detail::Snapshot::stage_statistics(view, journal, staged, stop);
    detail::observe_recovery_stage(detail::RecoveryStage::DatasetStatisticsStaged);

    // Never wait for the publication lock while holding the reader pin:
    // vacuum may own that lock while waiting for readers to leave.
    using Lock = detail::SnapshotWriterLock;
    detail::check_read_stop(stop);
    const Lock lock(root / "HEAD", LOCK_SH, {}, stop, Lock::Wait::Try);
    detail::check_read_stop(stop);
    if (!lock.locked()) return std::nullopt;
    const auto current = detail::read_pinned_dataset(root, reader, stop);
    if (current.id != head.id)
        throw StaleDatasetVersion("dataset changed; discard staged graph statistics");
    detail::observe_recovery_stage(detail::RecoveryStage::DatasetStatisticsBeforePublish);
    detail::check_read_stop(stop);
    staged.replace(base.string() + ".stats");
    if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync predicate statistics");
    return AnalyzeGraphResult{std::move(head.id), count};
}

std::size_t DatasetStore::verify(const std::filesystem::path& directory) {
    return verify_versioned(directory).graphs;
}

DatasetStore::VerificationResult DatasetStore::verify_versioned(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version) {
    return verify_versioned(directory, expected_version, {});
}

DatasetStore::VerificationResult DatasetStore::verify_versioned(
    const std::filesystem::path& directory, std::optional<std::string_view> expected_version,
    std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for verification");
    // Keep the reader pin through full index verification and WAL replay.
    // A writer may publish a newer catalog, but vacuum cannot retire this one.
    detail::verify_all_receipts(root, head, stop);
    for (const auto& [name, entry] : head.graphs) {
        detail::check_read_stop(stop);
        if (entry.identity.backup()) detail::invalid("unexpected backup snapshot in managed dataset");
        (void)detail::verified_dataset_graph_count(root, entry, stop);
    }
    detail::check_read_stop(stop);
    return {std::move(head.id), head.graphs.size()};
}

std::string DatasetStore::verify_graph(const std::filesystem::path& directory, std::string_view graph,
                                       std::optional<std::string_view> expected_version) {
    return verify_graph(directory, graph, expected_version, {});
}

std::string DatasetStore::verify_graph(const std::filesystem::path& directory, std::string_view graph,
                                       std::optional<std::string_view> expected_version, std::stop_token stop) {
    return verify_graph_with_count(directory, graph, expected_version, stop).version;
}

DatasetStore::GraphVerification DatasetStore::verify_graph_with_count(
    const std::filesystem::path& directory, std::string_view graph,
    std::optional<std::string_view> expected_version, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
    auto head = detail::read_pinned_dataset(root, reader, stop);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for verification");
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown scoped graph");
    const auto& entry = found->second;
    if (entry.identity.backup()) detail::invalid("unexpected backup snapshot in managed dataset");
    // Keep the reader pin until integrity checking and replay finish, so vacuum
    // cannot reclaim any component of this published generation mid-check.
    const auto count = detail::verified_dataset_graph_count(root, entry, stop);
    detail::check_read_stop(stop);
    return {std::move(head.id), count};
}

std::size_t DatasetStore::verify_backup(const std::filesystem::path& backup) {
    return verify_backup_archive(backup).graphs;
}

std::string DatasetStore::verify_backup_graph(const std::filesystem::path& backup, std::string_view graph,
    std::optional<std::string_view> expected_archive_id) {
    return verify_backup_graph(backup, graph, expected_archive_id, {});
}

std::string DatasetStore::verify_backup_graph(const std::filesystem::path& backup, std::string_view graph,
    std::optional<std::string_view> expected_archive_id, std::stop_token stop) {
    return verify_backup_graph_with_count(backup, graph, expected_archive_id, stop).archive_id;
}

DatasetStore::BackupGraphVerification DatasetStore::verify_backup_graph_with_count(
    const std::filesystem::path& backup, std::string_view graph,
    std::optional<std::string_view> expected_archive_id, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(backup);
    auto head = detail::read_dataset_backup(root, expected_archive_id, stop);
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown graph in backup archive");
    const auto count = detail::verified_dataset_graph_count(root, found->second, stop);
    detail::check_read_stop(stop);
    return {std::move(head.id), count};
}

Store DatasetStore::open_backup_graph(const std::filesystem::path& backup, std::string_view graph,
    std::optional<std::string_view> expected_archive_id) {
    return open_backup_graph(backup, graph, expected_archive_id, {});
}

Store DatasetStore::open_backup_graph(const std::filesystem::path& backup, std::string_view graph,
    std::optional<std::string_view> expected_archive_id, std::stop_token stop) {
    detail::check_read_stop(stop);
    const auto root = std::filesystem::canonical(backup);
    const auto head = detail::read_dataset_backup(root, expected_archive_id, stop);
    const auto found = head.graphs.find(detail::graph_name(graph));
    if (found == head.graphs.end()) throw std::invalid_argument("unknown graph in backup archive");
    auto view = std::make_shared<detail::Graph>(detail::verified_dataset_graph(root, found->second, stop));
    detail::Snapshot::expose_dataset_blanks(*view, found->second.blanks);
    detail::check_read_stop(stop);
    return Store(std::move(view));
}

DatasetStore::BackupGraphPage DatasetStore::list_backup_graph_page(const std::filesystem::path& backup,
    std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_archive_id) {
    if (limit == 0 || limit > max_graph_page)
        throw std::invalid_argument("backup graph page limit must be 1..100");
    if (offset != 0 && (!expected_archive_id || expected_archive_id->empty()))
        throw std::invalid_argument("backup graph page offset requires an archive ID");
    const auto root = std::filesystem::canonical(backup);
    auto head = detail::read_dataset_backup(root, expected_archive_id);
    BackupGraphPage page{std::move(head.id), {}, {}};
    if (offset >= head.graphs.size()) return page;
    const auto count = std::min(limit, head.graphs.size() - offset);
    auto it = head.graphs.begin();
    std::advance(it, offset);
    page.names.reserve(count);
    for (std::size_t n = 0; n < count; ++n, ++it) page.names.push_back(it->first);
    if (it != head.graphs.end()) page.next_offset = offset + count;
    return page;
}

DatasetStore::BackupArchiveVerification DatasetStore::verify_backup_archive(
    const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id) {
    return verify_backup_receipt_usage(backup, expected_archive_id).archive;
}

DatasetStore::BackupArchiveReceiptUsage DatasetStore::verify_backup_receipt_usage(
    const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id) {
    return verify_backup_receipt_usage(backup, expected_archive_id, {});
}

DatasetStore::BackupArchiveReceiptUsage DatasetStore::verify_backup_receipt_usage(
    const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id, std::stop_token stop) {
    return verify_backup_receipt_usage_for_limit(backup, detail::default_receipt_limit, expected_archive_id, stop);
}

namespace {

DatasetStore::BackupArchiveReceiptUsage verify_backup_contents(const std::filesystem::path& backup,
    std::size_t restore_limit, std::optional<std::string_view> expected_archive_id,
    std::vector<DatasetStore::GraphInfo>* counts, std::stop_token stop) {
    detail::check_read_stop(stop);
    detail::checked_receipt_limit(restore_limit);
    const auto root = std::filesystem::canonical(backup);
    auto head = detail::read_dataset_backup(root, expected_archive_id, stop);
    detail::verify_all_receipts(root, head, stop);
    if (counts) counts->reserve(head.graphs.size());
    for (const auto& [name, entry] : head.graphs) {
        const auto count = detail::verified_dataset_graph_count(root, entry, stop);
        if (counts) counts->push_back({name, count, 0});
    }
    detail::check_read_stop(stop);
    // The ID alone does not verify component integrity.
    return {{std::move(head.id), head.graphs.size()}, head.receipt_count(), restore_limit};
}

}  // namespace

DatasetStore::BackupArchiveReceiptUsage DatasetStore::verify_backup_receipt_usage_for_limit(
    const std::filesystem::path& backup, std::size_t restore_limit,
    std::optional<std::string_view> expected_archive_id) {
    return verify_backup_receipt_usage_for_limit(backup, restore_limit, expected_archive_id, {});
}

DatasetStore::BackupArchiveReceiptUsage DatasetStore::verify_backup_receipt_usage_for_limit(
    const std::filesystem::path& backup, std::size_t restore_limit,
    std::optional<std::string_view> expected_archive_id, std::stop_token stop) {
    return verify_backup_contents(backup, restore_limit, expected_archive_id, nullptr, stop);
}

DatasetStore::BackupInventory DatasetStore::verify_backup_inventory(const std::filesystem::path& backup,
    std::optional<std::string_view> expected_archive_id, std::optional<std::size_t> restore_limit) {
    return verify_backup_inventory(backup, expected_archive_id, restore_limit, {});
}

DatasetStore::BackupInventory DatasetStore::verify_backup_inventory(const std::filesystem::path& backup,
    std::optional<std::string_view> expected_archive_id, std::optional<std::size_t> restore_limit,
    std::stop_token stop) {
    std::vector<GraphInfo> graphs;
    auto usage = verify_backup_contents(backup, restore_limit.value_or(detail::default_receipt_limit),
                                        expected_archive_id, &graphs, stop);
    return {std::move(usage), std::move(graphs)};
}

std::size_t DatasetStore::vacuum(const std::filesystem::path& directory) {
    return vacuum(directory, {});
}

namespace {

// Cooperating writers publish new immutable components by rename, never
// modifying committed files. A metadata identity also detects supported
// sidecar replacements and conservatively rejects other same-size edits.
struct VacuumFileIdentity {
    dev_t device;
    ino_t inode;
    mode_t mode;
    off_t bytes;
    time_t changed_seconds, modified_seconds;
    long changed_nanoseconds, modified_nanoseconds;
    bool operator==(const VacuumFileIdentity&) const = default;
};

std::optional<VacuumFileIdentity> vacuum_file_identity(int directory_fd, const std::string& name) {
    struct stat info {};
    if (::fstatat(directory_fd, name.c_str(), &info, AT_SYMLINK_NOFOLLOW) != 0) {
        if (errno == ENOENT) return std::nullopt;
        detail::io_error("stat prepared vacuum component");
    }
    if (!S_ISREG(info.st_mode)) throw std::runtime_error("unsafe prepared vacuum component");
#ifdef __APPLE__
    const auto& changed = info.st_ctimespec;
    const auto& modified = info.st_mtimespec;
#else
    const auto& changed = info.st_ctim;
    const auto& modified = info.st_mtim;
#endif
    return VacuumFileIdentity{info.st_dev, info.st_ino, info.st_mode, info.st_size,
        changed.tv_sec, modified.tv_sec, changed.tv_nsec, modified.tv_nsec};
}

bool same_vacuum_directory(int prepared, int locked) {
    struct stat first {}, second {};
    if (::fstat(prepared, &first) != 0 || ::fstat(locked, &second) != 0)
        detail::io_error("stat prepared vacuum directory");
    return first.st_dev == second.st_dev && first.st_ino == second.st_ino;
}

bool vacuum_lock_busy(const std::system_error& error) {
    return error.code() == std::errc::operation_would_block ||
           error.code() == std::errc::resource_unavailable_try_again;
}

} // namespace

std::size_t DatasetStore::vacuum(const std::filesystem::path& directory,
                                const std::function<void(const VacuumProgress&)>& observer) {
    return vacuum_with_policy(directory, VacuumPolicy::VerifyUnderExclusiveLocks, observer).removed_files;
}

DatasetStore::VacuumResult DatasetStore::vacuum_with_policy(
    const std::filesystem::path& directory, VacuumPolicy policy,
    const std::function<void(const VacuumProgress&)>& observer) {
    return vacuum_impl(directory, policy, observer, std::nullopt);
}

DatasetStore::VacuumResult DatasetStore::vacuum_at(
    const std::filesystem::path& directory, std::string_view expected_version, VacuumPolicy policy,
    const std::function<void(const VacuumProgress&)>& observer) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty vacuum catalog version");
    return vacuum_impl(directory, policy, observer, expected_version);
}

DatasetStore::VacuumPreview DatasetStore::preview_vacuum(
    const std::filesystem::path& directory, VacuumPolicy policy,
    std::optional<std::string_view> expected_version,
    const std::function<void(const VacuumProgress&)>& observer) {
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty vacuum catalog version");
    VacuumPreview preview;
    preview.deferred = vacuum_impl(directory, policy, observer, expected_version, &preview).deferred;
    return preview;
}

DatasetStore::VacuumResult DatasetStore::vacuum_cold_at(
    const std::filesystem::path& directory, std::string_view expected_version, VacuumPolicy policy,
    const std::function<void(const VacuumProgress&)>& observer) {
    if (expected_version.empty()) throw std::invalid_argument("cold vacuum requires a nonempty exact catalog version");
    return vacuum_impl(directory, policy, observer, expected_version, nullptr, true);
}

DatasetStore::VacuumPreview DatasetStore::preview_vacuum_cold_at(
    const std::filesystem::path& directory, std::string_view expected_version, VacuumPolicy policy,
    const std::function<void(const VacuumProgress&)>& observer) {
    if (expected_version.empty()) throw std::invalid_argument("cold vacuum requires a nonempty exact catalog version");
    VacuumPreview preview;
    preview.deferred = vacuum_impl(directory, policy, observer, expected_version, &preview, true).deferred;
    return preview;
}

DatasetStore::VacuumResult DatasetStore::vacuum_impl(
    const std::filesystem::path& directory, VacuumPolicy policy,
    const std::function<void(const VacuumProgress&)>& observer,
    std::optional<std::string_view> expected_version, VacuumPreview* preview, bool reclaim_cold) {
    using Phase = VacuumProgress::Phase;
    bool reporting = static_cast<bool>(observer);
    std::size_t verified = 0, total = 0;
    const auto notify = [&](Phase phase, std::size_t removed = 0, std::string_view graph = {}) {
        if (!reporting) return;
        try {
            observer({phase, verified, total, removed, graph});
        } catch (...) {
            reporting = false;
        }
    };
    const auto root = std::filesystem::canonical(directory);
    struct Plan {
        std::string version;
        std::set<std::string> live, graph_ids;
        std::map<std::string, std::optional<VacuumFileIdentity>> identities;
        bool has_graph_owners = false;
    };
    const auto prepare = [&](const detail::DatasetReaderLock& reader, int directory_fd) {
        Plan plan;
        const auto track = [&](const std::string& name, bool required) {
            if (directory_fd < 0 || plan.identities.contains(name)) return;
            const auto identity = vacuum_file_identity(directory_fd, name);
            if (required && !identity) throw std::runtime_error("missing prepared vacuum component");
            plan.identities.emplace(name, identity);
        };
        // Record HEAD before opening it: publishing a new HEAD during capture
        // cannot accidentally authorize cleanup for some other generation.
        track("HEAD", true);
        track("READERS", true);
        track("GRAPH-OWNERS", false);
        const auto head = detail::read_pinned_dataset(root, reader);
        if (expected_version && head.id != *expected_version)
            throw StaleDatasetVersion("dataset changed; choose a current version for vacuum");
        if (!head.vacuumable)
            throw std::runtime_error("vacuum requires a permanent reader lock; use dataset-backup and dataset-restore to migrate");
        if (reclaim_cold && (!head.require_fenced_receipts || !reader.present()))
            throw std::runtime_error("cold vacuum requires a protected live catalog");
        plan.version = head.id;
        total = head.graphs.size();
        // All identities must precede validation, not just the final unlink.
        for (const auto& [name, entry] : head.graphs) {
            track(entry.base, true);
            track(entry.base + ".stats", false);
            for (const auto& segment : entry.segments) track(segment, true);
            plan.graph_ids.insert(detail::graph_id(entry.identity));
            plan.live.insert(entry.base);
            plan.live.insert(entry.base + ".stats");
            plan.live.insert(entry.segments.begin(), entry.segments.end());
        }
        for (const auto& ref : head.receipt_pages) {
            const auto filename = detail::receipt_filename(head, ref.checksum);
            track(filename, true);
            plan.live.insert(filename);
            (void)detail::load_receipt_page(root, head, ref);
        }
        // Track every referenced immutable cold object, including shared
        // leaves. The explicit cold option may reclaim only unreferenced
        // digest-verified components under the final exclusive locks.
        for (const auto& digest : head.cold_segments) {
            const auto filename = detail::receipt_archive::manifest_path(root, digest).filename().string();
            track(filename, true);
            plan.live.insert(filename);
            const auto manifest = detail::receipt_archive::read_manifest(root, digest);
            for (const auto& ref : manifest.pages) {
                const auto leaf = detail::receipt_archive::leaf_path(root, ref.checksum).filename().string();
                track(leaf, true);
                plan.live.insert(leaf);
            }
        }
        detail::verify_all_receipts(root, head);
        notify(Phase::Verifying);
        for (const auto& [name, entry] : head.graphs) {
            (void)detail::verified_dataset_graph_count(root, entry);
            ++verified;
            notify(Phase::GraphVerified, 0, name);
        }
        const auto owners = detail::read_graph_owners(root, head.graphs.at("").identity);
        plan.has_graph_owners = !owners.empty();
        for (const auto& [high, low] : owners)
            plan.graph_ids.insert(detail::graph_id({high, low, 1}));
        return plan;
    };
    const auto identities_match = [](const Plan& plan, int fd) {
        return std::all_of(plan.identities.begin(), plan.identities.end(), [&](const auto& item) {
            return vacuum_file_identity(fd, item.first) == item.second;
        });
    };
    const auto reclaim = [&](const Plan& plan, const detail::SnapshotWriterLock& writer) {
        if (reclaim_cold) {
            const detail::Descriptor current_directory(
                ::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW), "open current vacuum directory");
            if (!same_vacuum_directory(current_directory.get(), writer.parent_fd()) ||
                !identities_match(plan, writer.parent_fd()))
                throw std::runtime_error("cold vacuum directory or verified catalog was replaced");
        }
        if (preview) {
            notify(Phase::Previewing);
            const auto files = detail::inspect_reclaimable_dataset_files(
                writer.parent_fd(), plan.graph_ids, plan.live, reclaim_cold);
            *preview = {plan.version, files.count, files.logical_bytes, plan.has_graph_owners, false,
                        files.cold_files, files.cold_logical_bytes, files.cold_unverified};
            notify(Phase::PreviewComplete);
            return VacuumResult{};
        }
        notify(Phase::Reclaiming);
        std::function<void(std::size_t)> on_unlinked;
        if (reporting) on_unlinked = [&](std::size_t count) { notify(Phase::FilesUnlinked, count); };
        const auto removed = detail::reclaim_dataset_files(
            writer.parent_fd(), plan.graph_ids, plan.live, on_unlinked, reclaim_cold);
        // Obsolete graph owners are no longer needed after the removals are durable.
        if (plan.has_graph_owners) {
            if (::unlinkat(writer.parent_fd(), "GRAPH-OWNERS", 0) != 0) detail::io_error("remove dataset graph ownership file");
            if (::fsync(writer.parent_fd()) != 0) detail::io_error("sync vacuumed dataset graph ownership file");
        }
        notify(Phase::Complete, removed);
        return VacuumResult{removed, false};
    };

    if (policy == VacuumPolicy::VerifyUnderExclusiveLocks) {
        notify(Phase::WaitingForWriter);
        const detail::SnapshotWriterLock writer(root / "HEAD");
        notify(Phase::CheckingReaders);
        const detail::DatasetReaderLock readers(root, detail::DatasetReaderLock::Mode::Vacuum);
        return reclaim(prepare(readers, reclaim_cold ? writer.parent_fd() : -1), writer);
    }

    const auto deferred = [&]() {
        notify(Phase::Deferred);
        return VacuumResult{0, true};
    };
    const detail::Descriptor prepared_directory(
        ::open(root.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC), "open prepared vacuum directory");
    Plan plan;
    {
        // Preserve the captured files, but allow concurrent commits. Never
        // upgrade this lock while acquiring the writer lock (reverse order).
        const detail::DatasetReaderLock pin(root);
        plan = prepare(pin, prepared_directory.get());
        if (!identities_match(plan, prepared_directory.get())) return deferred();
    }
    notify(Phase::Prepared);
    notify(Phase::WaitingForWriter);
    std::optional<detail::SnapshotWriterLock> writer;
    try {
        writer.emplace(root / "HEAD", LOCK_EX | LOCK_NB);
    } catch (const std::system_error& error) {
        if (vacuum_lock_busy(error)) return deferred();
        throw;
    }
    notify(Phase::CheckingReaders);
    std::optional<detail::DatasetReaderLock> readers;
    try {
        readers.emplace(root, detail::DatasetReaderLock::Mode::Vacuum);
    } catch (const std::system_error& error) {
        if (vacuum_lock_busy(error)) return deferred();
        throw;
    }
    const auto fd = writer->parent_fd();
    if (!same_vacuum_directory(prepared_directory.get(), fd) || !identities_match(plan, fd)) return deferred();
    const auto current = detail::read_pinned_dataset(root, *readers);
    if (!current.vacuumable || current.id != plan.version) return deferred();
    return reclaim(plan, *writer);
}

std::size_t DatasetStore::checkpoint(const std::filesystem::path& directory, std::size_t graph_workspace) {
    return checkpoint(directory, graph_workspace, {});
}

std::size_t DatasetStore::checkpoint(const std::filesystem::path& directory, std::size_t graph_workspace,
                                     const std::function<void(const CheckpointProgress&)>& observer) {
    return checkpoint_impl(directory, graph_workspace, observer, nullptr, nullptr);
}

DatasetStore::CheckpointTiming DatasetStore::checkpoint_with_timing(
    const std::filesystem::path& directory, std::size_t graph_workspace,
    const std::function<void(const CheckpointProgress&)>& observer) {
    return checkpoint_with_policy(directory, graph_workspace, CheckpointPolicy::EnsureProgress, observer).timing;
}

DatasetStore::CheckpointResult DatasetStore::checkpoint_with_policy(
    const std::filesystem::path& directory, std::size_t graph_workspace, CheckpointPolicy policy,
    const std::function<void(const CheckpointProgress&)>& observer,
    std::optional<std::string_view> expected_version) {
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    CheckpointResult result;
    const auto start = detail::CheckpointClock::now();
    auto* defer = policy != CheckpointPolicy::EnsureProgress ? &result.deferred : nullptr;
    result.timing.compacted_graphs = checkpoint_impl(directory, graph_workspace, observer, &result.timing, defer, expected_version, {},
        policy == CheckpointPolicy::YieldToWrites);
    result.timing.total_ns = detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
    return result;
}

DatasetStore::CheckpointTiming DatasetStore::checkpoint_at(
    const std::filesystem::path& directory, std::string_view expected_version, std::size_t graph_workspace,
    const std::function<void(const CheckpointProgress&)>& observer) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    CheckpointTiming timing;
    const auto start = detail::CheckpointClock::now();
    timing.compacted_graphs = checkpoint_impl(directory, graph_workspace, observer, &timing, nullptr, expected_version);
    timing.total_ns = detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
    return timing;
}

DatasetStore::CheckpointResult DatasetStore::checkpoint_graph(
    const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
    CheckpointPolicy policy, std::optional<std::string_view> expected_version,
    const std::function<void(const CheckpointProgress&)>& observer) {
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    const auto name = detail::graph_name(graph);
    CheckpointResult result;
    const auto start = detail::CheckpointClock::now();
    auto* defer = policy != CheckpointPolicy::EnsureProgress ? &result.deferred : nullptr;
    result.timing.compacted_graphs = checkpoint_impl(directory, graph_workspace, observer,
        &result.timing, defer, expected_version, name, policy == CheckpointPolicy::YieldToWrites);
    result.timing.total_ns = detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
    return result;
}

DatasetStore::CheckpointPlan DatasetStore::checkpoint_plan(
    const std::filesystem::path& directory, std::size_t minimum_segments,
    std::optional<std::string_view> expected_version, std::optional<std::string_view> graph) {
    if (minimum_segments == 0) throw std::invalid_argument("expected a positive WAL segment threshold");
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    const auto name = graph ? std::optional<std::string>(detail::graph_name(*graph)) : std::nullopt;
    const auto root = std::filesystem::canonical(directory);
    const detail::DatasetReaderLock reader(root);
    const auto captured = detail::read_pinned_dataset(root, reader);
    if (expected_version && *expected_version != captured.id)
        throw StaleDatasetVersion("dataset changed; choose a current version for checkpoint");
    if (name && !captured.graphs.contains(*name))
        throw std::invalid_argument("unknown scoped checkpoint graph");
    CheckpointPlan plan{captured.id, minimum_segments, {}, 0};
    for (const auto& [graph_name, entry] : captured.graphs) {
        if (name && graph_name != *name) continue;
        if (entry.segments.size() >= minimum_segments)
            plan.eligible.emplace_back(graph_name, entry.segments.size());
        else ++plan.skipped_graphs;
    }
    return plan;
}

DatasetStore::CheckpointResult DatasetStore::checkpoint_min_wal_segments(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    CheckpointPolicy policy, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    const std::function<void(const CheckpointProgress&)>& observer) {
    if (minimum_segments == 0) throw std::invalid_argument("expected a positive WAL segment threshold");
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    const auto name = graph ? std::optional<std::string>(detail::graph_name(*graph)) : std::nullopt;
    CheckpointResult result;
    const auto start = detail::CheckpointClock::now();
    auto* defer = policy != CheckpointPolicy::EnsureProgress ? &result.deferred : nullptr;
    result.timing.compacted_graphs = checkpoint_impl(directory, graph_workspace, observer,
        &result.timing, defer, expected_version, name ? std::optional<std::string_view>(*name) : std::nullopt,
        policy == CheckpointPolicy::YieldToWrites, minimum_segments);
    result.timing.total_ns = detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
    return result;
}

DatasetStore::CheckpointResult DatasetStore::checkpoint_interruptible(
    const std::filesystem::path& directory, std::size_t graph_workspace, CheckpointPolicy policy,
    std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::optional<std::size_t> minimum_segments, const std::function<void(const CheckpointProgress&)>& observer,
    std::stop_token stop) {
    if (minimum_segments && *minimum_segments == 0) throw std::invalid_argument("expected a positive WAL segment threshold");
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty checkpoint catalog version");
    const auto name = graph ? std::optional<std::string>(detail::graph_name(*graph)) : std::nullopt;
    CheckpointResult result;
    const auto start = detail::CheckpointClock::now();
    auto* defer = policy != CheckpointPolicy::EnsureProgress ? &result.deferred : nullptr;
    result.timing.compacted_graphs = checkpoint_impl(directory, graph_workspace, observer,
        &result.timing, defer, expected_version, name ? std::optional<std::string_view>(*name) : std::nullopt,
        policy == CheckpointPolicy::YieldToWrites, minimum_segments, stop);
    result.timing.total_ns = detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
    return result;
}

std::size_t DatasetStore::checkpoint_impl(const std::filesystem::path& directory, std::size_t graph_workspace,
                                          const std::function<void(const CheckpointProgress&)>& observer,
                                          CheckpointTiming* timing, bool* defer_on_conflict,
                                          std::optional<std::string_view> expected_version,
                                          std::optional<std::string_view> selected_graph, bool yield_to_writes,
                                          std::optional<std::size_t> minimum_segments, std::stop_token stop) {
    using DiagnosticPhase = detail::CheckpointDiagnosticPhase;
    auto* diagnostic = detail::active_checkpoint_diagnostic;
    detail::checkpoint_phase(DiagnosticPhase::Prepare);
    detail::check_read_stop(stop);
    using Phase = CheckpointProgress::Phase;
    bool reporting = static_cast<bool>(observer);
    const auto notify = [&](Phase phase, std::size_t staged, std::size_t total, std::string_view graph = {}) {
        if (!reporting) return;
        try {
            observer({phase, staged, total, graph});
        } catch (...) {
            reporting = false;  // Progress is advisory, not part of the transaction.
        }
    };
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget) {
        throw std::invalid_argument("dataset checkpoint graph workspace must be at least 65536 bytes");
    }
    const auto root = std::filesystem::canonical(directory);
    const auto path = root / "HEAD";
    const auto require_expected = [&](std::string_view version) {
        if (expected_version && version != *expected_version)
            throw StaleDatasetVersion("dataset changed; choose a current version for checkpoint");
    };
    bool oversized_tail = false, admission_busy = false;
    const auto attempt = [&](bool exclusive) -> std::optional<std::size_t> {
        detail::checkpoint_phase(DiagnosticPhase::Prepare);
        detail::check_read_stop(stop);
        if (diagnostic) ++diagnostic->attempts;
        oversized_tail = false;
        auto* stats = timing ? &timing->attempts[timing->attempt_count++] : nullptr;
        if (stats) stats->locked_rebuild = exclusive;
        Store::CheckpointTiming stage_timing;
        auto* stage_stats = stats ? &stage_timing : nullptr;
        const auto now = [&] { return detail::checkpoint_mark(stage_stats); };
        const auto elapsed = [](auto mark) {
            return detail::checkpoint_elapsed(mark, detail::CheckpointClock::now());
        };
        struct WriterUse {
            CheckpointTiming::Attempt* stats;
            std::optional<detail::SnapshotWriterLock> lock;
            detail::CheckpointClock::time_point acquired{};
            ~WriterUse() {
                if (stats && lock) stats->writer_hold_ns =
                    detail::checkpoint_elapsed(acquired, detail::CheckpointClock::now());
            }
        };
        WriterUse writer{stats, std::nullopt};
        const auto acquire = [&] {
            using Wait = detail::SnapshotWriterLock::Wait;
            detail::checkpoint_phase(DiagnosticPhase::WriterWait);
            const auto waiting = now();
            writer.lock.emplace(path, LOCK_EX, detail::AdmissionDeadline{}, stop,
                                yield_to_writes ? Wait::Try : Wait::Block);
            detail::check_read_stop(stop);
            if (stats) {
                writer.acquired = now();
                stats->writer_wait_ns = detail::checkpoint_elapsed(waiting, writer.acquired);
            }
            if (writer.lock->locked()) return true;
            writer.lock.reset();
            admission_busy = true;
            return false;
        };
        notify(Phase::WaitingForLock, 0, 0);
        if (exclusive && !acquire()) return std::nullopt;
        // Keep both the captured catalog's components and the staged files
        // safe from vacuum. Vacuum takes the writer lock first but *does not
        // wait* for reader pins; this attempt can acquire the writer lock
        // while holding its pin, just like a managed write transaction.
        detail::checkpoint_phase(DiagnosticPhase::CatalogPin);
        const auto pin_start = now();
        const detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, stop);
        const auto captured = detail::read_pinned_dataset(root, reader, stop);
        if (stats) stats->catalog_pin_ns = elapsed(pin_start);
        require_expected(captured.id);
        if (selected_graph && !captured.graphs.contains(std::string(*selected_graph)))
            throw std::invalid_argument("unknown scoped checkpoint graph");
        const auto changed = static_cast<std::size_t>(std::count_if(captured.graphs.begin(), captured.graphs.end(),
            [&](const auto& item) {
                return (!selected_graph || item.first == *selected_graph) &&
                    item.second.segments.size() >= minimum_segments.value_or(1);
            }));
        notify(Phase::Started, 0, changed);
        detail::check_read_stop(stop);
        if (changed == 0) {
            if (expected_version) {
                if (!exclusive && !acquire()) return std::nullopt;
                require_expected(detail::read_pinned_dataset(root, reader, stop).id);
            }
            notify(Phase::Complete, 0, 0);
            return 0;
        }

        struct Replacement {
            const std::string* name; // Lives in the pinned catalog for the whole attempt.
            detail::Identity identity;
            std::unique_ptr<detail::TemporaryPath> temporary;
        };
        std::vector<Replacement> staged;
        staged.reserve(changed);
        for (const auto& [name, entry] : captured.graphs) {
            detail::check_read_stop(stop);
            if ((selected_graph && name != *selected_graph) ||
                (minimum_segments && entry.segments.size() < *minimum_segments))
                continue;
            detail::checkpoint_phase(DiagnosticPhase::GraphOpenReplay);
            const auto open_start = now();
            if (entry.segments.empty()) {
                detail::dataset_base(root, entry);
                if (stats) stats->graph_open_replay_ns += elapsed(open_start);
                continue;
            }
            auto graph = detail::open_dataset_graph(root, entry, detail::Snapshot::Access::Edit, graph_workspace, stop,
                                                    detail::Snapshot::ReplayInput::BufferedLargeCanonical);
            if (stats) stats->graph_open_replay_ns += elapsed(open_start);
            auto identity = entry.identity;
            if (identity.backup() || identity.version == detail::backup_flag - 1)
                throw std::runtime_error("invalid dataset snapshot generation for checkpoint");
            ++identity.version;
            auto temporary = std::make_unique<detail::TemporaryPath>(root, detail::identity_generation(identity));
            // The bounded encoder already checks cancellation during checksum,
            // sort, merge and index output. Forward the managed deadline into
            // it instead of waiting until the entire private stage finishes.
            detail::Snapshot::stage_snapshot(graph, *temporary, identity, graph_workspace != 0, stage_stats, stop);
            detail::check_read_stop(stop);
            staged.push_back({&name, identity, std::move(temporary)});
            if (diagnostic) ++diagnostic->staged_graphs;
            detail::checkpoint_phase(DiagnosticPhase::BetweenGraphs);
            if (stats) {
                stats->staged_graphs = staged.size();
                stats->encode_ns = stage_stats->encode_ns;
                stats->snapshot_sync_ns = stage_stats->snapshot_sync_ns;
            }
            notify(Phase::GraphStaged, staged.size(), changed, name);
        }

        if (!exclusive) {
            notify(Phase::WaitingToPublish, staged.size(), changed);
            if (!acquire()) return std::nullopt;
        }
        detail::checkpoint_phase(DiagnosticPhase::Revalidate);
        const auto check_start = now();
        auto current = detail::read_pinned_dataset(root, reader, stop);
        require_expected(current.id);
        // Match WAL compaction's lock order: a staged writer can hold
        // shared admission while waiting for this directory lock. Only
        // try exclusive admission, never wait while holding the lock.
        std::optional<detail::DatasetWriteAdmission> admission;
        if (yield_to_writes) {
            admission.emplace(root, detail::DatasetWriteAdmission::Mode::TryExclusive);
            if (!admission->locked()) {
                admission_busy = true;
                return std::nullopt;
            }
        }
        // Only bounded appends to the exact captured component chain can
        // survive compaction. All other changes retain the locked fallback.
        constexpr std::size_t group_after_segments = 32;
        constexpr std::size_t max_tail_segments = 256;
        constexpr std::uint64_t max_tail_bytes = 1024 * 1024;
        std::size_t tail_segments = 0;
        std::uint64_t tail_bytes = 0;
        const auto still_current = [&] {
            bool over_limit = false;
            if (current.id == captured.id) return true;
            if (current.vacuumable != captured.vacuumable ||
                detail::graph_id(current.graphs.at("").identity) != detail::graph_id(captured.graphs.at("").identity))
                return false;
            for (const auto& replacement : staged) {
                detail::check_read_stop(stop);
                const auto found = current.graphs.find(*replacement.name);
                if (found == current.graphs.end()) return false;
                const auto& before = captured.graphs.at(*replacement.name);
                const auto& after = found->second;
                if (detail::same_dataset_graph(after, before)) continue;
                if (after.identity != before.identity || after.base != before.base ||
                    after.blanks.origin != before.blanks.origin || after.blanks.escape != before.blanks.escape ||
                    after.segments.size() <= before.segments.size() ||
                    !std::equal(before.segments.begin(), before.segments.end(), after.segments.begin()))
                    return false;
                const auto count = after.segments.size() - before.segments.size();
                if (over_limit || count > max_tail_segments - tail_segments) {
                    over_limit = true;
                    continue;
                }
                tail_segments += count;
                for (std::size_t i = before.segments.size(); i < after.segments.size(); ++i) {
                    detail::check_read_stop(stop);
                    const auto bytes = detail::open_wal_segment(root / after.segments[i]).second;
                    if (bytes > max_tail_bytes - tail_bytes) {
                        over_limit = true;
                        break;
                    }
                    tail_bytes += bytes;
                }
            }
            oversized_tail = over_limit;
            return !over_limit;
        }();
        if (stats) stats->revalidate_ns = elapsed(check_start);
        if (!still_current) return std::nullopt;
        // Publish on top of the latest catalog, keeping unrelated graph changes
        // and re-emitting any compatible, bounded tail with new WAL headers.
        current.id = detail::dataset_id();
        std::vector<std::filesystem::path> installed;
        installed.reserve(staged.size() + tail_segments);
        auto tail_remaining = tail_bytes;
        detail::checkpoint_phase(DiagnosticPhase::Install);
        const auto install_start = now();
        try {
            for (auto& replacement : staged) {
                detail::check_read_stop(stop);
                auto& entry = current.graphs.at(*replacement.name);
                entry.identity = replacement.identity;
                entry.base = "graph-" + current.component_stem(entry.identity, installed.size()) + ".tb";
                auto destination = root / entry.base;
                detail::Snapshot::publish_staged(*replacement.temporary, destination, writer.lock->parent_fd(), true,
                                                nullptr);
                installed.push_back(std::move(destination));
                const auto& before = captured.graphs.at(*replacement.name);
                auto old_segments = std::move(entry.segments);
                entry.segments.clear();
                if (old_segments.size() == before.segments.size()) continue;
                const detail::Journal source{root, detail::identity_generation(before.identity), before.identity, {}};
                const auto generation = detail::identity_generation(entry.identity);
                const auto suffix = std::span(old_segments).subspan(before.segments.size());
                for (std::size_t i = 0; i < suffix.size();) {
                    detail::check_read_stop(stop);
                    const auto count = tail_segments > group_after_segments ? suffix.size() : std::size_t{1};
                    auto filename = "delta-" + current.component_stem(entry.identity, installed.size()) + ".txn";
                    auto delta = root / filename;
                    detail::rebind_segments(root, source, suffix.subspan(i, count),
                                                    before.segments.size() + i + 1, delta, generation,
                                                    entry.segments.size() + 1, tail_remaining);
                    installed.push_back(std::move(delta));
                    entry.segments.push_back(std::move(filename));
                    i += count;
                }
            }
            // Bind the replacement files durably before the single HEAD switch.
            if (tail_segments != 0 && ::fsync(writer.lock->parent_fd()) != 0)
                detail::io_error("sync rebased managed WAL files");
            if (stats) stats->install_ns = elapsed(install_start);
            detail::check_read_stop(stop);
            detail::checkpoint_phase(DiagnosticPhase::BeforePublish);
            notify(Phase::Publishing, staged.size(), changed);
            detail::check_read_stop(stop);
        } catch (...) {
            // HEAD still points to the old catalog. A component that was
            // linked just before an I/O error may be left for vacuum.
            for (const auto& file : installed) ::unlink(file.c_str());
            throw;
        }
        // A failure syncing a renamed HEAD leaves publication uncertain, so
        // no installed component is removed after entering this call.
        detail::checkpoint_phase(DiagnosticPhase::CatalogPublish);
        const auto publish_start = now();
        detail::publish_dataset_head(path, current, writer.lock->parent_fd());
        if (stats) stats->catalog_publish_ns = elapsed(publish_start);
        notify(Phase::Complete, staged.size(), changed);
        return staged.size();
    };
    if (const auto result = attempt(false)) return *result;
    // A large append to unchanged component chains can be staged again
    // without blocking writers. Try this at most once. Structural conflicts,
    // or a second unsuccessful optimistic attempt, still guarantee progress
    // by rebuilding once under the exclusive lock.
    if (oversized_tail && !admission_busy) {
        notify(Phase::Restaging, 0, 0);
        if (const auto result = attempt(false)) return *result;
    }
    if (defer_on_conflict) {
        *defer_on_conflict = true;
        notify(Phase::Deferred, 0, 0);
        return 0;
    }
    notify(Phase::Retrying, 0, 0);
    return attempt(true).value();
}

std::size_t DatasetStore::compact_wal(const std::filesystem::path& directory, std::size_t graph_workspace) {
    return compact_wal_impl(directory, graph_workspace, false).value();
}

std::optional<std::size_t> DatasetStore::try_compact_wal(const std::filesystem::path& directory,
                                                        std::size_t graph_workspace) {
    return compact_wal_impl(directory, graph_workspace, true);
}

std::optional<std::size_t> DatasetStore::compact_wal_at(const std::filesystem::path& directory,
    std::string_view expected_version, std::size_t graph_workspace, bool yield_to_writes) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty WAL catalog version");
    return compact_wal_impl(directory, graph_workspace, yield_to_writes, expected_version);
}

std::optional<std::size_t> DatasetStore::compact_graph_wal(const std::filesystem::path& directory,
    std::string_view graph, std::size_t graph_workspace, bool yield_to_writes,
    std::optional<std::string_view> expected_version) {
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty WAL catalog version");
    const auto name = detail::graph_name(graph);
    return compact_wal_impl(directory, graph_workspace, yield_to_writes, expected_version, name);
}

std::optional<std::size_t> DatasetStore::compact_wal_min_segments(const std::filesystem::path& directory,
    std::size_t minimum_segments, std::size_t graph_workspace, bool yield_to_writes,
    std::optional<std::string_view> expected_version, std::optional<std::string_view> graph) {
    if (minimum_segments < 2) throw std::invalid_argument("WAL-only compaction requires at least two segments");
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty WAL catalog version");
    const auto name = graph ? std::optional<std::string>(detail::graph_name(*graph)) : std::nullopt;
    return compact_wal_impl(directory, graph_workspace, yield_to_writes, expected_version,
                            name ? std::optional<std::string_view>(*name) : std::nullopt, minimum_segments);
}

std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph) {
    return compact_wal_with_receipt(directory, minimum_segments, graph_workspace, yield_to_writes,
                                    expected_version, graph, {});
}

std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::stop_token stop) {
    return compact_wal_with_receipt(directory, minimum_segments, graph_workspace, yield_to_writes,
                                    expected_version, graph, stop, {});
}

std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::stop_token stop, std::chrono::milliseconds publication_retry) {
    return compact_wal_with_receipt(directory, minimum_segments, graph_workspace, yield_to_writes,
                                    expected_version, graph, stop, publication_retry, {});
}
std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::stop_token stop, std::chrono::milliseconds publication_retry, std::optional<std::size_t> max_graphs_per_pass) {
    return compact_wal_with_receipt(directory, minimum_segments, graph_workspace, yield_to_writes,
                                    expected_version, graph, stop, publication_retry, max_graphs_per_pass, nullptr);
}
std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::stop_token stop, std::chrono::milliseconds publication_retry, std::optional<std::size_t> max_graphs_per_pass,
    std::size_t* budget_skipped_graphs) {
    return compact_wal_with_receipt(directory, minimum_segments, graph_workspace, yield_to_writes,
        expected_version, graph, stop, publication_retry, max_graphs_per_pass, budget_skipped_graphs, nullptr);
}
std::optional<DatasetStore::WalCompactionReceipt> DatasetStore::compact_wal_with_receipt(
    const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
    bool yield_to_writes, std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
    std::stop_token stop, std::chrono::milliseconds publication_retry, std::optional<std::size_t> max_graphs_per_pass,
    std::size_t* budget_skipped_graphs, std::size_t* graph_window_offset) {
    if (graph_window_offset && !max_graphs_per_pass)
        throw std::invalid_argument("rotating graph window requires a capped WAL maintenance pass");
    if (budget_skipped_graphs && !max_graphs_per_pass)
        throw std::invalid_argument("budget skipping requires a capped WAL maintenance pass");
    if (budget_skipped_graphs) *budget_skipped_graphs = 0;
    if (max_graphs_per_pass && (!yield_to_writes || graph || *max_graphs_per_pass < 1 ||
        *max_graphs_per_pass > max_wal_compaction_graphs))
        throw std::invalid_argument("graph cap requires unscoped yielding WAL compaction and 1..32 graphs");
    if (publication_retry.count() < 0 || publication_retry.count() > 1000 ||
        (publication_retry.count() && !yield_to_writes))
        throw std::invalid_argument("publication retry requires yielding WAL compaction and a 0..1000ms budget");
    if (minimum_segments < 2) throw std::invalid_argument("WAL-only compaction requires at least two segments");
    if (expected_version && expected_version->empty())
        throw std::invalid_argument("expected a nonempty WAL catalog version");
    const auto name = graph ? std::optional<std::string>(detail::graph_name(*graph)) : std::nullopt;
    WalCompactionReceipt receipt;
    auto next_offset = graph_window_offset ? *graph_window_offset : 0;
    const auto count = compact_wal_impl(directory, graph_workspace, yield_to_writes, expected_version,
        name ? std::optional<std::string_view>(*name) : std::nullopt, minimum_segments, &receipt, stop,
        publication_retry, max_graphs_per_pass, budget_skipped_graphs, graph_window_offset ? &next_offset : nullptr);
    if (!count) return std::nullopt;
    receipt.compacted_graphs = *count;
    if (graph_window_offset) *graph_window_offset = next_offset;
    return receipt;
}

std::optional<std::size_t> DatasetStore::compact_wal_impl(const std::filesystem::path& directory,
    std::size_t graph_workspace, bool yield_to_writes, std::optional<std::string_view> expected_version,
    std::optional<std::string_view> selected_graph, std::size_t minimum_segments, WalCompactionReceipt* receipt, std::stop_token stop,
    std::chrono::milliseconds publication_retry, std::optional<std::size_t> max_graphs_per_pass,
    std::size_t* budget_skipped_graphs, std::size_t* graph_window_offset) {
    detail::check_read_stop(stop);
    if (graph_workspace < detail::minimum_disk_budget) {
        throw std::invalid_argument("dataset WAL compaction graph workspace must be at least 65536 bytes");
    }
    const auto root = std::filesystem::canonical(directory);
    const auto path = root / "HEAD";
    const detail::DatasetReaderLock pin(root, detail::DatasetReaderLock::Mode::Reader, stop);
    const auto captured = detail::read_pinned_dataset(root, pin, stop);
    const auto check = [&](const std::string& actual) {
        if (expected_version && actual != *expected_version)
            throw StaleDatasetVersion("dataset changed; choose a current version for WAL compaction");
    };
    check(captured.id);
    if (receipt) receipt->captured_version = captured.id;
    if (selected_graph && !captured.graphs.contains(std::string(*selected_graph)))
        throw std::runtime_error("named graph does not exist");
    struct Replacement {
        std::string name;
        std::vector<detail::JournalBatch> batches;
    };
    std::vector<Replacement> staged;
    std::uint64_t bytes_left = 1024 * 1024;
    const auto stage = [&](const auto& name, const auto& entry) {
        detail::check_read_stop(stop);
        if (staged.size() == max_wal_compaction_graphs)
            throw std::runtime_error("managed WAL compaction supports up to " +
                                     std::to_string(max_wal_compaction_graphs) + " graphs; run a full checkpoint");
        const auto base = detail::dataset_base(root, entry);
        const auto journal = detail::dataset_journal(root, entry, graph_workspace, stop);
        const auto graph = detail::Snapshot::open_disk(base, graph_workspace, journal, stop);
        auto remaining = bytes_left;
        try {
            auto batches = detail::Snapshot::stage_net_wal(graph, remaining, stop);
            staged.push_back({name, std::move(batches)});
            bytes_left = remaining;
        } catch (const detail::WalNetBudgetExceeded&) {
            if (!budget_skipped_graphs) throw;
            // The failed graph's temporary spool is discarded. Its quota
            // consumption is not charged and its published chain stays intact.
            ++*budget_skipped_graphs;
        }
    };
    if (graph_window_offset) {
        // Traverse from a canonical ordinal, wrap once, and advance past
        // examined eligible chains even if byte budget skipping left them intact.
        // Catalog churn can change ordinals; publication still revalidates chains.
        const auto total = captured.graphs.size();
        if (!total) throw std::runtime_error("empty managed graph catalog");
        auto position = *graph_window_offset % total;
        auto entry = captured.graphs.begin();
        for (std::size_t i = 0; i < position; ++i, ++entry) detail::check_read_stop(stop);
        std::size_t considered = 0;
        for (std::size_t scanned = 0; scanned < total && considered < *max_graphs_per_pass; ++scanned) {
            detail::check_read_stop(stop);
            if (entry->second.segments.size() >= minimum_segments) {
                ++considered;
                stage(entry->first, entry->second);
            }
            if (++entry == captured.graphs.end()) entry = captured.graphs.begin();
            position = position + 1 == total ? 0 : position + 1;
        }
        *graph_window_offset = position;
    } else if (max_graphs_per_pass) {
        // Bound selection memory by the cap, even for very large catalogs.
        // Rank by segment count descending, then canonical graph name.
        using Ranked = std::pair<std::size_t, std::string_view>;
        std::vector<Ranked> ranked;
        ranked.reserve(*max_graphs_per_pass);
        const auto priority = [](const Ranked& a, const Ranked& b) {
            return a.first != b.first ? a.first > b.first : a.second < b.second;
        };
        for (const auto& [name, entry] : captured.graphs) {
            detail::check_read_stop(stop);
            if (entry.segments.size() < minimum_segments) continue;
            const Ranked item{entry.segments.size(), name};
            const auto position = std::lower_bound(ranked.begin(), ranked.end(), item, priority);
            if (ranked.size() == *max_graphs_per_pass) {
                if (position == ranked.end()) continue;
                const auto index = position - ranked.begin();
                ranked.pop_back();
                ranked.insert(ranked.begin() + index, item);
            } else ranked.insert(position, item);
        }
        for (const auto& item : ranked) {
            const auto& name = captured.graphs.find(std::string(item.second))->first;
            stage(name, captured.graphs.at(name));
        }
    } else {
        for (const auto& [name, entry] : captured.graphs) {
            detail::check_read_stop(stop);
            if ((selected_graph && name != *selected_graph) || entry.segments.size() < minimum_segments) continue;
            stage(name, entry);
        }
    }
    detail::check_read_stop(stop);
    if (staged.empty() && !expected_version) return 0;

    if (!staged.empty()) detail::observe_recovery_stage(detail::RecoveryStage::DatasetWalCompactionStaged);
    // A yielding compactor must not queue behind a publisher or wait for
    // the admission gate while holding the publication lock. Ordinary
    // compaction still waits and retains its existing rebase rules.
    using Wait = detail::SnapshotWriterLock::Wait;
    std::optional<detail::SnapshotWriterLock> publication;
    std::optional<detail::DatasetWriteAdmission> admission;
    const auto retry_until = std::chrono::steady_clock::now() + publication_retry;
    for (;;) {
        detail::check_read_stop(stop);
        publication.emplace(path, LOCK_EX, detail::AdmissionDeadline{}, stop,
                            yield_to_writes ? Wait::Try : Wait::Block);
        if (publication->locked()) {
            if (!yield_to_writes || staged.empty()) break;
            admission.emplace(root, detail::DatasetWriteAdmission::Mode::TryExclusive);
            if (admission->locked()) break;
        }
        // Never retain either gate during backoff; the staging reader pin
        // remains held so vacuum cannot remove captured components.
        admission.reset();
        publication.reset();
        const auto now = std::chrono::steady_clock::now();
        if (now >= retry_until) return std::nullopt;
        std::this_thread::sleep_until(std::min(retry_until, now + std::chrono::milliseconds(2)));
        detail::check_read_stop(stop);
        if (std::chrono::steady_clock::now() >= retry_until) return std::nullopt;
    }
    detail::check_read_stop(stop);
    const auto& lock = *publication;
    if (staged.empty()) {
        check(detail::read_pinned_dataset(root, pin, stop).id);
        return 0;
    }
    auto current = detail::read_pinned_dataset(root, pin, stop);
    check(current.id);
    const auto conflict = [] {
        throw std::runtime_error("dataset WAL compaction conflict: staged graph chain changed; retry");
    };
    const auto too_large = [] {
        throw std::runtime_error("dataset WAL compaction conflict: concurrent WAL tail exceeds bounds; retry");
    };
    if (current.vacuumable != captured.vacuumable ||
        detail::graph_id(current.graphs.at("").identity) != detail::graph_id(captured.graphs.at("").identity))
        conflict();
    // Preflight the whole replacement set before installing anything. Files
    // are immutable under the writer lock and pinned against vacuum.
    std::size_t tail_segments = 0;
    std::uint64_t tail_remaining = 0;
    for (const auto& replacement : staged) {
        const auto& prior = captured.graphs.at(replacement.name);
        const auto it = current.graphs.find(replacement.name);
        if (it == current.graphs.end()) conflict();
        const auto& graph = it->second;
        if (graph.identity != prior.identity || graph.base != prior.base ||
            graph.blanks.origin != prior.blanks.origin || graph.blanks.escape != prior.blanks.escape ||
            graph.segments.size() < prior.segments.size() ||
            !std::equal(prior.segments.begin(), prior.segments.end(), graph.segments.begin()))
            conflict();
        const auto count = graph.segments.size() - prior.segments.size();
        if (count > 256 - tail_segments) too_large();
        tail_segments += count;
        for (auto i = prior.segments.size(); i < graph.segments.size(); ++i) {
            detail::check_read_stop(stop);
            const auto bytes = detail::open_wal_segment(root / graph.segments[i]).second;
            if (bytes > bytes_left - tail_remaining) too_large();
            tail_remaining += bytes;
        }
    }
    auto previous = receipt ? current.id : std::string{};
    current.id = detail::dataset_id();
    std::vector<std::filesystem::path> installed;
    installed.reserve(staged.size() * 2);
    try {
        for (const auto& replacement : staged) {
            detail::check_read_stop(stop);
            auto& graph = current.graphs.at(replacement.name);
            const auto& prior = captured.graphs.at(replacement.name);
            const auto old_segments = std::move(graph.segments);
            graph.segments.clear();
            const auto generation = detail::identity_generation(graph.identity);
            if (!replacement.batches.empty()) {
                auto filename = "delta-" + current.component_stem(graph.identity, installed.size()) + ".txn";
                auto dest = root / filename;
                detail::publish_segment(dest, generation, 1, replacement.batches, true);
                installed.push_back(std::move(dest));
                graph.segments.push_back(std::move(filename));
            }
            const auto suffix = std::span(old_segments).subspan(prior.segments.size());
            if (!suffix.empty()) {
                auto filename = "delta-" + current.component_stem(graph.identity, installed.size()) + ".txn";
                auto dest = root / filename;
                const detail::Journal source{root, generation, graph.identity, {}};
                detail::rebind_segments(root, source, suffix, prior.segments.size() + 1, dest,
                                                generation, graph.segments.size() + 1, tail_remaining);
                installed.push_back(std::move(dest));
                graph.segments.push_back(std::move(filename));
            }
        }
        detail::check_read_stop(stop);
        if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync compacted dataset WAL");
        detail::check_read_stop(stop);
    } catch (...) {
        for (const auto& component : installed) ::unlink(component.c_str());
        throw;
    }
    // Once HEAD publication begins its result can be uncertain on fsync error.
    // Never discard files that the catalog may already reference.
    detail::publish_dataset_head(path, current, lock.parent_fd());
    if (receipt) {
        receipt->previous_version = std::move(previous);
        receipt->committed_version = std::move(current.id);
        receipt->preserved_tail_segments = tail_segments;
    }
    return staged.size();
}

DatasetStore::Transaction DatasetStore::begin(const std::filesystem::path& directory) {
    return begin_with_mode(directory, false);
}

DatasetStore::Transaction DatasetStore::begin(const std::filesystem::path& directory,
                                               std::chrono::milliseconds admission_timeout) {
    return begin(directory, admission_timeout, false);
}

DatasetStore::Transaction DatasetStore::begin(const std::filesystem::path& directory,
                                               std::chrono::milliseconds admission_timeout,
                                               bool coordinate_writes) {
    return begin_with_mode(directory, false, 0, {}, detail::write_admission_deadline(admission_timeout),
                           coordinate_writes);
}

DatasetStore::ProtocolWriteResult DatasetStore::update_preferring_disk_data(
    const std::filesystem::path& directory, std::istream& request, std::size_t workspace) {
    return update_preferring_disk_data(directory, request, workspace, {});
}

DatasetStore::ProtocolWriteResult DatasetStore::update_preferring_disk_data(
    const std::filesystem::path& directory, std::istream& request, std::size_t workspace,
    std::chrono::milliseconds admission_timeout) {
    return update_preferring_disk_data(directory, request, workspace, admission_timeout, false);
}

DatasetStore::ProtocolWriteResult DatasetStore::update_preferring_disk_data(
    const std::filesystem::path& directory, std::istream& request, std::size_t workspace,
    std::chrono::milliseconds admission_timeout, bool coordinate_writes) {
    if (workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("disk data write workspace must be at least 65536 bytes");
    // Only this complete-request entry point sets the preference. A transaction
    // cannot later mix this bounded view with a query-dependent staged update.
    auto tx = begin(directory, admission_timeout, coordinate_writes);
    tx.apply_sparql_impl(request, {}, {}, {}, workspace);
    const bool bounded = tx.state_->graph_workspace != 0;
    return {tx.commit(), bounded};
}

DatasetStore::Transaction DatasetStore::begin_at(const std::filesystem::path& directory,
                                                  std::string_view expected_version) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    return begin_with_mode(directory, false, 0, expected_version);
}

DatasetStore::Transaction DatasetStore::begin_graph_edits(const std::filesystem::path& directory,
                                                            std::size_t graph_workspace) {
    return begin_with_mode(directory, true, graph_workspace);
}

DatasetStore::Transaction DatasetStore::begin_graph_edits_at(const std::filesystem::path& directory,
                                                               std::string_view expected_version,
                                                               std::size_t graph_workspace) {
    if (expected_version.empty()) throw std::invalid_argument("expected a nonempty dataset version");
    return begin_with_mode(directory, true, graph_workspace, expected_version);
}

DatasetStore::Transaction DatasetStore::begin_with_mode(const std::filesystem::path& directory, bool graph_edits,
                                                          std::size_t graph_workspace,
                                                          std::optional<std::string_view> expected_version,
                                                          detail::AdmissionDeadline deadline,
                                                          bool coordinate_writes) {
    if (graph_workspace && graph_workspace < detail::minimum_disk_budget)
        throw std::invalid_argument("graph edit workspace must be at least 65536 bytes");
    using Admission = detail::DatasetWriteAdmission;
    const auto root = std::filesystem::canonical(directory);
    detail::DatasetReaderLock reader(root, detail::DatasetReaderLock::Mode::Reader, {}, deadline);
    // Do not wait for the exclusive coordinator while holding WRITERS:
    // the owner needs that gate to finish. The WAL compactor does not
    // acquire the coordinator, and the existing commit checks still apply.
    std::optional<Admission> coordination;
    if (coordinate_writes) coordination.emplace(root, Admission::Mode::Coordinated, deadline);
    Admission admission(root, Admission::Mode::Shared, deadline);
    auto head = detail::read_pinned_dataset(root, reader);
    detail::check_write_admission(deadline);
    if (expected_version && *expected_version != head.id)
        throw StaleDatasetVersion(graph_edits ? "dataset changed before graph edits began"
                                              : "dataset changed before the transaction began");
    return Transaction(std::make_unique<Transaction::State>(
        Transaction::State{root, std::move(reader), std::move(coordination), std::move(admission), std::move(head), {}, {}, {}, graph_edits, graph_workspace,
                           expected_version.has_value()}));
}

DatasetStore::Transaction::Transaction(std::unique_ptr<State> state) : state_(std::move(state)) {}
DatasetStore::Transaction::Transaction(Transaction&&) noexcept = default;
DatasetStore::Transaction& DatasetStore::Transaction::operator=(Transaction&&) noexcept = default;
DatasetStore::Transaction::~Transaction() = default;

std::uint64_t DatasetStore::Transaction::apply(std::string_view graph, std::istream& triples, Store::Edit edit) {
    return apply_triples(graph, triples, edit, false);
}

std::uint64_t DatasetStore::Transaction::apply_triples(std::string_view graph, std::istream& triples,
                                                       Store::Edit edit, bool dataset_terms) {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    try {
        const auto name = detail::graph_name(graph);
        const auto entry = state_->head.graphs.find(name);
        if (entry == state_->head.graphs.end()) throw std::invalid_argument("unknown dataset graph: " + name);
        auto position = state_->changes.find(name);
        if (position == state_->changes.end()) {
            const auto workspace = state_->graph_workspace;
            const auto probe = (state_->graph_edits ||
                (workspace != 0 && !state_->recorded_absence_checked.empty())) ? detail::managed_write_probe : nullptr;
            if (probe) probe(detail::ManagedWritePhase::OpenGraph, entry->second.segments.size());
            auto base = workspace ?
                detail::Snapshot::open_disk_writer(detail::dataset_base(state_->root, entry->second), workspace,
                                                   detail::dataset_journal(state_->root, entry->second, workspace), true) :
                detail::open_dataset_graph(state_->root, entry->second, detail::Snapshot::Access::Edit);
            if (probe) probe(detail::ManagedWritePhase::OpenedGraph, 0);
            position = state_->changes.emplace(name, State::GraphChange{std::move(base), {}, {}}).first;
        }
        auto& change = position->second;
        auto& blanks = entry->second.blanks;
        const auto encode = [&](std::string_view label) {
            if (!dataset_terms) return blanks.local_storage(label);
            if (!label.starts_with(blanks.origin) && blanks.escape.empty())
                blanks.escape = detail::Snapshot::unused_blank_escape(change.graph);
            return blanks.storage(label);
        };
        const auto count = state_->graph_workspace ?
            detail::Snapshot::apply_disk_encoded(change.graph, triples, edit, change.batches, encode,
                                                 entry->second.segments.empty()) :
            detail::Snapshot::apply_encoded(change.graph, triples, edit, change.batches, encode);
        auto& total = edit == Store::Edit::Insert ? state_->result.inserted : state_->result.deleted;
        if (count > std::numeric_limits<std::uint64_t>::max() - total) {
            throw std::length_error("dataset transaction change count overflow");
        }
        total += count;
        return count;
    } catch (...) {
        rollback();
        throw;
    }
}

Store DatasetStore::Transaction::graph_view(const std::string& name) const {
    const auto changed = state_->changes.find(name);
    const auto& entry = state_->head.graphs.at(name);
    auto graph = changed != state_->changes.end() ? detail::Snapshot::query_copy(changed->second.graph) :
        std::make_shared<detail::Graph>(detail::open_dataset_graph(state_->root, entry, detail::Snapshot::Access::Query));
    detail::Snapshot::expose_dataset_blanks(*graph, entry.blanks);
    return Store(std::move(graph));
}

Dataset DatasetStore::Transaction::view() const {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    if (state_->graph_edits) throw std::logic_error("graph edit transaction does not allow queries");
    Dataset result(graph_view(""));
    for (const auto& [name, entry] : state_->head.graphs) {
        if (!name.empty()) result.add_graph(name, graph_view(name));
    }
    return result;
}

std::vector<std::string> DatasetStore::Transaction::named_graphs() const {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    std::vector<std::string> names;
    names.reserve(state_->head.graphs.size());
    for (const auto& [name, entry] : state_->head.graphs) {
        if (!name.empty()) names.push_back(name);
    }
    return names;
}

bool DatasetStore::Transaction::apply_named_graph_store(std::string_view graph, NamedGraphMutation mode,
                                                       std::istream& request) {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    try {
        const auto name = detail::graph_name(graph);
        if (name.empty() || detail::iri_scheme(std::string_view(name).substr(1, name.size() - 2)).empty())
            throw std::invalid_argument("expected an absolute named graph IRI");
        const bool existed = state_->head.graphs.contains(name);
        apply_sparql_impl(request, {}, {}, {}, 0, std::pair<std::string_view, NamedGraphMutation>{name, mode});
        return existed;
    } catch (...) {
        state_.reset();
        throw;
    }
}

Store::UpdateResult DatasetStore::Transaction::apply_sparql(std::istream& request) {
    return apply_sparql(request, {});
}

Store::UpdateResult DatasetStore::Transaction::apply_sparql(std::istream& request, const LoadSource& load) {
    return apply_sparql_impl(request, load, {}, {});
}

Store::UpdateResult DatasetStore::Transaction::apply_protocol_update(
    std::istream& request, const std::vector<std::string>& defaults, const std::vector<std::string>& named) {
    return apply_sparql_impl(request, {}, defaults, named);
}

Store::UpdateResult DatasetStore::Transaction::apply_sparql_impl(
    std::istream& request, const LoadSource& load,
    const std::vector<std::string>& defaults, const std::vector<std::string>& selected_named,
    std::size_t prefer_disk_data,
    std::optional<std::pair<std::string_view, NamedGraphMutation>> graph_store) {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    try {
        if (state_->graph_edits) throw std::logic_error("graph edit transaction does not allow SPARQL");
        auto operations = detail::parse_updates(request, detail::UpdateTargets::Dataset);
        if (graph_store) {
            // The private protocol must not accept a different graph, LOAD,
            // a query-dependent update, or arbitrary SPARQL with a misleading
            // Graph Store status. Validate the parsed sequence before staging.
            using Action = detail::UpdateOperation::Action;
            using Scope = detail::UpdateOperation::Scope;
            const auto [target, mode] = *graph_store;
            const auto only_target = [&](const auto& op) {
                return op.scope == Scope::Graph && op.writes.size() == 1 &&
                    op.writes.begin()->first == target;
            };
            const auto lifecycle = [&](const auto& op, Action action, bool silent) {
                return op.action == action && op.silent == silent && only_target(op) &&
                    (action == Action::Create ? op.read_graph.empty() : op.read_graph == target);
            };
            if (mode == NamedGraphMutation::Delete) {
                if (operations.size() != 1 || !lifecycle(operations.front(), Action::Drop, false))
                    throw std::invalid_argument("invalid named Graph Store delete");
                if (!state_->head.graphs.contains(std::string(target))) return {};
            } else {
                const bool replace = mode == NamedGraphMutation::Replace;
                if (operations.size() != (replace ? 3u : 2u) ||
                    !lifecycle(operations.front(), Action::Create, true) ||
                    (replace && !lifecycle(operations[1], Action::Clear, false)))
                    throw std::invalid_argument("invalid named Graph Store write");
                const auto& data = operations.back();
                if (data.action != Action::Modify || !data.data_clause || data.where ||
                    !data.read_graph.empty() || data.reads_named || data.scope != Scope::Graph ||
                    (!data.writes.empty() && (!only_target(data) || !data.writes.begin()->second.remove.empty())))
                    throw std::invalid_argument("invalid named Graph Store data");
            }
        }
        const bool scoped = !defaults.empty() || !selected_named.empty();
        if (prefer_disk_data && !scoped) {
            // A complete DATA batch may write several existing graphs. Each
            // retained disk view must fit within a share of the original budget.
            constexpr std::size_t max_targets = 8;
            std::set<std::string_view> targets;
            const auto constant = [](const Query::Term& term) {
                return !term.variable && !term.text.starts_with("_:");
            };
            const auto ground = [&](const Query::Pattern& triple) {
                return constant(triple.subject) && constant(triple.predicate) && constant(triple.object);
            };
            // Classify the entire parsed request before touching a graph.
            // In particular do not create a graph or alter its blank namespace here.
            const auto eligible = [&](const detail::UpdateOperation& op) {
                if (!op.data_clause || op.action != detail::UpdateOperation::Action::Modify ||
                    op.where || !op.read_graph.empty()) return false;
                for (const auto& [name, edits] : op.writes) {
                    targets.insert(name);
                    if (targets.size() > max_targets) return false;
                    const auto entry = state_->head.graphs.find(name);
                    if (entry == state_->head.graphs.end() || entry->second.base.empty()) return false;
                    if (!std::all_of(edits.insert.begin(), edits.insert.end(), ground) ||
                        !std::all_of(edits.remove.begin(), edits.remove.end(), ground)) return false;
                }
                return true;
            };
            if (std::all_of(operations.begin(), operations.end(), eligible) && !targets.empty()) {
                const auto per_graph = prefer_disk_data / targets.size();
                if (per_graph >= detail::minimum_disk_budget)
                    state_->graph_workspace = per_graph;
            }
        }
        std::vector<std::string> protocol_defaults, protocol_named;
        if (scoped) {
            constexpr std::size_t max_sources = 16;
            if (defaults.size() > max_sources || selected_named.size() > max_sources - defaults.size())
                throw std::invalid_argument("expected at most 16 protocol dataset graph selectors");
            // A conflict anywhere in the request fails before any operation
            // can be staged, including preceding graph-management commands.
            for (const auto& op : operations) {
                if (op.action == detail::UpdateOperation::Action::Modify &&
                    (!op.read_graph.empty() || (op.where && op.where->has_dataset_clause())))
                    throw std::invalid_argument("protocol update selectors conflict with WITH or USING");
            }
            const auto resolve = [&](const auto& input, auto& output) {
                for (const auto& raw : input) {
                    const auto name = detail::graph_name(raw);
                    if (name.empty() || name.size() > 2050 ||
                        detail::iri_scheme(std::string_view(name).substr(1, name.size() - 2)).empty())
                        throw std::invalid_argument("invalid protocol dataset frame");
                    if (std::find(output.begin(), output.end(), name) == output.end()) output.push_back(name);
                }
            };
            resolve(defaults, protocol_defaults);
            resolve(selected_named, protocol_named);
        }
        const auto before = state_->result;
        const auto execute = [&](const detail::UpdateOperation& op, const Store* document = nullptr) {
            std::vector<std::string_view> named;
            if (op.reads_named) {
                for (const auto& [name, entry] : state_->head.graphs)
                    if (!name.empty()) named.emplace_back(name);
            }
            detail::apply_updates(std::span(&op, 1), state_->graph_workspace != 0,
                [&](const std::string& graph, const Query& query, const auto& emit) {
                    if (document) return document->select(query, emit);
                    if (!query.has_dataset_clause()) {
                        if (!state_->head.graphs.contains(graph))
                            throw std::invalid_argument("unknown dataset source graph: " + graph);
                        if (named.empty()) return graph_view(graph).select(query, emit);
                        Dataset sources(graph_view(graph));
                        for (const auto name : named) {
                            const std::string iri(name);
                            sources.add_graph(iri, graph_view(iri));
                        }
                        return sources.select(query, emit);
                    }
                    Dataset sources(Store{});
                    const auto include = [&](const std::string& name) {
                        if (sources.named_.contains(name)) return;
                        if (!state_->head.graphs.contains(name)) {
                            if (scoped) throw std::invalid_argument("unregistered protocol dataset graph");
                            throw std::invalid_argument("unknown dataset source graph: " + name);
                        }
                        sources.add_graph(name, graph_view(name));
                    };
                    for (const auto& name : query.from_graphs) include(name);
                    for (const auto& name : query.from_named) include(name);
                    sources.select(query, emit);
                },
                [&](const std::string& graph, std::istream& triples, Store::Edit edit) -> std::uint64_t {
                    if (!state_->head.graphs.contains(graph)) {
                        if (edit == Store::Edit::Delete) return 0;
                        state_->create_graph(graph);
                    }
                    return apply_triples(graph, triples, edit, true);
                },
                detail::UpdateTargets::Dataset);
        };
        const auto drop_graph = [&](const std::string& name, bool silent) {
            const auto position = state_->head.graphs.find(name);
            if (position == state_->head.graphs.end()) {
                if (silent) return;
                throw std::invalid_argument("unknown dataset graph: " + name);
            }
            const auto count = graph_view(name).size();
            if (count > std::numeric_limits<std::uint64_t>::max() - state_->result.deleted)
                throw std::length_error("dataset transaction change count overflow");
            state_->result.deleted += count;
            const auto& entry = position->second;
            if (!entry.base.empty()) state_->retired.emplace(entry.identity.high, entry.identity.low);
            state_->changes.erase(name);
            state_->head.graphs.erase(position);
        };
        const auto clear_graph = [&](const std::string& name) {
            detail::UpdateOperation clear;
            clear.read_graph = name;
            clear.match_all(name, Store::Edit::Delete);
            execute(clear);
        };
        for (auto& op : operations) {
            using Scope = detail::UpdateOperation::Scope;
            if (op.action == detail::UpdateOperation::Action::Load) {
                std::optional<Store> document;
                try {
                    if (!load) throw std::runtime_error("no LOAD source resolver for " + op.read_graph);
                    document.emplace(load(op.read_graph));
                } catch (const std::runtime_error&) {
                    if (op.silent) continue;
                    throw;
                }
                const auto& destination = op.writes.begin()->first;
                if (!state_->head.graphs.contains(destination)) state_->create_graph(destination);
                execute(op, &*document);
                continue;
            }
            if (op.action == detail::UpdateOperation::Action::Create) {
                const auto& name = op.writes.begin()->first;
                if (!state_->head.graphs.contains(name)) state_->create_graph(name);
                else if (!op.silent) throw std::invalid_argument("dataset graph already exists: " + name);
                continue;
            }
            if (op.action == detail::UpdateOperation::Action::Drop) {
                if (op.scope == Scope::Graph) {
                    drop_graph(op.read_graph, op.silent);
                } else {
                    if (op.scope == Scope::All) execute(op);  // Clear the permanent default graph.
                    for (auto it = state_->head.graphs.upper_bound(""); it != state_->head.graphs.end(); )
                        drop_graph((it++)->first, op.silent);
                }
                continue;
            }
            using Action = detail::UpdateOperation::Action;
            if (op.action == Action::Add || op.action == Action::Copy || op.action == Action::Move) {
                const auto& destination = op.writes.begin()->first;
                if (op.read_graph == destination) continue;
                if (!state_->head.graphs.contains(op.read_graph)) {
                    if (op.silent) continue;
                    throw std::invalid_argument("unknown dataset source graph: " + op.read_graph);
                }
                if (!state_->head.graphs.contains(destination)) state_->create_graph(destination);
                else if (op.action != Action::Add) clear_graph(destination);
                execute(op);
                if (op.action == Action::Move) {
                    if (op.read_graph.empty()) clear_graph("");
                    else drop_graph(op.read_graph, false);
                }
                continue;
            }
            if (op.scope != Scope::Graph) {
                const auto block = std::move(op.writes.begin()->second);
                for (const auto& [name, entry] : state_->head.graphs) {
                    if (name.empty() && op.scope == Scope::Named) continue;
                    op.read_graph = name;
                    op.writes.clear();
                    op.writes.emplace(name, block);
                    execute(op);
                }
                continue;
            }
            if (op.action == Action::Clear && !state_->head.graphs.contains(op.read_graph)) {
                if (op.silent) continue;
                throw std::invalid_argument("unknown dataset graph: " + op.read_graph);
            }
            if (scoped && op.action == Action::Modify && op.where) {
                // Do not touch write targets or management operations.
                // References see staged changes in the same transaction.
                op.where->from_graphs = protocol_defaults;
                op.where->from_named = protocol_named;
                op.reads_named = false;
                execute(op);
                op.where->from_graphs.clear();
                op.where->from_named.clear();
            } else {
                execute(op);
            }
        }
        return {state_->result.deleted - before.deleted, state_->result.inserted - before.inserted};
    } catch (...) {
        rollback();
        throw;
    }
}

Store::UpdateResult DatasetStore::Transaction::commit() {
    return commit_impl(state_ && state_->require_expected_version);
}

DatasetStore::Transaction::CommitReceipt DatasetStore::Transaction::commit_with_receipt() {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    if (!state_->require_expected_version || !state_->graph_edits)
        throw std::logic_error("a commit receipt requires version-guarded graph edits");
    CommitReceipt receipt;
    receipt.changes = commit_impl(true, &receipt);
    return receipt;
}

DatasetStore::RecordedWrite DatasetStore::Transaction::commit_recorded(
    std::string_view request_id, std::string_view digest) {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    if (!detail::fixed_lower_hex(request_id, 32) || !detail::fixed_lower_hex(digest, 64))
        throw std::invalid_argument("invalid write request ID or digest");
    if (state_->require_expected_version && !state_->graph_edits)
        throw std::logic_error("a version-guarded SPARQL transaction cannot replay a recorded write");
    RecordedWrite result{std::string(digest), {}, {}, {}};
    commit_impl(true, nullptr, request_id, &result);
    return result;
}

void DatasetStore::Transaction::validate_staged(std::string_view data_graph,
                                               std::string_view shapes_graph) const {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    if (state_->graph_edits)
        throw std::logic_error("SHACL validation requires a normal dataset transaction");
    if (shapes_graph.empty() || data_graph == shapes_graph)
        throw std::invalid_argument("SHACL requires a separate named shapes graph");
    const std::string data(data_graph), shapes(shapes_graph);
    if (!state_->head.graphs.contains(data) || !state_->head.graphs.contains(shapes))
        throw std::invalid_argument("SHACL data or shapes graph does not exist");
    if (state_->changes.contains(shapes))
        throw std::invalid_argument("cannot change the shapes graph in a validated transaction");
    // Read only the two selected graph views. The reader pin already
    // protects their committed components from vacuum; staged edits are
    // included, not confused with a new view of the live database.
    auto violations = [&] {
        Dataset scoped(graph_view(data));
        scoped.add_graph(shapes, graph_view(shapes));
        return validate_shacl(scoped, "", shapes);
    }();
    if (!violations.empty()) throw ShaclViolation(std::move(violations));
}

Store::UpdateResult DatasetStore::Transaction::commit_validated(std::string_view data_graph,
                                                               std::string_view shapes_graph) {
    try {
        validate_staged(data_graph, shapes_graph);
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetValidated);
        return commit_impl(true);
    } catch (...) {
        rollback();
        throw;
    }
}

Store::UpdateResult DatasetStore::Transaction::commit_impl(bool require_current_catalog, CommitReceipt* receipt,
                                                            std::string_view request_id, RecordedWrite* recorded) {
    if (!state_) throw std::logic_error("dataset transaction is closed");
    const auto state = std::move(state_);
    auto owners = std::move(state->retired);
    for (const auto& [name, entry] : state->head.graphs)
        if (entry.base.empty()) owners.emplace(entry.identity.high, entry.identity.low);
    const bool no_writes = state->result.deleted == 0 && state->result.inserted == 0 && owners.empty();
    if (!require_current_catalog && no_writes && (!state->graph_edits || state->changes.empty()))
        return state->result;
    using detail::ManagedWritePhase;
    // The bounded recorded DATA path touches only one existing graph and
    // must validate its exact catalog before publication. Like raw edits, its
    // WAL can be fsynced while the independent reader pin protects the staged
    // file, without holding HEAD's exclusive publication lock.
    const bool stage_before_head_lock = state->graph_edits || (recorded && state->graph_workspace != 0);
    const auto probe = stage_before_head_lock ? detail::managed_write_probe : nullptr;
    if (stage_before_head_lock && !no_writes) {
        if (probe) probe(ManagedWritePhase::StageWal, 0);
        // A stale catalog never adopts these staged components. No receipt
        // or graph data becomes visible before the existing HEAD publication.
        for (auto& [name, change] : state->changes) {
            if (change.batches.empty()) continue;
            const auto& graph = state->head.graphs.at(name);
            const auto generation = detail::identity_generation(graph.identity);
            auto temporary = std::make_unique<detail::TemporaryPath>(state->root, generation);
            detail::stage_segment(*temporary, generation, graph.segments.size() + 1, change.batches);
            change.staged_segment = std::move(temporary);
        }
        if (probe) probe(ManagedWritePhase::StagedWal, 0);
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetGraphEditsStaged);
    }
    // A bounded recorded DATA transaction cannot merge across catalog
    // versions. Prepare its content-addressed receipt pages against the
    // pinned catalog as well, without changing the saved version used by
    // the publication check. The reader pin prevents vacuum from unlinking
    // staged pages before commit. Inline migration and raw graph edits keep
    // their original path.
    const bool stage_receipt_before_head = recorded && !state->graph_edits &&
        state->graph_workspace != 0 && !state->head.receipt_pages.empty() &&
        state->head.receipt_count() < state->head.receipt_limit &&
        (!state->head.require_fenced_receipts || state->recorded_fence_checked) &&
        state->recorded_absence_checked == request_id;
    // No second point lookup in the same pinned catalog: update_recorded_impl
    // already established absence of this request ID before applying DATA.
    // The authoritative lookup below still runs under the publication lock.
    if (stage_receipt_before_head) {
        recorded->previous_version = state->head.id;
        recorded->committed_version = detail::dataset_id();
        recorded->changes = state->result;
        detail::add_recorded_write(state->root, state->head, request_id, *recorded);
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetRecordedReceiptStaged);
    }
    // All filenames of a bounded, exact-catalog write are known before
    // publication. Sync the candidate HEAD beside the WAL and paged receipt
    // while the reader pin protects the temporaries. The saved catalog id,
    // graph metadata and authoritative validation remain unchanged until
    // the exclusive publication check.
    std::unique_ptr<detail::TemporaryPath> staged_head;
    if (stage_receipt_before_head && owners.empty() &&
        std::all_of(state->changes.begin(), state->changes.end(), [&](const auto& entry) {
            const auto& graph = state->head.graphs.at(entry.first);
            return !graph.base.empty() && (entry.second.batches.empty() || entry.second.staged_segment);
        })) {
        auto planned = state->head;
        planned.id = recorded->committed_version;
        std::size_t ordinal = 0;
        for (const auto& [name, change] : state->changes) {
            if (change.batches.empty()) continue;
            auto& graph = planned.graphs.at(name);
            graph.segments.push_back("delta-" + planned.component_stem(graph.identity, ordinal++) + ".txn");
        }
        staged_head = std::make_unique<detail::TemporaryPath>(
            state->root, detail::identity_generation(planned.graphs.at("").identity));
        detail::stage_dataset_head(*staged_head, planned, detail::dataset_magic);
        detail::observe_recovery_stage(detail::RecoveryStage::DatasetRecordedHeadStaged);
    }
    const auto path = state->root / "HEAD";
    if (probe) probe(ManagedWritePhase::AcquireLock, 0);
    const detail::SnapshotWriterLock lock(path);
    if (probe) probe(ManagedWritePhase::AcquiredLock, 0);
    auto current = detail::read_pinned_dataset(state->root, state->reader);
    if (recorded) {
        if (const auto prior = detail::lookup_receipt(state->root, current, request_id)) {
            if (prior->digest != recorded->digest)
                throw RecordedWriteIdConflict();
            *recorded = *prior;
            return recorded->changes;
        }
        if (current.require_fenced_receipts && !state->recorded_fence_checked)
            throw std::invalid_argument("recorded writes require the original catalog version");
        if (current.receipt_count() >= current.receipt_limit)
            throw RecordedReceiptCapacity();
    }
    if (current.id != state->head.id) {
        // A caller that supplied an exact version opted out of the disjoint
        // graph merge below, even if its batch has no effective changes.
        // An ordinary recorded write has a separately checked fence, even
        // though its transaction was opened without require_expected_version.
        // Classify a changed catalog just like the first fence check, but
        // only after the authoritative receipt replay/mismatch check above.
        if (recorded && state->recorded_fence_checked && !state->require_expected_version)
            throw StaleDatasetVersion("recorded write catalog version is stale");
        if (state->require_expected_version)
            throw StaleDatasetVersion(state->graph_edits ? "dataset changed before graph edits could commit"
                                                         : "dataset changed before the transaction could commit");
        if (require_current_catalog || !state->graph_edits)
            throw std::runtime_error("dataset transaction conflict: head changed after begin");
        // Raw edits cannot observe other graphs. Compare the full committed
        // component chain, not just the segment count (checkpoint resets it).
        // Start from the latest catalog so unrelated writes and graph lifecycle
        // changes survive. Raw edits do not modify blank namespace metadata.
        if (current.graphs.at("").identity.high != state->head.graphs.at("").identity.high ||
            current.graphs.at("").identity.low != state->head.graphs.at("").identity.low)
            throw std::runtime_error("dataset transaction conflict: dataset identity changed after begin");
        for (const auto& [name, change] : state->changes) {
            const auto& pinned = state->head.graphs.at(name);
            const auto found = current.graphs.find(name);
            if (found == current.graphs.end() || !detail::same_dataset_graph(found->second, pinned)) {
                if (probe) probe(ManagedWritePhase::Conflict, 0);
                throw std::runtime_error("dataset transaction conflict: edited graph changed after begin: " +
                                         (name.empty() ? std::string("DEFAULT") : name));
            }
        }
        state->head = std::move(current);
    }
    if (probe) probe(ManagedWritePhase::Validated, 0);
    // Capture and allocate both version strings before publishing. The local
    // receipt cannot be returned on error and never rereads a later HEAD.
    if (receipt) receipt->previous_version = state->head.id;
    if (recorded) recorded->previous_version = state->head.id;
    if (stage_receipt_before_head) state->head.id = recorded->committed_version;
    else if (!no_writes || recorded) state->head.id = detail::dataset_id();
    if (receipt) receipt->committed_version = state->head.id;
    if (recorded) {
        if (!stage_receipt_before_head) {
            recorded->committed_version = state->head.id;
            recorded->changes = state->result;
            detail::add_recorded_write(state->root, state->head, request_id, *recorded);
        }
    } else if (no_writes) return state->result;
    if (state->head.vacuumable)
        detail::remember_graph_owners(state->root, lock.parent_fd(), state->head.graphs.at("").identity, owners);
    std::size_t ordinal = 0;
    for (const auto& [name, change] : state->changes) {
        auto& graph = state->head.graphs.at(name);
        if (graph.base.empty()) {
            graph.base = "graph-" + state->head.component_stem(graph.identity, ordinal++) + ".tb";
            detail::Snapshot::publish(change.graph, state->root / graph.base, lock.parent_fd(), graph.identity, true);
            continue;
        }
        if (change.batches.empty()) continue;
        auto filename = "delta-" + state->head.component_stem(graph.identity, ordinal++) + ".txn";
        if (change.staged_segment) {
            change.staged_segment->publish_new(state->root / filename);
        } else {
            detail::publish_segment(state->root / filename, detail::identity_generation(graph.identity),
                                    graph.segments.size() + 1, change.batches, true);
        }
        graph.segments.push_back(std::move(filename));
    }
    if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync dataset delta files");
    detail::observe_recovery_stage(detail::RecoveryStage::DatasetWriteComponentsSynced);
    if (staged_head) detail::publish_staged_dataset_head(*staged_head, path, lock.parent_fd());
    else detail::publish_dataset_head(path, state->head, lock.parent_fd());
    if (probe) probe(ManagedWritePhase::Published, 0);
    return state->result;
}

void DatasetStore::Transaction::rollback() noexcept { state_.reset(); }

#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
#ifndef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
#error "TIPF reference requires frozen dictionary"
#endif
experimental::MemorySession::Staged experimental::MemorySession::stage(
        const Store& current, std::istream& request, std::stop_token stop) {
    auto draft = stage_draft(current, request, stop, false, nullptr);
    if (!draft.graph) return {current, draft.changes};
    return {Store(std::move(draft.graph)), draft.changes};
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
experimental::MemorySession::Draft experimental::MemorySession::stage_draft(
        const Store& current, std::istream& request, std::stop_token stop,
        bool pair, const Scope* peer) {
    auto prepared = prepare_ops(current, request, stop, pair, peer);
    return stage_prepared(current, std::move(prepared), stop);
}
experimental::MemorySession::Prepared experimental::MemorySession::prepare_ops(
        const Store& current, std::istream& request, std::stop_token stop,
        bool pair, const Scope* peer) {
#else
experimental::MemorySession::Draft experimental::MemorySession::stage_draft(
        const Store& current, std::istream& request, std::stop_token stop,
        bool pair, const Scope* peer) {
#endif
#else
experimental::MemorySession::Staged experimental::MemorySession::stage(
        const Store& current, std::istream& request, std::stop_token stop) {
#endif
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    if (current.graph_->on_disk() || current.graph_->has_dataset_blanks())
        throw std::invalid_argument("memory session requires a standalone eager graph");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    current.graph_->reject_apc_read_mutation();
#endif

    constexpr std::size_t workspace = 4 * 1024 * 1024;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
    auto operations = detail::parse_updates(request, detail::UpdateTargets::SingleGraph, workspace);
#else
    const auto operations = detail::parse_updates(request, detail::UpdateTargets::SingleGraph, workspace);
#endif
    if (operations.empty()) throw std::invalid_argument("memory session requires an update");
    for (const auto& op : operations) {
        check();
        if (op.action != detail::UpdateOperation::Action::Modify || !op.data_clause || op.where ||
            !op.read_graph.empty() || op.reads_named || op.writes.size() != 1 ||
            !op.writes.begin()->first.empty())
            throw std::invalid_argument("memory session supports only default graph INSERT DATA and DELETE DATA");
    }
    // DATA-only staging never queries the private graph. The endpoint
    // postings and statistics are derived state discarded on every change;
    // a no-op returns the original Store. Copy all remaining graph fields.
    const auto& base = *current.graph_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
    std::optional<Scope> pair_scope;
    if (pair) {
        // Narrow immutable eager state. No hidden disk/blank/override/frozen
        // posting path, no dictionary mutation and no graph-size expansion.
        if (!base.canonical_terms_ || !base.frozen_dictionary_ ||
            !base.dictionary_.empty() || !base.ids_.empty() ||
            base.dictionary_view().size() > 65536 ||
            std::any_of(base.dictionary_view().begin(), base.dictionary_view().end(),
                        [](const std::string& term) { return term.starts_with("_:"); }) ||
            base.triple_count_ < 8192 || base.triple_count_ > 16384 ||
            base.buckets_.size() < 2 || base.buckets_.size() > 64 ||
            base.disk_ || base.wal_terms_.size() || base.disk_changes_.size() ||
            base.disk_insertions_ || base.overlay_estimates_ ||
            operations.size() != 2)
            throw std::invalid_argument("TIPF reference unsupported base");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        if (base.frozen_endpoints_ || !base.incoming_overrides_.empty())
            throw std::invalid_argument("TIPF reference frozen endpoints");
#endif
        const auto& a = operations[0]; const auto& b = operations[1];
        if (a.silent || b.silent || a.scope != detail::UpdateOperation::Scope::Graph ||
            b.scope != detail::UpdateOperation::Scope::Graph)
            throw std::invalid_argument("TIPF reference unsupported operations");
        const auto& x = a.writes.begin()->second; const auto& y = b.writes.begin()->second;
        if (x.remove.size() != 1 || !x.insert.empty() || !y.remove.empty() || y.insert.size() != 1)
            throw std::invalid_argument("TIPF reference requires exact swap");
        const auto exact_iri = [&](const Query::Term& t) -> Id {
            const std::string_view s = t.text;
            if (t.variable || s.size() < 3 || s.size() > 256 || s.front() != '<' || s.back() != '>')
                return 0;
            const auto body = s.substr(1, s.size() - 2);
            if (std::any_of(body.begin(), body.end(), [](unsigned char ch) {
                    return ch <= 32 || ch >= 127 ||
                        std::string_view("<>\"{}|^\x60\\").find(static_cast<char>(ch)) != std::string_view::npos;
                }) || detail::rdf_value(s).kind != detail::RdfKind::Iri) return 0;
            const auto id = base.lookup(s);
            return id && base.term(id) == s ? id : 0;
        };
        const auto& old = x.remove.front(); const auto& next = y.insert.front();
        Scope scope{exact_iri(old.subject), exact_iri(old.predicate),
                    exact_iri(old.object), exact_iri(next.object)};
        if (!scope.subject || !scope.predicate || !scope.removed || !scope.inserted ||
            scope.subject != exact_iri(next.subject) || scope.predicate != exact_iri(next.predicate) ||
            scope.removed == scope.inserted)
            throw std::invalid_argument("TIPF reference existing same-subject swap required");
        const auto bucket = base.buckets_.find(scope.predicate);
        if (bucket == base.buckets_.end() || !bucket->second.size || bucket->second.size > 4096)
            throw std::invalid_argument("TIPF reference bucket bound");
        if (peer && (peer->predicate == scope.predicate || peer->removed == scope.removed ||
                     peer->removed == scope.inserted || peer->inserted == scope.removed ||
                     peer->inserted == scope.inserted))
            throw std::invalid_argument("TIPF reference overlapping writes");
        const auto contains = [&](Id object) {
            detail::Graph::Cursor cursor;
            cursor.reset(base, detail::Triple{scope.subject, scope.predicate, object});
            detail::Triple row{};
            return cursor.next(row);
        };
        check();
        if (!contains(scope.removed) || contains(scope.inserted))
            throw std::invalid_argument("TIPF reference exact membership required");
        pair_scope = scope;
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
    // All original parsing/semantic admission is complete before any private
    // Graph allocation. Keep the exact immutable base pin and parser vector.
    return Prepared(current.graph_, std::move(operations), pair_scope);
}
experimental::MemorySession::Draft experimental::MemorySession::stage_prepared(
        const Store& current, Prepared&& prepared, std::stop_token stop) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    current.graph_->reject_apc_read_mutation();
#endif
    if (!prepared.base_ || prepared.base_ != current.graph_ || prepared.operations_.empty())
        throw std::invalid_argument("TIPF prepared identity or consumed request");
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    // Consume first, no retry or reinterpretation. The local vector is moved,
    // not copied; no stream remains for a second parser invocation.
    const auto operations = std::move(prepared.operations_);
    const auto pair_scope = std::exchange(prepared.scope_, std::nullopt);
    prepared.base_.reset();
    const auto& base = *current.graph_;
    constexpr std::size_t workspace = 4 * 1024 * 1024;
    if (pair_scope) check();
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    // Restrict the endpoint delta to two exact existing-IRI DATA patterns.
    // The original parser and apply_updates still own all write semantics.
    Id swap_predicate = 0, swap_removed = 0, swap_inserted = 0;
    if (base.frozen_endpoints_ && base.canonical_terms_ && base.buckets_.size() == 1 &&
        operations.size() == 2 && !operations[0].silent && !operations[1].silent) {
        const auto& first = operations[0].writes.begin()->second;
        const auto& second = operations[1].writes.begin()->second;
        const auto exact_iri = [&](const Query::Term& term) -> Id {
            if (term.variable || term.text.size() < 3 || term.text.size() > 256 ||
                term.text.front() != '<' || term.text.back() != '>' ||
                !std::all_of(term.text.begin() + 1, term.text.end() - 1, [](unsigned char c) {
                    return c > 32 && c < 127 && c != '<' && c != '>' && c != '\\';
                })) return 0;
            const auto id = base.lookup(term.text);
            return id && base.term(id) == term.text ? id : 0;
        };
        if (first.remove.size() == 1 && first.insert.empty() &&
            second.insert.size() == 1 && second.remove.empty()) {
            const auto& before = first.remove.front();
            const auto& after = second.insert.front();
            const auto subject = exact_iri(before.subject);
            const auto predicate = exact_iri(before.predicate);
            const auto removed = exact_iri(before.object);
            const auto inserted = exact_iri(after.object);
            if (subject && subject == exact_iri(after.subject) && predicate &&
                predicate == exact_iri(after.predicate) && predicate == base.buckets_.begin()->first &&
                removed && inserted && removed != inserted) {
                swap_predicate = predicate;
                swap_removed = removed;
                swap_inserted = inserted;
            }
        }
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
#ifndef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
#error "B1 block pair fusion requires the frozen dictionary control"
#endif
    // B1 only: a local plan for a same-cardinality existing-ID DATA swap.
    // All preflight reads are against the immutable base. In particular,
    // no delete is deferred unless BOTH compressed directions are admissible.
    struct BlockReplacement {
        std::size_t index;
        std::vector<Pair> rows;
    };
    struct BlockFusion {
        detail::Triple removed, inserted;
        BlockReplacement so, os;
    };
    const auto fusion = [&]() -> std::optional<BlockFusion> {
        if (!base.canonical_terms_ || !base.frozen_dictionary_ || operations.size() != 2)
            return std::nullopt;
        const auto& a = operations[0];
        const auto& b = operations[1];
        if (a.silent || b.silent || a.scope != detail::UpdateOperation::Scope::Graph ||
            b.scope != detail::UpdateOperation::Scope::Graph) return std::nullopt;
        const auto& x = a.writes.begin()->second;
        const auto& y = b.writes.begin()->second;
        if (x.remove.size() != 1 || !x.insert.empty() || !y.remove.empty() || y.insert.size() != 1)
            return std::nullopt;
        const auto ids = [&](const Query::Pattern& pattern) -> std::optional<detail::Triple> {
            const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
            detail::Triple result{};
            for (std::size_t i = 0; i < terms.size(); ++i) {
                const auto& t = *terms[i];
                const std::string_view s = t.text;
                if (t.variable || s.size() < 3 || s.size() > 256 || s.front() != '<' || s.back() != '>')
                    return std::nullopt;
                const auto body = s.substr(1, s.size() - 2);
                if (std::any_of(body.begin(), body.end(), [](unsigned char ch) {
                    return ch <= 32 || ch >= 127 ||
                        std::string_view("<>\"{}|^\x60\\").find(static_cast<char>(ch)) != std::string_view::npos;
                }) || detail::rdf_value(s).kind != detail::RdfKind::Iri) return std::nullopt;
                const auto id = base.lookup(s);
                if (!id || base.term(id) != s) return std::nullopt;
                result[i] = id;
            }
            return result;
        };
        const auto removed = ids(x.remove.front());
        const auto inserted = ids(y.insert.front());
        if (!removed || !inserted || (*removed)[1] != (*inserted)[1] || *removed == *inserted)
            return std::nullopt;
        const auto it = base.buckets_.find((*removed)[1]);
        if (it == base.buckets_.end() || it->second.size < 4096 || it->second.size > 65536)
            return std::nullopt;
        const auto& bucket = it->second;
        const auto count = static_cast<std::size_t>(bucket.size);
        constexpr auto block_rows = detail::Graph::block_rows;
        // All blocks have the original fixed partition. Check touched and
        // adjacent headers/restarts before at() or decode(). Do not reinterpret
        // invalid metadata or modify it to make fusion succeed.
        const auto direction_plan = [&](const detail::Graph::Direction& direction, Pair old_pair,
                                        Pair new_pair, bool object_first) -> std::optional<BlockReplacement> {
            check();
            const auto& blocks = direction.blocks;
            if (blocks.size() != (count + block_rows - 1) / block_rows)
                throw std::logic_error("B1 block partition invariant");
            const auto metadata = [&](std::size_t i) -> const detail::Graph::Block& {
                const auto& block = blocks.at(i);
                const auto expected = std::min(block_rows, count - i * block_rows);
                constexpr auto interval = detail::Graph::Block::restart_interval;
                if (!expected || block.size != expected || block.object_first != object_first ||
                    !block.min_key || block.min_key > block.max_key || block.bytes.empty() ||
                    block.restarts.size() != (expected + interval - 1) / interval ||
                    block.restarts.empty() || block.restarts.front() != 0 ||
                    block.restarts.back() >= block.bytes.size() ||
                    std::adjacent_find(block.restarts.begin(), block.restarts.end(),
                                       std::greater_equal<>{}) != block.restarts.end())
                    throw std::logic_error("B1 block metadata invariant");
                return block;
            };
            const auto range = direction.chunk_range(old_pair.first);
            const auto candidate = direction.chunk_range(new_pair.first);
            if (range.first > range.second || range.second > blocks.size() ||
                candidate.first > candidate.second || candidate.second > blocks.size())
                throw std::logic_error("B1 block range invariant");
            // Strict conservative admission: a key spanning multiple block
            // headers is not admitted. A gap in the new key range is allowed
            // only after exact full-pair adjacent rank proof below.
            if (range.second - range.first != 1 || candidate.second - candidate.first > 1)
                return std::nullopt;
            const auto index = range.first;
            const auto& block = metadata(index);
            std::vector<Pair> rows;
            rows.reserve(block.size);
            std::size_t offset = 0;
            constexpr auto interval = detail::Graph::Block::restart_interval;
            for (std::size_t row = 0; row < block.size; ++row) {
                if (row % interval == 0 && block.restarts[row / interval] != offset)
                    throw std::logic_error("B1 block restart invariant");
                rows.push_back(block.decode(offset));
            }
            if (offset != block.bytes.size() || rows.front().first != block.min_key ||
                rows.back().first != block.max_key ||
                std::adjacent_find(rows.begin(), rows.end(), std::greater_equal<>{}) != rows.end())
                throw std::logic_error("B1 block ordering invariant");
            const auto old_at = std::lower_bound(rows.begin(), rows.end(), old_pair);
            const auto new_at = std::lower_bound(rows.begin(), rows.end(), new_pair);
            if (old_at == rows.end() || *old_at != old_pair ||
                (new_at != rows.end() && *new_at == new_pair)) return std::nullopt;
            std::optional<Pair> before, after;
            if (index != 0) {
                const auto& neighbor = metadata(index - 1);
                before = neighbor.at(neighbor.size - 1);
                if (before->first != neighbor.max_key || !(*before < rows.front()))
                    throw std::logic_error("B1 preceding full-pair invariant");
            }
            if (index + 1 != blocks.size()) {
                const auto& neighbor = metadata(index + 1);
                after = neighbor.at(0);
                if (after->first != neighbor.min_key || !(rows.back() < *after))
                    throw std::logic_error("B1 following full-pair invariant");
            }
            rows.erase(old_at);
            rows.insert(std::lower_bound(rows.begin(), rows.end(), new_pair), new_pair);
            // These checks use the complete (key,value) pair, not just key
            // bounds. The other blocks are unchanged and strictly ordered.
            // They prove the new pair absent globally and in the same rank
            // partition as the old pair (including a partial final block).
            if (rows.size() != block.size ||
                std::adjacent_find(rows.begin(), rows.end(), std::greater_equal<>{}) != rows.end() ||
                (before && !(*before < rows.front())) || (after && !(rows.back() < *after)))
                return std::nullopt;
            check();
            return BlockReplacement{index, std::move(rows)};
        };
        auto so = direction_plan(bucket.so, {(*removed)[0], (*removed)[2]},
                                 {(*inserted)[0], (*inserted)[2]}, false);
        if (!so) return std::nullopt;
        auto os = direction_plan(bucket.os, {(*removed)[2], (*removed)[0]},
                                 {(*inserted)[2], (*inserted)[0]}, true);
        if (!os) return std::nullopt;
        check();
        return BlockFusion{*removed, *inserted, std::move(*so), std::move(*os)};
    }();
    unsigned fusion_calls = 0;
#endif
    auto next = std::make_shared<detail::Graph>();
    next->visible_blanks_ = base.visible_blanks_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    // The owner is immutable and lives as long as any Store/reader pin
    // or private next stage retains it. Stage never changes a shared term.
    if (base.frozen_dictionary_) {
        next->frozen_dictionary_ = base.frozen_dictionary_;
        next->dictionary_.clear();
    } else {
#endif
        next->dictionary_ = base.dictionary_;
        next->ids_ = base.ids_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    }
#endif
    next->buckets_ = base.buckets_;
    next->triple_count_ = base.triple_count_;
    next->canonical_terms_ = base.canonical_terms_;
    next->disk_ = base.disk_;
    next->memory_budget_ = base.memory_budget_;
    next->wal_terms_ = base.wal_terms_;
    next->disk_changes_ = base.disk_changes_;
    next->disk_insertions_ = base.disk_insertions_;
    next->overlay_estimates_ = base.overlay_estimates_;
    const auto result = detail::apply_updates(operations, false,
        [&](const std::string&, const Query&, const auto&) {
            throw std::logic_error("unexpected memory update WHERE");
        },
        [&](const std::string&
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
            graph_name
#endif
            , std::istream& triples, Store::Edit action) {
            check();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
            if (fusion) {
                const auto removing = fusion_calls == 0;
                if (!graph_name.empty() || fusion_calls > 1 ||
                    action != (removing ? Store::Edit::Delete : Store::Edit::Insert))
                    throw std::logic_error("B1 staged callback invariant");
                const auto& expected = removing ? fusion->removed : fusion->inserted;
                const auto groups = next->read_triples(triples, action);
                const Pair pair{expected[0], expected[2]};
                if (groups.size() != 1 || groups.begin()->first != expected[1] ||
                    groups.begin()->second.size() != 1 || groups.begin()->second.front() != pair ||
                    next->frozen_dictionary_ != base.frozen_dictionary_ ||
                    !next->dictionary_.empty() || !next->ids_.empty())
                    throw std::logic_error("B1 staged triple/dictionary invariant");
                ++fusion_calls;
                // No query or visible change occurs between these two DATA
                // callbacks. Deletion's exact count is local to staging.
                if (removing) return std::uint64_t{1};
                check();
                const auto pos = next->buckets_.find(expected[1]);
                const auto original = base.buckets_.find(expected[1]);
                if (pos == next->buckets_.end() || original == base.buckets_.end() ||
                    pos->second.size != original->second.size || next->triple_count_ != base.triple_count_)
                    throw std::logic_error("B1 private bucket invariant");
                auto& bucket = pos->second;
                // Encode both locally before either private block is changed.
                // Existing Graph::encode is the sole format implementation.
                const auto encode = [&](const BlockReplacement& plan, const detail::Graph::Direction& dir,
                                        const detail::Graph::Direction& prev, bool object_first) {
                    if (dir.blocks.size() != prev.blocks.size() || plan.index >= dir.blocks.size() ||
                        dir.blocks[plan.index].size != plan.rows.size() ||
                        dir.blocks[plan.index].object_first != object_first)
                        throw std::logic_error("B1 replacement partition invariant");
                    auto result = detail::Graph::encode(plan.rows, object_first);
                    if (result.blocks.size() != 1 || !result.index.empty() ||
                        result.blocks.front().size != plan.rows.size() ||
                        result.blocks.front().object_first != object_first ||
                        result.blocks.front().min_key != plan.rows.front().first ||
                        result.blocks.front().max_key != plan.rows.back().first)
                        throw std::logic_error("B1 local encoding invariant");
                    return std::move(result.blocks.front());
                };
                auto so = encode(fusion->so, bucket.so, original->second.so, false);
                check();
                auto os = encode(fusion->os, bucket.os, original->second.os, true);
                check();
                const auto install = [](detail::Graph::Direction& direction, std::size_t index,
                                        detail::Graph::Block block) {
                    auto& prior = direction.blocks[index];
                    const bool header_changed = prior.min_key != block.min_key || prior.max_key != block.max_key;
                    prior = std::move(block);
                    if (header_changed) direction.build_index();
                };
                // Both encodings are validated. Even a later allocation or
                // cancellation discards this whole private stage, not a
                // partially updated generation or silently retried delete.
                install(bucket.so, fusion->so.index, std::move(so));
                install(bucket.os, fusion->os.index, std::move(os));
                check();
                return std::uint64_t{1};
            }
#endif
            return next->apply_changes(triples, action);
        }, detail::UpdateTargets::SingleGraph, workspace);
    check();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
    if (fusion && (fusion_calls != 2 || result.deleted != 1 || result.inserted != 1 ||
                   next->triple_count_ != base.triple_count_))
        throw std::logic_error("B1 exact receipt invariant");
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
    if (!result.inserted && !result.deleted) {
        if (pair_scope) throw std::logic_error("TIPF reference zero receipt");
        return {nullptr, result, {}};
    }
#else
    if (!result.inserted && !result.deleted) return {current, result};
#endif
    next->statistics_.clear();
    // Keep the existing hash capacity hint without copying posting nodes or
    // their encoded payload. The full rebuild below remains authoritative.
    const auto prepare = [](auto& scratch, const auto& previous) {
        scratch.max_load_factor(previous.max_load_factor());
        if (previous.bucket_count() > 1) scratch.rehash(previous.bucket_count());
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (swap_predicate && result.inserted == 1 && result.deleted == 1 &&
        next->stage_endpoint_swap(base, swap_predicate, swap_removed, swap_inserted)) {
        // Same subject and predicate, with a different object: outgoing
        // degrees are unchanged; only the two incoming endpoints differ.
    } else {
        prepare(next->outgoing_, base.frozen_endpoints_ ? base.frozen_endpoints_->outgoing : base.outgoing_);
        prepare(next->incoming_, base.frozen_endpoints_ ? base.frozen_endpoints_->incoming : base.incoming_);
        next->rebuild_postings();
        next->freeze_inline_endpoints();
    }
#else
    prepare(next->outgoing_, base.outgoing_);
    prepare(next->incoming_, base.incoming_);
    next->rebuild_postings();
#endif
    check();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    // Experimental fixed threshold (includes reserved ID 0), not an
    // asserted optimum. W0's 16,386-slot dictionary crosses it on the
    // final successful seed. Small volatile graphs remain inline.
    constexpr std::size_t frozen_minimum_slots = 16384;
    if (!next->frozen_dictionary_ && next->dictionary_view().size() >= frozen_minimum_slots)
        next->freeze_inline_dictionary();
    check();
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
    if (pair_scope && (result.deleted != 1 || result.inserted != 1 ||
        next->triple_count_ != base.triple_count_ || next->buckets_.size() != base.buckets_.size() ||
        next->frozen_dictionary_ != base.frozen_dictionary_ || !next->dictionary_.empty() ||
        !next->ids_.empty() || !next->statistics_.empty()))
        throw std::logic_error("TIPF reference staged invariant");
    return {std::move(next), result, pair_scope};
#else
    return {Store(std::move(next)), result};
#endif
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
experimental::MemorySession::PairStages experimental::MemorySession::pair_reference(
        const Store& current, std::string_view first, std::string_view second,
        std::stop_token stop, PairFault fault) {
    const auto check = [&] { if (stop.stop_requested()) throw std::runtime_error("query cancelled"); };
    check();
    constexpr std::size_t request_cap = 16 * 1024;
    if (first.empty() || second.empty() || first.size() > request_cap || second.size() > request_cap)
        throw std::length_error("TIPF reference request bound");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
    std::istringstream a{std::string(first)}, b{std::string(second)};
    auto first_ops = prepare_ops(current, a, stop, true, nullptr);
    const auto first_scope = first_ops.scope();
    if (!first_scope) throw std::logic_error("TIPF prepared first scope");
    auto second_ops = prepare_ops(current, b, stop, true, &*first_scope);
    if (!second_ops.scope()) throw std::logic_error("TIPF prepared second scope");
    // Both scope admissions are complete before either private image exists.
    // A future owner can register these independently under its ticket lock.
    auto peer = stage_prepared(current, std::move(first_ops), stop);
    if (!peer.graph || !peer.scope) throw std::logic_error("TIPF reference first draft");
    if (fault == PairFault::AfterFirst) throw std::bad_alloc();
    check();
    auto draft = stage_prepared(current, std::move(second_ops), stop);
#else
    std::istringstream a{std::string(first)};
    auto peer = stage_draft(current, a, stop, true, nullptr);
    if (!peer.graph || !peer.scope) throw std::logic_error("TIPF reference first draft");
    if (fault == PairFault::AfterFirst) throw std::bad_alloc();
    check();
    std::istringstream b{std::string(second)};
    auto draft = stage_draft(current, b, stop, true, &*peer.scope);
#endif
    if (!draft.graph || !draft.scope) throw std::logic_error("TIPF reference second draft");
    if (fault == PairFault::BeforePatch) throw std::bad_alloc();
    check();
    auto& latest = *peer.graph;
    auto& next = *draft.graph;
    const auto& base = *current.graph_;
    const auto& scope = *peer.scope;
    if (peer.graph.use_count() != 1 || draft.graph.use_count() != 1 ||
        latest.frozen_dictionary_ != base.frozen_dictionary_ || next.frozen_dictionary_ != base.frozen_dictionary_ ||
        latest.triple_count_ != base.triple_count_ || next.triple_count_ != base.triple_count_ ||
        latest.buckets_.size() != base.buckets_.size() || next.buckets_.size() != base.buckets_.size() ||
        latest.memory_budget_ != base.memory_budget_ || next.memory_budget_ != base.memory_budget_)
        throw std::logic_error("TIPF reference mutable draft invariant");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (latest.frozen_endpoints_ || next.frozen_endpoints_ ||
        !latest.incoming_overrides_.empty() || !next.incoming_overrides_.empty())
        throw std::logic_error("TIPF reference endpoint root invariant");
#endif
    const auto old = base.buckets_.find(scope.predicate);
    const auto src = latest.buckets_.find(scope.predicate);
    const auto dst = next.buckets_.find(scope.predicate);
    if (old == base.buckets_.end() || src == latest.buckets_.end() || dst == next.buckets_.end() ||
        old->second.size != src->second.size || old->second.size != dst->second.size)
        throw std::logic_error("TIPF reference bucket invariant");
    detail::Graph::Bucket replacement = src->second; // complete SO+OS, no shared mutable value
    check();
    dst->second = std::move(replacement);
    if (fault == PairFault::AfterBucket) throw std::bad_alloc();
    for (Id id : {scope.removed, scope.inserted}) {
        check();
        const auto found = latest.incoming_.find(id);
        if (found == latest.incoming_.end()) next.incoming_.erase(id);
        else {
            detail::Graph::Posting value = found->second;
            next.incoming_.insert_or_assign(id, std::move(value));
        }
    }
    check();
    // No Store handle escaped before the complete patch. Both results are
    // immutable, and this reference performs no Owner publication or ACK.
    return {{Store(std::move(peer.graph)), peer.changes},
            {Store(std::move(draft.graph)), draft.changes}};
}

#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
experimental::MemorySession::Staged experimental::MemorySession::prepared_reference_probe(
        const Store& current, std::string_view request, const Store& different_base,
        std::stop_token stop, PreparedFault fault) {
    if (request.empty() || request.size() > 16 * 1024)
        throw std::length_error("TIPF prepared request bound");
    if (current.graph_ == different_base.graph_) throw std::invalid_argument("TIPF probe different base required");
    std::istringstream in{std::string(request)};
    auto prepared = prepare_ops(current, in, stop, true, nullptr);
    if (!prepared.scope()) throw std::logic_error("TIPF probe missing scope");
    // Wrong immutable base must be rejected before consuming the parser vector.
    bool wrong_rejected = false;
    try { (void)stage_prepared(different_base, std::move(prepared), stop); }
    catch (const std::invalid_argument&) { wrong_rejected = true; }
    if (!wrong_rejected || !prepared.scope()) throw std::logic_error("TIPF prepared wrong base admission");
    // Remove source stream contents. Stage takes a consumed Prepared only.
    in.str(std::string{});
    if (fault == PreparedFault::BadAllocAfterPrepare) throw std::bad_alloc();
    if (fault == PreparedFault::CancelAfterPrepare) {
        std::stop_source source; source.request_stop();
        (void)stage_prepared(current, std::move(prepared), source.get_token());
        throw std::logic_error("TIPF prepared post-parse cancellation accepted");
    }
    auto draft = stage_prepared(current, std::move(prepared), stop);
    bool reuse_rejected = false;
    try { (void)stage_prepared(current, std::move(prepared), stop); }
    catch (const std::invalid_argument&) { reuse_rejected = true; }
    if (!reuse_rejected || prepared.scope() || !draft.graph || !draft.scope || draft.graph.use_count() != 1)
        throw std::logic_error("TIPF prepared consumed request invariant");
    return {Store(std::move(draft.graph)), draft.changes};
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE
experimental::MemorySession::ApcEvidence experimental::MemorySession::apc_reference(
        const Store& current, std::string_view first, std::string_view second,
        const Store& independent_first, const Store& independent_final,
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
        std::stop_token stop, ApcFault fault, bool owner_mode, bool reverse_actor, bool read_mode, bool q3_mode, bool bridge_mode) {
#else
        std::stop_token stop, ApcFault fault, bool owner_mode, bool reverse_actor, bool read_mode, bool q3_mode) {
#endif
#else
        std::stop_token stop, ApcFault fault, bool owner_mode, bool reverse_actor, bool read_mode) {
#endif
#else
        std::stop_token stop, ApcFault fault, bool owner_mode, bool reverse_actor) {
#endif
#else
        std::stop_token stop, ApcFault fault) {
        constexpr bool owner_mode=false;
#endif
    // Correctness reference only. Independent serial Stores were constructed
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    // by the caller before entry. No populated Graph or draft is constructed;
    // the optional serial consumer creates only an empty read shell.
#else
    // by the caller before entry. This body never stages or constructs a Graph.
#endif
    using G = detail::Graph;
    const auto check_token = [](std::stop_token token) {
        if (token.stop_requested()) throw std::runtime_error("query cancelled");
    };
    const auto check = [&] { check_token(stop); };
    const auto need = [](bool ok, const char* why) { if (!ok) throw std::logic_error(why); };
    check();
    constexpr std::size_t request_cap = 16 * 1024;
    constexpr std::size_t workspace = 4 * 1024 * 1024;
    constexpr std::size_t canonical_term_cap = 256; // unchanged TIPF Prepared IRI admission.
    constexpr std::size_t data_frame_cap = 3 * canonical_term_cap + 2 + 3; // separators + " .\n".
    static_assert(data_frame_cap == 773);
    // This is a post-allocation vector-capacity bound for this finite test,
    // not a byte allocator or a production reservation. Real process AS remains bounded.
    constexpr std::size_t capsule_cap = 1024 * 1024;
    if (first.empty() || second.empty() || first.size() > request_cap || second.size() > request_cap)
        throw std::length_error("APC reference request bound");
    const auto anchor = current.graph_;
    const auto& base = *anchor;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    base.reject_apc_read_mutation();
#endif
    if (!base.statistics_.empty()) throw std::invalid_argument("APC statistics root outside scope");
    std::optional<Prepared> pa,pb;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    if(!owner_mode&&!bridge_mode){
#else
    if(!owner_mode){
#endif
        std::istringstream a{std::string(first)}, b{std::string(second)};
        pa.emplace(prepare_ops(current,a,stop,true,nullptr));
        const auto scope_a=pa->scope();
        need(scope_a.has_value(),"APC first exact scope");
        pb.emplace(prepare_ops(current,b,stop,true,&*scope_a));
        need(pb->scope().has_value(),"APC second exact scope");
        if(fault==ApcFault::CancelAfterPrepare){
            std::stop_source cancelled;cancelled.request_stop();
            check_token(cancelled.get_token());
            throw std::logic_error("APC cancelled token unexpectedly accepted");
        }
        if(fault==ApcFault::AfterPrepare)throw std::bad_alloc();
    }
    struct Incoming {
        Id id{};
        std::optional<G::Posting> value; // null is a tombstone, not fallback.
    };
    struct Capsule {
        Scope scope;
        G::Bucket bucket;
        std::array<Incoming, 2> incoming;
        std::size_t retained_capacity{};
        std::size_t row_scratch_capacity{};
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    using BvOwner=experimental::MemoryGenerationOwner;
    // Aliasing shared_ptr preserves exact prior Capsule sizeof/layout. Lease
    // is declared first and destroyed last, after retained encoded payload.
    struct ChargedCapsule {
        std::shared_ptr<BvOwner::BridgeLease> lease;
        Capsule value;
    };
#endif
    struct View {
        std::shared_ptr<const G> anchor;
        std::array<std::shared_ptr<const Capsule>, 2> patches{};
        std::size_t count{};
    };
    ApcEvidence evidence{};
    const auto capacity_add = [&](std::size_t& total, std::size_t n, std::size_t width) {
        if (total > capsule_cap || (width && n > (capsule_cap - total) / width))
            throw std::length_error("APC resident capacity bound");
        total += n * width;
    };
    const auto posting_entries = [&](const G::Posting* p) {
        std::vector<std::pair<Id,Id>> rows;
        if (!p) return rows;
        need(p->size() && p->size() <= base.buckets_.size(), "APC posting cardinality");
        rows.reserve(p->size());
        if (p->bits.empty()) {
            need(p->counts.empty(), "APC uncompressed degree shape");
            rows = p->entries;
        } else {
            need(p->entries.empty() && p->counts.size() == p->size(), "APC compressed degree shape");
            G::Posting::Iterator it;
            for (std::size_t rank = 0; rank < p->counts.size(); ++rank) {
                check();
                const auto key = it.next(*p);
                need(key != 0, "APC compressed rank underflow");
                rows.emplace_back(key, p->counts[rank]);
            }
            need(it.next(*p) == 0, "APC compressed rank overflow");
        }
        std::uint64_t total = 0;
        Id prior = 0;
        for (const auto& [pred, degree] : rows) {
            need(pred > prior && base.buckets_.contains(pred) && degree && degree <= base.triple_count_,
                 "APC exact positive ordered degree");
            prior = pred;
            total += degree;
        }
        need(total == p->total && total <= base.triple_count_, "APC exact posting total");
        return rows;
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    const auto build = [&](const Store& exact_base, Prepared&& prepared, bool inject,
                           std::size_t& callback_max, auto&& scratch_hook,
                           std::shared_ptr<BvOwner::BridgeLease> charge={}) {
#else
    const auto build = [&](const Store& exact_base, Prepared&& prepared, bool inject,
                           std::size_t& callback_max, auto&& scratch_hook) {
#endif
        if (!prepared.base_ || prepared.base_ != exact_base.graph_ ||
            prepared.base_ != anchor || !prepared.scope_ || prepared.operations_.empty())
            throw std::invalid_argument("APC wrong immutable base or consumed Prepared");
        check();
        const auto scope = *prepared.scope_;
        const auto operations = std::move(prepared.operations_);
        prepared.scope_.reset(); prepared.base_.reset();
        // Original apply_updates owns staged DATA callbacks and bounds. Exact
        // canonical existing IRI lexical frame, no mutable dictionary or second parser.
        unsigned calls = 0;
        const auto result = detail::apply_updates(operations, false,
            [&](const std::string&, const Query&, const auto&) { throw std::logic_error("APC WHERE"); },
            [&](const std::string& graph_name, std::istream& triples, Store::Edit action) {
                check();
                need(graph_name.empty() && calls < 2 &&
                     action == (calls == 0 ? Store::Edit::Delete : Store::Edit::Insert), "APC callback sequence");
                const Id obj = calls == 0 ? scope.removed : scope.inserted;
                std::string want;
                want.append(base.term(scope.subject)); want.push_back(' ');
                want.append(base.term(scope.predicate)); want.push_back(' ');
                want.append(base.term(obj)); want.append(" .\n");
                need(want.size() <= data_frame_cap, "APC exact callback byte bound");
                callback_max=std::max(callback_max,want.size());
                for (unsigned char ch : want)
                    need(triples.get() == ch, "APC callback exact RDF frame");
                need(triples.get() == std::char_traits<char>::eof() && triples.eof() && !triples.bad(),
                     "APC callback exact EOF");
                ++calls;
                return std::uint64_t{1};
            }, detail::UpdateTargets::SingleGraph, workspace);
        need(calls == 2 && result.deleted == 1 && result.inserted == 1, "APC exact receipt");
        const auto found = base.buckets_.find(scope.predicate);
        need(found != base.buckets_.end() && found->second.size && found->second.size <= 4096,
             "APC bounded local bucket");
        std::vector<Pair> pairs;
        pairs.reserve(static_cast<std::size_t>(found->second.size));
        for (const auto& block : found->second.so.blocks) {
            check();
            need(block.size <= G::block_rows && pairs.size() <= found->second.size &&
                 block.size <= found->second.size - pairs.size(), "APC bounded block rows");
            std::size_t offset = 0;
            for (std::size_t i = 0; i < block.size; ++i) pairs.push_back(block.decode(offset));
            need(offset == block.bytes.size(), "APC exact SO decode framing");
        }
        need(pairs.size() == found->second.size && std::is_sorted(pairs.begin(), pairs.end()) &&
             std::adjacent_find(pairs.begin(), pairs.end()) == pairs.end(), "APC ordered original bucket");
        const Pair removed{scope.subject, scope.removed}, inserted{scope.subject, scope.inserted};
        const auto old = std::lower_bound(pairs.begin(), pairs.end(), removed);
        need(old != pairs.end() && *old == removed && !std::binary_search(pairs.begin(), pairs.end(), inserted),
             "APC exact membership before edit");
        pairs.erase(old);
        pairs.insert(std::lower_bound(pairs.begin(), pairs.end(), inserted), inserted);
        std::size_t row_capacity = 0; capacity_add(row_capacity, pairs.capacity(), sizeof(Pair));
        if (inject && fault == ApcFault::AfterRows) throw std::bad_alloc();
        scratch_hook(); // test-only owner rendezvous while actual local decoded rows are live.
        check();
        auto bucket = G::make_bucket(pairs, {}); // existing exact SO/OS codec and chunk indexes.
        check();
        if (inject && fault == ApcFault::AfterBucket) throw std::bad_alloc();
        need(bucket.size == found->second.size, "APC count-preserving bucket");
        std::array<Incoming, 2> incoming{};
        std::size_t retained = sizeof(Capsule);
        const auto direction_capacity = [&](const G::Direction& d) {
            capacity_add(retained,d.blocks.capacity(),sizeof(G::Block));
            capacity_add(retained,d.index.capacity(),sizeof(G::ChunkIndex));
            for (const auto& block : d.blocks) {
                capacity_add(retained,block.bytes.capacity(),sizeof(std::uint8_t));
                capacity_add(retained,block.restarts.capacity(),sizeof(std::uint16_t));
            }
        };
        direction_capacity(bucket.so); direction_capacity(bucket.os);
        for (std::size_t i = 0; i < 2; ++i) {
            check();
            const auto id = i == 0 ? scope.removed : scope.inserted;
            const auto it = base.incoming_.find(id);
            const auto* prior = it == base.incoming_.end() ? nullptr : &it->second;
            auto entries = posting_entries(prior);
            const auto edge = std::lower_bound(entries.begin(), entries.end(), scope.predicate,
                [](const auto& x, Id p) { return x.first < p; });
            if (i == 0) {
                need(edge != entries.end() && edge->first == scope.predicate && edge->second,
                     "APC remove exact existing degree");
                if (--edge->second == 0) entries.erase(edge);
            } else if (edge != entries.end() && edge->first == scope.predicate) {
                need(edge->second < std::numeric_limits<Id>::max(), "APC degree overflow");
                ++edge->second;
            } else entries.insert(edge,{scope.predicate,1});
            incoming[i].id = id;
            if (!entries.empty()) {
                G::Posting p;
                for (const auto& [pred, count] : entries) {
                    (void)pred;
                    p.total += count;
                }
                need(p.total && p.total <= base.triple_count_ &&
                     entries.size() <= base.buckets_.size(), "APC bounded exact posting");
                p.entries = std::move(entries);
                p.seal();
                capacity_add(retained,p.entries.capacity(),sizeof(std::pair<Id,Id>));
                capacity_add(retained,p.bits.capacity(),sizeof(std::uint8_t));
                capacity_add(retained,p.counts.capacity(),sizeof(Id));
                incoming[i].value.emplace(std::move(p));
            }
            if (inject && i == 0 && fault == ApcFault::AfterFirstPosting) throw std::bad_alloc();
        }
        check();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
        if(charge){
            auto owned=std::make_shared<const ChargedCapsule>(ChargedCapsule{
                std::move(charge),Capsule{scope,std::move(bucket),std::move(incoming),retained,row_capacity}});
            const auto* payload=&owned->value;
            return std::shared_ptr<const Capsule>(std::move(owned),payload);
        }
        return std::make_shared<const Capsule>(Capsule{scope,std::move(bucket),std::move(incoming),retained,row_capacity});
#else
        return std::make_shared<const Capsule>(Capsule{scope,std::move(bucket),std::move(incoming),retained,row_capacity});
#endif
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
        const auto read_shell=[&](const std::shared_ptr<const View>& root){
            need(root&&root->anchor==anchor&&root->count<=2&&!base.apc_read_shell()&&
                 !base.on_disk()&&!base.has_dataset_blanks()&&base.canonical_terms_&&base.frozen_dictionary_&&
                 base.statistics_.empty()&&base.dictionary_.empty()&&base.ids_.empty(),
                 "APC reader concrete frozen anchor scope");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
            need(!base.frozen_endpoints_&&base.incoming_overrides_.empty(),"APC reader inline anchor postings");
#endif
            auto shell=std::make_shared<G>();
            shell->dictionary_.clear();shell->frozen_dictionary_=base.frozen_dictionary_;
            shell->triple_count_=base.triple_count_;shell->canonical_terms_=base.canonical_terms_;
            auto& v=shell->apc_read_;
            v.root=root;v.anchor=root->anchor.get();v.count=root->count;
            for(std::size_t i=0;i<root->count;++i){
                const auto& capsule=root->patches[i];
                need(capsule&&base.buckets_.contains(capsule->scope.predicate),"APC reader exact bucket scope");
                v.buckets[i]={capsule->scope.predicate,&capsule->bucket};
                for(std::size_t j=0;j<2;++j){
                    const auto& x=capsule->incoming[j];
                    need(x.id!=0,"APC reader incoming identity");
                    v.incoming[2*i+j]={x.id,x.value?&*x.value:nullptr};
                }
            }
            need(shell->buckets_.empty()&&shell->incoming_.empty()&&shell->outgoing_.empty()&&
                 shell->dictionary_.empty()&&shell->ids_.empty()&&shell->frozen_dictionary_==base.frozen_dictionary_,
                 "APC reader no graph payload copy");
            return std::shared_ptr<const G>(std::move(shell));
        };
        const auto parse_read=[&](std::string_view request,Query::Form form,std::stop_token token){
            check_token(token);
            if(request.empty()||request.size()>1024*1024)throw std::length_error("APC reader request size");
            std::istringstream in{std::string(request)};auto query=parse_query(in);
            if(query.form!=form||query.has_dataset_clause()||query.group||
               query.distinct||query.limit||query.offset||!query.order.empty()||
               !query.aggregates.empty()||!query.group_by.empty()||!query.group_expressions.empty()||
               !query.having.empty()||query.trailing_values||!query.select_expressions.empty())
                throw std::invalid_argument("APC reader supports plain default SELECT and ASK");
            return query;
        };
        const auto account=[](std::size_t& rows,std::size_t& remaining,const Store::Row& row){
            if(++rows>100000)throw std::length_error("APC reader result row limit");
            for(const auto term:row){
                if(!remaining||term.size()>remaining-1)throw std::length_error("APC reader result byte limit");
                remaining-=term.size()+1;
            }
        };
        const auto bounded_select=[&](const Store& store,std::string_view request,auto&& emit,std::stop_token token){
            const auto query=parse_read(request,Query::Form::Select,token);
            std::size_t rows=0,remaining=16*1024*1024;
            store.select_parallel(query,[&](const Store::Row& row){
                account(rows,remaining,row);check_token(token);emit(row);
            },1,token);
            check_token(token);
        };
        const auto read_ask=[&](const Store& store,std::string_view request,std::stop_token token){
            const auto query=parse_read(request,Query::Form::Ask,token);
            return store.ask_parallel(query,1,token);
        };
#endif
    auto old_root=std::make_shared<const View>(View{anchor,{},0});
    std::shared_ptr<const View> first_root,final_root;
    std::shared_ptr<const Capsule> ca,cb;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    std::unique_ptr<BvOwner> bridge_owner;
    std::shared_ptr<BvOwner::BridgeLedger> bridge_ledger;
    std::optional<BvOwner::ReadPin> bv_old_pin,bv_first_pin,bv_final_pin;
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
    need(!q3_mode||(owner_mode&&!read_mode&&fault==ApcFault::None),"APC concurrent reader exact mode");
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
    using Owner = experimental::apc_test::Owner<View,Capsule,Scope>;
    std::unique_ptr<Owner> owner_ref;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    if(bridge_mode){
        need(!owner_mode&&!read_mode&&!q3_mode&&fault==ApcFault::None,"APC bridge distinct scope");
        need(!base.apc_read_shell()&&!base.on_disk()&&!base.has_dataset_blanks()&&base.canonical_terms_&&
             base.frozen_dictionary_&&base.dictionary_.empty()&&base.ids_.empty()&&base.dictionary_view().size()<=65536&&
             base.triple_count_>=8192&&base.triple_count_<=16384&&base.buckets_.size()>=2&&base.buckets_.size()<=64&&
             !base.wal_terms_.size()&&!base.disk_changes_.size()&&!base.disk_insertions_&&!base.overlay_estimates_&&
             base.statistics_.empty()&&std::none_of(base.dictionary_view().begin(),base.dictionary_view().end(),
                 [](const std::string& term){return term.starts_with("_:");}),
             "APC bridge exact eligible concrete anchor before private owner construction");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        need(!base.frozen_endpoints_&&base.incoming_overrides_.empty(),"APC bridge inline endpoints before construction");
#endif
        BvOwner::Limits limits;limits.readers=3;limits.generations=3;limits.graph_triples=16384;
        bridge_owner=std::unique_ptr<BvOwner>(new BvOwner(limits,current)); // private construction, not retagging
        auto& owner=*bridge_owner;bridge_ledger=owner.bridge_ledger_;
        const auto initial=owner.version();
        need(initial.revision==0,"APC bridge initial Version");
        bv_old_pin.emplace(owner.pin());
        const auto ordinary_refused=[&](BvOwner& o){
            std::stop_source stopped;stopped.request_stop();bool rejected=false;
            try{(void)o.update("not a parsed update",o.version(),stopped.get_token());}
            catch(const std::invalid_argument& e){rejected=std::string_view(e.what())=="APC bridge owner forbids ordinary update";}
            need(rejected,"APC bridge ordinary route before parse/stop");++evidence.bv_routes;
        };
        const auto busy=[&](BvOwner& o,BvOwner::Version expected){
            bool rejected=false;
            try{(void)o.bridge_reserve("capacity probe",expected,{});}catch(const BvOwner::Busy&){rejected=true;}
            need(rejected,"APC bridge capacity probe preparse refusal");++evidence.bv_caps;
        };
        const auto ledger_is=[&](BvOwner& o,std::size_t pending,std::size_t committed,std::size_t reserved,std::size_t retained){
            const auto l=o.bridge_snapshot();
            need(l.pending==pending&&l.committed_input==committed&&l.reserved_input==reserved&&
                 l.reserved_credit==pending*BvOwner::bridge_ticket_credit&&
                 l.retained_credit==retained*BvOwner::bridge_ticket_credit,
                 "APC bridge exact pending/input/credit accounting");
        };
        ordinary_refused(owner);
        {
            BvOwner normal(limits);bool rejected=false;
            try{(void)normal.bridge_reserve("not a parsed update",normal.version(),{});}
            catch(const std::invalid_argument& e){rejected=std::string_view(e.what())=="APC bridge requires private tagged owner";}
            need(rejected,"APC bridge wrong normal owner preparse");++evidence.bv_routes;
        }
        {
            auto foreign=initial;foreign.epoch[0]^=1;bool rejected=false;
            try{(void)owner.bridge_reserve("not a parsed update",foreign,{});}catch(const BvOwner::Stale&){rejected=true;}
            need(rejected,"APC bridge foreign epoch stale");++evidence.bv_stale;
            std::stop_source stopped;stopped.request_stop();rejected=false;
            try{(void)owner.bridge_reserve("not a parsed update",foreign,stopped.get_token());}
            catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
            need(rejected,"APC bridge stop-first admission");++evidence.bv_cancel;
        }
        {
            BvOwner overflow(limits,current);
            auto v=overflow.version();v.revision=std::numeric_limits<std::uint64_t>::max();
            overflow.current_.store(std::make_shared<const BvOwner::Generation>(BvOwner::Generation{current,v}));
            bool rejected=false;
            try{(void)overflow.bridge_reserve("never parsed",v,stop);}
            catch(const std::length_error& e){rejected=std::string_view(e.what())=="memory generation version exhausted";}
            need(rejected&&overflow.version()==v,"APC bridge unexposed revision exhaustion before parser");
            ++evidence.bv_overflow;
        }
        using Ticket=BvOwner::BridgeTicket;
        using Lease=BvOwner::BridgeLease;
        using Generation=BvOwner::Generation;
        const auto scoped=[](Scope s){return BvOwner::BridgeScope{s.predicate,s.removed,s.inserted};};
        const auto current_dependency=[&](const Ticket& t,const std::shared_ptr<const View>& prev,const Scope& scope){
            need(t.base&&prev&&prev->anchor==anchor&&prev->count==t.base->version.revision,
                 "APC bridge exact admitted root Version");
            const auto& g=*t.base->store.graph_;
            if(prev->count){
                need(g.apc_read_shell()&&g.apc_read_.root==prev&&g.resident_bucket(scope.predicate)==&base.buckets_.at(scope.predicate),
                     "APC bridge unchanged local bucket dependency");
                for(Id id:{scope.removed,scope.inserted})
                    need(g.posting(g.incoming_,id)==base.posting(base.incoming_,id),"APC bridge unchanged incoming dependency");
            }else need(t.base->store.graph_==anchor,"APC bridge original concrete generation identity");
            need(g.frozen_dictionary_==base.frozen_dictionary_&&g.posting(g.outgoing_,scope.subject)==base.posting(base.outgoing_,scope.subject),
                 "APC bridge unchanged dictionary/outgoing dependency");
            for(Id id:{scope.removed,scope.inserted}){
                G::Cursor cursor;cursor.reset(g,{scope.subject,scope.predicate,id});detail::Triple row{};
                need(cursor.next(row)==(id==scope.removed),"APC bridge exact admitted membership");
            }
        };
        const std::array<std::string_view,2> requests=reverse_actor?std::array<std::string_view,2>{second,first}:
                                                                  std::array<std::string_view,2>{first,second};
        const std::size_t winner=reverse_actor?1:0,loser=1-winner;
        std::array<std::size_t,2> frames{};
        {
            // Actual owner reserves both before either parser; tickets outlive
            // all worker-local parser/scratch and explicit candidate disposal.
            auto t0=owner.bridge_reserve(requests[0],initial,stop);
            auto t1=owner.bridge_reserve(requests[1],initial,stop);
            // Declared AFTER both tickets: even thread-launch/worker failure
            // destroys every unpublished payload before either ticket releases.
            std::array<std::shared_ptr<const View>,2> roots;
            std::array<std::shared_ptr<const Capsule>,2> capsules;
            std::array<std::shared_ptr<Lease>,2> leases;
            std::array<std::shared_ptr<const Generation>,2> candidates;
            std::array<Ticket*,2> tickets{&t0,&t1};
            ledger_is(owner,2,0,first.size()+second.size(),0);
            ordinary_refused(owner);busy(owner,initial);
            std::mutex mu;std::condition_variable cv;bool abort=false,won=false;
            std::array<bool,2> scratch{},ready{},stale{};
            std::array<std::thread::id,2> ids{};
            std::array<std::exception_ptr,2> errors{};
            std::exception_ptr first_error,first_concrete;
            const auto wake_abort=[&]{std::lock_guard lock(mu);abort=true;cv.notify_all();};
            const auto record_failure=[&](std::exception_ptr error){
                bool peer=false;
                try{std::rethrow_exception(error);}catch(const std::runtime_error& e){
                    peer=std::string_view(e.what())=="APC bridge reference peer aborted";
                }catch(...){}
                std::lock_guard lock(mu);
                if(!first_error)first_error=error;
                if(!peer&&!first_concrete)first_concrete=error;
                abort=true;cv.notify_all();
            };
            const auto wait=[&](std::unique_lock<std::mutex>& lock,auto pred){
                if(!cv.wait_for(lock,std::chrono::seconds(10),[&]{return abort||pred();})){
                    abort=true;cv.notify_all();throw std::runtime_error("APC bridge reference barrier timeout");
                }
                if(abort)throw std::runtime_error("APC bridge reference peer aborted");
            };
            const auto worker=[&](std::size_t actor){
                try{
                    ids[actor]=std::this_thread::get_id();auto& ticket=*tickets[actor];
                    leases[actor]=std::make_shared<Lease>(bridge_ledger);
                    std::istringstream in{std::string(ticket.requested)};
                    auto prepared=prepare_ops(current,in,stop,true,nullptr);
                    const auto scope=prepared.scope();need(scope.has_value(),"APC bridge exact prepared scope");
                    owner.bridge_register(ticket,scoped(*scope),leases[actor],stop);
                    current_dependency(ticket,old_root,*scope);
                    capsules[actor]=build(current,std::move(prepared),false,frames[actor],[&]{
                        std::unique_lock lock(mu);scratch[actor]=true;cv.notify_all();
                        wait(lock,[&]{return scratch[0]&&scratch[1];});
                    },leases[actor]);
                    roots[actor]=std::make_shared<const View>(View{anchor,{capsules[actor],{}},1});
                    auto next=ticket.base->version;++next.revision;
                    candidates[actor]=std::make_shared<const Generation>(Generation{Store(read_shell(roots[actor])),next});
                    owner.bridge_ready(ticket,candidates[actor]);
                    {
                        std::unique_lock lock(mu);ready[actor]=true;cv.notify_all();
                        wait(lock,[&]{return ready[0]&&ready[1]&&(actor==winner||won);});
                    }
                    if(actor==winner){
                        const auto result=owner.bridge_publish(ticket,candidates[actor],leases[actor],stop);
                        need(result.previous==initial&&result.current==next&&result.changes.deleted==1&&result.changes.inserted==1,
                             "APC bridge exact V1 publication");
                        std::lock_guard lock(mu);won=true;cv.notify_all();
                    }else{
                        std::stop_source stopped;stopped.request_stop();
                        try{(void)owner.bridge_publish(ticket,candidates[actor],leases[actor],stopped.get_token());}
                        catch(const BvOwner::Stale&){stale[actor]=true;}
                        need(stale[actor],"APC bridge final stale-first despite stop");
                        owner.bridge_retire(ticket);
                    }
                }catch(...){errors[actor]=std::current_exception();record_failure(errors[actor]);}
            };
            std::jthread left,right;
            try{left=std::jthread(worker,0);right=std::jthread(worker,1);left.join();right.join();}
            catch(...){wake_abort();throw;}
            if(first_error){ // dispose all candidate custody before ticket destruction during unwind
                for(auto& x:candidates)x.reset();for(auto& x:roots)x.reset();for(auto& x:capsules)x.reset();for(auto& x:leases)x.reset();
                std::rethrow_exception(first_concrete?first_concrete:first_error);
            }
            need(ids[0]!=ids[1]&&scratch[0]&&scratch[1]&&ready[0]&&ready[1]&&won&&stale[loser],
                 "APC bridge actual distinct simultaneous preparation plus one winner");
            evidence.bv_overlap=1;evidence.bv_published=1;++evidence.bv_stale;
            first_root=roots[winner];ca=capsules[winner];need(owner.version().revision==1,"APC bridge only V1");
            bv_first_pin.emplace(owner.pin());
            ledger_is(owner,1,requests[winner].size(),requests[loser].size(),1);
            ordinary_refused(owner);busy(owner,owner.version());++evidence.bv_delayed;
            // Actual stale candidate root/capsule/lease destruction observed
            // before even the ledger slot release; keep ticket and credit.
            const std::weak_ptr<const Generation> stale_candidate=candidates[loser];
            const std::weak_ptr<const View> stale_root=roots[loser];
            candidates[loser].reset();roots[loser].reset();capsules[loser].reset();leases[loser].reset();
            need(stale_candidate.expired()&&stale_root.expired(),"APC bridge observed stale payload destruction");
            owner.bridge_destroyed(*tickets[loser]);
            ledger_is(owner,1,requests[winner].size(),requests[loser].size(),1);
            busy(owner,owner.version());ordinary_refused(owner);++evidence.bv_delayed;
            need(tickets[winner]->base&&tickets[winner]->base->version==initial,
                 "APC bridge successful publisher base still held");
            candidates[winner].reset();roots[winner].reset();capsules[winner].reset();leases[winner].reset();
            owner.bridge_destroyed(*tickets[winner]);++evidence.bv_delayed;
        }
        ledger_is(owner,0,requests[winner].size(),0,1);
        {
            bool rejected=false;
            try{(void)owner.bridge_reserve(requests[loser],initial,stop);}
            catch(const BvOwner::Stale&){rejected=true;}
            need(rejected,"APC bridge explicit stale retry refused");++evidence.bv_stale;
            const auto expected=owner.version();auto ticket=owner.bridge_reserve(requests[loser],expected,stop);
            {
                auto lease=std::make_shared<Lease>(bridge_ledger);
                std::istringstream in{std::string(ticket.requested)};auto prepared=prepare_ops(current,in,stop,true,nullptr);
                const auto scope=prepared.scope();need(scope.has_value(),"APC bridge fresh retry parsed");
                owner.bridge_register(ticket,scoped(*scope),lease,stop);current_dependency(ticket,first_root,*scope);
                auto local_capsule=build(current,std::move(prepared),false,frames[loser],[] {},lease);
                auto root=std::make_shared<const View>(View{anchor,{ca,local_capsule},2});
                auto next=expected;++next.revision;
                auto candidate=std::make_shared<const Generation>(Generation{Store(read_shell(root)),next});
                owner.bridge_ready(ticket,candidate);
                const auto result=owner.bridge_publish(ticket,candidate,lease,stop);
                need(result.previous==expected&&result.current==next&&next.revision==2&&
                     result.changes.deleted==1&&result.changes.inserted==1,"APC bridge exact fresh V2 receipt");
                ++evidence.bv_published;cb=local_capsule;final_root=root;
            } // Destroy all private request/parser/scratch/temporary handles first.
            owner.bridge_destroyed(ticket);
        }
        bv_final_pin.emplace(owner.pin());
        ledger_is(owner,0,first.size()+second.size(),0,2);
        busy(owner,owner.version());ordinary_refused(owner);
        need(bv_old_pin->version()==initial&&bv_first_pin->version().revision==1&&bv_first_pin->version().epoch==initial.epoch&&
             bv_final_pin->version()==owner.version()&&bv_final_pin->version().epoch==initial.epoch&&
             owner.bridge_snapshot().retained_generations==3,"APC bridge actual old/first/final Version pins");
        {
            bool rejected=false;
            try{(void)owner.pin();}catch(const BvOwner::Busy&){rejected=true;}
            need(rejected,"APC bridge existing actual reader cap");++evidence.bv_read_controls;
            std::stop_source cancelled;cancelled.request_stop();std::size_t calls=0;rejected=false;
            try{bv_old_pin->select("SELECT ?s WHERE { ?s ?p ?o }",[&](const Store::Row&){++calls;},cancelled.get_token());}
            catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
            need(rejected&&!calls,"APC bridge actual ReadPin pre-stop");++evidence.bv_read_controls;
            std::stop_source middle;rejected=false;bool in_use=false;
            try{bv_old_pin->select("SELECT ?s WHERE { ?s ?p ?o }",[&](const Store::Row&){
                ++calls;
                try{(void)bv_old_pin->ask("ASK WHERE { ?s ?p ?o }");}catch(const BvOwner::Busy&){in_use=true;}
                middle.request_stop();
            },middle.get_token());}
            catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
            need(in_use&&rejected&&calls==1,"APC bridge actual ReadPin reentrant use and callback stop");
            ++evidence.bv_read_controls;
        }
        const auto compare_pin=[&](const BvOwner::ReadPin& actual,const Store& expected){
            using Bag=std::vector<std::array<std::string,3>>;
            Bag a,b;const auto copy=[](Bag& out,const Store::Row& row){if(row.size()!=3)throw std::logic_error("APC bridge row width");
                out.push_back({std::string(row[0]),std::string(row[1]),std::string(row[2])});};
            constexpr std::string_view query="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
            actual.select(query,[&](const auto& row){copy(a,row);},stop);
            bounded_select(expected,query,[&](const auto& row){copy(b,row);},stop);
            std::sort(a.begin(),a.end());std::sort(b.begin(),b.end());
            need(a==b&&a.size()==expected.size(),"APC bridge exact actual ReadPin lexical bag");
            return a.size();
        };
        evidence.bv_old_rows=compare_pin(*bv_old_pin,current);
        evidence.bv_first_rows=compare_pin(*bv_first_pin,independent_first);
        evidence.bv_final_rows=compare_pin(*bv_final_pin,independent_final);
        const std::array<const BvOwner::ReadPin*,3> pins{&*bv_old_pin,&*bv_first_pin,&*bv_final_pin};
        const std::array<const Store*,3> refs{&current,&independent_first,&independent_final};
        const std::array<Scope,2> scopes{ca->scope,cb->scope};
        for(std::size_t i=0;i<pins.size();++i)for(std::size_t k=0;k<scopes.size();++k){
            const auto& scope=scopes[k];
            for(Id id:{scope.removed,scope.inserted}){
                const auto request="ASK WHERE { "+std::string(base.term(scope.subject))+" "+
                    std::string(base.term(scope.predicate))+" "+std::string(base.term(id))+" }";
                const bool truth=i>k?(id==scope.inserted):(id==scope.removed);
                need(pins[i]->ask(request,stop)==truth&&read_ask(*refs[i],request,stop)==truth,"APC bridge actual changed ASK");
                ++evidence.bv_changed_asks;
            }
        }
        evidence.max_callback_frame_bytes=std::max(frames[0],frames[1]);
        // Separate cap2/no-payload cancel and scope-conflict probes on the same
        // concrete anchor, no additional populated graph.
        {
            auto low=limits;low.generations=2;
            BvOwner probe(low,current);
            {
                auto ticket=probe.bridge_reserve(first,probe.version(),stop);
                busy(probe,probe.version());std::stop_source cancelled;cancelled.request_stop();bool rejected=false;
                try{probe.bridge_register(ticket,{},nullptr,cancelled.get_token());}
                catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
                need(rejected,"APC bridge actual zero-payload registration cancellation");
                probe.bridge_retire(ticket);ordinary_refused(probe);busy(probe,probe.version());
                probe.bridge_destroyed(ticket);busy(probe,probe.version());++evidence.bv_cancel;
            }
            ledger_is(probe,0,0,0,0);ordinary_refused(probe);++evidence.bv_cleanup;
        }
        for(bool incoming_overlap:{false,true}){
            BvOwner probe(limits,current);
            // Caller forms bytes from already validated independent scopes,
            // not an unreserved parser. Parse each only after ticket admission.
            const auto a_scope=ca->scope,b_scope=cb->scope;
            const auto lexical=[&](Id id){return std::string(base.term(id));};
            const std::string conflict=incoming_overlap?
                "DELETE DATA { "+lexical(b_scope.subject)+" "+lexical(b_scope.predicate)+" "+lexical(b_scope.removed)+
                " }; INSERT DATA { "+lexical(b_scope.subject)+" "+lexical(b_scope.predicate)+" "+lexical(a_scope.inserted)+" }":std::string(first);
            {
            auto a=probe.bridge_reserve(first,probe.version(),stop);auto b=probe.bridge_reserve(conflict,probe.version(),stop);
            {
                auto l=std::make_shared<Lease>(probe.bridge_ledger_);auto m=std::make_shared<Lease>(probe.bridge_ledger_);
                std::istringstream in_a{std::string(a.requested)},in{std::string(b.requested)};
                auto parsed_a=prepare_ops(current,in_a,stop,true,nullptr);auto pc=prepare_ops(current,in,stop,true,nullptr);
                const auto scope=pc.scope();const auto admitted_a=parsed_a.scope();
                need(scope&&admitted_a&&admitted_a->predicate==a_scope.predicate,"APC bridge conflict parsed scopes");
                probe.bridge_register(a,scoped(*admitted_a),l,stop);probe.bridge_retire(a);
                bool rejected=false;
                try{probe.bridge_register(b,scoped(*scope),m,stop);}catch(const std::invalid_argument& e){rejected=std::string_view(e.what())=="APC bridge pending scope conflict";}
                need(rejected,"APC bridge retiring registered scope conflict");++evidence.bv_conflicts;probe.bridge_retire(b);
            }
            probe.bridge_destroyed(a);probe.bridge_destroyed(b);
            }
            ledger_is(probe,0,0,0,0);need(probe.version().revision==0,"APC bridge conflict no publication");++evidence.bv_cleanup;
        }
        {
            auto low=limits;low.generations=2;BvOwner probe(low,current);
            {
            auto ticket=probe.bridge_reserve(first,probe.version(),stop);
            {
                auto lease=std::make_shared<Lease>(probe.bridge_ledger_);
                std::istringstream in{std::string(ticket.requested)};auto prepared=prepare_ops(current,in,stop,true,nullptr);
                const auto scope=prepared.scope();need(scope.has_value(),"APC bridge fault scope");
                probe.bridge_register(ticket,scoped(*scope),lease,stop);
                std::size_t frame=0;bool rejected=false;
                try{(void)build(current,std::move(prepared),false,frame,[]{throw std::bad_alloc();},lease);}
                catch(const std::bad_alloc&){rejected=true;}
                need(rejected,"APC bridge actual local scratch allocation fault control");
                probe.bridge_retire(ticket);busy(probe,probe.version());ordinary_refused(probe);++evidence.bv_faults;
            }
            probe.bridge_destroyed(ticket);busy(probe,probe.version());
            }
            ledger_is(probe,0,0,0,0);need(probe.version().revision==0,"APC bridge fault no publication");++evidence.bv_cleanup;
        }
        {
            auto low=limits;low.generations=2;BvOwner probe(low,current);
            const auto expected=probe.version();
            {
            auto ticket=probe.bridge_reserve(first,expected,stop);
            {
                auto lease=std::make_shared<Lease>(probe.bridge_ledger_);
                std::istringstream in{std::string(ticket.requested)};auto prepared=prepare_ops(current,in,stop,true,nullptr);
                const auto scope=prepared.scope();need(scope.has_value(),"APC bridge final cancel scope");
                probe.bridge_register(ticket,scoped(*scope),lease,stop);
                std::size_t frame=0;auto capsule=build(current,std::move(prepared),false,frame,[] {},lease);
                auto root=std::make_shared<const View>(View{anchor,{capsule,{}},1});
                auto next=expected;++next.revision;
                auto candidate=std::make_shared<const Generation>(Generation{Store(read_shell(root)),next});
                probe.bridge_ready(ticket,candidate);
                std::stop_source cancelled;cancelled.request_stop();bool rejected=false;
                try{(void)probe.bridge_publish(ticket,candidate,lease,cancelled.get_token());}
                catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
                need(rejected&&probe.version()==expected,"APC bridge valid current final cancellation");++evidence.bv_cancel;
                probe.bridge_retire(ticket);busy(probe,expected);ledger_is(probe,1,0,first.size(),0);
            }
            probe.bridge_destroyed(ticket);busy(probe,expected);ledger_is(probe,1,0,first.size(),0);
            }
            ledger_is(probe,0,0,0,0);need(probe.version()==expected,"APC bridge final cancel no publication");++evidence.bv_cleanup;
        }
        for(const auto generation_cap:{2u,3u}){
            // Cap2 isolates successful publisher base custody. Cap3 permits
            // one further generation but the two fixed credits forbid it.
            auto low=limits;low.generations=generation_cap;std::shared_ptr<BvOwner::BridgeLedger> retained_ledger;
            {
                BvOwner probe(low,current);retained_ledger=probe.bridge_ledger_;
                const auto expected=probe.version();
                {
                    auto ticket=probe.bridge_reserve(first,expected,stop);
                    const std::weak_ptr<const Generation> old_generation=ticket.base;
                    {
                        auto lease=std::make_shared<Lease>(probe.bridge_ledger_);
                        std::istringstream in{std::string(ticket.requested)};auto prepared=prepare_ops(current,in,stop,true,nullptr);
                        const auto scope=prepared.scope();need(scope.has_value(),"APC bridge successful cleanup scope");
                        probe.bridge_register(ticket,scoped(*scope),lease,stop);
                        std::size_t frame=0;auto capsule=build(current,std::move(prepared),false,frame,[] {},lease);
                        auto root=std::make_shared<const View>(View{anchor,{capsule,{}},1});
                        auto next=expected;++next.revision;
                        auto candidate=std::make_shared<const Generation>(Generation{Store(read_shell(root)),next});
                        probe.bridge_ready(ticket,candidate);
                        const auto result=probe.bridge_publish(ticket,candidate,lease,stop);
                        need(result.previous==expected&&result.current==next,"APC bridge successful cleanup receipt");
                    }
                    need(!old_generation.expired()&&probe.bridge_snapshot().retained_generations==2,
                         "APC bridge completed publisher holds old Generation even without readers");
                    ledger_is(probe,0,first.size(),0,1);
                    if(generation_cap==2)busy(probe,probe.version());
                    probe.bridge_destroyed(ticket);
                    need(old_generation.expired()&&probe.bridge_snapshot().retained_generations==1,
                         "APC bridge old Generation released only after actual publisher cleanup");
                    {
                        auto fresh=probe.bridge_reserve(second,probe.version(),stop);
                        ledger_is(probe,1,first.size(),second.size(),1);
                        probe.bridge_retire(fresh);probe.bridge_destroyed(fresh);
                    }
                    ledger_is(probe,0,first.size(),0,1);
                    if(generation_cap==2)++evidence.bv_success_cleanup;
                }
                ledger_is(probe,0,first.size(),0,1);
                if(generation_cap==3){
                    const auto v=probe.version();
                    {
                        auto pending=probe.bridge_reserve(second,v,stop);
                        const auto l=probe.bridge_snapshot();
                        need(l.active==1&&l.pending==1&&l.retained_generations==1&&l.patches==1&&
                             l.retained_credit+l.reserved_credit==BvOwner::bridge_credit_cap,
                             "APC bridge credit distinct from generation, slot and patch cap");
                        bool rejected=false;
                        try{(void)probe.bridge_reserve("credit probe",v,stop);}
                        catch(const BvOwner::Busy& e){rejected=std::string_view(e.what())=="APC bridge logical credit";}
                        need(rejected&&probe.version()==v,"APC bridge exact independent credit refusal");
                        ++evidence.bv_credit_refused;
                        ledger_is(probe,1,first.size(),second.size(),1);
                        probe.bridge_retire(pending);probe.bridge_destroyed(pending);
                    }
                    ledger_is(probe,0,first.size(),0,1);
                }
            }
            std::lock_guard ledger(retained_ledger->mu);
            need(!retained_ledger->reserved&&!retained_ledger->retained,"APC bridge unpinned successful capsule charge released");
        }
    }else
#endif
    if (owner_mode) {
        need(fault==ApcFault::None,"APC owner separate fault controls only");
        owner_ref=std::make_unique<Owner>(old_root);
        auto& owner=*owner_ref;
        const std::size_t first_actor=reverse_actor?1:0;
        const std::array<std::string_view,2> requests=reverse_actor
            ?std::array<std::string_view,2>{second,first}
            :std::array<std::string_view,2>{first,second};
        std::array<std::exception_ptr,2> errors{};
        std::array<typename Owner::Commit,2> receipts{};
        std::array<std::size_t,2> frames{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        // Q3 test orchestration only: private gate never used by production
        // owner or query executor. The query is live before either writer starts.
        std::mutex q3_mu;
        std::condition_variable q3_cv;
        bool q3_aborted=false,q3_reader_held=false,q3_reader_completed=false;
        std::shared_ptr<const View> q3_first,q3_final;
        std::array<std::thread::id,2> q3_actor_ids{};
        std::thread::id q3_reader_id{};
        std::exception_ptr q3_reader_error;
        using Q3Bag=std::vector<std::array<std::string,3>>;
        Q3Bag old_bag;
        std::exception_ptr q3_first_error,q3_first_concrete_error;
        const auto q3_peer_notice=[](const std::exception_ptr& error) noexcept {
            try{std::rethrow_exception(error);}
            catch(const std::runtime_error& e){
                const std::string_view message=e.what();
                return message=="APC concurrent read peer aborted"||
                       message=="APC reference peer aborted"||
                       message=="APC reference peer aborted before reserve"||
                       message=="APC reference peer aborted before registration"||
                       message=="APC reference peer aborted before publication";
            }catch(...){return false;}
        };
        const auto q3_record_failure=[&](std::exception_ptr error) noexcept {
            // All errors abort both gates. A known downstream notification
            // is retained as fallback, never preferred over a concrete fault.
            // The first concrete record is ordered by this mutex, not wall time.
            const bool peer=q3_peer_notice(error);
            std::lock_guard lock(q3_mu);
            if(!q3_first_error)q3_first_error=error;
            if(!peer&&!q3_first_concrete_error)q3_first_concrete_error=error;
            q3_aborted=true;q3_cv.notify_all();
        };
        const auto q3_rethrow_failure=[&]{
            // Called only after all relevant threads have joined.
            std::exception_ptr error;
            {
                std::lock_guard lock(q3_mu);
                error=q3_first_concrete_error?q3_first_concrete_error:q3_first_error;
            }
            if(error)std::rethrow_exception(error);
        };
        const auto q3_wait=[&](std::unique_lock<std::mutex>& lock,auto pred){
            if(!q3_cv.wait_for(lock,std::chrono::seconds(10),[&]{return q3_aborted||pred();})){
                q3_aborted=true;q3_cv.notify_all();
                throw std::runtime_error("APC concurrent read barrier timeout");
            }
            if(q3_aborted)throw std::runtime_error("APC concurrent read peer aborted");
        };
        constexpr std::string_view q3_request="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
        const auto q3_copy=[&](Q3Bag& bag,const Store::Row& row){
            need(row.size()==3,"APC concurrent read exact lexical row width");
            bag.push_back({std::string(row[0]),std::string(row[1]),std::string(row[2])});
        };
        const auto q3_bag=[&](const Store& store){
            Q3Bag result;
            bounded_select(store,q3_request,[&](const Store::Row& row){q3_copy(result,row);},stop);
            std::sort(result.begin(),result.end());return result;
        };
        const auto q3_reader=[&]{
            try{
                q3_reader_id=std::this_thread::get_id();
                need(owner.current()==old_root,"APC actual old root captured before writers");
                const Store reader(read_shell(old_root));
                bounded_select(reader,q3_request,[&](const Store::Row& row){
                    q3_copy(old_bag,row);
                    if(old_bag.size()==1){
                        std::unique_lock lock(q3_mu);
                        need(!q3_reader_held&&!q3_first&&!q3_final&&owner.current()==old_root,
                             "APC actual old query first callback before writer admission");
                        q3_reader_held=true;q3_cv.notify_all();
                        q3_wait(lock,[&]{return bool(q3_final);});
                        need(q3_first&&q3_first->count==1&&q3_final->count==2&&owner.current()==q3_final,
                             "APC old query resumes only after both actual publications");
                    }
                },stop);
                std::sort(old_bag.begin(),old_bag.end());
                {
                    std::lock_guard lock(q3_mu);
                    need(q3_reader_held&&q3_final&&q3_first&&!q3_reader_completed,
                         "APC old reader completion after final");
                    q3_reader_completed=true;q3_cv.notify_all();
                }
            }catch(...){q3_reader_error=std::current_exception();q3_record_failure(q3_reader_error);owner.abort();}
        };
#endif
        const auto worker=[&](std::size_t actor){
            try{
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
                if(q3_mode)q3_actor_ids[actor]=std::this_thread::get_id();
#endif
                // Ticket lifetime is outermost. Every unpublished local parser,
                // capsule, candidate root and strong pin dies before credit release.
                auto ticket=owner.reserve(actor,old_root,requests[actor].size());
                std::istringstream in{std::string(requests[actor])};
                auto prepared=prepare_ops(current,in,stop,true,nullptr);
                const auto scope=prepared.scope();
                need(scope.has_value(),"APC owner actual parsed scope");
                owner.register_scope(ticket,*scope);
                owner.wait_registered(ticket);
                auto capsule=build(current,std::move(prepared),false,frames[actor],
                    [&]{owner.scratch_barrier(ticket);});
                owner.ready_barrier(ticket);
                auto predecessor=owner.turn(ticket,first_actor);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
                if(q3_mode&&actor!=first_actor){
                    std::unique_lock lock(q3_mu);
                    q3_wait(lock,[&]{return bool(q3_first);});
                    need(q3_first==predecessor&&q3_reader_held&&!q3_reader_completed,
                         "APC concurrent reader exact first pin before second publish");
                }
#endif
                auto next_value=*predecessor;
                next_value.patches[next_value.count++]=capsule;
                auto next=std::make_shared<const View>(std::move(next_value));
                owner.track_candidate(ticket,next);
                receipts[actor]=owner.publish(ticket,predecessor,std::move(next),std::move(capsule),stop);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
                if(q3_mode){
                    const auto now=owner.current();
                    std::unique_lock lock(q3_mu);
                    need(q3_reader_held&&!q3_reader_completed,"APC actual reader callback held across publication");
                    if(actor==first_actor){
                        need(now&&now->count==1&&!q3_first&&!q3_final,"APC exact first publication capture");
                        q3_first=now;
                    }else{
                        need(q3_first==predecessor&&now&&now->count==2&&!q3_final,
                             "APC exact final publication capture");
                        q3_final=now;
                    }
                    q3_cv.notify_all();
                }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
            }catch(...){errors[actor]=std::current_exception();if(q3_mode)q3_record_failure(errors[actor]);owner.abort();}
#else
            }catch(...){errors[actor]=std::current_exception();owner.abort();}
#endif
        };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        if(q3_mode){
            // Default threads declared before construction so every failure
            // releases both independent gates before join/destruction.
            std::jthread reader,t0,t1;
            try{
                reader=std::jthread(q3_reader);
                {
                    std::unique_lock lock(q3_mu);
                    q3_wait(lock,[&]{return q3_reader_held;});
                }
                t0=std::jthread(worker,0);t1=std::jthread(worker,1);
                t0.join();t1.join();reader.join();
            }catch(...){
                // Preserve concrete launch/EAGAIN or reader/writer errors;
                // release both gates before joining every started thread.
                const auto original=std::current_exception();
                q3_record_failure(original);owner.abort();
                if(t0.joinable())t0.join();
                if(t1.joinable())t1.join();
                if(reader.joinable())reader.join();
                q3_rethrow_failure();
                std::rethrow_exception(original);
            }
            q3_rethrow_failure();
            if(q3_reader_error)std::rethrow_exception(q3_reader_error);
        }else{
            std::jthread t0(worker,0);
            try{
                std::jthread t1(worker,1);
                t0.join();t1.join();
            }catch(...){owner.abort();throw;}
        }
#else
        std::jthread t0(worker,0);
        try{
            std::jthread t1(worker,1);
            t0.join();t1.join();
        }catch(...){owner.abort();throw;}
#endif
        for(const auto& err:errors)if(err)std::rethrow_exception(err);
        first_root=owner.intermediate();final_root=owner.current();
        need(first_root&&final_root&&first_root->count==1&&final_root->count==2&&owner.actual_overlap()&&
             receipts[first_actor].previous==0&&receipts[first_actor].current==1&&
             receipts[1-first_actor].previous==1&&receipts[1-first_actor].current==2,"APC actual two-caller overlap and consecutive publication identities");
        ca=first_root->patches[0];cb=final_root->patches[1];
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        if(q3_mode){
            // All threads joined before examining their independent results.
            need(!q3_aborted&&q3_reader_held&&q3_reader_completed&&q3_first==first_root&&q3_final==final_root&&
                 q3_reader_id!=std::thread::id{}&&q3_actor_ids[0]!=std::thread::id{}&&q3_actor_ids[1]!=std::thread::id{}&&
                 q3_reader_id!=q3_actor_ids[0]&&q3_reader_id!=q3_actor_ids[1]&&q3_actor_ids[0]!=q3_actor_ids[1],
                 "APC actual three distinct threads and read callback held across both publications");
            need(old_bag.size()==current.size()&&old_bag==q3_bag(current),"APC actual old full lexical bag after final");
            evidence.q3_old_rows=old_bag.size();
            Q3Bag{}.swap(old_bag);
            const auto compare_q3=[&](const std::shared_ptr<const View>& root,const Store& expected){
                const Store reader(read_shell(root));
                const auto actual=q3_bag(reader);
                need(actual.size()==expected.size()&&actual==q3_bag(expected),"APC exact published root full lexical bag");
                for(const auto& scope:{ca->scope,cb->scope})for(Id id:{scope.removed,scope.inserted}){
                    bool changed=false;
                    for(std::size_t i=0;i<root->count;++i)changed|=root->patches[i]->scope.predicate==scope.predicate;
                    const bool truth=changed?(id==scope.inserted):(id==scope.removed);
                    const std::string request="ASK WHERE { "+std::string(base.term(scope.subject))+" "+
                        std::string(base.term(scope.predicate))+" "+std::string(base.term(id))+" }";
                    need(read_ask(reader,request,stop)==truth&&read_ask(expected,request,stop)==truth,
                         "APC exact published root changed ASK");
                }
                return actual.size();
            };
            // First root was acquired while it was live and before second
            // publish; only read it after both publications have completed.
            evidence.q3_first_rows=compare_q3(q3_first,independent_first);
            evidence.q3_final_rows=compare_q3(q3_final,independent_final);
            evidence.q3_reader_overlap=1;evidence.q3_distinct_threads=3;
            evidence.q3_first_capture=1;evidence.q3_publications=2;
        }
#endif
        const auto ledger=owner.ledger();
        need(ledger.active==0&&ledger.reservations==0&&ledger.reserved_input==0&&ledger.reserved_credit==0&&
             ledger.committed_input==first.size()+second.size()&&ledger.published_credit==2*Owner::ticket_credit&&
             ledger.retained==3,"APC exact retained old/intermediate/final root credit ledger");
        evidence.max_callback_frame_bytes=std::max(frames[0],frames[1]);
        evidence.owner_overlap=1;evidence.owner_publications=2;evidence.owner_first_actor=first_actor;
        evidence.owner_retained=ledger.retained;evidence.owner_committed_input=ledger.committed_input;
        evidence.owner_published_logical_credit=ledger.published_credit;
        // Deterministic owner controls use these exact immutable capsule scopes,
        // separate protocol instances, never publish through legacy Store owner.
        const auto rejected=[&](typename Owner::Refusal why,auto action){
            bool caught=false;
            try{action();}catch(const typename Owner::Rejected& ex){caught=ex.reason==why;}
            need(caught,"APC owner exact refusal reason");++evidence.owner_refusals;
        };
        const auto clean=[&](const Owner& o,std::size_t commits){
            const auto l=o.ledger();
            need(l.active==0&&l.reservations==0&&l.reserved_input==0&&l.reserved_credit==0&&
                 l.published_credit==commits*Owner::ticket_credit&&
                 l.committed_input==(commits?first.size():0)&&l.retained==1+commits,
                 "APC owner exact RAII credits");
            ++evidence.owner_credit_checks;
        };
        const auto next_for=[](const std::shared_ptr<const View>& from,const std::shared_ptr<const Capsule>& cap){
            auto n=*from;n.patches[n.count++]=cap;
            return std::make_shared<const View>(std::move(n));
        };
        {
            Owner ctl(old_root,2);
            {
                auto a=ctl.reserve(0,old_root,first.size());
                rejected(Owner::Refusal::Retention,[&]{(void)ctl.reserve(1,old_root,second.size());});
            }
            clean(ctl,0);
        }
        {
            Owner ctl(old_root,3,first.size());
            {
                auto a=ctl.reserve(0,old_root,first.size());
                rejected(Owner::Refusal::Input,[&]{(void)ctl.reserve(1,old_root,second.size());});
            }
            clean(ctl,0);
        }
        {
            Owner ctl(old_root,3,2*Owner::request_cap,Owner::ticket_credit);
            {
                auto a=ctl.reserve(0,old_root,first.size());
                rejected(Owner::Refusal::Credit,[&]{(void)ctl.reserve(1,old_root,second.size());});
            }
            clean(ctl,0);
        }
        for(bool same_predicate:{true,false}){
            Owner ctl(old_root);
            {
                auto a=ctl.reserve(0,old_root,first.size());
                auto b=ctl.reserve(1,old_root,second.size());
                ctl.register_scope(a,ca->scope);
                auto overlap=same_predicate?ca->scope:cb->scope;
                if(!same_predicate)overlap.inserted=ca->scope.removed;
                rejected(Owner::Refusal::Conflict,[&]{ctl.register_scope(b,overlap);});
            }
            clean(ctl,0);
        }
        {
            Owner ctl(old_root);
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto next=next_for(old_root,ca);ctl.track_candidate(a,next);std::stop_source cancelled;cancelled.request_stop();
                rejected(Owner::Refusal::Cancelled,[&]{(void)ctl.publish(a,old_root,next,ca,cancelled.get_token());});
                need(ctl.current()==old_root,"APC owner cancellation before publication leaves current");
            }
            clean(ctl,0);
        }
        {
            Owner ctl(old_root);
            std::weak_ptr<const View> dropped;
            bool failed=false;
            try{
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto next=next_for(old_root,ca);ctl.track_candidate(a,next);dropped=next;throw std::bad_alloc();
            }catch(const std::bad_alloc&){failed=true;}
            need(failed&&dropped.expired()&&ctl.current()==old_root,"APC owner discarded candidate before credit release");
            ++evidence.owner_fault_checks;clean(ctl,0);
            rejected(Owner::Refusal::Late,[&]{(void)ctl.reserve(0,old_root,first.size());});
        }
        {
            Owner ctl(old_root);
            std::stop_source late;
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto next=next_for(old_root,ca);ctl.track_candidate(a,next);
                const auto r=ctl.publish(a,old_root,next,ca,late.get_token());
                need(r.previous==0&&r.current==1,"APC owner exact first commit");
                late.request_stop();
                need(ctl.current()==next&&ctl.current()->count==1,"APC owner late cancellation not rollback");
                rejected(Owner::Refusal::Stale,[&]{(void)ctl.reserve(1,old_root,second.size());});
                rejected(Owner::Refusal::Late,[&]{(void)ctl.reserve(1,next,second.size());});
            }
            clean(ctl,1);
        }
        {
            Owner ctl(old_root);
            std::weak_ptr<const View> dropped;
            bool failed=false;
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                try{
                    auto b=ctl.reserve(1,old_root,second.size());ctl.register_scope(b,cb->scope);
                    const auto one=next_for(old_root,ca);ctl.track_candidate(a,one);(void)ctl.publish(a,old_root,one,ca,{});
                    auto next=next_for(one,cb);ctl.track_candidate(b,next);dropped=next;throw std::bad_alloc();
                }catch(const std::bad_alloc&){failed=true;}
            }
            need(failed&&dropped.expired()&&ctl.current()->count==1&&ctl.current()->patches[0]==ca,
                 "APC owner second candidate fault preserves first commit");
            ++evidence.owner_fault_checks;clean(ctl,1);
        }
        {
            Owner ctl(old_root);
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto b=ctl.reserve(1,old_root,second.size());ctl.register_scope(b,cb->scope);
                auto one=next_for(old_root,ca);ctl.track_candidate(a,one);(void)ctl.publish(a,old_root,one,ca,{});
                auto two=next_for(one,cb);ctl.track_candidate(b,two);std::stop_source cancelled;cancelled.request_stop();
                rejected(Owner::Refusal::Cancelled,[&]{(void)ctl.publish(b,one,two,cb,cancelled.get_token());});
                need(ctl.current()==one&&ctl.current()->count==1,"APC owner second cancellation preserves first commit");
            }
            clean(ctl,1);
        }
        {
            Owner ctl(old_root);
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto b=ctl.reserve(1,old_root,second.size());
                auto next=next_for(old_root,ca);ctl.track_candidate(a,next);
                rejected(Owner::Refusal::Unregistered,[&]{(void)ctl.publish(a,old_root,next,ca,{});});
                need(ctl.current()==old_root,"APC owner no publication over unregistered live reservation");
            }
            clean(ctl,0);
        }
        {
            Owner ctl(old_root);
            {
                auto a=ctl.reserve(0,old_root,first.size());ctl.register_scope(a,ca->scope);
                auto b=ctl.reserve(1,old_root,second.size());ctl.register_scope(b,cb->scope);
                auto one=next_for(old_root,ca);ctl.track_candidate(a,one);(void)ctl.publish(a,old_root,one,ca,{});
                // A stale prepared root cannot overwrite the current peer.
                auto stale=next_for(old_root,cb);ctl.track_candidate(b,stale);
                rejected(Owner::Refusal::Stale,[&]{(void)ctl.publish(b,old_root,stale,cb,{});});
                need(ctl.current()==one&&ctl.current()->patches[0]==ca,"APC owner exact stale CAS refuses");
            }
            clean(ctl,1);
        }
        need(evidence.owner_refusals==12&&evidence.owner_credit_checks==12&&evidence.owner_fault_checks==2,
             "APC owner exact control coverage");
    }else
#endif
    {
        need(pa.has_value()&&pb.has_value(),"APC exact serial prepared pair");
        const auto no_checkpoint=[] {};
        if(independent_first.graph_!=anchor){
            bool rejected=false;
            try{(void)build(independent_first,std::move(*pa),false,evidence.max_callback_frame_bytes,no_checkpoint);}
            catch(const std::invalid_argument&){rejected=true;}
            need(rejected&&pa->scope().has_value(),"APC wrong base rejected unconsumed");
        }
        ca=build(current,std::move(*pa),true,evidence.max_callback_frame_bytes,no_checkpoint);
        bool consumed=false;
        try{(void)build(current,std::move(*pa),false,evidence.max_callback_frame_bytes,no_checkpoint);}
        catch(const std::invalid_argument&){consumed=true;}
        need(consumed&&!pa->scope(),"APC consumed Prepared cannot replay");
        cb=build(current,std::move(*pb),false,evidence.max_callback_frame_bytes,no_checkpoint);
        if(fault==ApcFault::BeforeRoot)throw std::bad_alloc();
        check();
        first_root=std::make_shared<const View>(View{anchor,{ca,{}},1});
        if(fault==ApcFault::AfterFirstRoot)throw std::bad_alloc();
        check();
        final_root=std::make_shared<const View>(View{anchor,{first_root->patches[0],cb},2});
    }
    const View& old=*old_root;const View& v1=*first_root;const View& v2=*final_root;
    need(v1.patches[0] == v2.patches[0] && ca->scope.predicate != cb->scope.predicate &&
         ca->scope.removed != cb->scope.removed && ca->scope.removed != cb->scope.inserted &&
         ca->scope.inserted != cb->scope.removed && ca->scope.inserted != cb->scope.inserted,
         "APC exact disjoint immutable root");
    const auto bucket_of = [](const View& v, Id p) -> const G::Bucket* {
        for (std::size_t i = 0; i < v.count; ++i)
            if (v.patches[i]->scope.predicate == p) return &v.patches[i]->bucket;
        const auto it = v.anchor->buckets_.find(p);
        return it == v.anchor->buckets_.end() ? nullptr : &it->second;
    };
    const auto incoming_of = [](const View& v, Id o) -> const G::Posting* {
        for (std::size_t i = 0; i < v.count; ++i)
            for (const auto& x : v.patches[i]->incoming)
                if (x.id == o) return x.value ? &*x.value : nullptr;
        const auto it = v.anchor->incoming_.find(o);
        return it == v.anchor->incoming_.end() ? nullptr : &it->second;
    };
    const auto equal_direction = [&](const G::Direction& l, const G::Direction& r) {
        need(l.blocks.size() == r.blocks.size() && l.index.size() == r.index.size(), "APC exact direction shape");
        for (std::size_t i = 0; i < l.blocks.size(); ++i) {
            const auto& a = l.blocks[i]; const auto& b = r.blocks[i];
            need(a.size == b.size && a.min_key == b.min_key && a.max_key == b.max_key &&
                 a.object_first == b.object_first && a.bytes == b.bytes && a.restarts == b.restarts,
                 "APC exact independent encoded block");
        }
        for (std::size_t i = 0; i < l.index.size(); ++i) {
            const auto& a = l.index[i]; const auto& b = r.index[i];
            need(a.count == b.count && a.count <= a.segments.size(), "APC exact chunk segment count");
            for (std::size_t j = 0; j < a.count; ++j) {
                const auto& x = a.segments[j]; const auto& y = b.segments[j];
                need(x.last_key==y.last_key && x.first==y.first && x.end==y.end &&
                     x.origin==y.origin && x.slope==y.slope && x.intercept==y.intercept &&
                     x.min_error==y.min_error && x.max_error==y.max_error, "APC exact chunk segment");
            }
        }
    };
    const auto equal_posting = [&](const G::Posting* l,const G::Posting* r) {
        need(bool(l)==bool(r), "APC exact posting presence");
        if (l) {
            need(l->total==r->total && l->first_group==r->first_group && l->entries==r->entries &&
                 l->bits==r->bits && l->counts==r->counts, "APC exact independent posting encoding");
            need(posting_entries(l)==posting_entries(r), "APC exact logical posting degrees");
        }
    };
    const auto compare = [&](const View& view,const Store& expected) {
        check();
        const auto& ref = *expected.graph_;
        need(view.anchor == anchor && ref.frozen_dictionary_ == base.frozen_dictionary_ &&
             ref.triple_count_ == base.triple_count_ && ref.buckets_.size() == base.buckets_.size() &&
             ref.outgoing_.size() == base.outgoing_.size(), "APC independent graph invariants");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        need(!ref.frozen_endpoints_ && ref.incoming_overrides_.empty(), "APC independent inline endpoints");
#endif
        for (const auto& [p,bucket] : base.buckets_) {
            const auto* actual = bucket_of(view,p); const auto it=ref.buckets_.find(p);
            need(actual && it!=ref.buckets_.end() && actual->size==it->second.size,"APC independent bucket count");
            equal_direction(actual->so,it->second.so);equal_direction(actual->os,it->second.os);
            bool changed=false;
            for(std::size_t i=0;i<view.count;++i)changed |= view.patches[i]->scope.predicate==p;
            if (!changed) {need(actual==&bucket,"APC cold original Bucket identity");++evidence.cold_bucket_checks;}
        }
        for (const auto& [id,post] : base.outgoing_) {
            const auto it=ref.outgoing_.find(id);
            need(it!=ref.outgoing_.end(),"APC unchanged outgoing key");
            equal_posting(&post,&it->second);++evidence.outgoing_checks;
        }
        // Walk exact union without constructing a full map or duplicate keys.
        std::size_t seen = 0;
        const auto compare_incoming = [&](Id id,const G::Posting* original) {
            const auto* actual=incoming_of(view,id);const auto it=ref.incoming_.find(id);
            equal_posting(actual,it==ref.incoming_.end()?nullptr:&it->second);
            seen+=actual!=nullptr;
            bool changed=false;
            for(std::size_t i=0;i<view.count;++i)for(const auto& x:view.patches[i]->incoming)changed|=x.id==id;
            if(!changed){need(actual==original,"APC cold original Posting identity");++evidence.cold_posting_checks;}
            else if(!actual)++evidence.tombstone_checks;
        };
        for (const auto& [id,posting] : base.incoming_) compare_incoming(id,&posting);
        for (std::size_t i=0;i<view.count;++i)
            for (const auto& x:view.patches[i]->incoming)
                if(!base.incoming_.contains(x.id))compare_incoming(x.id,nullptr);
        need(seen==ref.incoming_.size(),"APC exact complete incoming union");
        ++evidence.root_checks;
    };
    compare(old,current);
    compare(v1,independent_first);
    compare(v2,independent_final);
    compare(v1,independent_first); // still pinned after constructing v2.
    compare(old,current);
    evidence.capsules=2;
    evidence.replacement_rows=ca->bucket.size+cb->bucket.size;
    evidence.retained_payload_capacity={ca->retained_capacity,cb->retained_capacity};
    evidence.row_scratch_capacity={ca->row_scratch_capacity,cb->row_scratch_capacity};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    if(bridge_mode){
        std::weak_ptr<const View> old_weak=old_root,first_weak=first_root,final_weak=final_root;
        const std::array<std::weak_ptr<const BvOwner::Generation>,3> generations{
            BvOwner::bridge_pin_weak(*bv_old_pin),BvOwner::bridge_pin_weak(*bv_first_pin),BvOwner::bridge_pin_weak(*bv_final_pin)};
        const std::array<Scope,2> scopes{ca->scope,cb->scope};
        ca.reset();cb.reset();old_root.reset();first_root.reset();final_root.reset();
        bridge_owner.reset();
        // V0 concrete base is intentionally not a shell; its root View was
        // never installed in the actual owner, unlike V1/V2.
        need(old_weak.expired()&&!first_weak.expired()&&!final_weak.expired(),"APC bridge roots held by actual ReadPins after owner");
        for(const auto& g:generations)need(!g.expired(),"APC bridge actual Generation pinned after owner destruction");
        std::size_t index=0;
        for(auto* pin:{&bv_old_pin,&bv_first_pin,&bv_final_pin}){
            need(pin->has_value()&&(*pin)->ask("ASK WHERE { ?s ?p ?o }",stop),"APC bridge actual pin outlives owner");
            ++evidence.bv_post_owner;
            for(std::size_t k=0;k<scopes.size();++k){
                const auto& scope=scopes[k];
                for(Id id:{scope.removed,scope.inserted}){
                    const auto request="ASK WHERE { "+std::string(base.term(scope.subject))+" "+
                        std::string(base.term(scope.predicate))+" "+std::string(base.term(id))+" }";
                    need((*pin)->ask(request,stop)==(index>k?(id==scope.inserted):(id==scope.removed)),
                         "APC bridge exact changed result after owner destruction");
                    ++evidence.bv_changed_asks;
                }
            }
            pin->reset();
            need(generations[index].expired(),"APC bridge actual Generation last pin expiry");
            for(std::size_t j=index+1;j<generations.size();++j)need(!generations[j].expired(),"APC bridge independent later Generation");
            ++index;++evidence.bv_generation_reclaimed;
        }
        need(first_weak.expired()&&final_weak.expired(),"APC bridge actual root weak expiry");
        {std::lock_guard lock(bridge_ledger->mu);
         need(!bridge_ledger->reserved&&!bridge_ledger->retained,"APC bridge actual final shared ledger release");}
        evidence.bv_reclaimed=2;
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    if(read_mode){
        using Triple=detail::Triple;
        need(!owner_mode&&fault==ApcFault::None,"APC serial reader scope");
        const auto text=[&](Id id){return std::string(base.term(id));};
        const auto lexical_triple=[&](const Scope& scope,Id object){
            return text(scope.subject)+" "+text(scope.predicate)+" "+text(object);
        };
        // Exact accounting boundary using a small reused lexical view (not
        // an engine query with 16 MiB materialized or an allocator measurement).
        {
            std::size_t rows=0,remaining=16*1024*1024;
            const std::string token(255,'x');const Store::Row row{std::string_view(token)};
            for(std::size_t i=0;i<65536;++i){check();account(rows,remaining,row);}
            need(rows==65536&&!remaining,"APC reader exact byte limit boundary");
            bool rejected=false;
            try{account(rows,remaining,row);}catch(const std::length_error& e){rejected=std::string_view(e.what())=="APC reader result byte limit";}
            need(rejected,"APC reader byte limit one extra row refusal");++evidence.read_accounting_checks;
        }
        const auto& a=ca->scope;const auto& b=cb->scope;
        Triple cold{};
        for(const auto& [p,bucket]:base.buckets_){
            if(p==a.predicate||p==b.predicate)continue;
            std::size_t offset=0;const auto [s,o]=bucket.so.blocks.front().decode(offset);
            cold={s,p,o};break;
        }
        need(cold[1]!=0,"APC reader cold bucket");
        const auto missing=std::numeric_limits<Id>::max();
        const std::array<Triple,6> probes{{
            {a.subject,a.predicate,a.removed},{a.subject,a.predicate,a.inserted},
            {b.subject,b.predicate,b.removed},{b.subject,b.predicate,b.inserted},
            cold,{missing,missing,missing}}};
        const auto compare_read=[&](const std::shared_ptr<const View>& root,const Store& expected){
            check();auto shell=read_shell(root);const auto& actual=*shell;const auto& ref=*expected.graph_;
            need(actual.size()==ref.size()&&actual.has_exact_degrees()&&!actual.has_statistics()&&
                 actual.lookup("<urn:apc:read:missing>")==0,"APC reader exact graph metadata");
            for(const auto& original:probes)for(unsigned mask=0;mask<8;++mask)for(bool prefer:{false,true}){
                check();Triple filter{};
                for(unsigned i=0;i<3;++i)if(mask&(1u<<i))filter[i]=original[i];
                need(actual.estimate(filter[0],filter[1],filter[2])==ref.estimate(filter[0],filter[1],filter[2]),
                     "APC reader exact estimate");
                ++evidence.read_metadata;
                G::Cursor left,right;left.reset(actual,filter,prefer);right.reset(ref,filter,prefer);
                std::size_t scalar=0,batch_rows=0;
                for(;;){
                    Triple x{},y{};const bool more=left.next(x);
                    need(more==right.next(y),"APC reader exact scalar exhaustion");
                    if(!more)break;
                    check();need(x==y,"APC reader exact scalar sequence");++scalar;
                }
                left.reset(actual,filter,prefer);right.reset(ref,filter,prefer);
                for(;;){
                    G::Cursor::Batch x{},y{};const bool more=left.next_batch(x,17);
                    need(more==right.next_batch(y,17)&&x.size==y.size&&x.selected==y.selected,
                         "APC reader exact batch shape/exhaustion");
                    if(!more)break;
                    for(std::size_t col=0;col<3;++col)for(std::size_t i=0;i<x.size;++i)
                        need(x.columns[col][i]==y.columns[col][i],"APC reader exact batch sequence");
                    check();batch_rows+=x.size;++evidence.read_batches;
                }
                need(scalar==batch_rows,"APC reader scalar batch reconciliation");
                evidence.read_scalar_rows+=scalar;evidence.read_batch_rows+=batch_rows;
                ++evidence.read_masks;
                if(!filter[0]||!filter[2]){
                    need(actual.eager_count(filter[0],filter[1],filter[2])==ref.eager_count(filter[0],filter[1],filter[2])&&
                         actual.eager_predicate_count_bound(filter[0],filter[2])==ref.eager_predicate_count_bound(filter[0],filter[2])&&
                         actual.eager_predicate_counts(filter[0],filter[2],64,stop)==ref.eager_predicate_counts(filter[0],filter[2],64,stop),
                         "APC reader exact metadata count/group");
                    ++evidence.read_metadata;
                }
            }
            const auto compare_chunks=[&](Id predicate){
                const auto x=actual.scan_chunks(predicate),y=ref.scan_chunks(predicate);
                need(x.size()==y.size()&&x.size()==actual.scan_chunk_count(predicate)&&
                     y.size()==ref.scan_chunk_count(predicate),"APC reader exact scan chunk cardinality");
                for(std::size_t i=0;i<x.size();++i){
                    check();std::vector<Triple> a_rows,b_rows;
                    need(x[i].predicate()==y[i].predicate()&&x[i].append_to(a_rows)==y[i].append_to(b_rows)&&a_rows==b_rows,
                         "APC reader exact scan chunk sequence/framing");
                    QueryProfile::Scan a_scan{},b_scan{};std::uint64_t ab=0,bb=0;
                    need(x[i].count_matches({},a_scan,ab)==y[i].count_matches({},b_scan,bb)&&ab==bb,
                         "APC reader exact scan metadata rows");
                    ++evidence.read_chunks;
                }
            };
            compare_chunks(0);for(const auto& [p,ignored]:base.buckets_){(void)ignored;compare_chunks(p);}
            // Reference Store internal only; never returned or passed to an arbitrary callback.
            const Store reader(shell);
            const auto bag=[&](const Store& store,const std::string& request){
                std::vector<std::vector<std::string>> rows;
                bounded_select(store,request,[&](const Store::Row& row){
                    auto& output=rows.emplace_back();
                    for(const auto value:row)output.emplace_back(value);
                },stop);
                std::sort(rows.begin(),rows.end());return rows;
            };
            const std::array<std::string,7> selects{{
                "SELECT ?s ?p ?o WHERE { ?s ?p ?o }",
                "SELECT ?p WHERE { ?s ?p ?o }", // projected duplicates, not a set
                "SELECT ?o WHERE { "+text(a.subject)+" "+text(a.predicate)+" ?o }",
                "SELECT ?p WHERE { "+text(a.subject)+" ?p "+text(a.removed)+" }",
                "SELECT ?s WHERE { ?s "+text(a.predicate)+" ?x . ?s "+text(b.predicate)+" ?y }",
                "SELECT ?s WHERE { ?s "+text(a.predicate)+" ?x . ?s "+text(b.predicate)+" ?y . ?z ?p "+text(a.removed)+" }",
                "SELECT ?p WHERE { ?s ?p ?s }"}};
            for(std::size_t i=0;i<selects.size();++i){
                const auto& request=selects[i];auto left=bag(reader,request);auto right=bag(expected,request);
                need(left==right,"APC reader exact existing SPARQL lexical bag");
                if(i==1)need(left.size()==base.size()&&std::adjacent_find(left.begin(),left.end())!=left.end(),
                            "APC reader projected duplicate multiplicity");
                ++evidence.read_queries;
            }
            for(const auto& scope:{a,b})for(Id id:{scope.removed,scope.inserted}){
                const auto request="ASK WHERE { "+lexical_triple(scope,id)+" }";
                bool changed=false;
                for(std::size_t i=0;i<root->count;++i)changed|=root->patches[i]->scope.predicate==scope.predicate;
                const bool truth=changed?(id==scope.inserted):(id==scope.removed);
                need(read_ask(reader,request,stop)==truth&&read_ask(expected,request,stop)==truth,
                     "APC reader exact changed ASK");
                ++evidence.read_queries;
            }
            need(!read_ask(reader,"ASK WHERE { <urn:apc:read:missing> ?p ?o }",stop),
                 "APC reader negative ASK");++evidence.read_queries;
            // No emission before unsupported admission or request-size refusal.
            std::size_t emitted=0;
            const auto emit=[&](const Store::Row&){++emitted;};
            for(const std::string_view request:{
                    "SELECT DISTINCT ?s WHERE { ?s ?p ?o }","SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s",
                    "SELECT ?s WHERE { ?s ?p ?o } LIMIT 1","SELECT ?s WHERE { GRAPH <urn:apc:g> { ?s ?p ?o } }",
                    "SELECT (COUNT(?s) AS ?n) WHERE { ?s ?p ?o }","SELECT ?s FROM <urn:apc:g> WHERE { ?s ?p ?o }",
                    "SELECT ?s WHERE { ?s ?p ?o OPTIONAL { ?s ?q ?x } }"}){
                bool rejected=false;
                try{bounded_select(reader,request,emit,stop);}catch(const std::invalid_argument&){rejected=true;}
                need(rejected&&!emitted,"APC reader unsupported pre-execution refusal");++evidence.read_refusals;
            }
            bool rejected=false;
            try{bounded_select(reader,std::string(1024*1024+1,'x'),emit,stop);}catch(const std::length_error&){rejected=true;}
            need(rejected&&!emitted,"APC reader request cap");++evidence.read_refusals;
            std::stop_source cancelled;cancelled.request_stop();rejected=false;
            try{bounded_select(reader,selects[0],emit,cancelled.get_token());}catch(const std::runtime_error&){rejected=true;}
            need(rejected&&!emitted,"APC reader pre-query cancellation");++evidence.read_refusals;
            std::stop_source during;rejected=false;
            try{bounded_select(reader,selects[0],[&](const Store::Row&){++emitted;during.request_stop();},during.get_token());}
            catch(const std::runtime_error&){rejected=true;}
            need(rejected&&emitted==1,"APC reader callback cancellation");++evidence.read_refusals;
            rejected=false;
            try{std::istringstream in{std::string(first)};(void)stage(reader,in,stop);}
            catch(const std::invalid_argument& e){rejected=std::string_view(e.what())=="APC read-only reference";}
            need(rejected,"APC reader mutation preparse refusal");++evidence.read_refusals;
            rejected=false;
            try{reader.save({});}catch(const std::invalid_argument& e){rejected=std::string_view(e.what())=="APC read-only reference";}
            need(rejected,"APC reader save before filesystem refusal");++evidence.read_refusals;
            // One actual 100001-row-or-more Cartesian query per fixture:
            // stop at exact existing public-row budget, not a shortened pilot.
            if(root->count==2){
                std::size_t count=0;rejected=false;
                const auto request="SELECT ?s WHERE { ?s "+text(a.predicate)+" ?x . ?u "+text(b.predicate)+" ?v }";
                try{bounded_select(reader,request,[&](const Store::Row&){++count;},stop);}
                catch(const std::length_error& e){rejected=std::string_view(e.what())=="APC reader result row limit";}
                need(rejected&&count==100000,"APC reader actual result row cap");++evidence.read_row_limit_checks;
            }
            // A shell cannot be installed as another root's anchor.
            rejected=false;
            try{(void)read_shell(std::make_shared<const View>(View{shell,{},0}));}
            catch(const std::logic_error&){rejected=true;}
            need(rejected,"APC reader nested root refusal");++evidence.read_refusals;
            ++evidence.read_roots;
            // The Store pin itself remains valid if local shell handle is released.
            const std::weak_ptr<const G> weak=shell;
            shell.reset();
            need(!weak.expired()&&read_ask(reader,"ASK WHERE { ?s ?p ?o }",stop),"APC reader retained graph/root pin");
            ++evidence.read_pins;
        };
        compare_read(old_root,current);
        compare_read(first_root,independent_first);
        compare_read(final_root,independent_final);
        compare_read(first_root,independent_first);
        compare_read(old_root,current);
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
    if(owner_mode){
        std::weak_ptr<const View> old_weak=old_root,first_weak=first_root,final_weak=final_root;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        std::array<std::shared_ptr<const G>,3> q3_shells{};
        const std::array<Scope,2> q3_scopes{ca->scope,cb->scope};
        if(q3_mode)q3_shells={read_shell(old_root),read_shell(first_root),read_shell(final_root)};
#endif
        ca.reset();cb.reset();old_root.reset();first_root.reset();final_root.reset();
        owner_ref.reset();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        if(q3_mode){
            // No Owner or explicit root handle remains. The three nonescaping
            // shell handles are sole root custody. Release independently;
            // later roots do not retain predecessor roots.
            const std::array<std::weak_ptr<const View>,3> roots{old_weak,first_weak,final_weak};
            for(const auto& w:roots)need(!w.expired(),"APC reader root survives owner destruction");
            for(std::size_t i=0;i<q3_shells.size();++i){
                {
                    const Store reader(q3_shells[i]);
                    need(read_ask(reader,"ASK WHERE { ?s ?p ?o }",stop),"APC live shell after owner destruction");
                    ++evidence.q3_post_owner_pins;
                    for(std::size_t k=0;k<q3_scopes.size();++k){
                        const auto& scope=q3_scopes[k];
                        for(Id id:{scope.removed,scope.inserted}){
                            const bool truth=i>k?(id==scope.inserted):(id==scope.removed);
                            const std::string request="ASK WHERE { "+std::string(base.term(scope.subject))+" "+
                                std::string(base.term(scope.predicate))+" "+std::string(base.term(id))+" }";
                            need(read_ask(reader,request,stop)==truth,"APC exact post-owner changed ASK");
                            ++evidence.q3_post_owner_asks;
                        }
                    }
                    if(i==0){
                        std::size_t calls=0;std::stop_source cancelled;cancelled.request_stop();
                        bool rejected=false;
                        try{bounded_select(reader,"SELECT ?s WHERE { ?s ?p ?o }",
                                [&](const Store::Row&){++calls;},cancelled.get_token());}
                        catch(const std::runtime_error&){rejected=true;}
                        need(rejected&&calls==0,"APC post-owner pre-stop control");++evidence.q3_cancel_controls;
                        std::stop_source mid;rejected=false;
                        try{bounded_select(reader,"SELECT ?s WHERE { ?s ?p ?o }",
                                [&](const Store::Row&){++calls;mid.request_stop();},mid.get_token());}
                        catch(const std::runtime_error&){rejected=true;}
                        need(rejected&&calls==1&&read_ask(reader,"ASK WHERE { ?s ?p ?o }",stop),
                             "APC post-owner callback-stop preserves reader pin");++evidence.q3_cancel_controls;
                    }
                }
                q3_shells[i].reset();
                need(roots[i].expired(),"APC exact root expiry after last shell pin");
                for(std::size_t j=i+1;j<roots.size();++j)need(!roots[j].expired(),"APC independent later reader root lifetime");
                ++evidence.q3_weak_expiry;
            }
        }
#endif
        need(old_weak.expired()&&first_weak.expired()&&final_weak.expired(),
             "APC owner root reclamation after final read pins");
        evidence.owner_reclaimed_roots=3;
    }
#endif
    check();
    return evidence;
}
#endif
#endif
bool experimental::MemorySession::reference_incoming_compressed(
        const Store& current, std::string_view term) {
    const auto& graph = *current.graph_;
    if (graph.on_disk() || graph.has_dataset_blanks() || !graph.frozen_dictionary_ ||
        graph.buckets_.size() < 2 || graph.buckets_.size() > 64 || graph.triple_count_ > 16384)
        throw std::invalid_argument("TIPF reference posting scope");
    const auto id = graph.lookup(term);
    const auto* found = id ? graph.posting(graph.incoming_, id) : nullptr;
    return found && !found->bits.empty() && found->counts.size() >= 8;
}

std::string experimental::MemorySession::reference_payload(const Store& current) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    current.graph_->reject_apc_read_mutation();
#endif
    // Exact bounded test witness, not a persisted format or public fingerprint.
    const auto& graph = *current.graph_;
    if (graph.on_disk() || graph.has_dataset_blanks() || !graph.frozen_dictionary_ ||
        graph.triple_count_ > 16384 || graph.buckets_.size() > 64 ||
        !graph.dictionary_.empty() || !graph.ids_.empty() || !graph.statistics_.empty() ||
        graph.wal_terms_.size() || graph.disk_changes_.size() || graph.disk_insertions_ || graph.overlay_estimates_)
        throw std::invalid_argument("TIPF reference payload scope");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (graph.frozen_endpoints_ || !graph.incoming_overrides_.empty())
        throw std::invalid_argument("TIPF reference payload endpoint scope");
#endif
    std::string bytes;
    constexpr std::size_t cap = 8 * 1024 * 1024;
    const auto append = [&](const char* p, std::size_t n) {
        if (n > cap - bytes.size()) throw std::length_error("TIPF reference payload cap");
        if (n) bytes.append(p, n);
    };
    const auto scalar = [&](auto value) { append(reinterpret_cast<const char*>(&value), sizeof(value)); };
    scalar(graph.triple_count_); scalar(graph.canonical_terms_); scalar(graph.memory_budget_);
    scalar(graph.dictionary_view().size());
    for (std::size_t i = 0; i < graph.dictionary_view().size(); ++i) {
        const auto& term = graph.dictionary_view()[i];
        if ((i == 0 && !term.empty()) || (i && graph.lookup(term) != i))
            throw std::logic_error("TIPF reference dictionary invariant");
        scalar(term.size()); append(term.data(), term.size());
    }
    const auto direction = [&](const detail::Graph::Direction& d) {
        scalar(d.blocks.size());
        for (const auto& b : d.blocks) {
            scalar(b.min_key); scalar(b.max_key); scalar(b.size); scalar(b.object_first);
            static_assert(sizeof(b.bytes.front()) == 1);
            scalar(b.bytes.size()); append(reinterpret_cast<const char*>(b.bytes.data()), b.bytes.size());
            scalar(b.restarts.size()); for (auto v : b.restarts) scalar(v);
        }
        scalar(d.index.size());
        for (const auto& index : d.index) {
            scalar(index.count);
            if (index.count > index.segments.size()) throw std::logic_error("TIPF reference chunk index");
            for (std::size_t i = 0; i < index.count; ++i) {
                const auto& s = index.segments[i];
                scalar(s.last_key); scalar(s.first); scalar(s.end); scalar(s.origin); scalar(s.slope);
                scalar(s.intercept); scalar(s.min_error); scalar(s.max_error);
            }
        }
    };
    scalar(graph.buckets_.size());
    for (const auto& [id, bucket] : graph.buckets_) {
        scalar(id); scalar(bucket.size); direction(bucket.so); direction(bucket.os);
    }
    const auto postings = [&](const detail::Graph::Postings& map) {
        if (map.size() > graph.triple_count_) throw std::logic_error("TIPF reference posting bound");
        std::vector<Id> keys; keys.reserve(map.size());
        for (const auto& [key, ignored] : map) { (void)ignored; keys.push_back(key); }
        std::sort(keys.begin(), keys.end()); scalar(keys.size());
        for (Id key : keys) {
            const auto& p = map.at(key); scalar(key); scalar(p.total); scalar(p.first_group);
            scalar(p.entries.size()); for (const auto& [id, count] : p.entries) { scalar(id); scalar(count); }
            static_assert(sizeof(p.bits.front()) == 1);
            scalar(p.bits.size()); append(reinterpret_cast<const char*>(p.bits.data()), p.bits.size());
            scalar(p.counts.size()); for (auto count : p.counts) scalar(count);
        }
    };
    postings(graph.outgoing_); postings(graph.incoming_);
    return bytes;
}
#endif

struct Store::Transaction::State {
    std::filesystem::path target;
    std::string generation;
    std::size_t sequence;
    detail::Graph graph;
    std::vector<detail::JournalBatch> batches;
    UpdateResult result;
    std::optional<detail::Identity> disk_identity;
    std::size_t catalogue_budget = std::numeric_limits<std::size_t>::max();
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
        target, journal.generation, journal.segments.size(), std::move(graph), {}, {}, std::nullopt}));
}

Store::Transaction Store::begin_disk(const std::filesystem::path& path, std::size_t memory_budget) {
    if (memory_budget < detail::minimum_disk_budget) {
        throw std::invalid_argument("disk write budget must be at least 65536 bytes");
    }
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    const auto journal = detail::journal_for(target, memory_budget - detail::minimum_disk_budget);
    auto graph = detail::Snapshot::open_disk_writer(target, memory_budget, journal);
    std::size_t catalogue_budget = 0;
    for (const auto& [sequence, segment] : journal.segments) catalogue_budget += detail::catalogue_bytes(segment);
    return Transaction(std::make_unique<Transaction::State>(Transaction::State{
        target, journal.generation, journal.segments.size(), std::move(graph), {}, {}, journal.identity,
        catalogue_budget}));
}

std::uint64_t Store::Transaction::apply(std::istream& triples, Edit edit) {
    if (!state_) throw std::logic_error("transaction is closed");
    try {
        const auto count = state_->disk_identity ?
            detail::Snapshot::apply_disk_encoded(state_->graph, triples, edit, state_->batches, {}, state_->sequence == 0) :
            detail::Snapshot::apply(state_->graph, triples, edit, state_->batches);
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

Store::UpdateResult Store::Transaction::apply_sparql(std::istream& request) {
    return apply_sparql(request, nullptr);
}

Store::UpdateResult Store::Transaction::apply_sparql(std::istream& request, const Dataset& sources) {
    return apply_sparql(request, &sources);
}

Store::UpdateResult Store::Transaction::apply_sparql_to_graph(std::istream& request, std::string_view graph,
                                                            const Dataset& sources) {
    if (graph.size() < 3 || !graph.starts_with('<') || !graph.ends_with('>') ||
        graph.find_first_of(" <>\t\r\n", 1) != graph.size() - 1) {
        rollback();
        throw std::invalid_argument("expected a writable graph IRI in angle brackets");
    }
    return apply_sparql(request, &sources, graph);
}

Store::UpdateResult Store::Transaction::apply_sparql(std::istream& request, const Dataset* sources,
                                                   std::string_view graph) {
    if (!state_) throw std::logic_error("transaction is closed");
    try {
        const bool disk = state_->graph.on_disk();
        auto parser_workspace = std::numeric_limits<std::size_t>::max();
        std::size_t reserved = 0;
        if (disk) {
            // Two staging streams with fixed I/O buffers and one parsed request
            // coexist with the query and the transaction overlay.
            constexpr std::size_t staging_workspace = 24 * 1024;
            const auto available = state_->graph.memory_budget_ - detail::minimum_disk_budget;
            if (available <= staging_workspace) detail::write_budget();
            parser_workspace = (available - staging_workspace) / 3;
            reserved = staging_workspace + parser_workspace;
            state_->graph.memory_budget_ -= reserved;
        }
        auto canonical = detail::canonical_term(graph);
        if (canonical) graph = *canonical;
        const auto operations = detail::parse_updates(request, detail::UpdateTargets::SingleGraph, parser_workspace);
        for (const auto& operation : operations) {
            if (operation.writes.begin()->first != graph) {
                throw std::invalid_argument("update write graph does not match the transaction target");
            }
        }
        const auto result = detail::apply_updates(operations, disk,
            [&](const std::string&, const Query& query, const auto& emit) {
                if (query.has_dataset_clause()) {
                    if (!sources) throw std::invalid_argument("USING requires registered source graphs");
                    sources->run(query, emit, nullptr, nullptr, {}, disk ? state_->graph.memory_budget_ : 0);
                    return;
                }
                if (!disk) {
                    view().select(query, emit);
                    return;
                }
                detail::execute_basic(state_->graph, query, [&](const Row& row) {
                    emit(row);
                    return false;
                }, {}, nullptr);
            },
            [&](const std::string&, std::istream& triples, Store::Edit edit) { return apply(triples, edit); },
            detail::UpdateTargets::SingleGraph);
        state_->graph.memory_budget_ += reserved;
        return result;
    } catch (...) {
        rollback();
        throw;
    }
}

Store Store::Transaction::view() const {
    if (!state_) throw std::logic_error("transaction is closed");
    return Store(detail::Snapshot::query_copy(state_->graph));
}

Store::UpdateResult Store::Transaction::commit() {
    if (!state_) throw std::logic_error("transaction is closed");
    const auto state = std::move(state_);
    if (state->batches.empty()) return state->result;
    const detail::SnapshotWriterLock lock(state->target);
    const auto conflict = [] { throw std::runtime_error("transaction conflict: database changed after begin"); };
    if (state->disk_identity) {
        if (detail::snapshot_identity(state->target) != state->disk_identity) conflict();
        const detail::Journal expected{state->target.string() + ".wal", state->generation, state->disk_identity, {}};
        if (detail::journal_head(expected) != state->sequence) conflict();
    }
    const auto journal = detail::journal_for(state->target, state->catalogue_budget);
    if (journal.generation != state->generation || journal.segments.size() != state->sequence) {
        conflict();
    }
    detail::append_journal(journal, state->batches, lock.parent_fd());
    return state->result;
}

void Store::Transaction::rollback() noexcept { state_.reset(); }

Store Store::open(const std::filesystem::path& path) {
    using detail::Snapshot;
    const auto target = std::filesystem::canonical(path);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    const auto journal = detail::journal_for(target);
    auto graph = std::make_shared<detail::Graph>(Snapshot::recover(target, journal, Snapshot::Access::Query));
    Snapshot::load_statistics(*graph, target, journal);
    return Store(std::move(graph));
}

Store Store::open_disk(const std::filesystem::path& path, std::size_t memory_budget) {
    return DiskReader(path, memory_budget).view_impl(false);
}

Store DiskReader::view() {
    return view_impl(true);
}

Store DiskReader::view_impl(bool retain_prefix) {
    const auto target = std::filesystem::canonical(path_);
    const detail::SnapshotWriterLock lock(target, LOCK_SH);
    if (budget_ < detail::minimum_disk_budget)
        throw std::invalid_argument("disk query budget must be at least 65536 bytes");
    const auto journal = detail::journal_for(target, budget_ - detail::minimum_disk_budget);
    // Legacy WAL has no committed head. Open it afresh on every request.
    const auto base = journal.identity ? journal.generation + ":" + detail::snapshot_generation(target) : std::string{};
    auto generation = base.empty() ? std::string{} : base + ":" + std::to_string(journal.segments.size());
    const auto stats_path = target.string() + ".stats";
    const auto stats_status = generation.empty() ? std::filesystem::file_status{} :
        std::filesystem::symlink_status(stats_path);
    if (!generation.empty() && std::filesystem::is_regular_file(stats_status))
        generation += ":" + detail::snapshot_generation(stats_path);
    if (cached_ && !generation.empty() && generation_ == generation) return *cached_;

    // During each open, each segment's catalogue has already reserved at
    // least 256 bytes. The 56-byte fingerprints fit in that charge, including
    // the temporary old/new overlap. The reader caps retained metadata at
    // 64 entries and never reuses a version-scoped statistics sidecar.
    constexpr std::size_t max_prefix_segments = 64;
    std::vector<SegmentFingerprint> marks;
    const auto fresh_base = retain_prefix && journal.identity && !journal.segments.empty() &&
        journal.segments.size() <= max_prefix_segments && !std::filesystem::exists(stats_status)
        ? detail::wal_fingerprint(target) : std::nullopt;
    if (fresh_base) {
        marks.reserve(journal.segments.size());
        for (const auto& [sequence, segment] : journal.segments) {
            if (auto m = detail::wal_fingerprint(segment)) marks.push_back(*m);
            else {
                marks.clear();
                break;
            }
        }
    }
    const bool can_extend = cached_ && cached_->graph_.use_count() == 1 && !prefix_.empty() &&
        fresh_base == cached_base_ && base == base_generation_ && marks.size() > prefix_.size() &&
        std::equal(prefix_.begin(), prefix_.end(), marks.begin());
    std::shared_ptr<detail::Graph> graph;
    if (can_extend) {
        // The cache is the only owner. Move it out before mutation so a failed
        // replay cannot expose a half-updated overlay. Previously returned
        // Store handles force a fresh graph instead.
        graph = std::const_pointer_cast<detail::Graph>(std::move(cached_->graph_));
        cached_.reset();
        try {
            detail::observe_recovery_stage(detail::RecoveryStage::DiskReaderReplaySuffix);
            detail::Snapshot::replay_disk_suffix(*graph, journal, prefix_.size());
        } catch (const std::runtime_error&) {
            // Rebuild from the full verified generation on any replay error.
            graph.reset();
        }
    }
    if (!graph) {
        graph = std::make_shared<detail::Graph>(detail::Snapshot::open_disk(target, budget_, journal));
        detail::Snapshot::load_statistics(*graph, target, journal);
    }
    cached_ = Store(std::move(graph));
    generation_ = std::move(generation);
    prefix_ = std::move(marks);
    cached_base_ = fresh_base;
    base_generation_ = base;
    return *cached_;
}

std::size_t Store::analyze(const std::filesystem::path& path) {
    return detail::Snapshot::analyze(path);
}

namespace {

enum class CheckpointMode { Optimistic, Guarded, Exclusive };

struct PinnedCheckpointInput {
    static constexpr std::size_t max_segments = 64;
    explicit PinnedCheckpointInput(const std::filesystem::path& target, const detail::Journal& journal)
        : base(::open(target.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK), "pin checkpoint snapshot") {
        wal.reserve(journal.segments.size());
        for (const auto& [sequence, path] : journal.segments) wal.push_back(detail::pin_wal_segment(path));
    }
    detail::Descriptor base;
    detail::PinnedWal wal;
};

// The marker is only for reclaiming obsolete files. A reader, including
// an older binary, chooses its WAL solely from the active snapshot identity.
constexpr std::string_view handoff_file = ".triplebit-checkpoint-handoff";
constexpr std::string_view handoff_magic = "TBHND001";
struct CheckpointHandoff {
    detail::Identity source;
    detail::Identity replacement;
};

bool same_checkpoint_lineage(const detail::Identity& a, const detail::Identity& b) {
    return a.high == b.high && a.low == b.low;
}

bool same_or_later_epoch(const detail::Identity& current, const detail::Identity& ancestor) {
    return !current.backup() && same_checkpoint_lineage(current, ancestor) && current.version >= ancestor.version;
}

std::optional<CheckpointHandoff> read_checkpoint_handoff(const std::filesystem::path& directory) {
    const auto path = directory / handoff_file;
    const auto raw = ::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (raw < 0 && errno == ENOENT) return std::nullopt;
    detail::Descriptor fd(raw, "open standalone checkpoint handoff");
    struct stat info {};
    if (::fstat(fd.get(), &info) != 0) detail::io_error("stat standalone checkpoint handoff");
    if (!S_ISREG(info.st_mode) || info.st_size != 60) detail::invalid("invalid checkpoint handoff size");
    auto file = detail::stream(fd, "rb");
    detail::Reader in(file.get(), static_cast<std::uint64_t>(info.st_size));
    if (in.text(handoff_magic.size()) != handoff_magic) detail::invalid("invalid checkpoint handoff");
    const auto id = [&] {
        return detail::Identity{in.number<std::uint64_t>(), in.number<std::uint64_t>(), in.number<std::uint64_t>()};
    };
    const CheckpointHandoff result{id(), id()};
    in.finish(false);
    if ((result.source.high == 0 && result.source.low == 0) ||
        (result.replacement.high == 0 && result.replacement.low == 0) ||
        result.source.version == 0 || result.source.version >= detail::backup_flag - 1 ||
        result.replacement.version != 1 || same_checkpoint_lineage(result.source, result.replacement))
        detail::invalid("invalid checkpoint handoff identities");
    return result;
}

void publish_checkpoint_handoff(const std::filesystem::path& directory, int directory_fd,
                                const CheckpointHandoff& handoff) {
    detail::TemporaryPath staged(directory);
    detail::Descriptor fd(staged.create(), "create standalone checkpoint handoff");
    auto file = detail::stream(fd, "wb");
    detail::Writer out(file.get());
    out.bytes(handoff_magic.data(), handoff_magic.size());
    for (const auto& id : {handoff.source, handoff.replacement}) {
        out.number(id.high);
        out.number(id.low);
        out.number(id.version);
    }
    out.finish();
    detail::sync_and_close(file);
    staged.publish_new(directory / handoff_file);
    if (::fsync(directory_fd) != 0) detail::io_error("sync standalone checkpoint handoff");
    detail::observe_recovery_stage(detail::RecoveryStage::CheckpointHandoffSynced);
}

// Call under the exclusive snapshot lock with a verified active view.
// Unrelated lineages (for example an out-of-band database replacement) do
// not prove anything about which chain is obsolete, so leave them alone.
bool resolve_checkpoint_handoff(const std::filesystem::path& directory, const detail::Identity& active,
                                int parent_fd, const auto& verify_active) {
    const auto handoff = read_checkpoint_handoff(directory);
    if (!handoff) return true;
    detail::Identity retired{};
    if (same_or_later_epoch(active, handoff->replacement)) retired = handoff->source;
    else if (same_or_later_epoch(active, handoff->source)) retired = handoff->replacement;
    else return false;
    verify_active();
    // Recovery may find a rename that did not yet reach durable storage.
    if (::fsync(parent_fd) != 0) detail::io_error("sync standalone base before retiring WAL");
    ++retired.version; // prune_wal removes epochs strictly below this boundary.
    detail::prune_wal(directory, retired, false, [] {});
    const detail::Descriptor dir(::open(directory.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC),
                                 "open standalone WAL handoff directory");
    if (::unlinkat(dir.get(), handoff_file.data(), 0) != 0) detail::io_error("remove resolved checkpoint handoff");
    if (::fsync(dir.get()) != 0) detail::io_error("sync resolved checkpoint handoff");
    return true;
}

bool stage_checkpoint_tail(const detail::Journal& captured, const detail::Identity& replacement,
                           std::uint64_t last, int parent_fd) {
    const auto first = captured.segments.rbegin()->first;
    if (last < first || last - first > 256) return false;
    std::vector<std::string> suffix;
    suffix.reserve(static_cast<std::size_t>(last - first));
    std::uint64_t allowance = 1024 * 1024;
    for (std::uint64_t i = 1; i <= last - first; ++i) {
        auto name = captured.generation + "." + std::to_string(first + i) + ".txn";
        const auto bytes = detail::open_wal_segment(captured.directory / name).second;
        if (bytes > allowance) return false;
        allowance -= bytes;
        suffix.push_back(std::move(name));
    }
    if (!resolve_checkpoint_handoff(captured.directory, *captured.identity, parent_fd, [] {})) return false;
    if (same_checkpoint_lineage(*captured.identity, replacement)) return false;
    const auto generation = detail::identity_generation(replacement);
    const auto prefix = generation.substr(0, generation.rfind('-') + 1);
    for (const auto& f : std::filesystem::directory_iterator(captured.directory)) {
        if (f.path().filename().string().starts_with(prefix)) return false;
    }
    const detail::Descriptor dir(::open(captured.directory.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW),
                                 "open standalone journal for lineage handoff");
    publish_checkpoint_handoff(captured.directory, dir.get(), {*captured.identity, replacement});
    if (suffix.empty()) return true;
    const detail::Journal rebased{captured.directory, generation, replacement, {}};
    allowance = 1024 * 1024;
    detail::rebind_segments(captured.directory, captured, suffix, first + 1,
                            captured.directory / (generation + ".1.txn"), generation, 1, allowance);
    if (::fsync(dir.get()) != 0) detail::io_error("sync rebased standalone WAL segment");
    detail::publish_wal_head(rebased, dir.get(), 1, true);
    detail::observe_recovery_stage(detail::RecoveryStage::CheckpointRebasedWalSynced);
    return true;
}

// Return false only if another writer changed the staged checkpoint's input.
bool checkpoint_snapshot(const std::filesystem::path& target, std::size_t memory_budget,
                         Store::CheckpointTiming* timing, CheckpointMode mode, bool pin_inputs = false) {
    std::optional<detail::SnapshotWriterLock> lock;
    const auto acquire = [&](int mode) {
        const auto waiting = detail::checkpoint_mark(timing);
        lock.emplace(target, mode);
        if (timing) timing->lock_wait_ns += detail::checkpoint_elapsed(waiting, detail::CheckpointClock::now());
    };
    const auto read_journal = [&] {
        const auto start = detail::checkpoint_mark(timing);
        auto journal = memory_budget == 0 ? detail::journal_for(target) :
            detail::journal_for(target, memory_budget - detail::minimum_disk_budget);
        if (timing) {
            timing->journal_read_ns += detail::checkpoint_elapsed(start, detail::CheckpointClock::now());
            timing->wal_segments = journal.segments.size();
        }
        return journal;
    };
    acquire(mode == CheckpointMode::Exclusive ? LOCK_EX : LOCK_SH);
    auto journal = read_journal();
    if (memory_budget != 0 && !journal.identity) {
        throw std::runtime_error("disk checkpoint requires an indexed v5 snapshot; use triplebit pack");
    }
    if (mode != CheckpointMode::Exclusive && (!journal.identity || journal.segments.empty())) {
        // The legacy log has no committed head. No-op cleanup may reclaim
        // orphan files, so both cases retain an exclusive, freshly read view.
        lock.reset();
        acquire(LOCK_EX);
        journal = read_journal();
        if (memory_budget != 0 && !journal.identity) {
            throw std::runtime_error("disk checkpoint requires an indexed v5 snapshot; use triplebit pack");
        }
        mode = CheckpointMode::Exclusive;
    }
    // A bad handoff is a maintenance error, not a reason to touch either
    // lineage. Readers never consult this file.
    if (journal.identity) (void)read_checkpoint_handoff(journal.directory);
    const auto discovered = detail::checkpoint_mark(timing);
    if (journal.segments.empty()) {
        if (journal.identity && !journal.identity->backup()) {
            const auto verify = [&] {
                const auto base = detail::Snapshot::open_disk(target, detail::minimum_disk_budget, journal);
                detail::Snapshot::verify_base_checksum(base);
            };
            resolve_checkpoint_handoff(journal.directory, *journal.identity, lock->parent_fd(), verify);
            detail::prune_wal(journal.directory, *journal.identity, true, [&] {
                verify();
                // The previous process may have stopped just after rename.
                if (::fsync(lock->parent_fd()) != 0) detail::io_error("sync checkpoint parent before WAL cleanup");
            });
        }
        if (timing) timing->wal_cleanup_ns += detail::checkpoint_elapsed(discovered, detail::CheckpointClock::now());
        return true;
    }
    const auto generation = mode != CheckpointMode::Exclusive ? detail::snapshot_generation(target) : std::string{};
    std::optional<PinnedCheckpointInput> input;
    if (pin_inputs && mode == CheckpointMode::Optimistic && journal.identity &&
        journal.segments.size() <= PinnedCheckpointInput::max_segments) {
        try {
            input.emplace(target, journal);
        } catch (const std::system_error& error) {
            // A low descriptor limit retains the original lock-held preparation.
            if (error.code() != std::errc::too_many_files_open &&
                error.code() != std::errc::too_many_files_open_in_system) throw;
        }
        if (input) {
            lock.reset();
            detail::observe_recovery_stage(detail::RecoveryStage::CheckpointInputPinned);
        }
    }
    auto graph = [&] {
        if (!input) return memory_budget == 0 ?
            detail::Snapshot::recover(target, journal, detail::Snapshot::Access::Edit) :
            detail::Snapshot::open_disk(target, memory_budget, journal);
        if (memory_budget != 0)
            return detail::Snapshot::open_disk(detail::Snapshot::open_disk_layout(input->base),
                                               memory_budget, journal, {}, &input->wal);
        return detail::Snapshot::replay(detail::Snapshot::read(input->base, detail::Snapshot::Access::Edit),
                                        journal, detail::Snapshot::Access::Edit, &input->wal);
    }();
    const bool fresh_lineage = input.has_value();
    input.reset();
    auto identity = journal.identity ? *journal.identity : detail::new_identity();
    if (journal.identity) {
        if (identity.backup()) throw std::runtime_error("restore the backup before checkpointing");
        if (identity.version == detail::backup_flag - 1) throw std::length_error("snapshot generation exhausted");
        if (fresh_lineage) identity = detail::new_identity();
        else ++identity.version;
    }
    if (timing) timing->prepare_ns += detail::checkpoint_elapsed(discovered, detail::CheckpointClock::now());
    if (mode != CheckpointMode::Exclusive) {
        // The graph owns its rows or a pinned base descriptor with its WAL
        // already replayed. The first attempt can prepare without any lock.
        // On a conflict, keep the shared lock for the retry so writes pause
        // during encoding but new read views can still open.
        const bool guarded = mode == CheckpointMode::Guarded;
        if (guarded) detail::observe_recovery_stage(detail::RecoveryStage::CheckpointGuarded);
        else lock.reset();
        detail::TemporaryPath temporary(detail::parent_of(target));
        detail::Snapshot::stage_snapshot(graph, temporary, identity, memory_budget != 0, timing);
        // The input graph is no longer needed. Reclaim its workspace before
        // taking the writer lock for the at-most-1 MiB tail.
        if (fresh_lineage) graph = detail::Graph{};
        if (guarded) {
            const auto waiting = detail::checkpoint_mark(timing);
            lock->change_mode(LOCK_EX);
            if (timing) timing->lock_wait_ns += detail::checkpoint_elapsed(waiting, detail::CheckpointClock::now());
        } else {
            detail::observe_recovery_stage(detail::RecoveryStage::CheckpointStaged);
            acquire(LOCK_EX);
        }
        const auto checking = detail::checkpoint_mark(timing);
        bool current = detail::snapshot_identity(target) == journal.identity &&
            detail::snapshot_generation(target) == generation;
        const auto last = current ? detail::journal_head(journal) : 0;
        if (timing) timing->journal_read_ns += detail::checkpoint_elapsed(checking, detail::CheckpointClock::now());
        if (current && !fresh_lineage) current = last == journal.segments.rbegin()->first;
        if (current && fresh_lineage) {
            const auto handoff = detail::checkpoint_mark(timing);
            current = stage_checkpoint_tail(journal, identity, last, lock->parent_fd());
            if (timing) timing->publish_ns += detail::checkpoint_elapsed(handoff, detail::CheckpointClock::now());
        }
        if (!current) {
            return false;  // RAII removes the unpublished file before retry.
        }
        detail::Snapshot::publish_staged(temporary, target, lock->parent_fd(), false, timing);
    } else {
        detail::Snapshot::publish(graph, target, lock->parent_fd(), identity, false, memory_budget != 0, timing);
    }
    const auto cleanup = detail::checkpoint_mark(timing);
    detail::observe_recovery_stage(detail::RecoveryStage::CheckpointPublished);
    if (!fresh_lineage) detail::remove_segments(journal);
    if (journal.identity) {
        resolve_checkpoint_handoff(journal.directory, identity, lock->parent_fd(), [] {});
        detail::prune_wal(journal.directory, identity, false, [] {});
    }
    if (timing) timing->wal_cleanup_ns += detail::checkpoint_elapsed(cleanup, detail::CheckpointClock::now());
    return true;
}

void checkpoint_current(const std::filesystem::path& path, std::size_t memory_budget, Store::CheckpointTiming* timing,
                        bool pin_inputs = false) {
    if (memory_budget != 0 && memory_budget < detail::minimum_disk_budget) {
        throw std::invalid_argument("disk checkpoint budget must be at least 65536 bytes");
    }
    const auto target = std::filesystem::canonical(path);
    if (checkpoint_snapshot(target, memory_budget, timing, CheckpointMode::Optimistic, pin_inputs)) return;
    if (timing) ++timing->optimistic_retries;
    if (checkpoint_snapshot(target, memory_budget, timing, CheckpointMode::Guarded)) return;
    // Lock conversion is not guaranteed atomic. Preserve the original
    // liveness fallback if another writer commits in that second window.
    if (timing) ++timing->exclusive_retries;
    checkpoint_snapshot(target, memory_budget, timing, CheckpointMode::Exclusive);
}

}  // namespace

void Store::checkpoint(const std::filesystem::path& path, std::size_t memory_budget) {
    checkpoint_current(path, memory_budget, nullptr);
}

Store::CheckpointTiming Store::checkpoint_with_timing(const std::filesystem::path& path, std::size_t memory_budget) {
    return checkpoint_with_timing(path, memory_budget, CheckpointPreparation::Default);
}

Store::CheckpointTiming Store::checkpoint_with_timing(const std::filesystem::path& path, std::size_t memory_budget,
                                                       CheckpointPreparation preparation) {
    Store::CheckpointTiming timing;
    const auto begin = detail::CheckpointClock::now();
    checkpoint_current(path, memory_budget, &timing, preparation == CheckpointPreparation::PinnedInputs);
    timing.total_ns = detail::checkpoint_elapsed(begin, detail::CheckpointClock::now());
    return timing;
}

std::uint64_t Store::verify(const std::filesystem::path& path) {
    return detail::Snapshot::verified(path, false).size();
}

namespace {

void export_verified(const std::filesystem::path& source, const std::filesystem::path& destination,
                     bool standalone_source) {
    auto graph = detail::Snapshot::verified(source, standalone_source);
    const auto target = std::filesystem::weakly_canonical(detail::parent_of(destination)) / destination.filename();
    const detail::SnapshotWriterLock lock(target);
    if (std::filesystem::exists(std::filesystem::symlink_status(target.string() + ".wal"))) {
        throw std::runtime_error("backup or restore destination already has a WAL directory");
    }
    auto identity = detail::new_identity();
    if (!standalone_source) identity.version |= detail::backup_flag;
    detail::Snapshot::publish(graph, target, lock.parent_fd(), identity, true);
}

}  // namespace

void Store::backup(const std::filesystem::path& source, const std::filesystem::path& destination) {
    export_verified(source, destination, false);
}

void Store::restore(const std::filesystem::path& source, const std::filesystem::path& destination) {
    export_verified(source, destination, true);
}

void Store::save(const std::filesystem::path& path) const {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    graph_->reject_apc_read_mutation();
#endif
    const auto target = std::filesystem::weakly_canonical(detail::parent_of(path)) / path.filename();
    const detail::SnapshotWriterLock lock(target);
    std::optional<detail::Journal> journal;
    if (std::filesystem::is_regular_file(std::filesystem::symlink_status(target))) {
        journal = detail::journal_for(target);
    }
    detail::Snapshot::publish(*graph_, target, lock.parent_fd());
    if (journal) detail::remove_segments(*journal);
}

std::uint64_t Store::build_snapshot(std::istream& triples, const std::filesystem::path& path,
                                    std::size_t memory_budget) {
    if (memory_budget == 0) {
        const auto store = Store::build(triples);
        store.save(path);
        return store.size();
    }
    if (memory_budget < detail::minimum_build_budget) {
        throw std::invalid_argument("disk build budget must be at least 131072 bytes");
    }
    const auto target = std::filesystem::weakly_canonical(detail::parent_of(path)) / path.filename();
    detail::TemporaryPath temporary(detail::parent_of(target));
    detail::Descriptor fd(temporary.create(), "create temporary snapshot");
    auto file = detail::stream(fd, "wb");
    detail::Writer out(file.get());
    const auto count = detail::Snapshot::write_bulk(triples, out, detail::new_identity(), memory_budget);
    detail::sync_and_close(file);
    // Readers keep using the previous snapshot while sorting and encoding.
    const detail::SnapshotWriterLock lock(target);
    std::optional<detail::Journal> journal;
    if (std::filesystem::is_regular_file(std::filesystem::symlink_status(target))) {
        journal = detail::journal_for(target, memory_budget - detail::minimum_disk_budget);
    }
    temporary.replace(target);
    if (::fsync(lock.parent_fd()) != 0) detail::io_error("sync snapshot directory after rename");
    if (journal) detail::remove_segments(*journal);
    return count;
}

std::uint64_t Store::edit_snapshot(const std::filesystem::path& path, std::istream& triples, Edit edit,
                                  std::size_t memory_budget) {
    if (edit == Edit::Delete) return detail::Snapshot::edit(path, &triples, nullptr, memory_budget).deleted;
    return detail::Snapshot::edit(path, nullptr, &triples, memory_budget).inserted;
}

Store::UpdateResult Store::update_snapshot(const std::filesystem::path& path,
                                          std::istream& deletions, std::istream& insertions,
                                          std::size_t memory_budget) {
    return detail::Snapshot::edit(path, &deletions, &insertions, memory_budget);
}

}  // namespace triplebit
