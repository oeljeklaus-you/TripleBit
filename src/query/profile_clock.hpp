#pragma once

#include <triplebit.hpp>

#include <chrono>
#include "select_trace.hpp"

namespace triplebit::detail {

using Phase = QueryProfile::Phase;

// A serial coordinator owns this clock. Switching phases attributes an
// interval once, even when callbacks execute other operators recursively.
class ProfileClock {
    using Clock = std::chrono::steady_clock;

public:
    explicit ProfileClock(QueryProfile* profile)
        : timing_(profile ? &profile->timing : nullptr) {
        if (timing_) since_ = Clock::now();
    }

    ~ProfileClock() {
        if (timing_) switch_to(Phase::Other);
    }

    ProfileClock(const ProfileClock&) = delete;
    ProfileClock& operator=(const ProfileClock&) = delete;

    class Scope {
    public:
        Scope(ProfileClock& clock, Phase phase)
            : clock_(clock.timing_ && phase != clock.phase_ ? &clock : nullptr), previous_(clock.phase_)
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
            , traced_(select_trace::from_profile(phase))
#endif
        {
            if (clock_) clock_->switch_to(phase);
        }
        ~Scope() { finish(); }
        Scope(const Scope&) = delete;
        Scope& operator=(const Scope&) = delete;

        void finish() {
 #if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
            traced_.finish();
#endif
            if (!clock_) return;
            clock_->switch_to(previous_);
            clock_ = nullptr;
        }

    private:
        ProfileClock* clock_;
        Phase previous_;
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
        select_trace::Scope traced_;
#endif
    };

    Scope measure(Phase phase) { return Scope(*this, phase); }

private:
    void switch_to(Phase next) {
        const auto now = Clock::now();
        const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(now - since_).count();
        timing_->phase_ns[static_cast<std::size_t>(phase_)] += elapsed;
        timing_->elapsed_ns += elapsed;
        phase_ = next;
        since_ = now;
    }

    QueryProfile::Timing* timing_;
    Phase phase_ = Phase::Other;
    Clock::time_point since_{};
};

}  // namespace triplebit::detail
