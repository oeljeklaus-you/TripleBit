#include "parallel_scan.hpp"

#include <algorithm>
#include <condition_variable>
#include <exception>
#include <mutex>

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

std::optional<CountScan> plan_count_scan(const Graph& graph, const Query::Group& root,
                                         const Query& query, std::size_t workers) {
    if (graph.on_disk() || query.aggregates.empty() || !query.group_by.empty() || !query.group_expressions.empty() ||
        root.steps.size() != 1 || !root.filters.empty()) return {};
    const auto& step = root.steps.front();
    const auto& [s, p, o] = step.pattern;
    if (step.kind != Query::Step::Kind::Triple || step.has_path() || !s.variable || !o.variable) return {};
    CountScan plan;
    if (!p.variable) {
        plan.predicate = graph.lookup(p.text);
        if (!plan.predicate) return {};
    }
    constexpr std::size_t descriptor_budget = 2 * 1024 * 1024;
    if (graph.estimate(0, plan.predicate, 0) < 8192 ||
        graph.scan_chunk_count(plan.predicate) > descriptor_budget / sizeof(Graph::ScanChunk)) return {};
    plan.equal = {p.variable && s.text == p.text, s.text == o.text, p.variable && p.text == o.text};
    for (const auto& spec : query.aggregates) {
        if (spec.kind != Query::Aggregate::Kind::Count || spec.distinct ||
            (!spec.star && spec.expression.op != Query::Expression::Op::Term)) return {};
        const auto& term = spec.expression.term;
        plan.bound.push_back(spec.star || !term.variable || term.text == s.text || term.text == o.text ||
                             (p.variable && term.text == p.text));
    }
    plan.workers = scan_worker_count(graph, plan.predicate, std::min(workers, query_worker_limit()));
    return plan;
}

std::uint64_t run_count_scan(const Graph& graph, const CountScan& plan, QueryProfile* profile,
                             std::stop_token cancellation) {
    const auto chunks = graph.scan_chunks(plan.predicate);
    QueryWorkers reservation(plan.workers);
    const auto workers = std::max(std::size_t{1}, reservation.size());
    struct Partial {
        std::uint64_t matched = 0, batches = 0;
        QueryProfile::Scan scan;
    };
    std::vector<Partial> results(workers);
    const auto worker = [&](std::size_t id, std::stop_token stop) {
        Partial local;
        for (auto i = id; i < chunks.size(); i += workers) {
            if (stop.stop_requested()) return;
            local.matched += chunks[i].count_matches(plan.equal, local.scan, local.batches);
        }
        results[id] = local;
    };
    if (workers == 1) worker(0, cancellation);
    else reservation.run_all(worker, cancellation);
    if (cancellation.stop_requested()) throw std::runtime_error("query cancelled");
    std::uint64_t matched = 0;
    if (profile) {
        profile->workers = workers;
        ++profile->algebra.scans.opens;
    }
    for (const auto& local : results) {
        matched += local.matched;
        if (profile) {
            auto& counters = profile->algebra;
            counters.count_batches += local.batches;
            counters.scans.rows += local.scan.rows;
            counters.scans.chunks += local.scan.chunks;
            counters.scans.decoded_bytes += local.scan.decoded_bytes;
        }
    }
    return matched;
}

void scan_parallel(const Graph& graph, Id predicate, QueryWorkers& workers,
                   const std::function<bool(const Triple&)>& consume,
                   QueryProfile::PatternProfile* stats, std::stop_token cancellation) {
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
        std::uint64_t decoded_bytes = 0;
        std::uint64_t decoded_chunks = 0;
    };
    const auto worker_count = workers.size();
    std::vector<Mailbox> mailboxes(worker_count);
    workers.run([&](std::size_t worker, std::stop_token stop) {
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
                for (auto i = first; i < last; ++i) {
                    const auto bytes = chunks[i].append_to(mailbox.rows);
                    if (stats) mailbox.decoded_bytes += bytes;
                }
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
    }, [&](std::stop_token stop) {
        std::vector<Triple> rows;
        for (std::size_t batch = 0; batch < batches; ++batch) {
            auto& mailbox = mailboxes[batch % worker_count];
            {
                std::unique_lock lock(mailbox.mutex);
                if (!mailbox.changed.wait(lock, stop, [&] { return mailbox.ready; }) ||
                    stop.stop_requested()) return;
                if (mailbox.error) std::rethrow_exception(mailbox.error);
                rows.swap(mailbox.rows);
                mailbox.ready = false;
            }
            mailbox.changed.notify_all();
            for (const auto& triple : rows) {
                if (stop.stop_requested()) return;
                if (stats) ++stats->parallel.rows;
                if (consume(triple)) return;
            }
            rows.clear();
        }
    }, cancellation);
    if (stats) {
        for (const auto& mailbox : mailboxes) {
            stats->parallel.chunks += mailbox.decoded_chunks;
            stats->parallel.decoded_bytes += mailbox.decoded_bytes;
            stats->parallel_decoded_rows += mailbox.decoded_rows;
        }
    }
}

}  // namespace triplebit::detail
