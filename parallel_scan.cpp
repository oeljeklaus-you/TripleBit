#include "parallel_scan.hpp"

#include <algorithm>
#include <condition_variable>
#include <exception>
#include <mutex>
#include <thread>

namespace tripbit::detail {

bool scan_parallel(const Graph& graph, Id predicate, std::size_t worker_limit,
                   const std::function<bool(const Triple&)>& consume) {
    constexpr std::size_t chunks_per_batch = 4;
    constexpr std::size_t min_scan_rows = 8192;
    if (graph.estimate(0, predicate, 0) < min_scan_rows) return false;

    const auto chunks = graph.scan_chunks(predicate);
    const auto batches = (chunks.size() - 1) / chunks_per_batch + 1;
    const auto worker_count = std::min(worker_limit, batches);
    if (worker_count < 2) return false;

    struct Mailbox {
        std::mutex mutex;
        std::condition_variable_any changed;
        bool ready = false;
        std::vector<Triple> rows;
        std::exception_ptr error;
    };
    std::vector<Mailbox> mailboxes(worker_count);
    // Destroy the threads before the mailboxes, including when consume throws
    // or a LIMIT finishes the scan while workers are waiting for space.
    std::vector<std::jthread> threads;
    threads.reserve(worker_count);
    for (std::size_t worker = 0; worker < worker_count; ++worker) {
        threads.emplace_back([&, worker](std::stop_token stop) {
            auto& mailbox = mailboxes[worker];
            for (auto batch = worker; batch < batches; batch += worker_count) {
                {
                    std::unique_lock lock(mailbox.mutex);
                    if (!mailbox.changed.wait(lock, stop, [&] { return !mailbox.ready; }) ||
                        stop.stop_requested()) return;
                }
                try {
                    const auto first = batch * chunks_per_batch;
                    const auto last = first + std::min(chunks_per_batch, chunks.size() - first);
                    for (auto i = first; i < last; ++i) chunks[i].append_to(mailbox.rows);
                } catch (...) {
                    mailbox.error = std::current_exception();
                }
                {
                    std::lock_guard lock(mailbox.mutex);
                    mailbox.ready = true;
                }
                mailbox.changed.notify_all();
                // The caller owns any published error until it joins this worker.
                if (mailbox.error) return;
            }
        });
    }

    std::vector<Triple> rows;
    for (std::size_t batch = 0; batch < batches; ++batch) {
        auto& mailbox = mailboxes[batch % worker_count];
        {
            std::unique_lock lock(mailbox.mutex);
            mailbox.changed.wait(lock, [&] { return mailbox.ready; });
            if (mailbox.error) std::rethrow_exception(mailbox.error);
            rows.swap(mailbox.rows);
            mailbox.ready = false;
        }
        mailbox.changed.notify_all();
        for (const auto& triple : rows) {
            if (consume(triple)) return true;
        }
        rows.clear();
    }
    return true;
}

}  // namespace tripbit::detail
