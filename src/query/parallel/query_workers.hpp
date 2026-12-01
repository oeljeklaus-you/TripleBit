#pragma once

#include <cstddef>
#include <functional>
#include <future>
#include <stop_token>
#include <vector>

namespace triplebit::detail {

std::size_t query_worker_limit();

// Reserve worker slots without waiting. A reservation smaller than two
// returns zero, so a nested or concurrent caller can proceed serially.
class QueryWorkers {
public:
    explicit QueryWorkers(std::size_t requested);
    ~QueryWorkers();
    QueryWorkers(const QueryWorkers&) = delete;
    QueryWorkers& operator=(const QueryWorkers&) = delete;

    std::size_t size() const { return count_; }
    void run_all(const std::function<void(std::size_t, std::stop_token)>& worker, std::stop_token cancellation);
    void run(const std::function<void(std::size_t, std::stop_token)>& worker,
             const std::function<void(std::stop_token)>& caller, std::stop_token cancellation);

private:
    void stop_and_join();
    std::size_t count_;
    std::stop_source stop_;
    std::vector<std::future<void>> jobs_;
};

}  // namespace triplebit::detail
