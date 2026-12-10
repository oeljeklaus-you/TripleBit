// Fixed-work managed graph-edit/read baseline. No service, timing gates or change to storage policy.
#include <triplebit.hpp>
#include "../experiments/write_admission/graph_edit_admission.hpp"
#include "storage/managed_write_probe.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <future>
#include <iostream>
#include <latch>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>
#include <unistd.h>  // mkdtemp on macOS

namespace {
using namespace triplebit;
using Clock = std::chrono::steady_clock;
using Samples = std::vector<double>;
using Triples = std::set<std::vector<std::string>>;
namespace fs = std::filesystem;
constexpr std::size_t workspace = 4 * 1024 * 1024, graph_count = 4, readers = 2;
constexpr std::string_view before = "<urn:pending>", after = "<urn:done>", predicate = "<urn:status>";

struct Fixture {
    Fixture() {
        auto pattern = (fs::temp_directory_path() / "triplebit-contention-XXXXXX").string();
        const auto* name = ::mkdtemp(pattern.data());
        if (!name) throw std::runtime_error("cannot create isolated fixture");
        root = name;
    }
    ~Fixture() {
        std::error_code error;
        fs::remove_all(root, error);
    }
    fs::path root;
};

void check(bool result, const char* message) {
    if (!result) throw std::runtime_error(message);
}

std::string row_id(std::size_t slot) { return "<urn:item:" + std::to_string(slot) + ">"; }
std::string graph_id(std::size_t slot) { return "<urn:shard:" + std::to_string(slot) + ">"; }

Query parse(const std::string& text) {
    std::istringstream input(text);
    return parse_query(input);
}

std::string triple(const std::string& subject, std::string_view value) {
    return subject + " " + std::string(predicate) + " " + std::string(value) + " .\n";
}

void seed(const fs::path& path, std::size_t slots) {
    std::string rows;
    for (std::size_t i = 0; i < slots; ++i) rows += triple(row_id(i), before);
    Dataset initial(Store{});
    for (std::size_t graph = 0; graph < graph_count; ++graph) {
        std::istringstream input(rows);
        initial.add_graph(graph_id(graph), Store::build(input));
    }
    DatasetStore::create(path, initial);
}

void verify(const Dataset& view, const std::vector<Triples>& expected) {
    const auto query = parse("SELECT ?s ?p ?o { ?s ?p ?o }");
    std::size_t names = 0;
    view.visit_graphs([&](std::string_view name, const Store& graph) {
        Triples actual;
        graph.select(query, [&](const Store::Row& row) {
            check(actual.emplace(row.begin(), row.end()).second, "duplicate RDF statements");
        });
        if (names == 0) check(name.empty() && actual.empty(), "default graph changed");
        else {
            check(names <= graph_count && name == graph_id(names - 1), "unexpected named graph");
            const auto& want = expected.at(names - 1);
            if (actual != want) {
                for (const auto& row : actual)
                    if (!want.contains(row)) std::cerr << "unexpected " << row[0] << ' ' << row[1] << ' ' << row[2] << '\n';
                for (const auto& row : want)
                    if (!actual.contains(row)) std::cerr << "missing " << row[0] << ' ' << row[1] << ' ' << row[2] << '\n';
                throw std::runtime_error("reopened " + std::string(name) + " differs from the expected RDF");
            }
        }
        ++names;
    });
    check(names == graph_count + 1, "graph inventory changed");
}

struct Replacement {
    explicit Replacement(std::size_t slot)
        : old(triple(row_id(slot), before)), updated(triple(row_id(slot), after)) {}
    std::istringstream old, updated;
};

void replace(DatasetStore::Transaction& tx, const std::string& graph, std::size_t slot) {
    Replacement rows(slot);
    check(tx.apply(graph, rows.old, Store::Edit::Delete) == 1, "expected one effective delete");
    check(tx.apply(graph, rows.updated, Store::Edit::Insert) == 1, "expected one effective insert");
}

bool commit(DatasetStore::Transaction& tx) {
    try {
        const auto result = tx.commit();
        check(result.inserted == 1 && result.deleted == 1, "wrong published edit count");
        return true;
    } catch (const std::runtime_error& error) {
        if (!std::string_view(error.what()).starts_with("dataset transaction conflict: edited graph changed"))
            throw;
        return false;
    }
}

double ms(Clock::duration value) {
    return std::chrono::duration<double, std::milli>(value).count();
}

struct CountOnExit {
    std::latch& latch;
    ~CountOnExit() { latch.count_down(); }
};

using Phase = detail::ManagedWritePhase;
constexpr std::array<std::string_view, 5> phase_names{
    "open_and_replay", "stage_and_sync", "acquire_lock", "validate_catalog", "publish_and_sync",
};
constexpr std::size_t phase_count = phase_names.size();
struct PhaseSample {
    std::size_t wal_segments;
    std::array<double, phase_count> durations;
};

struct Trace {
    std::size_t wal_segments = 0, seen = 0;
    bool duplicate = false;
    std::array<Clock::time_point, static_cast<std::size_t>(Phase::Count)> stamp{};
    void record(Phase phase, std::size_t segments) noexcept {
        const auto i = static_cast<std::size_t>(phase);
        const auto bit = std::size_t{1} << i;
        duplicate |= (seen & bit) != 0;
        seen |= bit;
        stamp[i] = Clock::now();
        if (phase == Phase::OpenGraph) wal_segments = segments;
    }
    PhaseSample finish(bool committed) const {
        const auto end = committed ? Phase::Validated : Phase::Conflict;
        const Phase sequence[] = {Phase::OpenGraph, Phase::OpenedGraph, Phase::StageWal,
                                  Phase::StagedWal, Phase::AcquireLock, Phase::AcquiredLock, end};
        std::size_t expected = 0;
        Clock::time_point previous{};
        for (const auto phase : sequence) {
            const auto i = static_cast<std::size_t>(phase);
            expected |= std::size_t{1} << i;
            check(stamp[i] >= previous, "managed write phase order changed");
            previous = stamp[i];
        }
        if (committed) {
            const auto i = static_cast<std::size_t>(Phase::Published);
            expected |= std::size_t{1} << i;
            check(stamp[i] >= previous, "publication preceded validation");
        }
        check(!duplicate && seen == expected, "wrong phase set for graph write outcome");
        const auto elapsed = [this](Phase a, Phase b) {
            return ms(stamp[static_cast<std::size_t>(b)] - stamp[static_cast<std::size_t>(a)]);
        };
        return {wal_segments, {
            elapsed(Phase::OpenGraph, Phase::OpenedGraph), elapsed(Phase::StageWal, Phase::StagedWal),
            elapsed(Phase::AcquireLock, Phase::AcquiredLock), elapsed(Phase::AcquiredLock, end),
            committed ? elapsed(Phase::Validated, Phase::Published) : 0,
        }};
    }
};

thread_local Trace* active_trace = nullptr;
struct ProbeScope {
    explicit ProbeScope(Trace* trace) : enabled(trace != nullptr) {
        if (!enabled) return;
        check(!active_trace && !detail::managed_write_probe, "overlapping managed writer probes");
        active_trace = trace;
        detail::managed_write_probe = [](Phase phase, std::size_t segments) noexcept {
            active_trace->record(phase, segments);
        };
    }
    ~ProbeScope() {
        if (!enabled) return;
        detail::managed_write_probe = nullptr;
        active_trace = nullptr;
    }
    ProbeScope(const ProbeScope&) = delete;
    ProbeScope& operator=(const ProbeScope&) = delete;
    bool enabled;
};

struct Writes {
    std::size_t committed = 0, retried = 0;
    Samples logical, accepted_calls, conflict_calls, admission_wait;
    std::vector<PhaseSample> accepted_phases, conflict_phases;
};

void percentiles(const char* name, Samples& samples) {
    std::sort(samples.begin(), samples.end());
    std::cout << ",\"" << name << "\":{\"samples\":" << samples.size();
    for (const std::size_t q : {50, 95, 99}) {
        // Do not report a nominal tail from fewer than one upper-tail observation.
        std::cout << ",\"p" << q << "_ms\":";
        if (samples.size() * (100 - q) >= 100) std::cout << samples[(q * samples.size() + 99) / 100 - 1];
        else std::cout << "null";
    }
    std::cout << '}';
}

void phase_summary(const char* name, const std::vector<PhaseSample>& data, bool accepted, bool common_depth) {
    std::array<Samples, phase_count> samples;
    for (const auto& sample : data) {
        // All three cases reach this WAL-length range in the full workload.
        if (common_depth && sample.wal_segments >= 64) continue;
        for (std::size_t phase = 0; phase < phase_count; ++phase)
            if (accepted || phase + 1 < phase_count) samples[phase].push_back(sample.durations[phase]);
    }
    std::cout << ",\"" << name << "\":{\"attempts\":" << samples[0].size();
    for (std::size_t phase = 0; phase < phase_count; ++phase) {
        if (!accepted && phase + 1 == phase_count) continue; // No publication of a losing writer.
        percentiles(phase_names[phase].data(), samples[phase]);
    }
    std::cout << '}';
}

void same_base_check(const fs::path& path, bool separate, bool profile) {
    seed(path, 2);
    auto a = DatasetStore::begin_graph_edits(path, workspace);
    auto b = DatasetStore::begin_graph_edits(path, workspace);
    Trace left, right;
    {
        const ProbeScope probe(profile ? &left : nullptr);
        replace(a, graph_id(0), 0);
    }
    {
        const ProbeScope probe(profile ? &right : nullptr);
        replace(b, graph_id(separate ? 1 : 0), 1);
    }
    // Both writers already pinned the same catalog. Scheduling can change
    // the winner, but not the number of accepted writes.
    auto writer = std::async(std::launch::async, [&] {
        const ProbeScope probe(profile ? &left : nullptr);
        return commit(a);
    });
    const auto second = [&] {
        const ProbeScope probe(profile ? &right : nullptr);
        return commit(b);
    }();
    const auto first = writer.get();
    if (profile) {
        check(left.finish(first).wal_segments == 0 && right.finish(second).wal_segments == 0,
              "same-base phase probe did not see the initial WAL");
    }
    check(first + second == (separate ? 2 : 1), "unexpected same-base commit behavior");
    const auto latest = DatasetStore::open_disk(path, workspace);
    std::vector<Triples> expected(graph_count);
    for (std::size_t g = 0; g < graph_count; ++g) {
        expected[g].insert({row_id(0), std::string(predicate), std::string(g == 0 && first ? after : before)});
        expected[g].insert({row_id(1), std::string(predicate),
                            std::string(g == (separate ? 1U : 0U) && second ? after : before)});
    }
    verify(latest, expected);
}

enum class Admission { Baseline, Optimistic, NativeWrapper };
struct ReadRun {
    Samples sampled;
    std::size_t missed = 0;
};

void trial(const fs::path& path, std::string_view mode, std::size_t ops, std::size_t writers,
           bool separate, bool profile, Admission admission = Admission::Baseline,
           std::size_t starting_wal = 0) {
    const std::size_t slots = ops + 512;
    seed(path, slots);
    check(starting_wal <= slots - ops && !(separate && admission != Admission::Baseline),
          "unexpected admission experiment fixture");
    for (std::size_t n = 0; n < starting_wal; ++n) {
        auto tx = DatasetStore::begin_graph_edits(path, workspace);
        replace(tx, graph_id(0), ops + n);
        check(commit(tx), "uncontended WAL preparation conflicted");
    }
    check(DatasetStore::health(path).wal_segments == starting_wal, "wrong starting WAL depth");
    const auto pinned = DatasetStore::open_disk(path, workspace);
    std::vector<Triples> initial(graph_count);
    for (std::size_t g = 0; g < graph_count; ++g)
        for (std::size_t slot = 0; slot < slots; ++slot) {
            const auto seeded = g == 0 && slot >= ops && slot < ops + starting_wal;
            initial[g].insert({row_id(slot), std::string(predicate), std::string(seeded ? after : before)});
        }
    std::vector<Query> probes;
    for (std::size_t slot = 0; slot < ops; ++slot)
        probes.push_back(parse("SELECT ?state { " + row_id(slot) + " <urn:status> ?state }"));

    std::latch ready(writers + readers), go(1), finished(writers);
    std::atomic<bool> stop = false;
    Clock::time_point start;
    // During handoff the old writer can rejoin before the next waiter becomes
    // active. Size for all producers pending, not merely writers - 1.
    std::optional<experimental::GraphEditAdmission> queue;
    if (admission == Admission::NativeWrapper)
        queue.emplace(path, std::vector{graph_id(0)}, writers, workspace);
    const bool paced = admission != Admission::Baseline;
    // Each reader gets a slot every 2 ms, staggered by 1 ms: 1,000 offered reads/s.
    const auto period = std::chrono::milliseconds(2);
    std::vector<std::future<Writes>> tasks;
    std::vector<std::future<ReadRun>> scans;
    tasks.reserve(writers);
    scans.reserve(readers);
    try {
        for (std::size_t worker = 0; worker < writers; ++worker) {
            tasks.push_back(std::async(std::launch::async, [&, worker] {
                // Do not do fallible setup before reaching the start gate.
                ready.count_down();
                go.wait();
                const CountOnExit finish{finished};
                const auto graph = graph_id(separate ? worker : 0);
                Writes out;
                for (std::size_t slot = worker; slot < ops && !stop.load(); slot += writers) {
                    const auto begin = Clock::now();
                    if (queue) {
                        Replacement rows(slot);
                        experimental::GraphEditAdmission::Timing timing;
                        Trace trace;
                        const ProbeScope probe(profile ? &trace : nullptr);
                        const auto result = queue->apply(graph, rows.old, rows.updated, {}, &timing);
                        const auto acknowledged = Clock::now();
                        check(result.inserted == 1 && result.deleted == 1, "wrong queued edit count");
                        ++out.committed;
                        out.logical.push_back(ms(acknowledged - begin));
                        out.admission_wait.push_back(ms(timing.admission_wait));
                        out.accepted_calls.push_back(ms(timing.commit_call));
                        if (profile) out.accepted_phases.push_back(trace.finish(true));
                        // Full, cancelled, conflict and other failures fail the run; no hidden retries.
                        continue;
                    }
                    bool published = false, retried = false;
                    // The harness retries from a fresh base; the engine itself does not.
                    for (std::size_t retry = 0; !published && retry <= ops; ++retry) {
                        Trace trace;
                        const ProbeScope probe(profile ? &trace : nullptr);
                        auto tx = DatasetStore::begin_graph_edits(path, workspace);
                        replace(tx, graph, slot);
                        const auto start_commit = Clock::now();
                        published = commit(tx);
                        auto& times = published ? out.accepted_calls : out.conflict_calls;
                        times.push_back(ms(Clock::now() - start_commit));
                        if (profile) {
                            auto& phases = published ? out.accepted_phases : out.conflict_phases;
                            phases.push_back(trace.finish(published));
                        }
                        if (!published) {
                            retried = true;
                            std::this_thread::yield();
                        }
                    }
                    check(published, "edit did not commit within retry bound");
                    const auto acknowledged = Clock::now();
                    ++out.committed;
                    if (retried) ++out.retried;
                    out.logical.push_back(ms(acknowledged - begin));
                }
                return out;
            }));
        }
        for (std::size_t reader = 0; reader < readers; ++reader) {
            scans.push_back(std::async(std::launch::async, [&, reader] {
                ready.count_down();
                go.wait();
                ReadRun out;
                auto deadline = start + std::chrono::milliseconds(reader);
                for (std::size_t sample = reader; !stop.load(); sample += readers) {
                    if (paced) {
                        std::this_thread::sleep_until(deadline);
                        if (stop.load()) break;
                        // Drop elapsed slots; don't turn a late reader into a burst.
                        const auto slots = (Clock::now() - deadline) / period;
                        if (slots > 0) {
                            out.missed += static_cast<std::size_t>(slots);
                            sample += static_cast<std::size_t>(slots) * readers;
                            deadline += period * slots;
                        }
                        deadline += period;
                    }
                    const auto graph = graph_id(sample % graph_count);
                    const auto begin = Clock::now();
                    const auto g = DatasetStore::open_graph(path, graph, workspace);
                    std::size_t found = 0;
                    g.select(probes[(sample / graph_count) % probes.size()], [&](const Store::Row& row) {
                        check(row.size() == 1 && (row[0] == before || row[0] == after), "reader saw invalid term");
                        ++found;
                    });
                    check(found == 1, "reader saw a partial replacement");
                    // Exclude reads completing after the measured write window.
                    if (!stop.load()) out.sampled.push_back(ms(Clock::now() - begin));
                }
                return out;
            }));
        }
    } catch (...) {
        stop = true;
        go.count_down();
        throw;
    }
    ready.wait();
    start = Clock::now();
    go.count_down();
    finished.wait();
    stop = true;
    const auto elapsed = ms(Clock::now() - start);
    Writes all;
    std::exception_ptr failure;
    for (auto& task : tasks) {
        try {
            auto w = task.get();
            all.committed += w.committed;
            all.retried += w.retried;
            all.logical.insert(all.logical.end(), w.logical.begin(), w.logical.end());
            all.accepted_calls.insert(all.accepted_calls.end(), w.accepted_calls.begin(), w.accepted_calls.end());
            all.conflict_calls.insert(all.conflict_calls.end(), w.conflict_calls.begin(), w.conflict_calls.end());
            all.admission_wait.insert(all.admission_wait.end(), w.admission_wait.begin(), w.admission_wait.end());
            all.accepted_phases.insert(all.accepted_phases.end(), w.accepted_phases.begin(), w.accepted_phases.end());
            all.conflict_phases.insert(all.conflict_phases.end(), w.conflict_phases.begin(), w.conflict_phases.end());
        } catch (...) {
            failure = std::current_exception();
        }
    }
    Samples reads;
    std::size_t missed_read_slots = 0;
    for (auto& task : scans) {
        auto values = task.get();
        missed_read_slots += values.missed;
        reads.insert(reads.end(), values.sampled.begin(), values.sampled.end());
    }
    if (failure) std::rethrow_exception(failure);
    const auto conflicts = all.conflict_calls.size();
    const auto attempts = all.accepted_calls.size() + conflicts;
    check(all.committed == ops && all.logical.size() == ops && all.accepted_calls.size() == ops &&
          all.retried <= conflicts && (all.retried != 0) == (conflicts != 0), "commit accounting failed");
    check((writers != 1 && !separate && !queue) || conflicts == 0,
          "unexpected conflict in an uncontended write");
    check(all.admission_wait.size() == (queue ? ops : 0),
          "missing admission wait samples");
    check(DatasetStore::health(path).wal_segments == starting_wal + ops, "wrong committed WAL depth");
    verify(pinned, initial);
    for (std::size_t slot = 0; slot < ops; ++slot) {
        auto& g = initial[separate ? slot % writers : 0];
        g.erase({row_id(slot), std::string(predicate), std::string(before)});
        g.insert({row_id(slot), std::string(predicate), std::string(after)});
    }
    verify(DatasetStore::open_disk(path, workspace), initial);
    check(DatasetStore::verify(path) == graph_count + 1, "dataset verify failed");
    check(DatasetStore::checkpoint(path, workspace) > 0, "checkpoint did not fold committed WAL");
    verify(DatasetStore::open(path), initial);
    std::cout << "{\"case\":\"" << mode << "\",\"writers\":" << writers << ",\"readers\":" << readers
              << ",\"triples\":" << slots * graph_count << ",\"commits\":" << all.committed
              << ",\"conflicts\":" << conflicts << ",\"attempts\":" << attempts
              << ",\"logical_writes_retried\":" << all.retried
              << ",\"conflict_fraction\":" << static_cast<double>(conflicts) / attempts
              << ",\"wall_ms\":" << elapsed << ",\"commits_per_second\":" << ops * 1000.0 / elapsed;
    percentiles("logical_write", all.logical);
    percentiles("accepted_commit_call", all.accepted_calls);
    percentiles("conflict_commit_call", all.conflict_calls);
    percentiles("point_read", reads);
    if (paced) {
        std::cout << ",\"starting_wal_segments\":" << starting_wal << ",\"reader_rate_hz\":1000"
                  << ",\"missed_read_slots\":" << missed_read_slots;
        percentiles("admission_wait", all.admission_wait);
    }
    if (profile) {
        check(all.accepted_phases.size() == ops && all.conflict_phases.size() == conflicts,
              "missing committed or conflicted phase samples");
        std::cout << ",\"phase_profiles\":{\"wal_common_max_segments\":63";
        phase_summary("accepted_all", all.accepted_phases, true, false);
        phase_summary("conflicted_all", all.conflict_phases, false, false);
        phase_summary("accepted_wal_0_63", all.accepted_phases, true, true);
        phase_summary("conflicted_wal_0_63", all.conflict_phases, false, true);
        std::cout << '}';
    }
    std::cout << ",\"verified\":true}\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        bool smoke = false, profile = false, admission = false;
        for (int i = 1; i < argc; ++i) {
            const std::string_view flag = argv[i];
            if (flag == "--smoke" && !smoke) smoke = true;
            else if (flag == "--phases" && !profile) profile = true;
            else if (flag == "--admission" && !admission) admission = true;
            else throw std::invalid_argument("usage: triplebit_contention [--smoke] [--phases] [--admission]");
        }
        const std::size_t ops = smoke ? 24 : 256, deep = smoke ? 8 : 64;
        const Fixture temp;
        same_base_check(temp.root / "same-base-hot", false, profile);
        same_base_check(temp.root / "same-base-split", true, profile);
        if (admission) {
            trial(temp.root / "shallow-control", "optimistic", ops, graph_count, false, profile,
                  Admission::Optimistic);
            trial(temp.root / "shallow-queued", "graph-edit-admission", ops, graph_count, false, profile,
                  Admission::NativeWrapper);
            // Reverse execution order at the second depth to avoid using one fixed policy order.
            trial(temp.root / "deep-queued", "graph-edit-admission", ops, graph_count, false, profile,
                  Admission::NativeWrapper, deep);
            trial(temp.root / "deep-control", "optimistic", ops, graph_count, false, profile,
                  Admission::Optimistic, deep);
        } else {
            trial(temp.root / "serial", "single-writer", ops, 1, false, profile);
            trial(temp.root / "hot", "shared-graph", ops, graph_count, false, profile);
            trial(temp.root / "split", "separate-graphs", ops, graph_count, true, profile);
        }
    } catch (const std::exception& error) {
        std::cerr << "managed contention: " << error.what() << '\n';
        return 1;
    }
}
