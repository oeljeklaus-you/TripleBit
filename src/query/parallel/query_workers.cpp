#include "query_workers.hpp"
#include <triplebit.hpp>

#include <algorithm>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>

namespace triplebit::detail {
namespace {

class Pool {
public:
    std::size_t acquire(std::size_t requested) {
        std::unique_lock lock(mutex_);
        const auto count = std::min(requested, query_worker_limit() - active_);
        if (count < 2) return 0;
        while (threads_.size() < active_ + count) {
            threads_.emplace_back([this](std::stop_token stop) { work(stop); });
        }
        active_ += count;
        return count;
    }

    void release(std::size_t count) {
        std::lock_guard lock(mutex_);
        active_ -= count;
    }

    std::future<void> submit(std::packaged_task<void()> task) {
        auto future = task.get_future();
        {
            std::lock_guard lock(mutex_);
            pending_.push_back(std::move(task));
        }
        ready_.notify_one();
        return future;
    }

private:
    void work(std::stop_token stop) {
        while (!stop.stop_requested()) {
            std::packaged_task<void()> task;
            {
                std::unique_lock lock(mutex_);
                if (!ready_.wait(lock, stop, [&] { return !pending_.empty(); })) return;
                task = std::move(pending_.front());
                pending_.pop_front();
            }
            task();
        }
    }

    std::mutex mutex_;
    std::condition_variable_any ready_;
    std::deque<std::packaged_task<void()>> pending_;
    std::size_t active_ = 0;
    std::vector<std::jthread> threads_;
};

Pool& pool() {
    static Pool instance;
    return instance;
}

}  // namespace

std::size_t query_worker_limit() {
    static const auto limit = std::clamp<std::size_t>(std::thread::hardware_concurrency(),
                                                       1, Store::max_query_workers);
    return limit;
}

QueryWorkers::QueryWorkers(std::size_t requested) : count_(requested < 2 ? 0 : pool().acquire(requested)) {}

QueryWorkers::~QueryWorkers() {
    stop_and_join();
    if (count_ != 0) pool().release(count_);
}

void QueryWorkers::run(const std::function<void(std::size_t, std::stop_token)>& worker,
                       const std::function<void(std::stop_token)>& caller, std::stop_token cancellation) {
    const std::stop_callback cancel(cancellation, [this] { stop_.request_stop(); });
    jobs_.reserve(count_);
    try {
        for (std::size_t i = 0; i < count_; ++i) {
            jobs_.push_back(pool().submit(std::packaged_task<void()>(
                [&, i] { worker(i, stop_.get_token()); })));
        }
        caller(stop_.get_token());
    } catch (...) {
        stop_and_join();
        throw;
    }
    stop_and_join();
}

void QueryWorkers::run_all(const std::function<void(std::size_t, std::stop_token)>& worker,
                           std::stop_token cancellation) {
    run([&](std::size_t id, std::stop_token stop) {
        try {
            worker(id, stop);
        } catch (...) {
            stop_.request_stop();
            throw;
        }
    }, [this](std::stop_token) {
        for (auto& job : jobs_) job.get();
    }, cancellation);
}

void QueryWorkers::stop_and_join() {
    stop_.request_stop();
    for (auto& job : jobs_) if (job.valid()) job.wait();
    jobs_.clear();
}

}  // namespace triplebit::detail
