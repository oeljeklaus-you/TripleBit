// Source-only focused test proposal. Do not execute before independent approval.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"

#ifndef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
#error "PRB test requires a uniform enabled core and public header"
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <vector>

using triplebit::Query;
using triplebit::Store;
using Rows = std::vector<std::vector<std::string>>;

namespace {
void require(bool success, const char* message) {
    if (!success) throw std::runtime_error(message);
}
struct Temp {
    std::filesystem::path dir = std::filesystem::temp_directory_path() /
        ("triplebit-prb-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Temp() { require(std::filesystem::create_directory(dir), "temporary directory"); }
    ~Temp() { std::error_code ec; std::filesystem::remove_all(dir, ec); }
};
Query parse(const char* query) {
    std::istringstream source(query);
    return triplebit::parse_query(source);
}
void append(Rows& rows, const Store::Row& row) {
    auto& result = rows.emplace_back();
    for (auto term : row) result.emplace_back(term);
}
Rows direct(const Store& store, const Query& query) {
    Rows rows;
    store.select(query, [&](const auto& row) { append(rows, row); });
    return rows;
}
Rows prepared(const Store& store, const Store::PreparedSelect& query) {
    Rows rows;
    store.select_prepared(query, [&](const auto& row) { append(rows, row); });
    return rows;
}
template<class F> void rejects(F&& f, const char* label) {
    bool rejected = false;
    try { f(); } catch (const std::invalid_argument&) { rejected = true; }
    require(rejected, label);
}
template<class F> void cancelled(F&& f, const char* label) {
    bool stopped = false;
    try { f(); } catch (const std::runtime_error& e) { stopped = std::string_view(e.what()) == "query cancelled"; }
    require(stopped, label);
}
Store graph(const std::filesystem::path& snapshot, const std::string& triples, std::size_t predicates) {
    std::istringstream source(triples);
    Store::build(source).save(snapshot);
    require(Store::analyze(snapshot) == predicates, "analyzed fixture predicate count");
    return Store::open(snapshot);
}
}  // namespace

void serial() {
    Temp temp;
    const std::string data =
        "<urn:s0> <urn:p> <urn:a> .\n"
        "<urn:s0> <urn:p> <urn:b> .\n"
        "<urn:s0> <urn:q> <urn:c> .\n"
        "<urn:s1> <urn:p> <urn:b> .\n"
        "<urn:s1> <urn:q> <urn:d> .\n"
        "<urn:s2> <urn:p> <urn:b> .\n";
    auto store = graph(temp.dir / "old.tb", data, 2);
    auto query = parse("SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . }");
    const auto expected = direct(store, query);
    auto sorted = expected;
    std::sort(sorted.begin(), sorted.end());
    require(sorted == Rows{{"<urn:s0>"}, {"<urn:s0>"}, {"<urn:s1>"}}, "known bag");
    const auto plan = store.prepare_resident_select(query);
    require(prepared(store, plan) == expected, "exact ordered direct parity");
    require(prepared(Store(store), plan) == expected, "copied Store identity");
    for (int i = 0; i < 8; ++i) require(prepared(store, plan) == expected, "repeated plan");
    query.projection.clear();
    query.patterns.clear();
    require(prepared(store, plan) == expected, "no mutable Query alias");
    const auto missing = parse("SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:missing> ?b . }");
    auto empty_plan = store.prepare_resident_select(missing);
    require(prepared(store, empty_plan).empty(), "missing predicate");
    // Different owners even if contents, dictionary IDs, size and statistics match.
    auto same = Store::open(temp.dir / "old.tb");
    rejects([&] { prepared(same, plan); }, "reopened identical snapshot");
    auto changed = graph(temp.dir / "new.tb",
                         "<urn:s0> <urn:p> <urn:a> .\n"
                         "<urn:s0> <urn:p> <urn:b> .\n"
                         "<urn:s0> <urn:q> <urn:c> .\n"
                         "<urn:s0> <urn:q> <urn:d> .\n"
                         "<urn:s1> <urn:p> <urn:b> .\n"
                         "<urn:s2> <urn:missing> <urn:e> .\n", 3);
    require(changed.size() == store.size(), "same cardinality adverse");
    rejects([&] { prepared(changed, plan); }, "same size changed graph/stats");
    rejects([&] { prepared(changed, empty_plan); }, "previously absent predicate is present");
    require(prepared(store, plan) == expected, "old store remains usable");
    std::istringstream noop_request("INSERT DATA { <urn:s0> <urn:p> <urn:a> . }");
    const auto noop = triplebit::experimental::MemorySession::stage(store, noop_request, {});
    require(noop.changes.inserted == 0 && noop.changes.deleted == 0 &&
            prepared(noop.store, plan) == expected, "actual no-op stage preserves owner");
    std::istringstream changed_request("INSERT DATA { <urn:s3> <urn:novel> <urn:e> . }");
    const auto updated = triplebit::experimental::MemorySession::stage(store, changed_request, {});
    require(updated.changes.inserted == 1 && updated.changes.deleted == 0 &&
            updated.store.size() == store.size() + 1, "actual changed stage receipt");
    rejects([&] { prepared(updated.store, plan); }, "changed stage owner");
    require(prepared(store, plan) == expected, "old prepared after private stage");
    const auto original = parse("SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . }");
    std::istringstream raw(data);
    const auto unanalyzed = Store::build(raw);
    rejects([&] { unanalyzed.prepare_resident_select(original); }, "unanalyzed resident");
    auto disk = Store::open_disk(temp.dir / "old.tb", 1024 * 1024);
    rejects([&] { disk.prepare_resident_select(original); }, "disk unsupported");
    for (const char* unsupported : {
        "SELECT DISTINCT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . }",
        "SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . } LIMIT 1",
        "SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . } OFFSET 1",
        "SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . } ORDER BY ?s",
        "SELECT ?s WHERE { ?s <urn:p> ?a . OPTIONAL { ?s <urn:q> ?b . } }",
        "SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:p> ?b . }",
        "SELECT ?s WHERE { ?s ?pred ?a . ?s <urn:q> ?b . }",
        "SELECT ?s WHERE { ?s <urn:p> <urn:a> . ?s <urn:q> ?b . }",
        "SELECT ?s WHERE { ?s <urn:p> ?s . ?s <urn:q> ?b . }",
        "ASK WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . }"}) {
        auto q = parse(unsupported);
        rejects([&] { store.prepare_resident_select(q); }, "unsupported shape");
    }
    auto unbound = original;
    unbound.projection.push_back("bad");
    rejects([&] { store.prepare_resident_select(unbound); }, "unbound projection");
    std::stop_source stop;
    stop.request_stop();
    cancelled([&] { store.prepare_resident_select(original, stop.get_token()); }, "pre-cancel prepare");
    cancelled([&] { store.select_prepared(plan, [](const auto&) {}, stop.get_token()); }, "pre-cancel execute");
    std::stop_source during;
    cancelled([&] { store.select_prepared(plan, [&](const auto&) { during.request_stop(); }, during.get_token()); }, "callback cancel");
    bool thrown = false;
    try {
        store.select_prepared(plan, [](const auto&) { throw std::runtime_error("callback"); });
    } catch (const std::runtime_error& e) { thrown = std::string_view(e.what()) == "callback"; }
    require(thrown && prepared(store, plan) == expected, "callback throw and reuse");
    // A plan can survive the destruction of the sole strong Store. It must
    // reject another owner; actual weak graph reclamation/RSS is a separate gate.
    auto expired = [&] {
        auto transient = Store::open(temp.dir / "old.tb");
        return transient.prepare_resident_select(original);
    }();
    rejects([&] { prepared(store, expired); }, "expired plan owner");
    std::string many;
    Query max_query;
    for (std::size_t i = 0; i < 32; ++i) {
        const auto p = "<urn:p" + std::to_string(i) + ">";
        many += "<urn:s> " + p + " <urn:o" + std::to_string(i) + "> .\n";
        max_query.patterns.push_back({{true,"s"}, {false,p}, {true,"v"+std::to_string(i)}});
    }
    max_query.projection.assign(96, "s");
    const auto max_store = graph(temp.dir / "capacity.tb", many, 32);
    const auto max_plan = max_store.prepare_resident_select(max_query);
    const auto maximum = prepared(max_store, max_plan);
    require(maximum == direct(max_store, max_query) &&
            maximum == Rows{std::vector<std::string>(96, "<urn:s>")}, "maximum capacity");
    std::cout << "PRB SERIAL exact order and bag, owner/no-op/new owner, cancellation, capacity PASS\n";
}

void four_read() {
    Temp temp;
    const auto store = graph(temp.dir / "parallel.tb",
        "<urn:s0> <urn:p> <urn:a> .\n"
        "<urn:s0> <urn:p> <urn:b> .\n"
        "<urn:s0> <urn:q> <urn:c> .\n"
        "<urn:s1> <urn:p> <urn:b> .\n"
        "<urn:s1> <urn:q> <urn:d> .\n", 2);
    const auto query = parse("SELECT ?s WHERE { ?s <urn:p> ?a . ?s <urn:q> ?b . }");
    const auto plan = store.prepare_resident_select(query);
    const auto expected = direct(store, query);
    require(expected.size() == 3, "four-read fixture exact size");
    std::mutex mu;
    std::condition_variable cv;
    std::size_t first_callbacks = 0;
    bool started = false, failed = false;
    std::vector<std::jthread> threads;
    const auto abort = [&] {
        { std::lock_guard<std::mutex> lock(mu); failed = true; started = true; }
        cv.notify_all();
    };
    try {
        threads.reserve(4);
        for (int i = 0; i < 4; ++i) threads.emplace_back([&] {
            try {
                {
                    std::unique_lock<std::mutex> lock(mu);
                    if (!cv.wait_for(lock, std::chrono::seconds(5), [&] { return started; }) || failed)
                        throw std::runtime_error("four-read start failed");
                }
                Rows observed;
                store.select_prepared(plan, [&](const auto& row) {
                    append(observed, row);
                    if (observed.size() != 1) return;
                    std::unique_lock<std::mutex> lock(mu);
                    ++first_callbacks;
                    cv.notify_all();
                    // All four calls hold independent runtime state at their
                    // first output concurrently before any may complete.
                    if (!cv.wait_for(lock, std::chrono::seconds(5),
                                     [&] { return first_callbacks == 4 || failed; }) || failed)
                        throw std::runtime_error("four-read overlap failed");
                });
                require(observed == expected, "four-read exact ordered output");
            } catch (...) { abort(); }
        });
    } catch (...) {
        abort();
        threads.clear();  // Wake and join any successfully created readers.
        throw;           // Thread creation failure is a real failed test.
    }
    { std::lock_guard<std::mutex> lock(mu); started = true; }
    cv.notify_all();
    threads.clear();
    require(!failed && first_callbacks == 4, "four-read actual simultaneous callback witness");
    require(prepared(store, plan) == expected, "after four readers");
    std::cout << "PRB FOUR_READ simultaneous_callbacks=4 exact_ordered_rows=3 each PASS\n";
}

int main(int argc, char** argv) {
    if (argc != 2) throw std::invalid_argument("expected --serial or --four-read");
    const std::string_view mode(argv[1]);
    if (mode == "--serial") serial();
    else if (mode == "--four-read") four_read();
    else throw std::invalid_argument("unknown PRB test scope");
}
