#pragma once

// Private diagnostic only. Uniform compile flag, no public or persisted layout.
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
#include <triplebit.hpp>
#include <array>
#include <chrono>
#include <cstdint>
#include <stdexcept>

namespace triplebit::detail::select_trace {
enum class Stage : std::size_t {
    Other, Planning, ConstantLookup, PairCost, Estimate, StatsLookup, Replan,
    CursorScan, Join, Reduction, Materialize, Algebra, DistinctSort,
    Project, Callback, Count
};
struct Record {
    std::array<std::uint64_t, static_cast<std::size_t>(Stage::Count)> ns{};
    std::array<std::uint64_t, static_cast<std::size_t>(Stage::Count)> entries{};
    std::uint64_t elapsed = 0, switches = 0, callbacks = 0;
};
using Clock = std::chrono::steady_clock;
class Session;
inline thread_local Session* active = nullptr;
class Session {
public:
    explicit Session(Record& out) : out_(out) {
        if (active) throw std::logic_error("nested select trace session");
        out_ = {};
        start_ = since_ = Clock::now();
        active = this;
    }
    Session(const Session&) = delete;
    Session& operator=(const Session&) = delete;
    ~Session() { finish(); }
    void finish() noexcept {
        if (active != this) return;
        switch_to(Stage::Other);
        out_.elapsed = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(since_ - start_).count());
        active = nullptr;
    }
    Stage phase() const noexcept { return phase_; }
    void enter(Stage next) noexcept {
        ++out_.entries[static_cast<std::size_t>(next)];
        if (next == Stage::Callback) ++out_.callbacks;
        if (next != phase_) switch_to(next);
    }
    void restore(Stage prior) noexcept {
        if (prior != phase_) switch_to(prior);
    }
private:
    void switch_to(Stage next) noexcept {
        const auto now = Clock::now();
        const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(now - since_).count();
        out_.ns[static_cast<std::size_t>(phase_)] += static_cast<std::uint64_t>(elapsed);
        out_.elapsed += static_cast<std::uint64_t>(elapsed);
        ++out_.switches;
        phase_ = next;
        since_ = now;
    }
    Record& out_;
    Stage phase_ = Stage::Other;
    Clock::time_point start_{}, since_{};
};
class Scope {
public:
    explicit Scope(Stage next) noexcept : session_(active) {
        if (session_) {
            prior_ = session_->phase();
            session_->enter(next);
        }
    }
    Scope(const Scope&) = delete;
    Scope& operator=(const Scope&) = delete;
    ~Scope() { finish(); }
    void finish() noexcept {
        if (!session_) return;
        session_->restore(prior_);
        session_ = nullptr;
    }
private:
    Session* session_;
    Stage prior_ = Stage::Other;
};
inline Stage from_profile(QueryProfile::Phase p) noexcept {
    using P = QueryProfile::Phase;
    switch (p) {
        case P::Other: return Stage::Other;
        case P::Planning: return Stage::Planning;
        case P::Scan: return Stage::CursorScan;
        case P::Join: return Stage::Join;
        case P::Reduction: return Stage::Reduction;
        case P::Distinct: case P::Sort: return Stage::DistinctSort;
        case P::Project: return Stage::Project;
        case P::Output: return Stage::Callback;
        default: return Stage::Algebra;
    }
}
} // namespace triplebit::detail::select_trace
#endif
