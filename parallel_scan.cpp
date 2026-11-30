#include "parallel_scan.hpp"

#include <algorithm>
#include <condition_variable>
#include <exception>
#include <mutex>
#include <thread>

namespace triplebit::detail {
namespace {

constexpr std::size_t chunks_per_batch = 4;

std::size_t batch_count(std::size_t chunks) {
    return chunks / chunks_per_batch + (chunks % chunks_per_batch != 0);
}

}  // namespace

std::size_t scan_worker_count(const Graph& graph, Id predicate, std::size_t worker_limit) {
    constexpr std::size_t min_scan_rows = 8192;
    if (graph.estimate(0, predicate, 0) < min_scan_rows) return 1;
    return std::max(std::size_t{1}, std::min(worker_limit, batch_count(graph.scan_chunk_count(predicate))));
}

void scan_parallel(const Graph& graph, Id predicate, std::size_t worker_count,
                   const std::function<bool(const Triple&)>& consume,
                   QueryProfile::PatternProfile* stats) {
    const auto chunks = graph.scan_chunks(predicate);
    const auto batches = batch_count(chunks.size());
    if (stats) ++stats->parallel.opens;

    struct Mailbox {
        std::mutex mutex;
        std::condition_variable_any changed;
        bool ready = false;
        std::vector<Triple> rows;
        std::exception_ptr error;
        std::uint64_t decoded_rows = 0;
        std::uint64_t decoded_chunks = 0;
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
                    if (stats) {
                        mailbox.decoded_rows += mailbox.rows.size();
                        mailbox.decoded_chunks += last - first;
                    }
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
    bool done = false;
    for (std::size_t batch = 0; batch < batches && !done; ++batch) {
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
            if (stats) ++stats->parallel.rows;
            if (consume(triple)) {
                done = true;
                break;
            }
        }
        rows.clear();
    }
    for (auto& thread : threads) thread.request_stop();
    threads.clear();
    if (stats) {
        for (const auto& mailbox : mailboxes) {
            stats->parallel.chunks += mailbox.decoded_chunks;
            stats->parallel_decoded_rows += mailbox.decoded_rows;
        }
    }
}

}  // namespace triplebit::detail
