#pragma once

#include <chrono>
#include <cstdint>
#include <condition_variable>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <thread>

namespace triplebit::detail {

// A protocol worker is sequential. Keep one timer thread for the worker,
// rather than creating/joining a thread for every query. A new stop source
// is allocated for each operation; completion disarms the exact timer and
// waits for an already-running cancellation callback before the next arm.
class WorkerDeadline {
public:
    WorkerDeadline() : timer_([this](std::stop_token stop) { watch(stop); }) {}
    WorkerDeadline(const WorkerDeadline&) = delete;
    WorkerDeadline& operator=(const WorkerDeadline&) = delete;

    template<class Action>
    void run(std::chrono::milliseconds timeout, Action action, const char* error = "query timed out") {
        if (timeout.count() == 0) {
            action(std::stop_token{});
            return;
        }
        std::stop_source source;
        {
            std::lock_guard guard(mutex_);
            if (active_ || firing_) throw std::logic_error("worker deadline already armed");
            active_.emplace(Request{source, Clock::now() + timeout});
            ++generation_;
        }
        wake_.notify_all();
        // Disarming on every exception is part of the worker lifecycle.
        struct Disarm {
            WorkerDeadline& owner;
            ~Disarm() { owner.finish(); }
        } disarm{*this};
        try {
            action(source.get_token());
        } catch (const std::runtime_error& failure) {
            if (source.stop_requested() && std::string_view(failure.what()) == "query cancelled")
                throw std::runtime_error(error);
            throw;
        }
    }

private:
    using Clock = std::chrono::steady_clock;
    struct Request { std::stop_source source; Clock::time_point until; };
    void finish() {
        std::unique_lock lock(mutex_);
        active_.reset();
        ++generation_;
        wake_.notify_all();
        // If the timer has already taken the source, its callbacks must
        // finish before the next protocol frame can arm a timeout.
        wake_.wait(lock, [this] { return !firing_; });
    }
    void watch(std::stop_token stop) {
        std::unique_lock lock(mutex_);
        while (!stop.stop_requested()) {
            wake_.wait(lock, stop, [this] { return active_.has_value(); });
            if (stop.stop_requested()) break;
            const auto generation = generation_;
            const auto until = active_->until;
            wake_.wait_until(lock, stop, until,
                [this,generation] { return !active_ || generation_ != generation; });
            if (stop.stop_requested()) break;
            if (!active_ || generation_ != generation || Clock::now() < until) continue;
            auto source = active_->source;
            active_.reset();
            firing_ = true;
            lock.unlock();
            source.request_stop();
            lock.lock();
            firing_ = false;
            wake_.notify_all();
        }
    }

    std::mutex mutex_;
    std::condition_variable_any wake_;
    std::optional<Request> active_;
    std::uint64_t generation_ = 0;
    bool firing_ = false;
    // Last member, stopped and joined before any observed state is destroyed.
    std::jthread timer_;
};

} // namespace triplebit::detail
