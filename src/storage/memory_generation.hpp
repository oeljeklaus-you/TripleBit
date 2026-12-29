#pragma once

#include "memory_session.hpp"

#include <atomic>
#include <limits>
#include <mutex>
#include <random>
#include <sstream>
#include <type_traits>
#include <utility>

namespace triplebit::experimental {

// Internal preview, not an installed API or a durable database. Only the
// owner publishes; readers retain exactly one immutable volatile generation.
class MemoryGenerationOwner {
    struct Admission {
        explicit Admission(std::size_t limit) : maximum(limit) {}
        const std::size_t maximum;
        std::atomic<std::size_t> active{0};
    };
public:
    // Explicitly opt-in. Inline keeps the original weak-history policy and
    // synchronous old-reference release under the writer lock.
    enum class Reclamation { Inline, AfterUnlockTracked };
    struct Limits {
        std::size_t readers = 8;
        std::size_t generations = 3;
        std::uint64_t graph_triples = 100000;
        std::size_t committed_input_bytes = 16 * 1024 * 1024;
        Reclamation reclamation = Reclamation::Inline;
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
private:
    static_assert(std::is_nothrow_move_constructible_v<Store> &&
                  std::is_nothrow_destructible_v<Store>);
    struct ReclaimState {
        std::atomic<bool> complete{false};
    };
    struct ReclaimCompletion {
        explicit ReclaimCompletion(std::shared_ptr<ReclaimState> state) noexcept
            : state(std::move(state)) {}
        ReclaimCompletion(const ReclaimCompletion&) = delete;
        ReclaimCompletion& operator=(const ReclaimCompletion&) = delete;
        ~ReclaimCompletion() {
            if (state) state->complete.store(true, std::memory_order_release);
        }
        std::shared_ptr<ReclaimState> state;
    };
    struct Generation {
        Generation(Store value, Version generation, std::shared_ptr<ReclaimState> state) noexcept
            : completion(std::move(state)), store(std::move(value)), version(generation) {}
        // Construct in place (no temporary copied/moved completion marker).
        Generation(const Generation&) = delete;
        Generation& operator=(const Generation&) = delete;

        // Destruction is reverse declaration order. The completion marker is
        // signalled only AFTER the generation's Store reference is released.
        // weak_ptr::expired alone can be true while the last destructor runs.
        ReclaimCompletion completion;
        Store store;
        Version version;
    };
    struct HistorySlot {
        std::weak_ptr<const Generation> generation;
        std::shared_ptr<const ReclaimState> completion;
        bool retained() const noexcept {
            if (completion) return !completion->complete.load(std::memory_order_acquire);
            return !generation.expired();
        }
        void clear() noexcept {
            generation.reset();
            completion.reset();
        }
        void record(const std::shared_ptr<const Generation>& old) noexcept {
            generation = old;
            completion = old->completion.state;
        }
    };
    static std::shared_ptr<const Generation> make_generation(Store store, Version version,
                                                            Reclamation policy) {
        // No separate completion allocation for the existing default mode.
        auto marker = policy == Reclamation::AfterUnlockTracked
            ? std::make_shared<ReclaimState>() : std::shared_ptr<ReclaimState>{};
        return std::make_shared<const Generation>(std::move(store), version, std::move(marker));
    }
    static constexpr std::size_t mib = 1024 * 1024;
    static void check(std::stop_token stop) {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    }
    static Limits validate(Limits limits) {
        if (limits.readers < 1 || limits.readers > 8 ||
            limits.generations < 2 || limits.generations > 8 ||
            !limits.graph_triples || limits.graph_triples > 1000000 ||
            !limits.committed_input_bytes || limits.committed_input_bytes > 64 * mib ||
            (limits.reclamation != Reclamation::Inline &&
             limits.reclamation != Reclamation::AfterUnlockTracked))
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

    explicit MemoryGenerationOwner(Limits limits)
        : limits_(validate(limits)), admission_(std::make_shared<Admission>(limits_.readers)),
          current_(make_generation(Store{}, initial_version(), limits_.reclamation)) {}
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
private:
    friend struct MemoryGenerationTestAccess;
    template<class BeforePublish>
    Commit update_impl(std::string_view request, Version expected, std::stop_token stop,
                       BeforePublish before_publish) {
        check(stop);
        // Declared before the lock so reverse local destruction drops only
        // a successfully retired old reference AFTER releasing writer_.
        // No background reclamation, queue, eviction, or raw pointer.
        std::shared_ptr<const Generation> retire_after_unlock;
        std::unique_lock lock(writer_, std::try_to_lock);
        if (!lock.owns_lock()) throw Busy("memory writer admission full");
        check(stop);
        auto old = current_.load(std::memory_order_acquire);
        if (old->version != expected) throw Stale("stale memory generation");
        if (request.empty() || request.size() > mib)
            throw std::length_error("memory generation update size");
        if (request.size() > limits_.committed_input_bytes - committed_input_bytes_)
            throw Busy("memory committed input budget reached");
        // Count retained generations conservatively, including the current
        // graph and the next private stage, even if a reader releases mid-write.
        // Opt-in tracked reclamation also reserves a slot through synchronous
        // destruction, including when the old strong count is already zero.
        std::size_t retained = 0, slot = history_.size();
        for (std::size_t i = 0; i < history_.size(); ++i) {
            if (history_[i].retained()) ++retained;
            else {
                history_[i].clear();
                if (slot == history_.size()) slot = i;
            }
        }
        if (retained + 2 > limits_.generations || slot == history_.size())
            throw Busy("memory retained generation limit reached");

        std::istringstream in{std::string(request)};
        auto staged = MemorySession::stage(old->store, in, stop);
        if (staged.store.size() > limits_.graph_triples)
            throw Busy("memory graph triple limit reached");
        if (!staged.changes.inserted && !staged.changes.deleted) {
            check(stop);
            return {old->version, old->version, staged.changes};
        }
        if (old->version.revision == std::numeric_limits<std::uint64_t>::max())
            throw std::length_error("memory generation version exhausted");
        auto version = old->version;
        ++version.revision;
        auto next = make_generation(std::move(staged.store), version, limits_.reclamation);
        const Commit result{old->version, version, staged.changes};
        before_publish(); // No-op in normal calls. Private deterministic test seam.
        check(stop);
        // Cancellation is admitted at the final check, not after commit.
        // Everything below is nonthrowing, under the single writer lock.
        history_[slot].record(old);
        committed_input_bytes_ += request.size();
        current_.store(std::move(next), std::memory_order_release);
        if (limits_.reclamation == Reclamation::AfterUnlockTracked)
            retire_after_unlock = std::move(old); // noexcept, empty destination
        return result;
    }
    // These are logical admission limits, not a heap/RSS accounting promise.
    // A resource-bounded host process remains necessary for a hard byte cap.
    const Limits limits_;
    const std::shared_ptr<Admission> admission_;
    std::atomic<std::shared_ptr<const Generation>> current_;
    std::mutex writer_;
    std::array<HistorySlot, 8> history_{};
    std::size_t committed_input_bytes_ = 0;
};

}  // namespace triplebit::experimental
