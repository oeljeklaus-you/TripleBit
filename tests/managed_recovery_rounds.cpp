#include <triplebit.hpp>
#include "storage/recovery_test.hpp"
#include "cli/checkpoint_diagnostic_json.hpp"

#include <algorithm>
#include <array>
#include <barrier>
#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <functional>
#include <future>
#include <iostream>
#include <iterator>
#include <map>
#include <limits>
#include <sstream>
#include <set>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace triplebit;
using detail::RecoveryStage;
using Rows = std::vector<std::vector<std::string>>;
constexpr std::size_t workspace = 4 * 1024 * 1024;

struct FixtureDirectory {
    FixtureDirectory() {
        auto pattern = (std::filesystem::temp_directory_path() / "triplebit-recovery-XXXXXX").string();
        const char* dirname = ::mkdtemp(pattern.data());
        if (!dirname) throw std::runtime_error("cannot create recovery fixture directory");
        path = dirname;
    }
    ~FixtureDirectory() {
        std::error_code error;
        std::filesystem::remove_all(path, error);
    }
    std::filesystem::path path;
};

void check(bool passed, const std::string& label) {
    if (!passed) throw std::runtime_error(label);
}

void crash_at(RecoveryStage target, const auto& operation) {
    const auto pid = ::fork();
    if (pid < 0) throw std::runtime_error("cannot start recovery fixture worker");
    if (!pid) {
        static const auto failure_point = target;
        detail::recovery_test_hook = [](RecoveryStage observed) {
            if (observed == failure_point) ::kill(::getpid(), SIGKILL);
        };
        try { operation(); }
        catch (...) { ::_exit(2); }
        ::_exit(3);
    }
    int status = 0;
    pid_t waited;
    do { waited = ::waitpid(pid, &status, 0); } while (waited < 0 && errno == EINTR);
    check(waited == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
          "child stopped at requested durable publication boundary, status " + std::to_string(status));
}

Rows rows(const Dataset& dataset, const char* text) {
    std::istringstream input(text);
    Rows out;
    dataset.select(parse_query(input), [&](const auto& row) { out.emplace_back(row.begin(), row.end()); });
    std::sort(out.begin(), out.end());
    return out;
}

std::string literal(unsigned number) {
    return "\"00" + std::to_string(number) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
}

void run() {
    const FixtureDirectory tmp;
    const auto path = tmp.path / "dataset";
    Dataset initial(Store{});
    initial.add_graph("<urn:items>", Store{});
    initial.add_graph("<urn:empty>", Store{});
    DatasetStore::create(path, initial);

    const auto publish = [&](std::string text) {
        auto tx = DatasetStore::begin(path);
        std::istringstream request(std::move(text));
        tx.apply_sparql(request);
        tx.commit();
    };
    publish("PREFIX : <urn:> INSERT DATA { "
            "_:shared :label \"Café\"@fr . :item :revision " + literal(0) +
            " GRAPH :items { _:shared :belongs :item . :item :revision " + literal(0) + " } }");
    DatasetStore::checkpoint(path, workspace);

    // Learn only the system's opaque blank identifier; all other terms and graph names
    // in the expected result come from the fixture, not the tested recovery path.
    const auto id = rows(DatasetStore::open(path), "SELECT ?s { ?s <urn:label> \"Café\"@fr }");
    check(id.size() == 1 && id.front().front().starts_with("_:"), "expected the shared blank node");
    const auto blank = id.front().front();
    const auto verify = [&](unsigned number, const std::string& step) {
        const std::vector<std::string> graphs{"", "<urn:empty>", "<urn:items>"};
        const auto head = DatasetStore::committed_version(path);
        check(DatasetStore::list_graphs(path) == graphs, step + ": exact committed graph names");
        check(DatasetStore::verify(path) == graphs.size(), step + ": verify data and indexes");
        check(DatasetStore::committed_version(path) == head, step + ": verify did not publish");
        Rows default_rdf{{blank, "<urn:label>", "\"Café\"@fr"}, {"<urn:item>", "<urn:revision>", literal(number)}};
        Rows named_rdf{{"<urn:items>", blank, "<urn:belongs>", "<urn:item>"},
                       {"<urn:items>", "<urn:item>", "<urn:revision>", literal(number)}};
        std::sort(default_rdf.begin(), default_rdf.end());
        std::sort(named_rdf.begin(), named_rdf.end());
        const auto compare = [&](const Dataset& view, const char* mode) {
            auto phase = step + ": " + mode;
            check(rows(view, "SELECT ?s ?p ?o { ?s ?p ?o }") == default_rdf, phase + " default RDF");
            check(rows(view, "SELECT ?g ?s ?p ?o { GRAPH ?g { ?s ?p ?o } }") == named_rdf, phase + " named RDF");
            check(rows(view, "SELECT ?g { GRAPH ?g {} }") == Rows{{"<urn:empty>"}, {"<urn:items>"}}, phase + " graph inventory");
        };
        compare(DatasetStore::open(path), "eager");
        compare(DatasetStore::open_disk(path, workspace), "disk index");
    };
    verify(0, "foundation");
    for (unsigned round = 1; round <= 3; ++round) {
        const auto label = "round " + std::to_string(round);
        const auto change = [&] {
            const auto pair = [&](unsigned n) {
                const auto statement = " :item :revision " + literal(n);
                return statement + " GRAPH :items {" + statement + " }";
            };
            publish("PREFIX : <urn:> DELETE DATA {" + pair(round - 1) + " }; INSERT DATA {" + pair(round) + " }");
        };
        const auto old_head = DatasetStore::committed_version(path);
        crash_at(RecoveryStage::DatasetBeforePublish, change);
        check(DatasetStore::committed_version(path) == old_head, label + ": uncommitted catalog stays invisible");
        verify(round - 1, label + " before commit");
        crash_at(RecoveryStage::DatasetPublished, change);
        check(DatasetStore::committed_version(path) != old_head, label + ": catalog was published");
        verify(round, label + " after commit");

        const auto checkpoint = [&] { DatasetStore::checkpoint(path, workspace); };
        const bool after_publish = round % 2 == 0;
        crash_at(after_publish ? RecoveryStage::DatasetPublished : RecoveryStage::DatasetBeforePublish, checkpoint);
        check(DatasetStore::health(path).wal_segments == (after_publish ? 0 : 2), label + ": checkpoint boundary");
        verify(round, label + " interrupted checkpoint");
        check(DatasetStore::checkpoint(path, workspace) == (after_publish ? 0 : 2), label + ": checkpoint was restartable");
        DatasetStore::vacuum(path);
        verify(round, label + " after maintenance");
    }
}

void recorded_checkpoint_recovery() {
    const FixtureDirectory tmp;
    const auto path = tmp.path / "recorded-checkpoint";
    Dataset initial(Store{});
    initial.add_graph("<urn:recorded:named>", Store{});
    DatasetStore::create(path, initial);
    const auto key = [](unsigned ordinal) {
        constexpr std::string_view hex = "0123456789abcdef";
        std::string out(32, '0');
        out[30] = hex.at(ordinal / 16);
        out[31] = hex.at(ordinal % 16);
        return out;
    };
    const std::string digest(64, 'a');
    const auto submit = [&](unsigned ordinal, bool change) {
        auto tx = DatasetStore::begin(path);
        if (change) {
            std::istringstream data(R"(INSERT DATA {
                _:shared <urn:recorded:p> "first" .
                GRAPH <urn:recorded:named> { _:shared <urn:recorded:p> "named" }
            })");
            tx.apply_sparql(data);
        }
        return tx.commit_recorded(key(ordinal), digest);
    };
    using Receipt = decltype(submit(0, false));
    std::vector<Receipt> receipts;
    for (unsigned n = 0; n < 41; ++n) receipts.push_back(submit(n, n == 40));
    DatasetStore::vacuum(path);
    const auto live_pages = [&] {
        std::vector<std::filesystem::path> pages;
        for (const auto& entry : std::filesystem::directory_iterator(path))
            if (entry.path().extension() == ".tbp") pages.push_back(entry.path());
        std::sort(pages.begin(), pages.end());
        return pages;
    };
    const auto pages = live_pages();
    check(pages.size() > 1, "maintenance fixture must include multiple active receipt pages");
    const auto verify = [&](const std::string& label) {
        const auto usage = DatasetStore::write_receipt_usage(path);
        check(usage.used == receipts.size() && usage.limit == 1024,
              label + ": exact receipt capacity");
        check(usage.version == DatasetStore::committed_version(path) && DatasetStore::verify(path) == 2,
              label + ": verified recovered version and inventory");
        for (unsigned n = 0; n < receipts.size(); ++n) {
            const auto observed = DatasetStore::recorded_write(path, key(n));
            const auto& wanted = receipts[n];
            check(observed && observed->previous_version == wanted.previous_version &&
                  observed->committed_version == wanted.committed_version && observed->digest == wanted.digest &&
                  observed->changes.inserted == wanted.changes.inserted &&
                  observed->changes.deleted == wanted.changes.deleted, label + ": exact receipt " + std::to_string(n));
        }
        constexpr const char* rdf = R"(SELECT ?s { ?s <urn:recorded:p> "first" .
            GRAPH <urn:recorded:named> { ?s <urn:recorded:p> "named" } })";
        const auto eager = rows(DatasetStore::open(path), rdf);
        check(eager.size() == 1 && eager.front().front().starts_with("_:") &&
              rows(DatasetStore::open_disk(path, workspace), rdf) == eager, label + ": exact shared blank join");
        check(!DatasetStore::recorded_write(path, key(127)), label + ": unused receipt absent");
    };
    verify("baseline");
    check(DatasetStore::health(path).wal_segments == 2, "two graphs require a real checkpoint");
    const auto before = DatasetStore::committed_version(path);
    const auto checkpoint = [&] { DatasetStore::checkpoint(path, workspace); };
    crash_at(RecoveryStage::DatasetBeforePublish, checkpoint);
    check(DatasetStore::committed_version(path) == before && DatasetStore::health(path).wal_segments == 2,
          "interrupted checkpoint retains old catalog and WAL");
    verify("before checkpoint publication");
    crash_at(RecoveryStage::DatasetPublished, checkpoint);
    check(DatasetStore::committed_version(path) != before && DatasetStore::health(path).wal_segments == 0,
          "published checkpoint retained new catalog and compacted WAL");
    verify("after checkpoint publication");
    check(DatasetStore::vacuum(path) > 0 && live_pages() == pages,
          "vacuum removes retired snapshots and preserves only the original receipt pages");
    const auto reopened = DatasetStore::committed_version(path);
    const auto replay = submit(40, true);
    check(replay.committed_version == receipts.back().committed_version && DatasetStore::committed_version(path) == reopened,
          "replayed write returns original commit without publishing again");
    verify("after replay");
    receipts.push_back(submit(41, false));
    check(receipts.back().previous_version == reopened, "new recorded no-op resumes from recovered version");
    verify("after new receipt");
    std::cout << "Paged write receipts survive checkpoint interruptions, vacuum and exact replay\n";

    // An ordinary write can stage against a catalog that is subsequently
    // replaced by maintenance, even though checkpoint does not change RDF.
    {
        auto dirty = DatasetStore::begin(path);
        std::istringstream op(R"(INSERT DATA { GRAPH <urn:recorded:named> {
            <urn:maintenance> <urn:recorded:dirty> "next checkpoint" } })");
        dirty.apply_sparql(op);
        dirty.commit();
    }
    const auto late = R"(INSERT DATA { _:attempt <urn:recorded:late> "once" })";
    const auto late_query = R"(SELECT ?s { ?s <urn:recorded:late> "once" })";
    auto staged = DatasetStore::begin(path);
    std::istringstream first(late);
    staged.apply_sparql(first);
    const auto before_conflict = DatasetStore::committed_version(path);
    using Policy = DatasetStore::CheckpointPolicy;
    const auto guarded = DatasetStore::checkpoint_with_policy(path, workspace, Policy::YieldToWrites);
    const auto guarded_graph = DatasetStore::checkpoint_graph(path, "<urn:recorded:named>",
        workspace, Policy::YieldToWrites, before_conflict);
    check(guarded.deferred && guarded.timing.compacted_graphs == 0 &&
          guarded_graph.deferred && guarded_graph.timing.compacted_graphs == 0 &&
          DatasetStore::committed_version(path) == before_conflict && DatasetStore::health(path).wal_segments == 1,
          "full and graph-scoped checkpoints yield before publication to a staged managed writer");
    std::cout << "Full checkpoints yield before publication to an actual staged managed write\n";
    check(DatasetStore::checkpoint(path, workspace) == 1, "unrelated named graph checkpoints during staged write");
    const auto conflict_head = DatasetStore::committed_version(path);
    check(conflict_head != before_conflict, "checkpoint advances catalog");
    bool refused = false;
    try { staged.commit_recorded(key(42), digest); }
    catch (const std::runtime_error& error) {
        refused = std::string_view(error.what()) == "dataset transaction conflict: head changed after begin";
        if (!refused) throw;
    }
    check(refused && DatasetStore::committed_version(path) == conflict_head &&
          !DatasetStore::recorded_write(path, key(42)) && rows(DatasetStore::open(path), late_query).empty(),
          "explicit pre-publication conflict leaves no receipt or RDF");
    const auto attempt = [&] {
        auto tx = DatasetStore::begin(path);
        std::istringstream again(late);
        tx.apply_sparql(again);
        return tx.commit_recorded(key(42), digest);
    };
    const auto committed = attempt();
    const auto repeated = attempt();
    receipts.push_back(committed);
    check(committed.previous_version == conflict_head && committed.changes.inserted == 1 &&
          repeated.committed_version == committed.committed_version &&
          DatasetStore::committed_version(path) == committed.committed_version &&
          rows(DatasetStore::open(path), late_query).size() == 1,
          "an explicitly refused write can be submitted at a fresh catalog and replayed only once");
    verify("after checkpoint conflict and fresh retry");
    std::cout << "A recorded write refused by checkpoint has no effect and its fresh retry commits once\n";
}

class GatedSource : public std::streambuf {
public:
    GatedSource(std::string data, std::function<void()> begin_read)
        : data_(std::move(data)), begin_read_(std::move(begin_read)) {}
    bool entered = false;

private:
    int_type underflow() override {
        if (entered) return traits_type::eof();
        entered = true;
        // The update has already pinned HEAD, but no bytes have been parsed.
        begin_read_();
        setg(data_.data(), data_.data(), data_.data() + data_.size());
        return traits_type::to_int_type(*gptr());
    }
    std::string data_;
    std::function<void()> begin_read_;
};

void bounded_data() {
    const FixtureDirectory tmp;
    const auto path = tmp.path / "bounded";
    DatasetStore::create(path, Dataset(Store{}));
    const auto update = [&](const std::string& text) {
        std::istringstream input(text);
        return DatasetStore::update_preferring_disk_data(path, input, workspace);
    };
    const auto contents = [&] { return rows(DatasetStore::open(path), "SELECT ?s ?o { ?s <urn:value> ?o }"); };
    const auto first = update("INSERT DATA { <urn:key> <urn:value> " + literal(1) + " }");
    check(first.used_bounded_data && first.changes.inserted == 1, "ground default DATA selects bounded mode");
    const auto old_reader = DatasetStore::open_disk(path, workspace);
    const auto replacing = "DELETE DATA { <urn:key> <urn:value> " + literal(1) +
        " }; INSERT DATA { <urn:key> <urn:value> " + literal(2) + " }";
    const auto before = DatasetStore::committed_version(path);
    crash_at(RecoveryStage::DatasetBeforePublish, [&] { update(replacing); });
    check(DatasetStore::committed_version(path) == before &&
          contents() == Rows{{"<urn:key>", literal(1)}}, "unpublished bounded batch is invisible");
    crash_at(RecoveryStage::DatasetPublished, [&] { update(replacing); });
    check(contents() == Rows{{"<urn:key>", literal(2)}}, "published bounded batch fully recovers");
    check(rows(old_reader, "SELECT ?s ?o { ?s <urn:value> ?o }") == Rows{{"<urn:key>", literal(1)}},
          "old reader keeps its bounded-write snapshot");
    const auto duplicate_before = DatasetStore::committed_version(path);
    const auto duplicate = update("INSERT DATA { <urn:key> <urn:value> " + literal(2) + " }");
    check(duplicate.used_bounded_data && duplicate.changes.inserted == 0 &&
          DatasetStore::committed_version(path) == duplicate_before, "duplicate does not publish");
    bool malformed_rejected = false;
    try {
        update("DELETE DATA { <urn:key> <urn:value> " + literal(2) + " }; INSERT DATA {");
    } catch (const std::runtime_error&) { malformed_rejected = true; }
    check(malformed_rejected && DatasetStore::committed_version(path) == duplicate_before &&
          contents() == Rows{{"<urn:key>", literal(2)}}, "malformed input did not partly apply");
    bool budget_rejected = false;
    try {
        // The existing committed WAL doesn't fit at the exact minimum.
        std::istringstream tiny("INSERT DATA { <urn:too-large> <urn:value> <urn:o> }");
        DatasetStore::update_preferring_disk_data(path, tiny, 65536);
    } catch (const std::runtime_error& error) {
        budget_rejected = std::string_view(error.what()).find("budget") != std::string_view::npos;
    }
    check(budget_rejected && DatasetStore::committed_version(path) == duplicate_before &&
          contents() == Rows{{"<urn:key>", literal(2)}}, "bounded budget failure did not retry or publish");
    check(!update("INSERT DATA { GRAPH <urn:new> { <urn:g> <urn:value> <urn:o> } }").used_bounded_data,
          "implicit graph creation falls back");
    check(update("INSERT DATA { GRAPH <urn:new> { <urn:h> <urn:value> <urn:o> } }").used_bounded_data,
          "registered named graph uses bounded DATA");
    check(update("INSERT DATA { <urn:a> <urn:test> <urn:o> GRAPH <urn:new> { <urn:c> <urn:test> <urn:o> }}")
               .used_bounded_data, "registered default and named graphs share the bounded workspace");
    check(!update("INSERT DATA { _:b <urn:test> <urn:o> }").used_bounded_data, "blanks fall back");
    check(!update("INSERT { ?s <urn:where> ?o } WHERE { ?s <urn:value> ?o }").used_bounded_data, "WHERE falls back");

    std::barrier<> gate(2);
    std::array<int, 2> outcomes{};
    const auto contender = [&](unsigned n) {
        GatedSource source("INSERT DATA { <urn:writer" + std::to_string(n) + "> <urn:race> <urn:o> }",
                           [&] { gate.arrive_and_wait(); });
        try {
            std::istream input(&source);
            const auto receipt = DatasetStore::update_preferring_disk_data(path, input, workspace);
            outcomes[n] = receipt.used_bounded_data ? 1 : -1;
        } catch (const std::exception& error) {
            if (!source.entered) gate.arrive_and_drop();
            outcomes[n] = std::string(error.what()).find("dataset transaction conflict") != std::string::npos ? 2 : -1;
        }
    };
    std::thread a(contender, 0), b(contender, 1);
    a.join();
    b.join();
    std::sort(outcomes.begin(), outcomes.end());
    check(outcomes == std::array{1, 2}, "concurrent bounded requests retain the catalog conflict gate");
    check(rows(DatasetStore::open_disk(path, workspace), "SELECT ?s { ?s <urn:race> <urn:o> }").size() == 1,
          "only one conflicting write survived");
    std::cout << "Bounded managed DATA preserves recovery, read isolation and commit conflicts\n";
}
void bounded_multi_graph_data() {
    const FixtureDirectory tmp;
    const auto path = tmp.path / "bounded-multi";
    Dataset initial(Store{});
    initial.add_graph("<urn:other>", Store{});
    for (unsigned n = 0; n < 8; ++n) initial.add_graph("<urn:extra:" + std::to_string(n) + ">", Store{});
    DatasetStore::create(path, initial);
    const auto update = [&](std::string_view text, std::size_t budget = workspace) {
        std::istringstream stream{std::string(text)};
        return DatasetStore::update_preferring_disk_data(path, stream, budget);
    };
    const std::string seed = "INSERT DATA { <urn:a> <urn:p> <urn:start> GRAPH <urn:other> { <urn:b> <urn:p> <urn:start> } }";
    const auto first = update(seed);
    check(first.used_bounded_data && first.changes.inserted == 2, "two graph batch must use bounded path");
    const auto read = [](const Dataset& db) {
        return rows(db, "SELECT ?a ?b { <urn:a> <urn:p> ?a . GRAPH <urn:other> { <urn:b> <urn:p> ?b } }");
    };
    const Rows before_rows{{"<urn:start>", "<urn:start>"}}, after_rows{{"<urn:end>", "<urn:end>"}};
    const auto pinned = DatasetStore::open_disk(path, workspace);
    const auto before = DatasetStore::committed_version(path);
    const auto noop = update(seed);
    check(noop.used_bounded_data && noop.changes.inserted == 0 && DatasetStore::committed_version(path) == before,
          "multi graph duplicate must not publish");
    check(!update(seed, 65536).used_bounded_data && DatasetStore::committed_version(path) == before,
          "insufficient minimum shares retain original path");
    std::string oversized = "INSERT DATA { <urn:oversized> <urn:q> <urn:o> ";
    for (unsigned n = 0; n < 8; ++n)
        oversized += "GRAPH <urn:extra:" + std::to_string(n) + "> { <urn:oversized> <urn:q> <urn:o> } ";
    oversized += "}";
    check(!update(oversized).used_bounded_data, "more than eight graphs use original path");
    std::string at_limit = "INSERT DATA { ";
    for (unsigned n = 0; n < 8; ++n)
        at_limit += "GRAPH <urn:extra:" + std::to_string(n) + "> { <urn:at-limit> <urn:q> <urn:o> } ";
    at_limit += "}";
    const auto eight = update(at_limit);
    check(eight.used_bounded_data && eight.changes.inserted == 8, "all eight registered targets use bounded shares");
    const auto after_eight = DatasetStore::committed_version(path);
    const auto duplicates = update(at_limit);
    check(duplicates.used_bounded_data && duplicates.changes.inserted == 0 &&
          DatasetStore::committed_version(path) == after_eight, "eight target replay has no partial effects");
    check(!update(at_limit, 8 * 65536 - 1).used_bounded_data &&
          DatasetStore::committed_version(path) == after_eight, "one byte below minimum aggregate shares retains ordinary path");
    // Both graphs have committed WAL. At exactly the minimum share the
    // bounded writer may not hold its journal. It must not upgrade to eager
    // execution or publish a partially applied batch on workspace failure.
    const auto before_small_budget = DatasetStore::committed_version(path);
    const std::string shortage = "INSERT DATA { <urn:shortage> <urn:p> <urn:o> GRAPH <urn:other> { <urn:shortage> <urn:p> <urn:o> } }";
    bool insufficient = false;
    try { update(shortage, 2 * 65536); }
    catch (const std::runtime_error& e) {
        insufficient = std::string_view(e.what()).find("budget") != std::string_view::npos;
        if (!insufficient) throw;
    }
    check(insufficient && DatasetStore::committed_version(path) == before_small_budget &&
          rows(DatasetStore::open(path), "SELECT ?p { <urn:shortage> ?p <urn:o> }").empty() &&
          rows(DatasetStore::open(path), "SELECT ?p { GRAPH <urn:other> { <urn:shortage> ?p <urn:o> } }").empty(),
          "split workspace exhaustion never publishes a partial change");
    check(!update("INSERT DATA { <urn:a> <urn:q> <urn:o> GRAPH <urn:missing> { <urn:b> <urn:q> <urn:o> } }").used_bounded_data,
          "unregistered graph in multi graph batch uses original path");
    const std::string replace = "DELETE DATA { <urn:a> <urn:p> <urn:start> GRAPH <urn:other> { <urn:b> <urn:p> <urn:start> } }; "
                                "INSERT DATA { <urn:a> <urn:p> <urn:end> GRAPH <urn:other> { <urn:b> <urn:p> <urn:end> } }";
    const auto v = DatasetStore::committed_version(path);
    const auto key0 = std::string(32, '1'), key1 = std::string(32, '2');
    const auto digest0 = std::string(64, 'a'), digest1 = std::string(64, 'b');
    std::istringstream first_record(seed);
    const auto receipt0 = DatasetStore::update_recorded_at(path, first_record, key0, digest0, v, {}, workspace);
    check(receipt0.changes.inserted == 0 && receipt0.changes.deleted == 0, "seed first paged receipt");
    const auto start = DatasetStore::committed_version(path);
    const auto submit = [&] {
        std::istringstream input(replace);
        return DatasetStore::update_recorded_at(path, input, key1, digest1, start, {}, workspace);
    };
    // The candidate HEAD is staged only for the exact bounded recorded path.
    crash_at(RecoveryStage::DatasetRecordedHeadStaged, submit);
    check(DatasetStore::committed_version(path) == start && !DatasetStore::recorded_write(path, key1) &&
          read(DatasetStore::open(path)) == before_rows, "staged multi graph write and receipt are invisible");
    crash_at(RecoveryStage::DatasetPublished, submit);
    const auto committed = DatasetStore::recorded_write(path, key1);
    check(committed && committed->previous_version == start && committed->changes.inserted == 2 &&
          committed->changes.deleted == 2 && read(DatasetStore::open_disk(path, workspace)) == after_rows &&
          read(pinned) == before_rows && DatasetStore::verify(path) == 11,
          "published multi graph mutation and receipt recover atomically while old reader stays pinned");
    const auto replay = submit();
    check(replay.committed_version == committed->committed_version &&
          DatasetStore::committed_version(path) == committed->committed_version &&
          DatasetStore::write_receipt_usage(path).used == 2, "same fenced request replays exactly once");
    std::cout << "Multi-graph bounded DATA and recorded publication recover atomically\n";
}

void bounded_catalog_interleavings() {
    const FixtureDirectory tmp;
    const std::string target = "<urn:a>", other = "<urn:b>", empty = "<urn:empty>";
    const std::vector<std::string> graphs{"", target, other, empty};
    const auto create = [&](const auto& path) {
        Dataset initial(Store{});
        for (const auto& graph : {target, other, empty})
            initial.add_graph(graph, Store{});
        DatasetStore::create(path, initial);
    };
    const auto edit = [&](const auto& path, const std::string& graph, const std::string& subject) {
        auto tx = DatasetStore::begin_graph_edits(path, workspace);
        std::istringstream input(subject + " <urn:p> <urn:o> .");
        check(tx.apply(graph, input, Store::Edit::Insert) == 1 && tx.commit().inserted == 1,
              "external write committed exactly one triple");
    };
    const auto verify = [&](const auto& path, const Rows& expected, std::size_t wal) {
        const auto version = DatasetStore::committed_version(path);
        check(DatasetStore::list_graphs(path) == graphs && DatasetStore::verify(path) == graphs.size() &&
              DatasetStore::health(path).wal_segments == wal, "reopened graph roster, indexes and WAL match");
        const auto disk = DatasetStore::open_disk(path, workspace);
        const auto eager = DatasetStore::open(path);
        for (const auto* view : {&disk, &eager}) {
            check(rows(*view, "SELECT ?s ?p ?o { ?s ?p ?o }").empty(), "default graph remains empty");
            check(rows(*view, "SELECT ?g ?s ?p ?o { GRAPH ?g { ?s ?p ?o } }") == expected,
                  "only confirmed changes survive reopen");
        }
        check(DatasetStore::committed_version(path) == version, "reopen did not publish");
    };

    for (const bool raw : {false, true}) {
        const auto path = tmp.path / (raw ? "raw-checkpoint" : "bounded-checkpoint");
        create(path);
        edit(path, other, "<urn:retained>");
        const auto pinned = DatasetStore::committed_version(path);
        std::string checkpointed;
        const auto checkpoint = [&] {
            check(DatasetStore::checkpoint(path, workspace) == 1, "checkpoint only the dirty unrelated graph");
            checkpointed = DatasetStore::committed_version(path);
            check(checkpointed != pinned && DatasetStore::health(path).wal_segments == 0,
                  "unrelated checkpoint changed HEAD, not RDF");
        };
        Rows expected{{other, "<urn:retained>", "<urn:p>", "<urn:o>"}};
        if (raw) {
            auto tx = DatasetStore::begin_graph_edits(path, workspace);
            std::istringstream prepared("<urn:attempt> <urn:p> <urn:o> .");
            check(tx.apply(target, prepared, Store::Edit::Insert) == 1, "raw edit staged before checkpoint");
            checkpoint();
            check(tx.commit().inserted == 1 && DatasetStore::committed_version(path) != checkpointed,
                  "raw edit merges with a checkpoint of a different graph");
            expected.insert(expected.begin(), {target, "<urn:attempt>", "<urn:p>", "<urn:o>"});
        } else {
            GatedSource source("INSERT DATA { GRAPH <urn:a> { <urn:attempt> <urn:p> <urn:o> } }", checkpoint);
            std::istream request(&source);
            request.exceptions(std::ios::badbit);
            bool conflict = false;
            try { DatasetStore::update_preferring_disk_data(path, request, workspace); }
            catch (const std::runtime_error& error) {
                conflict = std::string_view(error.what()) == "dataset transaction conflict: head changed after begin";
                if (!conflict) throw;
            }
            check(conflict && source.entered && !checkpointed.empty() &&
                  DatasetStore::committed_version(path) == checkpointed,
                  "effective bounded DATA still rejects a changed catalog even when another graph checkpointed");
        }
        verify(path, expected, raw ? 1 : 0);
    }

    const auto path = tmp.path / "bounded-noop";
    create(path);
    std::string external;
    GatedSource source("DELETE DATA { GRAPH <urn:a> { <urn:late> <urn:p> <urn:o> } }", [&] {
        edit(path, target, "<urn:late>");
        external = DatasetStore::committed_version(path);
    });
    std::istream request(&source);
    request.exceptions(std::ios::badbit);
    const auto result = DatasetStore::update_preferring_disk_data(path, request, workspace);
    check(source.entered && !external.empty() && result.used_bounded_data &&
          result.changes.inserted == 0 && result.changes.deleted == 0 &&
          DatasetStore::committed_version(path) == external,
          "bounded no-op on the pinned graph neither consumes the newer triple nor publishes");
    verify(path, {{target, "<urn:late>", "<urn:p>", "<urn:o>"}}, 1);
    std::cout << "Bounded DATA and raw graph edits preserve their distinct catalog checkpoint and no-op semantics\n";
}

// This tiny synthetic fixture owns its parent directory. Inventory is evidence,
// not a way to identify or remove abandoned copies in an operator's directory.
void interrupted_copy_residue() {
    namespace fs = std::filesystem;
    const FixtureDirectory tmp;
    const auto parent = tmp.path / "copies";
    fs::create_directory(parent);
    const auto live = parent / "live";
    const auto backup = parent / "backup";
    const auto backup_lost_reply = parent / "backup-lost-reply";
    const auto restored = parent / "restored";
    const auto restore_lost_reply = parent / "restore-lost-reply";
    Dataset initial(Store{});
    initial.add_graph("<urn:copy:named>", Store{});
    initial.add_graph("<urn:copy:empty>", Store{});
    DatasetStore::create(live, initial);
    const std::string key(32, 'a'), absent(32, 'b'), digest(64, 'c');
    const auto initial_version = DatasetStore::committed_version(live);
    std::istringstream update(R"(INSERT DATA {
        <urn:copy:s> <urn:copy:p> "01"^^<http://www.w3.org/2001/XMLSchema#integer> .
        GRAPH <urn:copy:named> { <urn:copy:s> <urn:copy:p> "name"@en }
    })");
    const auto receipt = DatasetStore::update_recorded_at(live, update, key, digest,
                                                           initial_version, {}, workspace);
    const auto pinned = DatasetStore::committed_version(live);
    check(receipt.previous_version == initial_version && receipt.committed_version == pinned &&
          receipt.changes.inserted == 2 && receipt.changes.deleted == 0 &&
          DatasetStore::health(live).wal_segments > 0, "copy fixture has a recorded two-graph live WAL write");

    // All components are deliberately tiny; bound even this test's evidence read.
    const auto files = [&](const fs::path& path) {
        std::map<std::string, std::string> out;
        std::uintmax_t bytes = 0;
        for (const auto& entry : fs::directory_iterator(path)) {
            check(fs::is_regular_file(entry.symlink_status()), "fixture inventory is flat regular files");
            const auto size = entry.file_size();
            check(out.size() < 64 && size <= workspace - bytes, "fixture inventory byte/file bound");
            bytes += size;
            std::ifstream input(entry.path(), std::ios::binary);
            check(input.good(), "open fixture inventory component");
            std::string contents(static_cast<std::size_t>(size), '\0');
            input.read(contents.data(), static_cast<std::streamsize>(size));
            check(input && input.peek() == std::char_traits<char>::eof(), "read exact fixture inventory component");
            out.emplace(entry.path().filename().string(), std::move(contents));
        }
        return out;
    };
    const auto inventory = [&] {
        std::set<fs::path> entries;
        for (const auto& entry : fs::directory_iterator(parent)) entries.insert(entry.path());
        return entries;
    };
    const auto source_files = files(live);
    const auto verify_receipt = [&](const auto& observed) {
        check(observed && observed->digest == receipt.digest &&
              observed->previous_version == receipt.previous_version &&
              observed->committed_version == receipt.committed_version &&
              observed->changes.inserted == 2 && observed->changes.deleted == 0,
              "copy retains the exact original recorded receipt");
    };
    const auto verify_live = [&](const fs::path& path) {
        check(DatasetStore::verify(path) == 3 &&
              DatasetStore::list_graphs(path) ==
                  std::vector<std::string>{"", "<urn:copy:empty>", "<urn:copy:named>"},
              "copy preserves exact graph roster including empty graph");
        const Rows expected_default{{"<urn:copy:s>", "<urn:copy:p>",
                                     "\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>"}};
        const Rows expected_named{{"<urn:copy:named>", "<urn:copy:s>", "<urn:copy:p>", "\"name\"@en"}};
        for (const bool disk : {false, true}) {
            auto view = disk ? DatasetStore::open_disk(path, workspace) : DatasetStore::open(path);
            check(rows(view, "SELECT ?s ?p ?o { ?s ?p ?o }") == expected_default &&
                  rows(view, "SELECT ?g ?s ?p ?o { GRAPH ?g { ?s ?p ?o } }") == expected_named,
                  "copy retains whole exact RDF in eager and disk mode");
        }
        verify_receipt(DatasetStore::recorded_write(path, key));
        check(DatasetStore::write_receipt_usage(path).used == 1 &&
              !DatasetStore::recorded_write(path, absent), "copy receipt inventory exact");
    };
    const auto unchanged_source = [&] {
        verify_live(live);
        check(DatasetStore::committed_version(live) == pinned && files(live) == source_files,
              "copy crash or retry leaves source HEAD and every component byte unchanged");
    };

    using FileInventory = decltype(files(live));
    std::map<fs::path, FileInventory> residues;
    const auto before_publish = [&](const fs::path& target, const auto& operation, const char* label) {
        const auto before = inventory();
        crash_at(RecoveryStage::DatasetCopyBeforePublish, operation);
        const auto after = inventory();
        check(!fs::exists(target) && std::includes(after.begin(), after.end(), before.begin(), before.end()) &&
              after.size() == before.size() + 1, "pre-publication crash leaves only one new private entry");
        std::vector<fs::path> added;
        std::set_difference(after.begin(), after.end(), before.begin(), before.end(), std::back_inserter(added));
        const auto& stage = added.at(0);
        check(stage.filename().string().starts_with(".triplebit-copy-") &&
              fs::is_directory(fs::symlink_status(stage)), "new private stage in owned fixture parent");
        auto staged = files(stage);
        std::uintmax_t bytes = 0;
        for (const auto& [name, content] : staged) bytes += content.size();
        check(!staged.empty() && bytes > 0, "crashed synthetic stage retains payload");
        std::cout << label << ": " << staged.size() << " private files, " << bytes
                  << " logical file bytes; destination absent\n";
        residues.emplace(stage, std::move(staged));
    };
    const auto unchanged_residues = [&] {
        for (const auto& [stage, expected] : residues)
            check(files(stage) == expected, "subsequent copy never changes previous private stage");
    };
    const auto exactly_target_added = [&](std::set<fs::path> before, const fs::path& target) {
        check(before.insert(target).second && inventory() == before,
              "published copy adds only final target; no extra private stage");
        unchanged_residues();
    };

    before_publish(backup, [&] { (void)DatasetStore::backup_with_archive_id(live, backup, pinned); },
                   "SIGKILL before backup rename");
    unchanged_source();
    auto before = inventory();
    const auto saved = DatasetStore::backup_with_archive_id(live, backup, pinned);
    exactly_target_added(before, backup);
    check(saved.source_version == pinned && saved.graphs == 3, "retry returns pinned backup receipt");
    const auto archive_files = files(backup);
    const auto verify_archive = [&](const fs::path& path, const std::string& id) {
        const auto report = DatasetStore::verify_backup_receipt_usage(path, id);
        check(report.archive.archive_id == id && report.archive.graphs == 3 && report.used == 1,
              "published archive verification and receipt inventory exact");
        verify_receipt(DatasetStore::backup_recorded_write(path, id, key));
        check(!DatasetStore::backup_recorded_write(path, id, absent), "archive absent receipt");
    };
    verify_archive(backup, saved.archive_id);
    before = inventory();
    crash_at(RecoveryStage::DatasetCopyPublished, [&] {
        (void)DatasetStore::backup_with_archive_id(live, backup_lost_reply, pinned);
    });
    exactly_target_added(before, backup_lost_reply);
    const auto recovered = DatasetStore::verify_backup_archive(backup_lost_reply);
    check(recovered.archive_id != saved.archive_id, "separate backup publication has a distinct archive ID");
    verify_archive(backup_lost_reply, recovered.archive_id);
    const auto recovered_archive_files = files(backup_lost_reply);
    // This post-publication, lost-reply backup must itself restore correctly.
    before = inventory();
    const auto lost_reply_check = parent / "backup-lost-reply-restored";
    const auto recovered_restore = DatasetStore::restore_with_receipt(backup_lost_reply, lost_reply_check,
                                                                      recovered.archive_id);
    exactly_target_added(before, lost_reply_check);
    check(recovered_restore.restored_version == DatasetStore::committed_version(lost_reply_check),
          "lost-reply archive restores a new exact catalog");
    verify_live(lost_reply_check);
    check(files(backup_lost_reply) == recovered_archive_files, "lost-reply archive remains byte-exact");
    unchanged_source();

    before_publish(restored, [&] { (void)DatasetStore::restore_with_receipt(backup, restored, saved.archive_id); },
                   "SIGKILL before restore rename");
    check(files(backup) == archive_files, "pre-publication restore crash leaves archive unchanged");
    before = inventory();
    const auto retry = DatasetStore::restore_with_receipt(backup, restored, saved.archive_id);
    exactly_target_added(before, restored);
    check(retry.archive_id == saved.archive_id && retry.graphs == 3 &&
          retry.restored_version == DatasetStore::committed_version(restored) && retry.restored_version != pinned,
          "same-target restore retry returns exact new catalog receipt");
    verify_live(restored);
    before = inventory();
    crash_at(RecoveryStage::DatasetCopyPublished, [&] {
        (void)DatasetStore::restore_with_receipt(backup, restore_lost_reply, saved.archive_id);
    });
    exactly_target_added(before, restore_lost_reply);
    check(DatasetStore::committed_version(restore_lost_reply) != retry.restored_version,
          "lost-reply restore publishes separate new catalog");
    verify_live(restore_lost_reply);
    check(files(backup) == archive_files && residues.size() == 2, "copy inputs and both private residues preserved");
    unchanged_source();
    std::cout << "Backup and restore before/after publication SIGKILL: exact retry, RDF, receipts and inventory\n";
}

void backup_during_recorded_writes() {
    const FixtureDirectory tmp;
    const auto live = tmp.path / "live";
    const auto archive = tmp.path / "archive";
    const auto restored = tmp.path / "restored";
    Dataset initial(Store{});
    initial.add_graph("<urn:backup:named>", Store{});
    initial.add_graph("<urn:backup:empty>", Store{});
    DatasetStore::create(live, initial);

    const auto key = [](unsigned n) {
        auto decimal = std::to_string(n);
        return std::string(32 - decimal.size(), '0') + decimal;
    };
    const std::string digest(64, 'a');
    const auto submit = [&](unsigned n, std::string_view update) {
        auto tx = DatasetStore::begin(live);
        if (!update.empty()) {
            std::istringstream request{std::string(update)};
            tx.apply_sparql(request);
        }
        return tx.commit_recorded(key(n), digest);
    };
    constexpr auto update = R"(INSERT DATA {
        <urn:base> <urn:backup:p> <urn:base> .
        GRAPH <urn:backup:named> { <urn:base> <urn:backup:p> <urn:base> }
    })";
    std::vector<DatasetStore::RecordedWrite> receipts;
    for (unsigned n = 0; n < 41; ++n) receipts.push_back(submit(n, n == 40 ? update : ""));
    DatasetStore::vacuum(live);
    const auto pinned = DatasetStore::committed_version(live);
    const auto receipt_pages = [&] {
        std::vector<std::filesystem::path> out;
        for (const auto& entry : std::filesystem::directory_iterator(live))
            if (entry.path().extension() == ".tbp") out.push_back(entry.path());
        return out;
    }();
    check(receipt_pages.size() > 1, "backup fixture must copy paged receipts");
    check(DatasetStore::health(live).wal_segments > 0, "backup fixture must pin live WAL");

    using Phase = DatasetStore::DatasetCopyProgress::Phase;
    std::exception_ptr concurrent_failure;
    std::vector<Phase> phases;
    const auto saved = DatasetStore::backup_with_archive_id(live, archive, pinned, [&](const auto& event) {
        phases.push_back(event.phase);
        if (event.phase != Phase::Started) return;
        // The backup has pinned HEAD but has not read its receipt pages or graph data.
        // Use a separate thread and no sleeps or filesystem speed assumptions.
        // Report exceptions after backup: progress observers are deliberately advisory.
        try {
            std::async(std::launch::async, [&] {
                check(!std::filesystem::exists(archive), "archive is not published at Started");
                const auto added = submit(41, R"(INSERT DATA {
                    <urn:later> <urn:backup:p> <urn:later> .
                    GRAPH <urn:backup:named> { <urn:later> <urn:backup:p> <urn:later> }
                })");
                check(added.previous_version == pinned && added.changes.inserted == 2,
                      "one whole two-graph write committed while the backup is pinned");
                check(DatasetStore::checkpoint(live, workspace) == 2 &&
                      DatasetStore::health(live).wal_segments == 0,
                      "live checkpoint independently retires both old WAL chains");
                const auto gc = DatasetStore::vacuum_with_policy(
                    live, DatasetStore::VacuumPolicy::VerifyBeforeExclusiveLocks);
                check(gc.deferred && gc.removed_files == 0,
                      "vacuum must not reclaim components while backup holds a reader");
                for (const auto& page : receipt_pages)
                    check(std::filesystem::exists(page), "pinned receipt page survives concurrent vacuum");
            }).get();
        } catch (...) {
            concurrent_failure = std::current_exception();
        }
    });
    if (concurrent_failure) std::rethrow_exception(concurrent_failure);
    check(phases == std::vector<Phase>{Phase::Started, Phase::GraphCopied, Phase::GraphCopied,
                                      Phase::GraphCopied, Phase::Publishing, Phase::Complete},
          "backup publication followed the pinned generation copy");
    check(saved.source_version == pinned && saved.graphs == 3 &&
          DatasetStore::committed_version(live) != pinned,
          "backup receipt names the original source version, not the newer one");
    const auto inventory = DatasetStore::verify_backup_receipt_usage(archive, saved.archive_id);
    check(inventory.used == receipts.size() && inventory.archive.graphs == 3,
          "archive captures exactly the pinned receipt and graph inventory");

    const auto freed = DatasetStore::vacuum_with_policy(
        live, DatasetStore::VacuumPolicy::VerifyBeforeExclusiveLocks);
    check(!freed.deferred && freed.removed_files > 0, "retired components are reclaimable after backup");
    const auto receipt = DatasetStore::restore_with_receipt(archive, restored, saved.archive_id);
    check(receipt.archive_id == saved.archive_id && receipt.graphs == 3 && receipt.restored_version != pinned &&
          receipt.restored_version == DatasetStore::committed_version(restored),
          "restore publishes a new exact generation for the pinned archive");
    check(DatasetStore::list_graphs(restored) ==
              std::vector<std::string>{"", "<urn:backup:empty>", "<urn:backup:named>"} &&
          DatasetStore::verify(restored) == 3, "restore includes the registered empty graph");
    const auto check_rdf = [&](const auto& folder, bool has_later) {
        Rows expected{{"<urn:base>"}};
        if (has_later) expected.push_back({"<urn:later>"});
        auto db = DatasetStore::open_disk(folder, workspace);
        check(rows(db, "SELECT ?s { ?s <urn:backup:p> ?o }") == expected, "exact default RDF");
        check(rows(db, "SELECT ?s { GRAPH <urn:backup:named> { ?s <urn:backup:p> ?o } }") == expected,
              "exact named RDF");
    };
    check_rdf(live, true);
    check_rdf(restored, false);
    for (unsigned n = 0; n < receipts.size(); ++n) {
        const auto found = DatasetStore::recorded_write(restored, key(n));
        const auto& expected = receipts[n];
        check(found && found->digest == expected.digest && found->previous_version == expected.previous_version &&
              found->committed_version == expected.committed_version &&
              found->changes.inserted == expected.changes.inserted &&
              found->changes.deleted == expected.changes.deleted, "original receipt survives exactly");
    }
    check(!DatasetStore::recorded_write(restored, key(41)) && DatasetStore::recorded_write(live, key(41)),
          "post-pin receipt belongs only to the still-live dataset");
    std::cout << "Pinned live backup survives a recorded write, checkpoint and deferred vacuum\n";
}

void wal_compaction_receipt_after_rebase() {
    const FixtureDirectory tmp;
    const auto source = tmp.path / "live";
    DatasetStore::create(source, Dataset(Store{}));
    const auto insert = [](const auto& path, const char* update) {
        auto tx = DatasetStore::begin(path);
        std::istringstream input(update);
        tx.apply_sparql(input);
        tx.commit();
        return DatasetStore::committed_version(path);
    };
    insert(source, "INSERT DATA { <urn:base> <urn:p> <urn:o> }");
    const auto captured = insert(source, "INSERT DATA { <urn:second> <urn:p> <urn:o> }");
    static thread_local const std::filesystem::path* target = nullptr;
    static thread_local std::string after_writer;
    after_writer.clear();
    target = &source;
    // Reset even on a failing test so later recovery tests cannot inherit a hook.
    struct Reset {
        ~Reset() { detail::recovery_test_hook = nullptr; target = nullptr; }
    } reset;
    detail::recovery_test_hook = [](RecoveryStage phase) {
        if (phase != RecoveryStage::DatasetWalCompactionStaged) return;
        after_writer = std::async(std::launch::async, [live = *target] {
            auto tx = DatasetStore::begin(live);
            std::istringstream request("INSERT DATA { <urn:concurrent> <urn:p> <urn:o> }");
            tx.apply_sparql(request);
            tx.commit();
            return DatasetStore::committed_version(live);
        }).get();
    };
    const auto receipt = DatasetStore::compact_wal_with_receipt(source, 2, workspace, false);
    check(receipt && !after_writer.empty() && after_writer != captured, "a write advanced HEAD during staging");
    check(receipt->captured_version == captured && receipt->previous_version == after_writer &&
          receipt->committed_version == DatasetStore::committed_version(source) &&
          receipt->committed_version != receipt->previous_version && receipt->compacted_graphs == 1 &&
          receipt->preserved_tail_segments == 1, "receipt names the actual rebase and durable new catalog");
    check(DatasetStore::verify(source) == 1 &&
          rows(DatasetStore::open_disk(source, workspace), "SELECT ?s { ?s <urn:p> <urn:o> }") ==
              Rows{{"<urn:base>"}, {"<urn:concurrent>"}, {"<urn:second>"}},
          "new catalog contains the captured RDF and the preserved concurrent write");
    std::cout << "WAL compaction receipt names each version across a compatible rebase\n";
}

void checkpoint_diagnostic_pipe_budget() {
    using namespace triplebit::detail;
    CheckpointDiagnostic trace;
    const auto max = std::numeric_limits<std::uint64_t>::max();
    trace.total_ns = max;
    trace.attempts = trace.staged_graphs = trace.replay_operations = max;
    trace.examined_changes = trace.effective_changes = trace.spill_graphs = max;
    for (std::size_t phase = 0; phase < checkpoint_phase_names.size(); ++phase) {
        trace.phase = static_cast<CheckpointDiagnosticPhase>(phase);
        trace.elapsed_ns.fill(0);
        trace.elapsed_ns[phase] = max / 2;
        trace.elapsed_ns[(phase + 1) % checkpoint_phase_names.size()] = max - max / 2;
        const auto full = checkpoint_diagnostic_json(trace, 4096);
        const auto compact = checkpoint_diagnostic_json(trace, 512);
        const auto current = std::string("\"") + std::string(checkpoint_phase_names[phase]) +
            "\":" + std::to_string(max / 2);
        check(full.size() > 512 && full.size() <= 4096 && full.back() == '\n' &&
              full.find("detail_truncated") == std::string::npos &&
              full.find(current) != std::string::npos,
              "full checkpoint diagnostic retains prior schema");
        check(!compact.empty() && compact.size() <= 512 && compact.back() == '\n' &&
              std::count(compact.begin(), compact.end(), '\n') == 1 &&
              compact.find("\"detail_truncated\":true") != std::string::npos &&
              compact.find(current) != std::string::npos &&
              compact.find("\"other_phases\":" + std::to_string(max - max / 2)) != std::string::npos,
              "maximal compact checkpoint diagnostic fits POSIX minimum atomic pipe record");
        check(checkpoint_diagnostic_json(trace, compact.size() - 1).empty(),
              "too-small pipe budget refuses whole advisory line");
    }
    trace.phase = CheckpointDiagnosticPhase::Prepare;
    trace.total_ns = 0;
    trace.elapsed_ns.fill(0);
    check(checkpoint_diagnostic_json(trace, 512).find("\"other_phases\":0") != std::string::npos,
          "zero-elapsed prepare phase remains valid");
}

void checkpoint_cooperative_publication_boundary() {
    const FixtureDirectory tmp;
    const auto source = tmp.path / "live";
    Dataset initial(Store{});
    initial.add_graph("<urn:checkpoint:named>", Store{});
    DatasetStore::create(source, initial);

    {
        auto tx = DatasetStore::begin(source);
        std::istringstream input(R"(INSERT DATA {
            <urn:row> <urn:p> <urn:default> .
            GRAPH <urn:checkpoint:named> { <urn:row> <urn:p> <urn:named> }
        })");
        tx.apply_sparql(input);
        tx.commit();
    }
    const auto pinned = DatasetStore::committed_version(source);
    const auto components = [&] {
        std::vector<std::string> names;
        for (const auto& f : std::filesystem::directory_iterator(source))
            if (f.path().extension() == ".tb" || f.path().extension() == ".txn")
                names.push_back(f.path().filename().string());
        std::sort(names.begin(), names.end());
        return names;
    };
    const auto before = components();
    using Phase = DatasetStore::CheckpointProgress::Phase;
    // Pin the old catalog and capture every directory entry, not just final
    // component names: cancelled encoding must reclaim its private temp too.
    const auto old_view = DatasetStore::open_disk(source, workspace);
    const auto entries = [&] {
        std::vector<std::string> names;
        for (const auto& f : std::filesystem::directory_iterator(source))
            names.push_back(f.path().filename().string());
        std::sort(names.begin(), names.end());
        return names;
    };
    const auto original_entries = entries();
    const auto head_bytes = [&] {
        std::ifstream head(source / "HEAD", std::ios::binary);
        check(static_cast<bool>(head), "read committed HEAD");
        std::ostringstream bytes;
        bytes << head.rdbuf();
        return bytes.str();
    };
    const auto original_head = head_bytes();
    const auto catalog_bytes = [&] {
        std::map<std::string, std::string> result;
        for (const auto& f : std::filesystem::directory_iterator(source)) {
            if (!f.is_regular_file()) continue;
            std::ifstream file(f.path(), std::ios::binary);
            check(static_cast<bool>(file), "read private fixture catalog component");
            std::ostringstream bytes;
            bytes << file.rdbuf();
            result.emplace(f.path().filename().string(), bytes.str());
        }
        return result;
    };
    const auto original_bytes = catalog_bytes();
    using DiagnosticPhase = detail::CheckpointDiagnosticPhase;
    detail::CheckpointDiagnostic replay_trace;
    std::stop_source replay_stop;
    bool replay_seen = false, replay_cancelled = false;
    {
        const detail::CheckpointDiagnosticScope scope(&replay_trace);
        static thread_local std::stop_source* stop_at_refill = nullptr;
        static thread_local bool* saw_refill = nullptr;
        stop_at_refill = &replay_stop;
        saw_refill = &replay_seen;
        struct ResetReplay {
            ~ResetReplay() {
                detail::recovery_test_hook = nullptr;
                stop_at_refill = nullptr;
                saw_refill = nullptr;
            }
        } reset;
        detail::recovery_test_hook = [](RecoveryStage stage) {
            if (stage == RecoveryStage::WalReplayPayloadRefill) {
                *saw_refill = true;
                stop_at_refill->request_stop();
            }
        };
        try {
            DatasetStore::checkpoint_interruptible(source, workspace, DatasetStore::CheckpointPolicy::EnsureProgress,
                pinned, {}, {}, {}, replay_stop.get_token());
        } catch (const std::runtime_error& error) {
            if (std::string_view(error.what()) != "query cancelled") throw;
            replay_cancelled = true;
        }
        replay_trace.finish();
    }
    check(replay_seen && replay_cancelled && replay_trace.phase == DiagnosticPhase::GraphOpenReplay &&
          replay_trace.attempts == 1 && replay_trace.staged_graphs == 0 && replay_trace.replay_operations == 0 &&
          catalog_bytes() == original_bytes && entries() == original_entries,
          "interrupted replay diagnostic identifies the phase without changing any catalog bytes");
    detail::CheckpointDiagnostic encode_trace;
    std::stop_source during;
    bool saw_chunk = false, mid_cancelled = false, staged = false, published = false;
    {
        const detail::CheckpointDiagnosticScope scope(&encode_trace);
        static thread_local std::stop_source* mid_stop = nullptr;
        static thread_local bool* mid_seen = nullptr;
        mid_stop = &during;
        mid_seen = &saw_chunk;
        struct ResetMid {
            ~ResetMid() { detail::recovery_test_hook = nullptr; mid_stop = nullptr; mid_seen = nullptr; }
        } reset;
        // Existing private bounded encoding hook, after first generated chunk
        // and before any staged-file sync or publication. It is only reached
        // with a real stoppable token, so the formerly missing propagation
        // deterministically fails this regression even for a tiny fixture.
        detail::recovery_test_hook = [](RecoveryStage stage) {
            if (stage == RecoveryStage::DatasetCopyWalCheckpoint) {
                *mid_seen = true;
                mid_stop->request_stop();
            }
        };
        try {
            DatasetStore::checkpoint_interruptible(source, workspace, DatasetStore::CheckpointPolicy::EnsureProgress,
                pinned, {}, {}, [&](const auto& event) {
                    if (event.phase == Phase::GraphStaged) staged = true;
                    if (event.phase == Phase::Publishing || event.phase == Phase::Complete) published = true;
                }, during.get_token());
        } catch (const std::runtime_error& error) {
            if (std::string_view(error.what()) != "query cancelled") throw;
            mid_cancelled = true;
        }
        encode_trace.finish();
    }
    check(saw_chunk && mid_cancelled && !staged && !published &&
          encode_trace.phase == DiagnosticPhase::MatrixMerge && encode_trace.attempts == 1 &&
          encode_trace.staged_graphs == 0 && encode_trace.replay_operations == 1 &&
          encode_trace.examined_changes == 1 && encode_trace.effective_changes == 1 &&
          encode_trace.spill_graphs == 0 && catalog_bytes() == original_bytes &&
          entries() == original_entries && head_bytes() == original_head &&
          DatasetStore::committed_version(source) == pinned && DatasetStore::health(source).wal_segments == 2,
          "cancelled bounded encoding must stop before staging, reclaim temp and keep exact HEAD");
    check(rows(old_view, "SELECT ?o { <urn:row> <urn:p> ?o }") == Rows{{"<urn:default>"}} &&
          rows(old_view, "SELECT ?o { GRAPH <urn:checkpoint:named> { <urn:row> <urn:p> ?o } }") == Rows{{"<urn:named>"}},
          "old pinned view remains exact after cancelled encoding");
    std::stop_source early;
    bool ready = false, completed = false, cancelled = false;
    try {
        DatasetStore::checkpoint_interruptible(source, workspace, DatasetStore::CheckpointPolicy::EnsureProgress,
            pinned, {}, {}, [&](const auto& event) {
                if (event.phase == Phase::Publishing) {
                    ready = event.staged_graphs == 2 && components().size() == before.size() + 2;
                    early.request_stop();
                }
                if (event.phase == Phase::Complete) completed = true;
            }, early.get_token());
    } catch (const std::runtime_error& error) {
        if (std::string_view(error.what()) != "query cancelled") throw;
        cancelled = true;
    }
    check(ready && cancelled && !completed && components() == before &&
          DatasetStore::committed_version(source) == pinned && DatasetStore::health(source).wal_segments == 2,
          "cancellation after staging but before head must reclaim only unpublished files");
    std::stop_source late;
    static thread_local std::stop_source* after_commit = nullptr;
    after_commit = &late;
    struct Reset {
        ~Reset() { detail::recovery_test_hook = nullptr; after_commit = nullptr; }
    } reset;
    detail::recovery_test_hook = [](RecoveryStage stage) {
        if (stage == RecoveryStage::DatasetPublished) after_commit->request_stop();
    };
    const auto result = DatasetStore::checkpoint_interruptible(source, workspace,
        DatasetStore::CheckpointPolicy::EnsureProgress, pinned, {}, {}, {}, late.get_token());
    const auto current = DatasetStore::committed_version(source);
    check(late.stop_requested() && !result.deferred && result.timing.compacted_graphs == 2 &&
          current != pinned && DatasetStore::verify(source) == 2 && DatasetStore::health(source).wal_segments == 0,
          "late cancellation must preserve the successful durable checkpoint outcome");
    const auto view = DatasetStore::open_disk(source, workspace);
    check(rows(view, "SELECT ?o { <urn:row> <urn:p> ?o }") == Rows{{"<urn:default>"}} &&
          rows(view, "SELECT ?o { GRAPH <urn:checkpoint:named> { <urn:row> <urn:p> ?o } }") == Rows{{"<urn:named>"}},
          "reopened scoped RDF is unchanged after the retry");
    check(rows(old_view, "SELECT ?o { <urn:row> <urn:p> ?o }") == Rows{{"<urn:default>"}} &&
          rows(old_view, "SELECT ?o { GRAPH <urn:checkpoint:named> { <urn:row> <urn:p> ?o } }") == Rows{{"<urn:named>"}},
          "old pin still exact after successful retry");
    std::cout << "Checkpoint cancellation during bounded encoding and at publication boundary verified\n";
}

void checkpoint_large_canonical_wal_preserves_old_pin() {
    const FixtureDirectory tmp;
    const auto source = tmp.path / "bulk";
    DatasetStore::create(source, Dataset(Store{}));
    // One >16 MiB physical canonical batch, followed by a small update.
    const auto value = "\"" + std::string(2300, 'x') + "\"";
    Rows expected;
    {
        auto tx = DatasetStore::begin_graph_edits(source, 64 * 1024 * 1024);
        std::ostringstream data;
        for (unsigned i = 0; i < 8192; ++i) {
            const auto subject = "<urn:checkpoint:bulk-subject:" + std::to_string(i) + ">";
            data << subject << " <urn:checkpoint:predicate> " << value << " .\n";
            expected.push_back({subject, value});
        }
        std::istringstream input(data.str());
        tx.apply("", input, Store::Edit::Insert);
        check(tx.commit().inserted == expected.size(), "large checkpoint WAL inserted exactly");
    }
    bool large_batch = false;
    for (const auto& f : std::filesystem::directory_iterator(source))
        if (f.path().extension() == ".txn" && f.file_size() > 16 * 1024 * 1024 + 1024) large_batch = true;
    check(large_batch, "fixture contains large canonical WAL");
    {
        auto tx = DatasetStore::begin_graph_edits(source, 64 * 1024 * 1024);
        std::istringstream deleted("<urn:checkpoint:bulk-subject:7> <urn:checkpoint:predicate> " + value + " .\n");
        std::istringstream inserted("<urn:checkpoint:bulk-subject:7> <urn:checkpoint:predicate> <urn:checkpoint:replacement> .\n");
        tx.apply("", deleted, Store::Edit::Delete);
        tx.apply("", inserted, Store::Edit::Insert);
        const auto result = tx.commit();
        check(result.deleted == 1 && result.inserted == 1, "small checkpoint WAL tail exact");
    }
    expected[7][1] = "<urn:checkpoint:replacement>";
    std::sort(expected.begin(), expected.end());
    constexpr auto query = "SELECT ?s ?o { ?s <urn:checkpoint:predicate> ?o }";
    const auto version = DatasetStore::committed_version(source);
    const auto pinned = DatasetStore::open_disk(source, 64 * 1024 * 1024);
    check(rows(pinned, query) == expected, "large live canonical WAL exact pinned bag");
    const auto result = DatasetStore::checkpoint_at(source, version, 64 * 1024 * 1024);
    check(result.compacted_graphs == 1 && DatasetStore::committed_version(source) != version &&
          DatasetStore::health(source).wal_segments == 0 && DatasetStore::verify(source) == 1,
          "large canonical checkpoint publishes only fully checked new catalog");
    check(rows(DatasetStore::open_disk(source, 64 * 1024 * 1024), query) == expected &&
          rows(DatasetStore::open(source), query) == expected && rows(pinned, query) == expected,
          "large canonical checkpoint preserves exact eager/disk and old pinned RDF");
    std::cout << "Large canonical bounded checkpoint: exact bulk and small WAL tail, new and old pin\n";
}

// Test-only subprocess entry point used by the synthetic loopback harness.
// Reject other paths and confirm that the selected catalog is our synthetic fixture.
[[noreturn]] void interrupt_maintenance_fixture(const std::filesystem::path& path) {
    const auto parent = path.parent_path();
    check(path == std::filesystem::canonical(path) &&
          path.filename() == "maintenance" &&
          parent.filename().string().starts_with("triplebit-managed-maintenance-"),
          "checkpoint interruption requires an isolated maintenance fixture");
    std::ifstream guard(parent / "fixture-owner");
    std::string guard_text;
    std::getline(guard, guard_text);
    check(guard_text == "triplebit synthetic maintenance fixture v1", "missing synthetic fixture guard");
    check(DatasetStore::list_graphs(path) ==
          std::vector<std::string>{"", "<urn:mix:hot>", "<urn:mix:registered-empty>"},
          "unexpected maintenance fixture graph roster");

    detail::recovery_test_hook = [](RecoveryStage observed) {
        if (observed != RecoveryStage::DatasetBeforePublish) return;
        std::cout << "Checkpoint reached synced catalog before publication" << std::endl;
        if (::kill(::getpid(), SIGKILL) != 0) ::_exit(5);
    };
    DatasetStore::checkpoint(path, 64 * 1024 * 1024);
    throw std::runtime_error("fixture checkpoint did not reach publication");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 3 && std::string_view(argv[1]) == "--interrupt-maintenance-fixture")
            interrupt_maintenance_fixture(argv[2]);
        if (argc == 2 && std::string_view(argv[1]) == "--copy-residue-only") {
            interrupted_copy_residue();
            return 0;
        }
        check(argc == 1, "unexpected managed recovery test arguments");
        run();
        recorded_checkpoint_recovery();
        bounded_data();
        bounded_multi_graph_data();
        bounded_catalog_interleavings();
        backup_during_recorded_writes();
        interrupted_copy_residue();
        wal_compaction_receipt_after_rebase();
        checkpoint_diagnostic_pipe_budget();
        checkpoint_cooperative_publication_boundary();
        checkpoint_large_canonical_wal_preserves_old_pin();
    }
    catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    std::cout << "Repeated managed recovery: 3 rounds, 9 interruptions, whole dataset verified\n";
}
