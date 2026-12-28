#pragma once

#include "memory_session.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <limits>
#include <mutex>
#include <optional>
#include <random>
#include <sstream>

namespace triplebit::experimental {

// Internal preview, not an installed API or a durable database. Only the
// owner publishes; readers retain exactly one immutable volatile generation.
class MemoryGenerationOwner {
    struct RetentionWaitControl {
        std::mutex mutex;
        std::condition_variable_any wake;
        bool hint = false; // Protected by mutex; at most one admitted waiter.
        std::atomic<bool> failed{false};

        void released() noexcept {
            try {
                std::lock_guard lock(mutex);
                hint = true;
            } catch (...) {
                // ReadPin destruction is noexcept. A synchronization failure
                // must refuse a future waiting write, not grant admission.
                failed.store(true, std::memory_order_release);
            }
            wake.notify_all();
        }
    };
    struct Admission {
        explicit Admission(std::size_t limit, bool wait)
            : maximum(limit), retention(wait ? std::make_unique<RetentionWaitControl>() : nullptr) {}
        const std::size_t maximum;
        std::atomic<std::size_t> active{0};
        const std::unique_ptr<RetentionWaitControl> retention;
    };
public:
    struct Limits {
        std::size_t readers = 8;
        std::size_t generations = 3;
        std::uint64_t graph_triples = 100000;
        std::size_t committed_input_bytes = 16 * 1024 * 1024;
    };
    struct Version {
        std::array<std::uint32_t, 4> epoch{};
        std::uint64_t revision = 0;
        bool operator==(const Version&) const = default;
    };
    struct Commit {
        Version previous, current;
        Store::UpdateResult changes;
    };
    struct Busy : std::runtime_error { using std::runtime_error::runtime_error; };
    struct Stale : std::runtime_error { using std::runtime_error::runtime_error; };
    struct DeadlineExceeded : std::runtime_error { using std::runtime_error::runtime_error; };
    struct RetentionTimeout : DeadlineExceeded { using DeadlineExceeded::DeadlineExceeded; };
    enum class RetentionPolicy { Refuse, WaitBounded };
    using Deadline = std::chrono::steady_clock::time_point;
private:
    struct Generation {
        Store store;
        Version version;
    };
    using Clock = std::chrono::steady_clock;
    static constexpr std::size_t mib = 1024 * 1024;
    static void check(std::stop_token stop) {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    }
    static void check_deadline(std::optional<Deadline> until) {
        if (until && Clock::now() >= *until)
            throw DeadlineExceeded("memory update deadline expired");
    }
    static Limits validate(Limits limits) {
        if (limits.readers < 1 || limits.readers > 8 ||
            limits.generations < 2 || limits.generations > 8 ||
            !limits.graph_triples || limits.graph_triples > 1000000 ||
            !limits.committed_input_bytes || limits.committed_input_bytes > 64 * mib)
            throw std::invalid_argument("invalid memory generation limits");
        return limits;
    }
    static Version initial_version() {
        Version result;
        std::random_device random;
        for (auto& word : result.epoch) word = static_cast<std::uint32_t>(random());
        return result;
    }
    static Query parse_read(std::string_view request, Query::Form form) {
        if (request.empty() || request.size() > mib)
            throw std::length_error("memory generation query size");
        std::istringstream in{std::string(request)};
        auto query = parse_query(in);
        // First internal concurrency gate is deliberately just plain default
        // BGP SELECT/ASK. Do not silently replace named-graph or algebra semantics.
        if (query.form != form || query.has_dataset_clause() || query.group ||
            query.distinct || query.limit || query.offset || !query.order.empty() ||
            !query.aggregates.empty() || !query.group_by.empty() ||
            !query.group_expressions.empty() || !query.having.empty() ||
            query.trailing_values || !query.select_expressions.empty())
            throw std::invalid_argument("memory generation supports plain default SELECT and ASK");
        return query;
    }
public:
    class ReadPin {
        friend class MemoryGenerationOwner;
        struct QueryUse {
            explicit QueryUse(std::atomic_flag& flag) : flag_(flag) {
                if (flag_.test_and_set(std::memory_order_acquire))
                    throw Busy("memory read pin already executing");
            }
            ~QueryUse() { flag_.clear(std::memory_order_release); }
            std::atomic_flag& flag_;
        };
        ReadPin(std::shared_ptr<Admission> admission, std::shared_ptr<const Generation> generation) noexcept
            : admission_(std::move(admission)), generation_(std::move(generation)) {}
        const Generation& get() const {
            if (!generation_) throw std::logic_error("closed memory read pin");
            return *generation_;
        }
    public:
        ReadPin(const ReadPin&) = delete;
        ReadPin& operator=(const ReadPin&) = delete;
        // A pin may be moved or destroyed only when no call uses it.
        ReadPin(ReadPin&& other) noexcept
            : admission_(std::move(other.admission_)), generation_(std::move(other.generation_)) {}
        ReadPin& operator=(ReadPin&&) = delete;
        ~ReadPin() {
            if (admission_) {
                generation_.reset();
                admission_->active.fetch_sub(1, std::memory_order_acq_rel);
                if (admission_->retention) admission_->retention->released();
            }
        }
        Version version() const { return get().version; }
        std::uint64_t size() const { return get().store.size(); }
        // Borrowed row values are valid only during the callback. No Store
        // handle escapes the pin, and each call uses one query worker.
        void select(std::string_view request, const std::function<void(const Store::Row&)>& emit,
                    std::stop_token stop = {}) const {
            QueryUse use(in_use_);
            check(stop);
            auto query = parse_read(request, Query::Form::Select);
            auto remaining = 16 * mib;
            std::size_t rows = 0;
            get().store.select_parallel(query, [&](const Store::Row& row) {
                if (++rows > 100000) throw std::length_error("memory generation result row limit");
                for (const auto term : row) {
                    if (!remaining || term.size() > remaining - 1)
                        throw std::length_error("memory generation result byte limit");
                    remaining -= term.size() + 1;
                }
                check(stop);
                emit(row);
            }, 1, stop);
        }
        bool ask(std::string_view request, std::stop_token stop = {}) const {
            QueryUse use(in_use_);
            check(stop);
            return get().store.ask_parallel(parse_read(request, Query::Form::Ask), 1, stop);
        }
    private:
        std::shared_ptr<Admission> admission_;
        std::shared_ptr<const Generation> generation_;
        mutable std::atomic_flag in_use_ = ATOMIC_FLAG_INIT;
    };

    explicit MemoryGenerationOwner(Limits limits, RetentionPolicy policy = RetentionPolicy::Refuse)
        : limits_(validate(limits)),
          admission_(std::make_shared<Admission>(limits_.readers, policy == RetentionPolicy::WaitBounded)),
          current_(std::make_shared<const Generation>(Generation{Store{}, initial_version()})) {}
    MemoryGenerationOwner(const MemoryGenerationOwner&) = delete;
    MemoryGenerationOwner& operator=(const MemoryGenerationOwner&) = delete;
    // The owner must outlive calls into it. A completed pin can outlive it.
    ReadPin pin(std::stop_token stop = {}) const {
        check(stop);
        auto n = admission_->active.load(std::memory_order_relaxed);
        do {
            check(stop);
            if (n >= limits_.readers) throw Busy("memory reader admission full");
        } while (!admission_->active.compare_exchange_weak(n, n + 1, std::memory_order_acq_rel,
                                                           std::memory_order_relaxed));
        ReadPin result(admission_, current_.load(std::memory_order_acquire));
        check(stop);
        return result;
    }
    Version version() const {
        return current_.load(std::memory_order_acquire)->version;
    }
    Commit update(std::string_view request, Version expected, std::stop_token stop = {}) {
        return update_impl(request, expected, stop, [] {});
    }
    // Wait only for retained generations after acquiring the single writer
    // slot. No waiting on competing writers, retries, or implicit rebase.
    Commit update_wait(std::string_view request, Version expected, Deadline until,
                       std::stop_token stop = {}) {
        check(stop);
        if (!admission_->retention)
            throw std::invalid_argument("memory retention wait is not enabled");
        if (until > Clock::now() + std::chrono::seconds(30))
            throw std::invalid_argument("memory update deadline exceeds wait budget");
        check_deadline(until);
        return update_impl(request, expected, stop, [] {}, until);
    }
private:
    friend struct MemoryGenerationTestAccess;

    // Only under writer_. Retain the original conservative count, including
    // the current graph and the next private stage.
    std::optional<std::size_t> stage_slot() {
        std::size_t retained = 0, slot = history_.size();
        for (std::size_t i = 0; i < history_.size(); ++i) {
            if (!history_[i].expired()) ++retained;
            else {
                history_[i].reset();
                if (slot == history_.size()) slot = i;
            }
        }
        if (retained + 2 > limits_.generations || slot == history_.size()) return {};
        return slot;
    }

    template<class BeforeWait>
    std::size_t wait_slot(Version expected, Deadline until, std::stop_token stop,
                          BeforeWait before_wait) {
        auto& control = *admission_->retention;
        std::unique_lock lock(control.mutex);
        for (;;) {
            check(stop);
            if (control.failed.load(std::memory_order_acquire))
                throw std::runtime_error("memory retention wait synchronization failed");
            if (current_.load(std::memory_order_acquire)->version != expected)
                throw Stale("stale memory generation");
            if (Clock::now() >= until)
                throw RetentionTimeout("memory retained generation wait expired");
            if (const auto slot = stage_slot()) return *slot;
            control.hint = false;
            before_wait(); // Private test signal only; must not block.
            // A transient version() load can release an old reference with
            // no ReadPin notification. Recheck only during this admitted wait.
            const auto poll = std::min(until, Clock::now() + std::chrono::milliseconds(2));
            control.wake.wait_until(lock, stop, poll, [&] {
                return control.hint || control.failed.load(std::memory_order_acquire);
            });
        }
    }

    template<class BeforePublish, class BeforeWait = void(*)()>
    Commit update_impl(std::string_view request, Version expected, std::stop_token stop,
                       BeforePublish before_publish, std::optional<Deadline> until = {},
                       BeforeWait before_wait = [] {}) {
        check(stop);
        check_deadline(until);
        std::unique_lock lock(writer_, std::try_to_lock);
        if (!lock.owns_lock()) throw Busy("memory writer admission full");
        check(stop);
        const auto old = current_.load(std::memory_order_acquire);
        if (old->version != expected) throw Stale("stale memory generation");
        if (request.empty() || request.size() > mib)
            throw std::length_error("memory generation update size");
        if (request.size() > limits_.committed_input_bytes - committed_input_bytes_)
            throw Busy("memory committed input budget reached");
        auto available = stage_slot();
        if (!available) {
            if (!until || !admission_->retention)
                throw Busy("memory retained generation limit reached");
            available = wait_slot(expected, *until, stop, before_wait);
        }
        const auto slot = *available;
        if (until) {
            check(stop);
            check_deadline(until);
            if (current_.load(std::memory_order_acquire)->version != expected)
                throw Stale("stale memory generation");
        }

        std::istringstream in{std::string(request)};
        auto staged = MemorySession::stage(old->store, in, stop);
        if (until) {
            check(stop);
            check_deadline(until);
        }
        if (staged.store.size() > limits_.graph_triples)
            throw Busy("memory graph triple limit reached");
        if (!staged.changes.inserted && !staged.changes.deleted) {
            check(stop);
            check_deadline(until);
            return {old->version, old->version, staged.changes};
        }
        if (old->version.revision == std::numeric_limits<std::uint64_t>::max())
            throw std::length_error("memory generation version exhausted");
        auto version = old->version;
        ++version.revision;
        auto next = std::make_shared<const Generation>(Generation{std::move(staged.store), version});
        const Commit result{old->version, version, staged.changes};
        before_publish(); // No-op in normal calls. Private deterministic test seam.
        check(stop);
        check_deadline(until);
        // Cancellation is admitted at the final check, not after commit.
        // Everything below is nonthrowing, under the single writer lock.
        history_[slot] = old;
        committed_input_bytes_ += request.size();
        current_.store(std::move(next), std::memory_order_release);
        return result;
    }
    // These are logical admission limits, not a heap/RSS accounting promise.
    // A resource-bounded host process remains necessary for a hard byte cap.
    const Limits limits_;
    const std::shared_ptr<Admission> admission_;
    std::atomic<std::shared_ptr<const Generation>> current_;
    std::mutex writer_;
    std::array<std::weak_ptr<const Generation>, 8> history_{};
    std::size_t committed_input_bytes_ = 0;
};

}  // namespace triplebit::experimental
