// Internal graph-scoped multiwriter qualification. No durable paths.
// Deterministic latches prove overlap and independent commits, not speed.
#include "storage/memory_graph_set.hpp"

#include <chrono>
#include <exception>
#include <future>
#include <iostream>
#include <latch>
#include <optional>
#include <set>
#include <thread>
#include <tuple>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    template<class Hook>
    static auto update(MemoryGenerationOwner& owner, std::string_view body,
                       MemoryGenerationOwner::Version expected, std::stop_token stop, Hook hook) {
        return owner.update_impl(body, expected, stop, std::move(hook));
    }
};
struct MemoryGraphSetTestAccess {
    template<class Hook>
    static auto update(MemoryGraphSet& set, std::size_t lane, std::string_view body,
                       MemoryGraphSet::Version expected, std::stop_token stop, Hook hook) {
        return set.update_impl(lane, expected, [&](MemoryGenerationOwner& owner,
                                                   MemoryGenerationOwner::Version generation) {
            return MemoryGenerationTestAccess::update(owner, body, generation, stop, std::move(hook));
        });
    }
};
} // namespace triplebit::experimental

namespace {
using Set = triplebit::experimental::MemoryGraphSet;
using Access = triplebit::experimental::MemoryGraphSetTestAccess;
using Triple = std::tuple<std::string, std::string, std::string>;
using Rows = std::set<Triple>;
using Receipt = Set::Commit;
using Version = Set::Version;
using Pin = Set::ReadPin;
using namespace std::chrono_literals;

constexpr auto query = "SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
constexpr auto seed_a = "INSERT DATA { <urn:a> <urn:p> <urn:old-a> . }";
constexpr auto seed_b = "INSERT DATA { <urn:b> <urn:p> <urn:old-b> . }";
constexpr auto change_a =
    "DELETE DATA { <urn:a> <urn:p> <urn:old-a> . }; INSERT DATA { <urn:a> <urn:p> <urn:new-a> . }";
constexpr auto change_b =
    "DELETE DATA { <urn:b> <urn:p> <urn:old-b> . }; INSERT DATA { <urn:b> <urn:p> <urn:new-b> . }";
constexpr auto revert_b =
    "DELETE DATA { <urn:b> <urn:p> <urn:new-b> . }; INSERT DATA { <urn:b> <urn:p> <urn:old-b> . }";
const Rows old_a{{"<urn:a>","<urn:p>","<urn:old-a>"}};
const Rows old_b{{"<urn:b>","<urn:p>","<urn:old-b>"}};
const Rows new_a{{"<urn:a>","<urn:p>","<urn:new-a>"}};
const Rows new_b{{"<urn:b>","<urn:p>","<urn:new-b>"}};

void require(bool value, const char* reason) {
    if (!value) throw std::runtime_error(reason);
}
template<class Error, class Action>
void refused(Action action, const char* reason) {
    try { action(); }
    catch (const Error&) { return; }
    throw std::runtime_error(reason);
}
template<class Action>
void cancelled(Action action, const char* reason) {
    try { action(); }
    catch (const std::runtime_error& error) {
        require(std::string_view(error.what()) == "query cancelled", "wrong cancel diagnostic");
        return;
    }
    throw std::runtime_error(reason);
}
Rows all(const Pin& pin) {
    Rows rows;
    std::size_t count = 0;
    pin.select(query, [&](const triplebit::Store::Row& row) {
        require(row.size() == 3, "row shape");
        rows.emplace(std::string(row[0]), std::string(row[1]), std::string(row[2]));
        ++count;
    });
    require(count == rows.size() && count == pin.size(), "missing/duplicate rows");
    return rows;
}

Version seed(Set& set, std::size_t lane, std::string_view body) {
    const auto zero = set.version(lane);
    auto r = set.update(lane, body, zero);
    require(r.previous == zero && r.current.lane == lane &&
            r.current.generation.epoch == zero.generation.epoch &&
            r.current.generation.revision == zero.generation.revision + 1 &&
            r.changes.inserted == 1 && r.changes.deleted == 0, "seed receipt");
    return r.current;
}
void changed_receipt(const Receipt& r, Version before) {
    require(r.previous == before && r.current.lane == before.lane &&
            r.current.generation.epoch == before.generation.epoch &&
            r.current.generation.revision == before.generation.revision + 1 &&
            r.changes.inserted == 1 && r.changes.deleted == 1, "changed receipt");
}

struct OpenGate {
    std::latch& gate;
    bool opened = false;
    void open() { if (!opened) { gate.count_down(); opened = true; } }
    ~OpenGate() { open(); }
};
struct BlockedWriter {
    std::promise<void> staged;
    std::future<void> entered = staged.get_future();
    std::latch gate{1};
    std::exception_ptr error;
    std::optional<Receipt> receipt;
    void run(Set& set, std::size_t lane, std::string_view body, Version token) {
        bool signalled = false;
        try {
            receipt = Access::update(set, lane, body, token, {}, [&] {
                staged.set_value();
                signalled = true;
                gate.wait();
            });
        } catch (...) {
            error = std::current_exception();
            if (!signalled) staged.set_exception(error);
        }
    }
    void ready() {
        // On a regressed shared lock, bounded timeout + RAII gate opening
        // avoids retaining either writer indefinitely before the joins.
        require(entered.wait_for(4s) == std::future_status::ready, "writer stage did not overlap");
        entered.get();
    }
};

void overlapping_independent_commits(std::size_t lane_a, std::size_t lane_b) {
    Set set({{2,3,32,4096},{2,3,32,4096}});
    require(set.size() == 2, "lane count");
    const auto va = seed(set, lane_a, seed_a);
    const auto vb = seed(set, lane_b, seed_b);
    std::optional<Pin> pa(set.pin(lane_a)), pb(set.pin(lane_b));
    require(pa->version() == va && pb->version() == vb && all(*pa) == old_a && all(*pb) == old_b,
            "independent seeded scopes");

    BlockedWriter a, b;
    std::vector<std::jthread> writers;
    writers.reserve(2);
    OpenGate release_a{a.gate}, release_b{b.gate}; // open before jthread destructors
    writers.emplace_back([&] { a.run(set, lane_a, change_a, va); });
    writers.emplace_back([&] { b.run(set, lane_b, change_b, vb); });
    a.ready();
    b.ready(); // Both hold their own M1 writer lock, neither may publish yet.
    require(set.version(lane_a) == va && set.version(lane_b) == vb, "unpublished stage visible");
    require(all(*pa) == old_a && all(*pb) == old_b, "old pins in simultaneous stages");
    refused<Set::Busy>([&] { set.update(lane_a, change_a, va); }, "same-lane writer 0 not refused");
    refused<Set::Busy>([&] { set.update(lane_b, change_b, vb); }, "same-lane writer 1 not refused");

    // Lane 1 actually commits while lane A remains staged and blocked.
    release_b.open();
    writers[1].join();
    if (b.error) std::rethrow_exception(b.error);
    require(b.receipt.has_value(), "missing lane B commit");
    changed_receipt(*b.receipt, vb);
    const auto vb2 = b.receipt->current;
    require(set.version(lane_a) == va && set.version(lane_b) == vb2, "lane B publication coupled to lane A");
    auto pb2 = std::optional<Pin>(set.pin(lane_b));
    require(all(*pb) == old_b && all(*pb2) == new_b, "lane B atomic old/new");
    refused<Set::Busy>([&] { (void)set.pin(lane_b); }, "lane B reader quota exceeded");
    { auto fresh_a = set.pin(lane_a); require(all(fresh_a) == old_a, "reader quotas unexpectedly shared"); }

    // Another lane B commit can complete without lane A releasing. RDF can
    // return to its original value, but its revision advances (no ABA).
    const auto rb = set.update(lane_b, revert_b, vb2);
    changed_receipt(rb, vb2);
    require(set.version(lane_a) == va && set.version(lane_b) == rb.current &&
            all(*pb) == old_b && all(*pb2) == new_b, "independent reversion/old snapshots");
    refused<Set::Stale>([&] { set.update(lane_b, change_b, vb); }, "lane-local stale ABA token accepted");
    refused<Set::Stale>([&] { set.update(lane_b, change_b, va); }, "wrong lane version accepted");
    refused<Set::Busy>([&] { set.update(lane_b, change_b, rb.current); }, "lane retention quota exceeded");
    pb.reset();
    pb2.reset();
    require(all(set.pin(lane_b)) == old_b, "reverted lane B exact rows");
    const auto noop = set.update(lane_b, seed_b, rb.current);
    require(noop.previous == rb.current && noop.current == rb.current &&
            !noop.changes.inserted && !noop.changes.deleted, "lane-local no-op changed version");

    release_a.open();
    writers[0].join();
    if (a.error) std::rethrow_exception(a.error);
    require(a.receipt.has_value(), "missing lane A commit");
    changed_receipt(*a.receipt, va);
    require(all(*pa) == old_a && all(set.pin(lane_a)) == new_a &&
            all(set.pin(lane_b)) == old_b && set.version(lane_b) == rb.current, "cross-lane publication leakage");
    refused<Set::Stale>([&] { set.update(lane_a, change_a, va); }, "same-lane strict token not enforced");
}

void cancellation_and_scope() {
    Set set({{2,2,8,4096},{2,2,8,4096}});
    const auto va = seed(set, 0, seed_a);
    const auto vb = seed(set, 1, seed_b);
    std::stop_source stop;
    std::promise<void> stage_entered;
    auto arrived = stage_entered.get_future();
    std::latch proceed(1);
    std::exception_ptr error;
    bool did_cancel = false, signalled = false;
    std::vector<std::jthread> threads;
    threads.reserve(1);
    OpenGate release{proceed};
    threads.emplace_back([&] {
        try {
            cancelled([&] {
                Access::update(set, 0, change_a, va, stop.get_token(), [&] {
                    signalled = true;
                    stage_entered.set_value();
                    proceed.wait();
                });
            }, "late cancellation accepted");
            did_cancel = true;
        } catch (...) { error = std::current_exception(); }
        if (!signalled) {
            if (error) stage_entered.set_exception(error);
            else stage_entered.set_exception(std::make_exception_ptr(std::logic_error("missing cancellation stage")));
        }
    });
    require(arrived.wait_for(4s) == std::future_status::ready, "cancellation stage deadline");
    arrived.get();
    auto b = set.update(1, change_b, vb);
    changed_receipt(b, vb); // Successful commit on other graph despite cancellation.
    stop.request_stop();
    release.open();
    threads[0].join();
    if (error) std::rethrow_exception(error);
    require(did_cancel && signalled && set.version(0) == va && all(set.pin(0)) == old_a &&
            set.version(1) == b.current && all(set.pin(1)) == new_b, "cancelled lane affected another");
    refused<std::logic_error>([&] {
        Access::update(set, 0, change_a, va, {}, [] { throw std::logic_error("abort"); });
    }, "stage exception accepted");
    refused<std::invalid_argument>([&] {
        set.update(0, "INSERT DATA { <urn:z> <urn:p> <urn:o> . }; CLEAR DEFAULT", va);
    }, "unsupported partial script accepted");
    bool named_refused = false;
    try { set.update(0, "INSERT DATA { GRAPH <urn:g> { <urn:z> <urn:p> <urn:o> . } }", va); }
    catch (const std::invalid_argument&) { named_refused = true; }
    catch (const std::runtime_error& e) { named_refused = std::string_view(e.what()).starts_with("line "); }
    require(named_refused, "named write accepted by fixed lane preview");
    require(set.version(0) == va && all(set.pin(0)) == old_a && all(set.pin(1)) == new_b,
            "aborted lane published or contaminated another");
    auto fresh = set.update(0, change_a, va);
    changed_receipt(fresh, va); // rollback did not leak writer permit or commit budget
    require(all(set.pin(0)) == new_a, "fresh commit after abort");
}

void scope_and_budget() {
    // Invalid lane count, sum of readers/generations/triples/bytes and
    // overflow-shaped user sizes; do not let the per-lane cap multiply.
    refused<std::invalid_argument>([] { Set set({{1,2,1,16}}); }, "single lane accepted");
    refused<std::invalid_argument>([] { Set set({{1,2,1,16},{1,2,1,16},{1,2,1,16},{1,2,1,16},{1,2,1,16}}); }, "five lanes accepted");
    refused<std::invalid_argument>([] { Set set({{5,2,1,16},{4,2,1,16}}); }, "aggregate readers");
    refused<std::invalid_argument>([] { Set set({{1,5,1,16},{1,4,1,16}}); }, "aggregate generations");
    refused<std::invalid_argument>([] { Set set({{1,2,500001,16},{1,2,500000,16}}); }, "aggregate triples");
    refused<std::invalid_argument>([] { Set set({{1,2,1,32*1024*1024+1},{1,2,1,32*1024*1024}}); }, "aggregate input bytes");
    refused<std::invalid_argument>([] { Set set({{std::numeric_limits<std::size_t>::max(),2,1,16},{1,2,1,16}}); }, "overflow readers");
    refused<std::invalid_argument>([] { Set set({{0,2,1,16},{1,2,1,16}}); }, "individual quota lower bound");
    refused<std::invalid_argument>([] { Set set({{1,1,1,16},{1,2,1,16}}); }, "individual generation lower bound");

    std::optional<Pin> orphan;
    {
        Set set({{1,2,1,std::string_view(seed_a).size()},{1,2,2,4096}});
        const auto va = seed(set, 0, seed_a);
        const auto vb = seed(set, 1, seed_b);
        refused<std::out_of_range>([&] { (void)set.version(2); }, "out-of-range lane");
        refused<std::out_of_range>([&] { (void)set.pin(2); }, "out-of-range read");
        refused<std::out_of_range>([&] { set.update(2, seed_b, vb); }, "out-of-range write");
        refused<Set::Stale>([&] { set.update(0, seed_a, vb); }, "foreign scope token");
        refused<Set::Busy>([&] { set.update(0, change_a, va); }, "lane input budget bypass");
        require(set.version(0) == va && all(set.pin(0)) == old_a, "lane 0 changed on budget refusal");
        const auto b = set.update(1, change_b, vb);
        changed_receipt(b, vb); // lane 0 cannot exhaust lane 1 quota
        require(all(set.pin(1)) == new_b, "lane 1 quota unexpectedly exhausted");
        orphan.emplace(set.pin(0));
    }
    require(orphan && all(*orphan) == old_a, "pin did not outlive graph set");

    Set capped({{1,2,1,4096},{1,2,2,4096}});
    const auto zero = capped.version(0);
    refused<Set::Busy>([&] {
        capped.update(0, "INSERT DATA { <urn:a> <urn:p> <urn:b> . <urn:c> <urn:p> <urn:d> . }", zero);
    }, "lane triple quota bypass");
    require(capped.version(0) == zero && all(capped.pin(0)).empty(), "lane triple refusal published");
    // A graph set with four fixed lanes can saturate the aggregate generation
    // bound, and all retain their own separate, strict version namespace.
    Set four({{1,2,1,1024},{1,2,1,1024},{1,2,1,1024},{1,2,1,1024}});
    require(four.size() == 4, "four fixed lanes");
}
} // namespace

int main() {
    try {
        overlapping_independent_commits(0,1);
        overlapping_independent_commits(1,0);
        cancellation_and_scope();
        scope_and_budget();
        std::cout << "PASS fixed volatile independent graph writer overlap, commit, scope, bounds and rollback\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
