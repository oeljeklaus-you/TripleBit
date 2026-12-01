#pragma once

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <filesystem>
#include <functional>
#include <memory>
#include <memory_resource>
#include <optional>
#include <span>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <system_error>
#include <unistd.h>
#include <utility>
#include <vector>

namespace triplebit::detail {

class BudgetExceeded final : public std::runtime_error {
public:
    BudgetExceeded() : std::runtime_error("query algebra memory budget exceeded") {}
};

class Budget final : public std::pmr::memory_resource {
public:
    Budget(std::size_t capacity, std::size_t* peak,
           std::pmr::memory_resource* upstream = std::pmr::new_delete_resource())
        : capacity_(capacity), remaining_(capacity), peak_(peak), upstream_(upstream) {}
private:
    void* do_allocate(std::size_t bytes, std::size_t alignment) override {
        if (bytes > remaining_) throw BudgetExceeded();
        auto* result = upstream_->allocate(bytes, alignment);
        remaining_ -= bytes;
        if (peak_) *peak_ = std::max(*peak_, capacity_ - remaining_);
        return result;
    }
    void do_deallocate(void* p, std::size_t bytes, std::size_t alignment) override {
        upstream_->deallocate(p, bytes, alignment);
        remaining_ += bytes;
    }
    bool do_is_equal(const std::pmr::memory_resource& other) const noexcept override { return this == &other; }
    std::size_t capacity_;
    std::size_t remaining_;
    std::size_t* peak_;
    std::pmr::memory_resource* upstream_;
};

struct SortRow {
    std::pmr::string data;
    std::uint64_t ordinal = 0;
};

using RowCompare = std::function<bool(const SortRow&, const SortRow&)>;
struct SortCounters {
    std::size_t& peak_rows;
    std::uint64_t& spill_runs;
    std::uint64_t& spill_bytes;
    std::uint64_t& merge_passes;
};

// Each run is a byte count followed by its records. A pass merges adjacent
// runs into a new anonymous file, so neither run metadata nor file count grows
// with the result set. The format is private to a single query.
class SortRuns {
public:
    SortRuns(std::pmr::memory_resource* memory, std::optional<SortCounters> stats) : memory_(memory), stats_(stats) {}

    void append(std::span<const SortRow> rows) {
        if (!file_) file_ = open();
        std::uint64_t bytes = 0;
        for (const auto& row : rows) bytes += 2 * sizeof(std::uint64_t) + row.data.size();
        write(file_.get(), &bytes, sizeof(bytes));
        for (const auto& row : rows) write_row(file_.get(), row);
        ++runs_;
        if (stats_) ++stats_->spill_runs;
    }

    bool spilled() const { return runs_ != 0; }

    template<class Output, class Check>
    void finish(const RowCompare& precedes, const RowCompare& same_key, Output output, Check check) {
        auto fd = read_descriptor();
        while (runs_ > 2) {
            auto destination = open();
            std::uint64_t position = 0;
            for (std::uint64_t run = 0; run < runs_; run += 2) {
                const auto left_range = header(fd, position);
                const auto right_range = run + 1 < runs_ ? header(fd, position) : Range{position, position};
                const auto bytes = left_range.end - left_range.position + right_range.end - right_range.position;
                const auto header_position = same_key ? tell(destination.get()) : 0;
                write(destination.get(), &bytes, sizeof(bytes));
                merge(fd, left_range, right_range, precedes, same_key, [&](const SortRow& row) {
                    write_row(destination.get(), row);
                    return false;
                }, check);
                if (same_key) {
                    const auto end = tell(destination.get());
                    const std::uint64_t actual = end - header_position - sizeof(bytes);
                    seek(destination.get(), header_position);
                    write(destination.get(), &actual, sizeof(actual));
                    seek(destination.get(), end);
                }
            }
            file_ = std::move(destination);
            fd = read_descriptor();
            runs_ = runs_ / 2 + runs_ % 2;
            if (stats_) ++stats_->merge_passes;
        }
        std::uint64_t position = 0;
        const auto left = header(fd, position);
        const auto right = runs_ == 2 ? header(fd, position) : Range{position, position};
        if (stats_ && runs_ == 2) ++stats_->merge_passes;
        // Stream the final merge to the caller so LIMIT can stop reading early.
        merge(fd, left, right, precedes, same_key, output, check);
        file_.reset();
        runs_ = 0;
    }

private:
    using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;
    struct Range { std::uint64_t position, end; };

    [[noreturn]] static void io_error(const char* operation) {
        throw std::system_error(errno, std::generic_category(), operation);
    }

    static off_t tell(std::FILE* file) {
        const auto position = ::ftello(file);
        if (position < 0) io_error("measure query sort temporary file");
        return position;
    }

    static void seek(std::FILE* file, off_t position) {
        if (::fseeko(file, position, SEEK_SET) != 0) io_error("seek query sort temporary file");
    }

    static File open() {
        auto path = (std::filesystem::temp_directory_path() / "triplebit-sort-XXXXXX").string();
        const int fd = ::mkstemp(path.data());
        if (fd < 0) io_error("create query sort temporary file");
        if (::unlink(path.c_str()) == 0 && ::fcntl(fd, F_SETFD, FD_CLOEXEC) == 0) {
            if (auto* stream = ::fdopen(fd, "w+b")) return File(stream, &std::fclose);
        }
        const auto error = errno;
        ::close(fd);
        throw std::system_error(error, std::generic_category(), "open query sort temporary file");
    }

    int read_descriptor() const {
        if (std::fflush(file_.get()) != 0) io_error("flush query sort temporary file");
        return ::fileno(file_.get());
    }

    static void read(int fd, std::uint64_t& position, void* data, std::size_t size) {
        auto* bytes = static_cast<char*>(data);
        while (size != 0) {
            const auto count = ::pread(fd, bytes, size, static_cast<off_t>(position));
            if (count < 0 && errno == EINTR) continue;
            if (count < 0) io_error("read query sort temporary file");
            if (count == 0) throw std::runtime_error("truncated query sort temporary file");
            position += count;
            bytes += count;
            size -= count;
        }
    }

    static Range header(int fd, std::uint64_t& position) {
        std::uint64_t bytes;
        read(fd, position, &bytes, sizeof(bytes));
        const Range range{position, position + bytes};
        position = range.end;
        return range;
    }

    class Reader {
    public:
        Reader(int fd, Range range) : fd_(fd), range_(range) {}

        bool next(SortRow& row) {
            if (remaining() == 0) return false;
            std::array<std::uint64_t, 2> metadata;
            if (remaining() < sizeof(metadata)) throw std::runtime_error("truncated query sort record");
            bytes(metadata.data(), sizeof(metadata));
            if (metadata[0] > remaining()) throw std::runtime_error("invalid query sort record size");
            row.ordinal = metadata[1];
            // Release the old allocation before growing a head in the merge.
            if (metadata[0] > row.data.capacity()) std::pmr::string(row.data.get_allocator()).swap(row.data);
            row.data.resize(metadata[0]);
            bytes(row.data.data(), row.data.size());
            return true;
        }

    private:
        std::uint64_t remaining() const { return range_.end - range_.position + end_ - start_; }

        void bytes(void* data, std::size_t size) {
            auto* output = static_cast<char*>(data);
            while (size != 0) {
                if (start_ == end_) {
                    if (size >= buffer_.size()) {
                        read(fd_, range_.position, output, size);
                        return;
                    }
                    start_ = 0;
                    end_ = std::min<std::uint64_t>(buffer_.size(), range_.end - range_.position);
                    read(fd_, range_.position, buffer_.data(), end_);
                }
                const auto count = std::min(size, end_ - start_);
                std::memcpy(output, buffer_.data() + start_, count);
                start_ += count;
                output += count;
                size -= count;
            }
        }

        int fd_;
        Range range_;
        std::array<char, 2048> buffer_;
        std::size_t start_ = 0, end_ = 0;
    };

    template<class Output, class Check>
    void merge(int fd, Range first, Range second, const RowCompare& precedes, const RowCompare& same_key,
               const Output& output, const Check& check) {
        Reader left(fd, first), right(fd, second);
        SortRow a{std::pmr::string(memory_)}, b{std::pmr::string(memory_)};
        bool have_a = left.next(a), have_b = right.next(b);
        while (have_a || have_b) {
            check();
            const bool take_left = !have_b || (have_a && precedes(a, b));
            // Each run is already unique. When both heads have the same
            // projection, emit the earlier one and advance both inputs.
            const bool duplicate = same_key && have_a && have_b && same_key(a, b);
            if (output(take_left ? a : b)) return;
            if (take_left || duplicate) have_a = left.next(a);
            if (!take_left || duplicate) have_b = right.next(b);
        }
    }

    void write(std::FILE* file, const void* data, std::size_t size) {
        if (size && std::fwrite(data, 1, size, file) != size) io_error("write query sort temporary file");
        if (stats_) stats_->spill_bytes += size;
    }

    void write_row(std::FILE* file, const SortRow& row) {
        const std::array<std::uint64_t, 2> metadata{row.data.size(), row.ordinal};
        write(file, metadata.data(), sizeof(metadata));
        write(file, row.data.data(), row.data.size());
    }

    std::pmr::memory_resource* memory_;
    std::optional<SortCounters> stats_;
    File file_{nullptr, &std::fclose};
    std::uint64_t runs_ = 0;
};

class SortBuffer {
public:
    SortBuffer(Budget& memory, std::size_t limit, bool spillable, std::optional<std::uint64_t> keep,
               RowCompare precedes, RowCompare same_key, std::optional<SortCounters> stats, std::stop_token stop)
        : memory_(memory), buffer_(spillable ? limit / 3 : limit, nullptr, &memory),
          rows_(&buffer_), runs_(&memory, stats), spillable_(spillable), keep_(keep),
          precedes_(std::move(precedes)), same_key_(std::move(same_key)), stats_(stats), stop_(stop) {}

    std::pmr::memory_resource* row_memory() { return spillable_ ? &memory_ : &buffer_; }

    bool accepts(const SortRow& row) const {
        return !keep_ || rows_.size() < *keep_ || precedes_(row, rows_.front());
    }

    void add(SortRow& row) {
        if (!accepts(row)) return;
        bool full = keep_ && rows_.size() == *keep_;
        SortRow buffered{std::pmr::string(&buffer_), row.ordinal};
        // Allocate before changing the heap so a failed insertion leaves the run intact.
        for (;;) {
            try {
                if (spillable_) buffered.data = row.data;
                else buffered.data = std::move(row.data);
                if (!full) rows_.push_back(std::move(buffered));
                break;
            } catch (const BudgetExceeded&) {
                if (!spillable_) throw;
                std::pmr::string(&buffer_).swap(buffered.data);
                if (rows_.empty()) {
                    runs_.append(std::span(&row, 1));
                    return;
                }
                flush();
                full = false;
            }
        }
        if (full) {
            std::pop_heap(rows_.begin(), rows_.end(), precedes_);
            rows_.back() = std::move(buffered);
        }
        if (keep_) std::push_heap(rows_.begin(), rows_.end(), precedes_);
        if (stats_) stats_->peak_rows = std::max(stats_->peak_rows, rows_.size());
    }

    template<class Output>
    void finish(const Output& output) {
        const auto check = [&] {
            if (stop_.stop_requested()) throw std::runtime_error("query cancelled");
        };
        if (runs_.spilled()) {
            if (!rows_.empty()) flush();
            runs_.finish(precedes_, same_key_, output, check);
        } else {
            sort();
            for (auto& row : rows_) {
                check();
                if (output(row)) break;
            }
            std::pmr::vector<SortRow>(&buffer_).swap(rows_);
        }
    }

private:
    void sort() {
        if (keep_) std::sort_heap(rows_.begin(), rows_.end(), precedes_);
        else std::sort(rows_.begin(), rows_.end(), precedes_);
        if (same_key_) rows_.erase(std::unique(rows_.begin(), rows_.end(), same_key_), rows_.end());
    }

    void flush() {
        sort();
        runs_.append(rows_);
        std::pmr::vector<SortRow>(&buffer_).swap(rows_);
    }

    Budget& memory_;
    Budget buffer_;
    std::pmr::vector<SortRow> rows_;
    SortRuns runs_;
    bool spillable_;
    std::optional<std::uint64_t> keep_;
    RowCompare precedes_, same_key_;
    std::optional<SortCounters> stats_;
    std::stop_token stop_;
};

}  // namespace triplebit::detail
