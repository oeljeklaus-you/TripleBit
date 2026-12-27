#include <triplebit.hpp>
#include <triplebit_search.hpp>
#include "sparql/syntax.hpp"
#include "rdf/rdf_value.hpp"
#include "storage/recovery_test.hpp"
#include "storage/ordered_probe_test.hpp"
#include "storage/checksum.hpp"
#include "storage/checkpoint_order.hpp"
#include "storage/checkpoint_diagnostic.hpp"
#include "storage/replay_term_cache.hpp"
#include "storage/wal_dictionary.hpp"
#include "storage/wal_changes.hpp"
#include "cli/export_file.hpp"

#include "query/parallel/query_workers.hpp"
#include "query/path_test.hpp"

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <latch>
#include <list>
#include <array>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <deque>
#include <filesystem>
#include <fstream>
#include <future>
#include <iostream>
#include <iterator>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <sstream>
#include <thread>
#include <stdexcept>
#include <sys/wait.h>
#include <unistd.h>

namespace {

using Rows = std::vector<std::vector<std::string>>;
using Triple = std::array<std::string, 3>;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

// The storage format uses reflected IEEE CRC-32, not CRC32C. Compare
// against an independent bit-at-a-time reference, including unaligned
// starts and chunk boundaries across the slicing table.
void storage_crc_compatibility() {
    using triplebit::detail::Checksum;
    const auto reference = [](const std::uint8_t* data, std::size_t count) {
        std::uint32_t crc = 0xffffffffU;
        for (std::size_t i = 0; i < count; ++i) {
            crc ^= data[i];
            for (int bit = 0; bit < 8; ++bit)
                crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320U : 0U);
        }
        return ~crc;
    };
    Checksum known;
    known.update("123456789", 9);
    require(known.value() == 0xcbf43926U, "IEEE CRC-32 known vector");
    std::mt19937 random(12345);
    std::vector<std::uint8_t> bytes(1024*1024);
    for (auto& value : bytes) value = static_cast<std::uint8_t>(random());
    for (std::size_t offset = 0; offset < 16; ++offset) {
        for (std::size_t n = 0; n < 257; ++n) {
            Checksum checksum;
            checksum.update(bytes.data()+offset, n);
            require(checksum.value() == reference(bytes.data()+offset,n), "CRC exact at unaligned offset and short size");
        }
    }
    const auto expect = reference(bytes.data(),bytes.size());
    for (unsigned round = 0; round < 32; ++round) {
        Checksum checksum;
        for (std::size_t offset = 0; offset < bytes.size();) {
            const auto n = std::min<std::size_t>(bytes.size()-offset, 1+random()%32768);
            checksum.update(bytes.data()+offset, n);
            checksum.update(nullptr, 0);
            offset += n;
        }
        require(checksum.value() == expect, "CRC exact under arbitrary chunking");
    }
    std::cout << "Portable IEEE CRC-32 matches scalar reference, known vector and arbitrary chunking\n";
}

template <class Error = std::runtime_error, class Function>
void require_error(Function action, const char* message) {
    try {
        action();
    } catch (const Error&) {
        return;
    }
    throw std::runtime_error(message);
}

void crash_at(triplebit::detail::RecoveryStage stage, const auto& action) {
    using triplebit::detail::RecoveryStage;
    const auto pid = ::fork();
    if (pid < 0) throw std::runtime_error("fork failed");
    if (pid == 0) {
        static RecoveryStage target = stage;
        triplebit::detail::recovery_test_hook = [](RecoveryStage point) {
            if (point == target) ::kill(::getpid(), SIGKILL);
        };
        try {
            action();
        } catch (...) {
            ::_exit(2);
        }
        ::_exit(3);
    }
    int status = 0;
    require(::waitpid(pid, &status, 0) == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
            "worker reached the requested publication boundary");
}

triplebit::Store build(const std::string& data) {
    std::istringstream stream(data);
    return triplebit::Store::build(stream);
}

triplebit::Query parse(const std::string& query) {
    std::istringstream stream(query);
    return triplebit::parse_query(stream);
}

Rows run(const triplebit::Store& store, const triplebit::Query& query) {
    Rows rows;
    store.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    std::sort(rows.begin(), rows.end());
    return rows;
}

Rows reference(const std::set<Triple>& triples, const triplebit::Query& query) {
    using Binding = std::map<std::string, std::string>;
    std::vector<Binding> bindings(1);
    for (const auto& pattern : query.patterns) {
        std::vector<Binding> next;
        const std::array terms{pattern.subject, pattern.predicate, pattern.object};
        for (const auto& binding : bindings) {
            for (const auto& triple : triples) {
                auto candidate = binding;
                bool match = true;
                for (std::size_t i = 0; i < triple.size(); ++i) {
                    if (!terms[i].variable) {
                        match = terms[i].text == triple[i];
                    } else {
                        match = candidate.try_emplace(terms[i].text, triple[i]).first->second == triple[i];
                    }
                    if (!match) break;
                }
                if (match) next.push_back(std::move(candidate));
            }
        }
        bindings = std::move(next);
    }
    Rows rows;
    for (const auto& binding : bindings) {
        auto& row = rows.emplace_back();
        for (const auto& name : query.projection) row.push_back(binding.at(name));
    }
    std::sort(rows.begin(), rows.end());
    if (query.distinct) rows.erase(std::unique(rows.begin(), rows.end()), rows.end());
    return rows;
}

void diagnostics() {
    using Strategy = triplebit::QueryPlan::Strategy;
    using Phase = triplebit::QueryProfile::Phase;
    const auto complete_timing = [](const triplebit::QueryProfile& profile) {
        const auto& timing = profile.timing;
        return timing.elapsed_ns != 0 && timing.elapsed_ns ==
            std::accumulate(timing.phase_ns.begin(), timing.phase_ns.end(), std::uint64_t{0});
    };
    const auto store = build(
        "<urn:a> <urn:p> <urn:b> .\n<urn:a> <urn:p> <urn:c> .\n"
        "<urn:b> <urn:q> <urn:d> .\n<urn:c> <urn:q> <urn:d> .\n");
    const auto traversal = parse("SELECT DISTINCT ?end { <urn:a> <urn:p> ?hop . ?hop ?p ?end }");
    const auto plan = store.explain(traversal, 8);
    require(plan.strategy == Strategy::SemiJoin && plan.workers == 1 && plan.first_pattern == 0,
            "adaptive join plan selects the bound pattern first");
    require(plan.patterns[0].estimated_rows == 2 && plan.patterns[0].so_chunks == 1 &&
            plan.patterns[1].estimated_rows == 4 && plan.patterns[1].so_chunks == 2,
            "plan derives row and chunk counts from existing indexes");

    Rows rows;
    const auto emit = [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); };
    const auto prof = store.profile(traversal, emit, 8);
    const auto& seed = prof.patterns[0];
    const auto& adjacent = prof.patterns[1];
    require(prof.workers == 1 && prof.solutions == 2 && prof.output_rows == 1 &&
            rows == run(store, traversal), "profile preserves DISTINCT and reports complete bindings");
    require(complete_timing(prof) && prof.timing.nanoseconds(Phase::Reduction) != 0 &&
            prof.timing.nanoseconds(Phase::Join) != 0, "basic query times reduction and JOIN separately");
    require(seed.reduction.opens == 1 && seed.reduction.rows == 2 && seed.reduction.chunks == 1 &&
            adjacent.reduction.opens == 2 && adjacent.reduction.rows == 2 &&
            adjacent.reduction.chunks == 2, "semi-join reduction counts both seed scans and probes");
    require(adjacent.probe.opens == 2 && adjacent.probe.rows == 2 && adjacent.probe.chunks == 2,
            "indexed join counts repeated chunk visits");

    const auto merge = parse("SELECT ?hop { <urn:a> <urn:p> ?hop . ?hop <urn:q> <urn:d> }");
    rows.clear();
    const auto joined = store.profile(merge, emit);
    std::sort(rows.begin(), rows.end());
    require(joined.plan.strategy == Strategy::MergeJoin && joined.output_rows == 2 && rows == run(store, merge),
            "merge join profile preserves results");
    for (const auto& pattern : joined.patterns) {
        require(pattern.merge.opens == 1 && pattern.merge.rows == 2 && pattern.merge.chunks == 1 &&
                pattern.group_opens == 2 && pattern.group_rows == 2 && pattern.probe.opens == 0,
                "merge scans and reads from buffered groups have separate counters");
    }
    const auto os = store.explain(parse("SELECT ?s { ?s <urn:q> <urn:d> }"));
    require(os.patterns[0].os_chunks == 1 && os.patterns[0].so_chunks == 0, "OS plan");
    const auto missing = store.profile(parse("ASK { ?s <urn:missing> ?o }"), {}, 8);
    require(missing.plan.strategy == Strategy::Empty && missing.workers == 0 &&
            missing.plan.patterns[0].estimated_rows == 0 && missing.output_rows == 0, "missing constant plan");
    const auto identity = store.profile(parse("ASK { }"), {}, 8);
    require(identity.plan.strategy == Strategy::Identity && identity.workers == 1 &&
            identity.solutions == 1 && identity.output_rows == 1, "empty BGP profile");
    const auto zero = store.profile(parse("SELECT * { ?s ?p ?o } LIMIT 0"), {});
    require(zero.plan.strategy == Strategy::Empty && zero.solutions == 0 &&
            zero.patterns[0].probe.opens == 0, "zero limit skips all operators");
    require(complete_timing(zero) && zero.timing.nanoseconds(Phase::Scan) == 0 &&
            zero.timing.nanoseconds(Phase::Output) == 0, "skipped operators carry zero elapsed time");
    const auto ask = store.profile(parse("ASK { ?s <urn:p> ?o }"), {}, 8);
    require(ask.workers == 1 && ask.output_rows == 1 && ask.patterns[0].probe.rows == 1,
            "ASK profile stops after the first match");
    const auto algebra = parse(
        "SELECT ?s (COUNT(?o) AS ?n) { ?s <urn:p> ?o OPTIONAL { ?o <urn:q> ?end } FILTER(BOUND(?o)) } "
        "GROUP BY ?s HAVING (COUNT(?o) > 0) ORDER BY ?s");
    Rows grouped_rows;
    const auto grouped = store.profile(algebra, [&](const auto& row) {
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
        grouped_rows.emplace_back(row.begin(), row.end());
    });
    require(grouped_rows == run(store, algebra) && complete_timing(grouped) &&
            grouped.timing.nanoseconds(Phase::Output) >= 2000000,
            "algebra reports callback time once and preserves results");
    for (const auto phase : {Phase::Planning, Phase::Scan, Phase::Optional, Phase::Filter, Phase::Group,
                             Phase::Aggregate, Phase::Having, Phase::Sort, Phase::Project}) {
        require(grouped.timing.nanoseconds(phase) != 0, "executed algebra phase is timed");
    }

    std::ostringstream data;
    for (int i = 0; i < 8193; ++i) data << "<urn:s" << i << "> <urn:p> <urn:o> .\n";
    const auto large = build(data.str());
    const auto full = large.profile(parse("SELECT * { ?s <urn:p> ?o }"), [](const auto&) {}, 8);
    const auto workers = std::clamp(std::thread::hardware_concurrency(), 1U, 3U);
    require(full.workers == workers && full.output_rows == 8193, "scan respects the pool capacity");
    require(complete_timing(full) && full.timing.nanoseconds(Phase::Scan) != 0,
            "scan timing accounts for worker coordination without summing worker times");
    if (workers == 1) return;
    require(full.plan.strategy == Strategy::ParallelScan &&
            full.plan.patterns[0].so_chunks == 9 && full.patterns[0].parallel.chunks == 9 &&
            full.patterns[0].parallel.rows == 8193 && full.patterns[0].parallel_decoded_rows == 8193 &&
            full.output_rows == 8193, "parallel profile reports selected workers and completed batches");
    const auto limited = large.profile(parse("SELECT * { ?s <urn:p> ?o } LIMIT 1024"), [](const auto&) {}, 8);
    const auto& parallel = limited.patterns[0];
    require(limited.output_rows == 1024 && parallel.parallel.rows == 1024 &&
            parallel.parallel.chunks >= 4 && parallel.parallel.chunks <= 9 &&
            parallel.parallel_decoded_rows >= 4096 && parallel.parallel_decoded_rows <= 8193,
            "parallel profile distinguishes speculative decoding from caller consumption");
}

void semantics() {
    const auto store = build(
        "<g:a> <g:p> <g:b> .\n<g:a> <g:p> <g:b> .\n<g:a> <g:p> <g:c> .\n"
        "<g:b> <g:p> <g:a> .\n<g:a> <g:q> <g:a> .\n<g:c> <g:q> <g:a> .\n"
        "<g:b> <g:q> \"hello # .\"@en .\n");
    require(store.size() == 6, "RDF graph deduplication");
    const auto star = "PREFIX g: <g:> SELECT ?x WHERE { ?x g:p ?value . ?x g:q ?other }";
    require(run(store, parse(star)) == Rows{{"<g:a>"}, {"<g:a>"}, {"<g:b>"}}, "star bag");
    require(run(store, parse("SELECT DISTINCT ?x { ?x <g:p> ?v . ?x <g:q> ?z } LIMIT 2")) ==
            Rows{{"<g:a>"}, {"<g:b>"}}, "DISTINCT before LIMIT");
    require(run(store, parse("SELECT ?x { ?x <g:q> ?x }")) == Rows{{"<g:a>"}}, "repeated variable");
    require(run(store, parse("SELECT * { <g:a> ?p <g:a> }")) == Rows{{"<g:q>"}}, "predicate intersection");
    require(run(store, parse("SELECT * { <g:b> <g:q> \"hello # .\"@en }")) == Rows(1), "quoted literal");
    require(run(store, parse("SELECT * { }")) == Rows(1), "empty BGP identity");
    require(run(store, parse("SELECT * { } LIMIT 0")).empty(), "zero limit");
    require(run(store, parse("SELECT * { <g:missing> ?p ?o }")).empty(), "missing dictionary term");
    require(store.ask(parse("PREFIX g: <g:> ASK WHERE { g:a g:p ?x . ?x g:q g:a }")),
            "ASK finds a two-hop path");
    require(!store.ask(parse("ASK { <g:b> <g:p> ?x . ?x <g:q> \"hello # .\"@en }")),
            "ASK rejects a missing path between known terms");
    require(store.ask(parse("ASK { }")), "ASK on an empty pattern is true");
    require(!store.ask(parse("ASK { } LIMIT 0")), "ASK with LIMIT 0 is false");
    require(run(store, parse("SELECT DISTINCT ?missing { ?s ?p ?o }")) == Rows{{""}}, "unbound projection is empty");
    require_error([] { parse("SELECT * { ?s missing:p ?o }"); }, "undefined prefix rejected");
    require_error([] { build("<x> <p> \"unterminated"); }, "malformed RDF rejected");
}

void predicate_matrix() {
    std::ostringstream data;
    for (int i = 0; i < 520; ++i) {
        data << "<hub> <p" << i << "> <shared> .\n";
    }
    for (int i = 520; i < 990; ++i) {
        data << "<distractor> <p" << i << "> <z> .\n";
    }
    for (int i = 990; i < 1050; ++i) {
        data << "<hub> <p" << i << "> <other> .\n";
    }
    const auto store = build(data.str());
    require(run(store, parse("SELECT * { <hub> ?p ?x }")).size() == 580, "compressed predicate rows");
    require(run(store, parse("SELECT * { <hub> ?p <shared> }")).size() == 520, "compressed intersection");
    require(run(store, parse("SELECT * { <hub> ?p <other> }")).size() == 60, "compressed zero-fill skip");
    require(run(store, parse("SELECT * { <hub> <p800> ?x }")).empty(), "compressed absence");
    require(run(store, parse("SELECT * { <hub> <p1049> ?x }")) == Rows{{"<other>"}}, "compressed rank");
}

void high_degree_star() {
    std::ostringstream data;
    for (int i = 0; i < 2200; ++i) {
        data << "<a> <p> <n" << i << "> .\n";
        data << "<n" << i << "> <q> <a> .\n";
    }
    data << "<b> <p> <z> . <z> <q> <b> . <a> <tag> <one> . <b> <tag> <two> .";
    const auto store = build(data.str());
    const auto query = parse("SELECT ?a { ?a <p> ?x . ?x <q> ?a }");
    Rows expected(2200, {"<a>"});
    expected.push_back({"<b>"});
    require(run(store, query) == expected, "two oversized groups preserve secondary bindings and the next hub");
    const auto profile = store.profile(query, [](const auto&) {});
    require(profile.merge_streamed_groups == 1 && profile.merge_streamed_rows == 2200 &&
            profile.merge_peak_buffer_rows <= 4096 && profile.patterns[0].probe.opens == 0,
            "oversized input streams once while the shared secondary endpoint is probed");
    const auto tagged = parse("SELECT ?t { ?h <p> ?x . ?x <q> ?h . ?h <tag> ?t }");
    Rows tags(2200, {"<one>"});
    tags.push_back({"<two>"});
    require(run(store, tagged) == tags, "streaming one hub preserves multiplicity across a third pattern");
}

void parallel_scan() {
    std::ostringstream data;
    for (int i = 0; i < 24000; ++i) {
        data << "<hub> " << (i < 15000 ? "<p>" : "<q>") << " <n" << i << "> .\n";
    }
    const auto store = build(data.str());
    const auto caller = std::this_thread::get_id();
    for (const auto text : {
        "SELECT * { ?s ?p ?o }",
        "SELECT ?s { ?s <p> ?o }",
        "SELECT DISTINCT ?s { ?s ?p ?o }",
        "SELECT ?o { ?s ?p ?o } LIMIT 1100",
        "SELECT ?o { ?s ?p ?o } OFFSET 1500 LIMIT 7",
        "SELECT * { ?x ?p ?x }",
        "SELECT * { ?s <p> ?o . ?s <q> <n15000> }"
    }) {
        const auto query = parse(text);
        Rows serial;
        Rows parallel;
        store.select(query, [&](const auto& row) { serial.emplace_back(row.begin(), row.end()); });
        store.select_parallel(query, [&](const auto& row) {
            require(std::this_thread::get_id() == caller, "parallel callbacks run on the caller");
            parallel.emplace_back(row.begin(), row.end());
        }, 4);
        require(serial == parallel, "parallel query result differs from serial result");
    }
    const auto query = parse("SELECT * { ?s ?p ?o }");
    require_error([&] {
        store.select_parallel(query, [](const auto&) { throw std::runtime_error("callback failed"); }, 4);
    }, "callback failure propagates and joins workers");
    for (const auto workers : {0U, 65U}) {
        try {
            store.select_parallel(query, [](const auto&) {}, workers);
            throw std::runtime_error("invalid thread count accepted");
        } catch (const std::invalid_argument&) {}
    }
}

void differential() {
    std::mt19937 random(517);
    const std::array nodes{"<a>", "<b>", "<c>", "<d>", "<e>", "<f>"};
    const std::array predicates{"<p>", "<q>", "<r>"};
    const std::array queries{
        "SELECT * { ?s ?p ?o }",
        "SELECT * { <a> ?p ?o }",
        "SELECT * { ?s ?p <c> }",
        "SELECT * { <d> ?p <b> }",
        "SELECT * { ?s <p> ?o }",
        "SELECT * { <d> <p> ?o }",
        "SELECT * { ?s <p> <b> }",
        "SELECT * { <d> <p> <b> }",
        "SELECT * { ?x <p> ?y . ?y <q> ?z . ?z <r> ?x }",
        "SELECT * { ?x <p> ?y . ?y <q> ?z . ?z <r> ?w }",
        "SELECT * { ?h <p> ?x . ?y <q> ?h . ?h <r> ?z }",
        "SELECT * { ?h <p> <a> . ?y <q> ?h . <b> <r> ?h }",
        "SELECT * { ?h <p> ?h . ?h <q> ?y }",
        "SELECT * { ?x <p> ?y . ?x <q> ?y }",
        "SELECT * { ?x ?p ?y . ?y ?p ?x }",
        "SELECT DISTINCT ?x { ?x <p> ?y . ?z <q> ?w }",
        "SELECT * { ?x ?x ?y }"
    };
    for (int trial = 0; trial < 48; ++trial) {
        std::set<Triple> graph;
        std::ostringstream data;
        for (int i = 0; i < trial; ++i) {
            const Triple triple{nodes[random() % nodes.size()],
                                predicates[random() % predicates.size()],
                                nodes[random() % nodes.size()]};
            graph.insert(triple);
            data << triple[0] << ' ' << triple[1] << ' ' << triple[2] << " .\n";
        }
        const auto store = build(data.str());
        require(store.size() == graph.size(), "deduplicated graph size mismatch");
        for (const auto text : queries) {
            const auto query = parse(text);
            if (run(store, query) != reference(graph, query)) {
                throw std::runtime_error(std::string("differential mismatch for ") + text);
            }
        }
    }
}

void parallel_joins() {
    using Strategy = triplebit::QueryPlan::Strategy;
    std::ostringstream data;
    for (int i = 0; i < 8300; ++i) {
        data << "<u" << i << "> <p> <v" << i << "> .\n"
             << "<u" << i << "> <q> <w" << i % 11 << "> .\n"
             << "<v" << i << "> <r> <w" << i % 11 << "> .\n"
             << "<w" << i % 11 << "> <s> <u" << i << "> .\n";
    }
    const auto store = build(data.str());
    const auto caller = std::this_thread::get_id();
    const std::array queries{
        "SELECT * { ?u <p> ?v . ?u <q> ?w }",
        "SELECT * { ?u <p> ?v . ?v <r> ?w }",
        "SELECT * { ?u <p> ?v . ?v <r> ?w . ?w <s> ?u }",
        "SELECT ?w { ?u <p> ?v . ?v <r> ?w }",
        "SELECT DISTINCT ?w { ?u <p> ?v . ?v <r> ?w }",
    };
    for (const auto text : queries) {
        const auto query = parse(text);
        const auto expected = run(store, query);
        for (const auto workers : {2U, 4U, 8U}) {
            Rows actual;
            const auto profile = store.profile(query, [&](const auto& row) {
                require(std::this_thread::get_id() == caller, "join callback runs on the caller");
                actual.emplace_back(row.begin(), row.end());
            }, workers);
            std::sort(actual.begin(), actual.end());
            require(actual == expected, "parallel JOIN must preserve the result multiset");
            if (std::thread::hardware_concurrency() > 1) {
                require(profile.actual_strategy == Strategy::ParallelJoin && profile.workers <= workers &&
                        profile.join_seed_rows == 8300 && profile.join_batches > 0 &&
                        profile.join_active_workers > 0 && profile.join_produced_rows == 8300,
                        "parallel JOIN reports actual seed and result work");
            }
        }
    }
    const auto limited = parse("SELECT DISTINCT ?w { ?u <p> ?v . ?v <r> ?w } LIMIT 3");
    require(run(store, limited).size() == 3, "serial limit");
    std::set<std::string> distinct;
    store.select_parallel(limited, [&](const auto& row) { distinct.emplace(row[0]); }, 8);
    require(distinct.size() == 3, "parallel DISTINCT and LIMIT are global");
    const auto ask = parse("ASK { ?u <p> ?v . ?v <r> ?w }");
    require(store.ask_parallel(ask, 8), "parallel ASK can stop early");
    const auto full = parse(queries.front());
    require_error([&] {
        store.select_parallel(full, [](const auto&) { throw std::runtime_error("stop callback"); }, 8);
    }, "callback exception releases join workers");
    std::stop_source cancellation;
    require_error([&] {
        store.select_parallel(full, [&](const auto&) { cancellation.request_stop(); }, 8,
                              cancellation.get_token());
    }, "external cancellation releases join workers");
    const auto nested = parse("SELECT * { ?u <p> ?v . ?u <q> ?w } LIMIT 1");
    store.select_parallel(nested, [&](const auto&) {
        const auto chain = parse("SELECT * { ?u <p> ?v . ?v <r> ?w }");
        const auto inner = store.profile(chain, [](const auto&) {}, triplebit::Store::max_query_workers);
        require(inner.workers == 1 && inner.output_rows == 8300,
                "nested mixed-direction join safely falls back to serial");
    }, triplebit::Store::max_query_workers);
}

struct TempDirectory {
    TempDirectory() {
        auto pattern = (std::filesystem::temp_directory_path() / "triplebit-tests-XXXXXX").string();
        if (::mkdtemp(pattern.data()) == nullptr) throw std::runtime_error("mkdtemp failed");
        path = pattern;
    }
    ~TempDirectory() {
        std::error_code ignored;
        std::filesystem::remove_all(path, ignored);
    }
    std::filesystem::path path;
};

std::string read(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    require(static_cast<bool>(input), "read snapshot fixture");
    return {std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
}

void write(const std::filesystem::path& path, const std::string& contents) {
    std::ofstream output(path, std::ios::binary);
    output.write(contents.data(), static_cast<std::streamsize>(contents.size()));
    output.close();
    require(static_cast<bool>(output), "write snapshot fixture");
}

std::string hex_bytes(std::string_view hex) {
    std::string bytes;
    for (std::size_t i = 0; i < hex.size(); i += 2) {
        bytes.push_back(static_cast<char>(std::stoi(std::string(hex.substr(i, 2)), nullptr, 16)));
    }
    return bytes;
}

void sparql_algebra() {
    constexpr auto prefixes = "PREFIX ex: <urn:> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ";
    const auto query = [&](std::string_view text) { return parse(std::string(prefixes) + std::string(text)); };
    const auto store = build(
        "<urn:a> <urn:score> \"10\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
        "<urn:b> <urn:score> \"2\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n"
        "<urn:c> <urn:score> \"03\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
        "<urn:a> <urn:label> \"Hello\"@EN-gb .\n"
        "<urn:b> <urn:label> \"Bonjour\"@fr .\n"
        "<urn:a> <urn:group> <urn:g1> .\n"
        "<urn:b> <urn:group> <urn:g1> .\n"
        "<urn:c> <urn:group> <urn:g2> .\n"
        "<urn:a> <urn:time> \"2026-11-30T23:30:00-02:00\"^^<http://www.w3.org/2001/XMLSchema#dateTime> .\n"
        "<urn:a> <urn:amount> \"0.1\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n"
        "<urn:b> <urn:amount> \"0.2\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n"
        "<urn:a> <urn:big> \"9007199254740993\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
        "<urn:b> <urn:big> \"9007199254740992\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    const auto ordered = [&](const triplebit::Store& source, std::string_view text) {
        Rows rows;
        source.select(query(text), [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        return rows;
    };
    const auto optional =
        "SELECT ?s ?l WHERE { FILTER(?n >= +.5) ?s ex:score ?n "
        "OPTIONAL { ?s ex:label ?l FILTER(langMatches(lang(?l), \"en\")) } } ORDER BY ?n";
    require(ordered(store, optional) == Rows{{"<urn:b>", ""}, {"<urn:c>", ""}, {"<urn:a>", "\"Hello\"@en-gb"}},
            "OPTIONAL preserves unbound rows and sorts a hidden numeric key");
    require(ordered(store,
        "SELECT ?s { ?s ex:score ?n OPTIONAL { ?s ex:label ?l } FILTER(!BOUND(?l) || ?n < 3) } "
        "ORDER BY DESC(?n) LIMIT 1") == Rows{{"<urn:c>"}}, "filter errors and ORDER precede LIMIT");
    require(store.ask(query("ASK { ex:c ex:score ?x FILTER(?x = 3 && !sameTerm(?x, 3)) }")),
            "numeric value equality differs from term identity");
    require(store.ask(query("ASK { ex:a ex:time ?t FILTER(?t = \"2026-12-01T01:30:00Z\"^^xsd:dateTime) }")),
            "datetime comparison normalizes timezone");
    require(store.ask(query("ASK { ex:a ex:label ?l FILTER(lang(?l) = \"en-gb\" && STR(?l) = \"Hello\") }")),
            "language and string functions");
    require(store.ask(query("ASK { FILTER(true || ?missing = 1) }")), "true OR error");
    require(!store.ask(query("ASK { FILTER(false || ?missing = 1) }")), "false OR error is filtered");
    require(ordered(store, "SELECT ?s { ?s ex:big ?n } ORDER BY ?n") == Rows{{"<urn:b>"}, {"<urn:a>"}},
            "integer ordering preserves digits beyond double precision");
    const auto integer = [](std::string_view digits) {
        return "\"" + std::string(digits) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    };
    require(ordered(store,
        "SELECT ?g (COUNT(*) AS ?n) (COUNT(?label) AS ?l) { "
        "?s ex:group ?g ; ex:score ?v OPTIONAL { ?s ex:label ?label } } GROUP BY ?g ORDER BY DESC(?n)") ==
        Rows{{"<urn:g1>", integer("2"), integer("2")}, {"<urn:g2>", integer("1"), integer("0")}},
        "grouping counts solutions and bound values separately");
    require(ordered(store, "SELECT (SUM(?x) AS ?s) { ?u ex:amount ?x }") ==
        Rows{{"\"0.3\"^^<http://www.w3.org/2001/XMLSchema#decimal>"}}, "decimal sum is exact");
    require(ordered(store, "SELECT (SUM(?x) AS ?s) { ?u ex:big ?x }") ==
        Rows{{integer("18014398509481985")}}, "large integer sum is exact");
    require(ordered(store, "SELECT (COUNT(*) AS ?n) { ?s ex:missing ?x }") ==
        Rows{{integer("0")}}, "empty implicit group returns count zero");
    require(ordered(store, "SELECT (COUNT(DISTINCT ?g) AS ?n) { ?s ex:group ?g }") ==
        Rows{{integer("2")}}, "aggregate DISTINCT");
    require(ordered(store,
        "SELECT (AVG(?n) AS ?avg) (MIN(?n) AS ?min) (MAX(?n) AS ?max) "
        "{ ?s ex:score ?n FILTER(isNumeric(?n) && datatype(?n) = xsd:integer) }") ==
        Rows{{"\"6.5\"^^<http://www.w3.org/2001/XMLSchema#decimal>", integer("03"), integer("10")}},
        "numeric aggregate projection");
    require_error([&] { query("SELECT ?s (COUNT(*) AS ?n) { ?s ex:score ?v }"); },
                  "ungrouped projection is rejected");
    require_error([&] { query("SELECT ?s { ?s ex:score ?v } HAVING ()"); },
                  "unsupported solution modifier is rejected");
    const TempDirectory temp;
    const auto path = temp.path / "algebra.tb";
    store.save(path);
    const auto disk = triplebit::Store::open_disk(path, 1024 * 1024);
    require(ordered(disk, optional) == ordered(store, optional), "disk algebra matches eager algebra");
    const auto profile = disk.profile(query(optional), [](const auto&) {}, 8);
    require(profile.plan.strategy == triplebit::QueryPlan::Strategy::Algebra && profile.output_rows == 3 &&
            profile.workers == 1 && !profile.plan.operators.empty(), "algebra diagnostics are populated");
    require(profile.algebra.filter_evaluations == 5 && profile.algebra.filter_passes == 4 &&
            profile.algebra.optional_matches == 1 && profile.algebra.optional_fallbacks == 2 &&
            profile.algebra.scans.opens != 0 && profile.algebra.sort_peak_rows == 3 &&
            profile.algebra.peak_workspace_bytes != 0, "algebra counts filters, OPTIONAL and sort workspace");
    const auto distinct_order =
        "SELECT DISTINCT ?g { ?s ex:group ?g ; ex:score ?n } ORDER BY ?g ?n LIMIT 2";
    require(ordered(disk, distinct_order) == Rows{{"<urn:g1>"}, {"<urn:g2>"}},
            "ordered DISTINCT with LIMIT retains enough rows for deduplication");
    const auto grouped = disk.profile(query(
        "SELECT ?g (COUNT(*) AS ?n) { ?s ex:group ?g ; ex:score ?v } GROUP BY ?g ORDER BY DESC(?n) LIMIT 1"),
        [](const auto&) {});
    require(grouped.algebra.aggregate_input_rows == 3 && grouped.algebra.aggregate_groups == 2 &&
            grouped.algebra.sort_input_rows == 2 && grouped.algebra.sort_peak_rows == 1,
            "grouped top-k counts input rows and groups separately");
}

void streaming_runtime_profile() {
    using triplebit::Store;
    using triplebit::QueryPlan;
    const TempDirectory temp;
    const auto path = temp.path / "runtime-profile.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:b> .\n<urn:a> <urn:p> <urn:c> .\n"
                             "<urn:b> <urn:p> <urn:b> .\n<urn:b> <urn:q> <urn:c> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const auto check = [](const auto& view, const auto& query, bool omit_plan) {
        Rows full_rows, runtime_rows;
        const auto full = view.profile(query, [&](const auto& row) {
            full_rows.emplace_back(row.begin(), row.end());
        });
        const auto runtime = view.profile_runtime(query, [&](const auto& row) {
            runtime_rows.emplace_back(row.begin(), row.end());
        });
        require(full_rows == runtime_rows && full.output_rows == runtime.output_rows &&
                full.solutions == runtime.solutions && full.offset_rows == runtime.offset_rows &&
                full.actual_strategy == runtime.actual_strategy && full.workers == runtime.workers &&
                full.algebra.peak_workspace_bytes == runtime.algebra.peak_workspace_bytes &&
                full.algebra.sort_spill_bytes == runtime.algebra.sort_spill_bytes &&
                full.algebra.group_spill_bytes == runtime.algebra.group_spill_bytes,
                "transport profile preserves exact results and runtime accounting");
        if (omit_plan) {
            require(!full.plan.patterns.empty() && runtime.plan.patterns.empty() &&
                    runtime.plan.operators.empty() &&
                    runtime.actual_strategy == full.actual_strategy &&
                    full.patterns.size() == runtime.patterns.size(),
                    "runtime basic disk query omits only explanatory plan");
            for (std::size_t i = 0; i < full.patterns.size(); ++i) {
                const auto& a = full.patterns[i].probe;
                const auto& b = runtime.patterns[i].probe;
                require(a.opens == b.opens && a.rows == b.rows && a.chunks == b.chunks &&
                        a.decoded_bytes == b.decoded_bytes && a.disk_reads == b.disk_reads &&
                        a.disk_hits == b.disk_hits &&
                        full.patterns[i].intermediate_rows == runtime.patterns[i].intermediate_rows,
                        "runtime join executes the same actual cursor probes and intermediate rows");
            }
        }
    };
    for (const auto* text : {"SELECT ?o { <urn:a> <urn:p> ?o }",
                            "SELECT ?s { ?s <urn:p> <urn:b> }",
                            "SELECT ?x { ?x <urn:p> ?x }",
                            "SELECT ?o { <urn:a> <urn:p> ?o } LIMIT 1 OFFSET 1",
                            "ASK { <urn:a> <urn:p> <urn:b> }",
                            "SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:q> ?o }",
                            "SELECT ?s { <urn:a> <urn:p> ?s . ?s <urn:p> ?s . ?s <urn:q> ?o }",
                            "SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:p> ?o . ?s <urn:q> ?t } LIMIT 1",
                            "SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:p> ?o } OFFSET 1",
                            "ASK { <urn:a> <urn:p> ?s . ?s <urn:q> <urn:c> }",
                            "ASK { <urn:a> <urn:p> ?s . ?s <urn:missing> <urn:c> }",
                            "SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:q> ?o } LIMIT 0"}) {
        const auto query = parse(text);
        check(disk, query, true);
        check(triplebit::Dataset(disk), query, true);
        check(eager, query, false);
    }
    for (const auto* text : {"ASK { <urn:missing> <urn:p> <urn:b> }",
                            "SELECT ?o { <urn:a> <urn:p> ?o } LIMIT 0",
                            "SELECT DISTINCT ?o { ?s <urn:p> ?o } ORDER BY ?o",
                            "SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?o }",
                            "CONSTRUCT { ?s <urn:new> ?o } WHERE { ?s <urn:p> ?o }"}) {
        check(disk, parse(text), false);
    }
    // Use a real committed WAL and compare full vs streaming on both
    // the retained old view and the new pinned view.
    std::istringstream append("<urn:a> <urn:p> <urn:extra> .\n<urn:extra> <urn:q> <urn:tail> .\n");
    require(Store::edit_snapshot(path, append, Store::Edit::Insert, 1024 * 1024) == 2,
            "streaming join fixture commits two WAL triples");
    const auto changed = Store::open_disk(path, 1024 * 1024);
    const auto join = parse("SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:q> ?o }");
    check(disk, join, true);
    check(changed, join, true);
    require(run(disk, join) == Rows{{"<urn:c>"}} &&
            run(changed, join) == Rows{{"<urn:c>"}, {"<urn:tail>"}},
            "runtime plan omission preserves pinned old/new WAL join results");
    auto dataset = triplebit::Dataset(disk);
    dataset.add_graph("<urn:graph>", disk);
    check(dataset, parse("SELECT ?o { GRAPH <urn:graph> { <urn:a> <urn:p> ?o } }"), false);
    std::stop_source stop;
    stop.request_stop();
    require_error([&] {
        disk.profile_runtime(parse("SELECT ?o { <urn:a> <urn:p> ?s . ?s <urn:q> ?o }"),
                             [](const auto&) {}, 1, stop.get_token());
    }, "runtime-only disk profile honors cancellation");
    std::cout << "Streaming runtime profile preserves results, accounting and explicit plans\n";
}

void having_and_trailing_values() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "modifiers.tb";
    const auto eager = build("<urn:a> <urn:group> <urn:g1> .\n<urn:b> <urn:group> <urn:g1> .\n"
                             "<urn:c> <urn:group> <urn:g2> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 65536);
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        for (const auto& store : {eager, disk}) {
            if (run(store, query) != expected) throw std::runtime_error("solution modifier mismatch for " + std::string(text));
        }
    };
    const std::string two = "\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const std::string one = "\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const std::string aggregate =
        "SELECT ?g (COUNT(*) AS ?n) { ?s <urn:group> ?g } GROUP BY ?g "
        "HAVING (COUNT(DISTINCT ?s) > 1) (?g = <urn:g1>) ORDER BY ?g "
        "VALUES ?g { <urn:g1> <urn:g1> <urn:g2> }";
    check(aggregate, {{"<urn:g1>", two}, {"<urn:g1>", two}});
    check("SELECT ?g (COUNT(*) AS ?n) { ?s <urn:group> ?g } GROUP BY ?g HAVING (!BOUND(?n))",
          {{"<urn:g1>", two}, {"<urn:g2>", one}});
    check("SELECT ?g { ?s <urn:group> ?g } GROUP BY ?g HAVING (?g = <urn:g1>)", {{"<urn:g1>"}});
    check("SELECT ?g { ?s <urn:group> ?g } GROUP BY ?g HAVING (?g < <urn:g2>)", {});
    check("SELECT ?g { ?s <urn:group> ?g } HAVING (BOUND(?after)) VALUES ?after { <urn:value> }", {});
    check("SELECT * {} VALUES (?s ?o) { (<urn:new> UNDEF) (<urn:new> UNDEF) }", {{"<urn:new>", ""}, {"<urn:new>", ""}});
    check("SELECT ?s {} ORDER BY DESC(?s) LIMIT 1 VALUES ?s { <urn:a> <urn:z> }", {{"<urn:z>"}});
    check("SELECT ?s { ?s <urn:group> ?g } VALUES ?s { UNDEF <urn:a> }",
          {{"<urn:a>"}, {"<urn:a>"}, {"<urn:b>"}, {"<urn:c>"}});
    check("SELECT DISTINCT ?s { ?s <urn:group> ?g } ORDER BY ?s LIMIT 1 OFFSET 1 "
          "VALUES ?s { <urn:a> <urn:a> <urn:c> }", {{"<urn:c>"}});
    for (const auto& store : {eager, disk}) {
        require(store.ask(parse("ASK { ?s <urn:missing> ?g } HAVING (COUNT(*) = 0)")), "HAVING sees the implicit empty group");
        require(!store.ask(parse("ASK { ?s <urn:group> ?g } HAVING (COUNT(*) = 0)")), "ASK honors rejection of its group");
        require(!store.ask(parse("ASK {} VALUES ?x {}")), "trailing VALUES can eliminate the empty pattern match");
    }
    const auto profile = disk.profile(parse(aggregate), [](const auto&) {});
    const std::vector<std::string> expected_ops{"indexed-scan", "group-sort", "aggregate-distinct-sort",
                                                "aggregate", "having", "trailing-values",
                                                "select-expression", "sort"};
    require(profile.plan.operators == expected_ops && profile.algebra.aggregate_input_rows == 3 &&
            profile.algebra.having_passes == 1 && profile.algebra.having_rejections == 1 &&
            profile.algebra.values_rows == 2, "modifier diagnostics preserve evaluation order");
    for (const auto text : {"SELECT * {} HAVING", "SELECT * {} HAVING (COUNT(COUNT(*)) > 0)",
                            "SELECT (COUNT(*) AS ?n) {} VALUES ?n { 1 }",
                            "SELECT * {} VALUES ?s { <urn:a> } LIMIT 1"}) {
        require_error([&] { parse(text); }, "invalid modifier placement or scope is rejected");
    }
}

void select_expressions() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "select-expressions.tb";
    const auto eager = build(
        "<urn:a> <urn:score> \"1\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
        "<urn:a> <urn:score> \"2\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
        "<urn:b> <urn:score> \"7\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 65536);
    const auto number = [](std::string_view n) {
        return "\"" + std::string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    };
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        for (const auto& store : {eager, disk}) {
            Rows rows;
            store.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
            if (rows != expected) throw std::runtime_error("SELECT expression mismatch for " + std::string(text));
        }
    };
    check("SELECT (2*3 AS ?v) (?v+1 AS ?next) {}", {{number("6"), number("7")}});
    check("SELECT (?n*2 AS ?v) {} VALUES ?n { 2 }", {{number("4")}});
    check("SELECT (?n*2 AS ?v) { VALUES ?n { \"bad\" 2 } } ORDER BY ?v", {{""}, {number("4")}});
    check("SELECT DISTINCT (?n*2 AS ?v) { VALUES ?n { 2 1 1 } } ORDER BY ?v LIMIT 1 OFFSET 1", {{number("4")}});
    check("SELECT (SUM(?n)+COUNT(*) AS ?total) { ?s <urn:score> ?n }", {{number("13")}});
    check("SELECT ?s { ?s <urn:score> ?n } GROUP BY ?s ORDER BY DESC(SUM(?n)) ?s",
          {{"<urn:b>"}, {"<urn:a>"}});
    check("SELECT ?s { ?s <urn:score> ?n } GROUP BY ?s ORDER BY DESC(COUNT(*)) ?s",
          {{"<urn:a>"}, {"<urn:b>"}});
    check("SELECT ?s (SUM(?n)*2 AS ?total) (?total+1 AS ?adjusted) { ?s <urn:score> ?n } "
          "GROUP BY ?s HAVING (!BOUND(?total)) ORDER BY DESC(?adjusted) LIMIT 1",
          {{"<urn:b>", number("14"), number("15")}});
    require_error([&] { parse("SELECT (?n+1 AS ?n) { ?s <urn:score> ?n }"); }, "projection rejects alias already in scope");
    require_error([&] { parse("SELECT (SUM(COUNT(*)) AS ?v) {}"); }, "projection rejects nested aggregate");
    require_error([&] { parse("SELECT (?n+1 AS ?v) { ?s <urn:score> ?n } GROUP BY ?s"); }, "grouped projection requires a group key");
}

void group_expressions() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "group-expressions.tb";
    const auto eager = build("<urn:a> <urn:p> \"x\" .\n<urn:b> <urn:p> \"x\"@en .\n"
                             "<urn:c> <urn:p> \"y\" .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 65536);
    const auto number = [](std::string_view n) {
        return "\"" + std::string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    };
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        for (const auto& store : {eager, disk}) {
            Rows rows;
            store.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
            if (rows != expected) throw std::runtime_error("GROUP BY expression mismatch for " + std::string(text));
        }
    };
    check("SELECT ?key (COUNT(*) AS ?n) { ?s <urn:p> ?v } "
          "GROUP BY (STR(?v) AS ?key) HAVING (COUNT(*) > 1) ORDER BY ?key", {{"\"x\"", number("2")}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?v } GROUP BY STR(?v) ORDER BY ?n",
          {{number("1")}, {number("2")}});
    check("SELECT ?s (COUNT(*) AS ?n) { ?s <urn:p> ?v } GROUP BY (?s) (STR(?v)) ORDER BY ?s",
          {{"<urn:a>", number("1")}, {"<urn:b>", number("1")}, {"<urn:c>", number("1")}});
    check("SELECT ?m ?d (SUM(?d) AS ?sum) { VALUES ?v { 1 1 2 } } "
          "GROUP BY (?v+1 AS ?m) (?m*2 AS ?d) ORDER BY ?m",
          {{number("2"), number("4"), number("8")}, {number("3"), number("6"), number("6")}});
    check("SELECT ?k (COUNT(*) AS ?all) (COUNT(?k) AS ?bound) { VALUES ?v { UNDEF \"bad\" 2 } } "
          "GROUP BY (?v+1 AS ?k) ORDER BY ?k",
          {{"", number("2"), number("0")}, {number("3"), number("1"), number("1")}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:missing> ?v } GROUP BY (STR(?v))", {});
    check("SELECT ?key (?key AS ?out) { ?s <urn:p> ?v } GROUP BY (STR(?v) AS ?key) "
          "ORDER BY ?out VALUES ?key { \"y\" }", {{"\"y\"", "\"y\""}});
    const auto profile = disk.profile(
        parse("SELECT ?key { ?s <urn:p> ?v } GROUP BY (STR(?v) AS ?key)"), [](const auto&) {});
    require(profile.algebra.aggregate_input_rows == 3 && profile.algebra.aggregate_groups == 2 &&
            profile.plan.operators == std::vector<std::string>{"indexed-scan", "group-expression", "group-sort", "aggregate"},
            "computed grouping keys appear in the query plan");
    for (const auto text : {"SELECT (COUNT(*) AS ?n) {} GROUP BY",
                            "SELECT (COUNT(*) AS ?n) {} GROUP BY (COUNT(*) AS ?key)",
                            "SELECT ?s { ?s <urn:p> ?v } GROUP BY (STR(?v) AS ?s)",
                            "SELECT (COUNT(*) AS ?n) {} GROUP BY (1 AS ?key) (2 AS ?key)"}) {
        require_error([&] { parse(text); }, "invalid grouping expression is rejected");
    }
}

void union_and_offset() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "union.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:y> .\n"
                             "<urn:a> <urn:q> <urn:z> .\n<urn:c> <urn:q> <urn:w> .\n"
                             "<urn:a> <urn:tag> <urn:ok> .\n<urn:c> <urn:tag> <urn:ok> .\n");
    eager.save(path);
    // Only one branch is active at a time, even at this workspace size.
    const auto disk = Store::open_disk(path, 65536);
    const auto bag = parse("SELECT * { { ?s <urn:p> ?left } UNION { ?s <urn:q> ?right } "
                           "UNION { ?s <urn:p> ?left FILTER(?s = <urn:a>) } }");
    const Rows expected{{"<urn:a>", "", "<urn:z>"}, {"<urn:a>", "<urn:x>", ""},
                        {"<urn:a>", "<urn:x>", ""}, {"<urn:b>", "<urn:y>", ""},
                        {"<urn:c>", "", "<urn:w>"}};
    require(run(eager, bag) == expected && run(disk, bag) == expected,
            "UNION preserves duplicate rows and unbound sibling columns in both execution modes");
    const auto profile = disk.profile(bag, [](const auto&) {});
    require(profile.algebra.union_branches == 3 && profile.algebra.union_rows == 5 &&
            profile.plan.operators.front() == "union", "UNION explain and profile record branch execution");
    const auto early = disk.profile(parse("SELECT ?s { { ?s <urn:p> ?x } UNION { ?s <urn:q> ?x } } LIMIT 1"),
                                    [](const auto&) {});
    require(early.algebra.union_branches == 1 && early.algebra.union_rows == 1 && early.output_rows == 1,
            "UNION streams and stops before later branches once LIMIT is satisfied");
    const auto larger_disk = Store::open_disk(path, 256 * 1024);
    const auto branch_domains = parse("SELECT ?s ?o ?value { VALUES (?s ?o) { "
        "(<urn:a> <urn:z>) (<urn:a> <urn:z>) (<urn:b> <urn:w>) } "
        "{ ?s <urn:p> ?value } UNION { ?some <urn:q> ?o . ?some <urn:tag> ?value } }");
    const Rows branch_expected{{"<urn:a>", "<urn:z>", "<urn:ok>"},
        {"<urn:a>", "<urn:z>", "<urn:ok>"}, {"<urn:a>", "<urn:z>", "<urn:x>"},
        {"<urn:a>", "<urn:z>", "<urn:x>"}, {"<urn:b>", "<urn:w>", "<urn:ok>"},
        {"<urn:b>", "<urn:w>", "<urn:y>"}};
    require(run(eager, branch_domains) == branch_expected && run(larger_disk, branch_domains) == branch_expected,
        "disk UNION probes only variables shared by each branch, preserving bags");
    const auto seeded = larger_disk.profile(parse("SELECT ?s { VALUES ?s { <urn:a> <urn:c> } "
        "{ ?s <urn:p> ?x } UNION { ?s <urn:q> ?x } }"), [](const auto&) {});
    require(seeded.algebra.scans.rows == 3 && seeded.algebra.union_branches == 4 &&
        seeded.algebra.union_rows == 3, "disk UNION skips incompatible index rows");
    const auto optional_union = parse("SELECT ?s ?tag ?q { ?s <urn:p> ?x OPTIONAL { "
        "{ ?s <urn:tag> ?tag } UNION { ?s <urn:q> ?q } } }");
    const Rows optional_expected{{"<urn:a>", "", "<urn:z>"}, {"<urn:a>", "<urn:ok>", ""},
        {"<urn:b>", "", ""}};
    require(run(eager, optional_union)==optional_expected && run(larger_disk, optional_union)==optional_expected,
        "OPTIONAL UNION preserves unmatched and branch-local unbound columns");
    const auto optional_probe = larger_disk.profile(optional_union, [](const auto&) {});
    require(optional_probe.algebra.scans.rows==4 && optional_probe.algebra.optional_matches==2 &&
        optional_probe.algebra.optional_fallbacks==1, "OPTIONAL UNION avoids incompatible branch scans");
    const auto filtered_optional = parse("SELECT ?s ?tag { ?s <urn:p> ?x OPTIONAL { "
        "{ ?s <urn:tag> ?tag FILTER(BOUND(?x)) } UNION { ?s <urn:missing> ?tag } } }");
    const Rows filtered_empty{{"<urn:a>", ""}, {"<urn:b>", ""}};
    require(run(eager, filtered_optional)==filtered_empty && run(larger_disk, filtered_optional)==filtered_empty,
        "OPTIONAL UNION filtered branch retains its independent scope");
    for (const auto& store : {eager, larger_disk}) {
        require(!store.ask(parse("ASK { <urn:a> <urn:tag> ?outer "
                                 "{ FILTER(BOUND(?outer)) } UNION { <urn:missing> <urn:p> ?x } }")),
                "UNION branch FILTER has local scope");
        require(run(store, parse("SELECT ?s { ?s <urn:tag> <urn:ok> "
                                 "{ { ?s <urn:p> ?x } UNION { ?s <urn:q> ?x } } }")) ==
                Rows{{"<urn:a>"}, {"<urn:a>"}, {"<urn:c>"}}, "nested UNION joins compatible outer rows");
        require(run(store, parse("SELECT ?s { ?s <urn:p> ?x OPTIONAL { "
                                 "{ ?s <urn:tag> ?tag } UNION { ?s <urn:q> ?q } } }")) ==
                Rows{{"<urn:a>"}, {"<urn:a>"}, {"<urn:b>"}}, "OPTIONAL over UNION retains unmatched rows");
        require(store.ask(parse("ASK { { <urn:missing> <urn:p> ?x } UNION {} }")),
                "empty UNION branch contributes one solution");
        require(store.ask(parse("ASK { ?s <urn:p> ?x } OFFSET 1")) &&
                !store.ask(parse("ASK { ?s <urn:p> ?x } OFFSET 2")) &&
                !store.ask(parse("ASK { { ?s <urn:p> ?x } UNION {} } OFFSET 3")),
                "ASK tests existence after OFFSET in both executors");
        require(run(store, parse("SELECT ?s { ?s <urn:p> ?x } OFFSET 1 LIMIT 0")).empty(),
                "LIMIT zero takes precedence over any OFFSET");
        for (const auto modifiers : {"LIMIT 1 OFFSET 1", "OFFSET 1 LIMIT 1"}) {
            const auto page = parse("SELECT DISTINCT ?s { { ?s <urn:p> ?x } UNION { ?s <urn:q> ?x } } "
                                    "ORDER BY ?s " + std::string(modifiers));
            Rows rows;
            const auto page_profile = store.profile(page, [&](const auto& row) {
                rows.emplace_back(row.begin(), row.end());
            });
            require(rows == Rows{{"<urn:b>"}} && page_profile.offset_rows == 1 &&
                    page_profile.plan.operators.back() == "offset", "DISTINCT and ORDER BY precede pagination");
        }
    }
    require(run(disk, parse("SELECT ?s { ?s <urn:p> ?x } ORDER BY ?s OFFSET 18446744073709551615 LIMIT 2")).empty(),
            "an OFFSET plus LIMIT larger than uint64 does not wrap");
    require(run(disk, parse("SELECT DISTINCT ?x { ?s <urn:tag> ?x } OFFSET 1")).empty(),
            "external DISTINCT applies OFFSET after deduplication even without ORDER BY");
    for (const auto text : {"SELECT * {} OFFSET -1", "SELECT * {} OFFSET", "SELECT * {} OFFSET 0 OFFSET 0",
                            "SELECT * {} LIMIT 0 OFFSET 1 LIMIT 2", "SELECT * {} OFFSET 18446744073709551616",
                            "ASK { {} UNION }", "ASK { UNION {} }"}) {
        require_error([&] { parse(text); }, "invalid UNION or OFFSET syntax is rejected");
    }
    std::istringstream update(
        "INSERT { ?s <urn:union> <urn:value> } WHERE { { ?s <urn:p> ?x } UNION { ?s <urn:q> ?x } }");
    require(Store::sparql_update(path, update).inserted == 3, "SPARQL Update WHERE supports UNION");
    std::istringstream forbidden(
        "INSERT { ?s <urn:union> <urn:value> } WHERE { {} UNION { GRAPH <urn:g> { ?s <urn:p> ?x } } }");
    require_error([&] { Store::sparql_update(path, forbidden); }, "update graph restrictions apply within UNION");
}

void minus_and_values() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "inline.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:y> .\n"
                             "<urn:a> <urn:q> <urn:x> .\n<urn:b> <urn:q> <urn:x> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 128 * 1024);
    const auto check = [&](std::string_view query, const Rows& expected) {
        const auto parsed = parse(std::string(query));
        if (run(eager, parsed) != expected || run(disk, parsed) != expected) {
            throw std::runtime_error("MINUS or VALUES result mismatch for " + std::string(query));
        }
    };
    check("SELECT * { ?s <urn:p> ?o MINUS { ?s <urn:q> ?hidden FILTER(?s = <urn:a>) } }",
          {{"<urn:b>", "<urn:y>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { ?s <urn:q> ?o } }", {{"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { ?else <urn:q> ?other } MINUS {} }", {{"<urn:a>"}, {"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { { VALUES ?s { UNDEF } } UNION { VALUES ?s { <urn:b> } } } }",
          {{"<urn:a>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { ?s <urn:q> ?value FILTER(BOUND(?o)) } }",
          {{"<urn:a>"}, {"<urn:b>"}});
    check("SELECT ?s { VALUES ?s { <urn:a> <urn:a> <urn:b> } MINUS { VALUES ?s { <urn:b> } } }",
          {{"<urn:a>"}, {"<urn:a>"}});
    check("SELECT * { VALUES (?s ?o) { (<urn:a> UNDEF) (UNDEF <urn:y>) (UNDEF UNDEF) } ?s <urn:p> ?o }",
          {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:x>"}, {"<urn:b>", "<urn:y>"}, {"<urn:b>", "<urn:y>"}});
    check("SELECT ?o { <urn:a> <urn:p> ?o VALUES ?o { <urn:y> UNDEF <urn:x> } }", {{"<urn:x>"}, {"<urn:x>"}});
    check("SELECT ?v { VALUES ?v { <urn:outside> UNDEF } }", {{""}, {"<urn:outside>"}});
    check("SELECT ?v { VALUES ?v {} }", {});
    check("SELECT * { VALUES () { () () } }", {{}, {}});
    check("SELECT ?v { VALUES ?v { 1 \"01\"^^<http://www.w3.org/2001/XMLSchema#integer> } "
          "MINUS { VALUES ?v { 1 } } }", {{"\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    require(disk.ask(parse("ASK { VALUES ?s { <urn:a> } MINUS { VALUES ?s { UNDEF } } }")),
            "UNDEF is absent from the domain of a MINUS binding");
    for (const auto query : {"SELECT * { VALUES (?v ?v) { (1 2) } }",
                             "SELECT * { VALUES (?v ?x) { (1) } }",
                             "SELECT * { VALUES (?v) { (1 2) } }",
                             "SELECT * { VALUES ?v { ?x } }",
                             "SELECT * { VALUES ?v { _:b } }",
                             "ASK { MINUS <urn:p> }"}) {
        require_error([&] { parse(query); }, "invalid MINUS or VALUES form is rejected");
    }
    const auto profile = disk.profile(parse("SELECT ?s { VALUES ?s { <urn:a> <urn:b> } MINUS { VALUES ?s { <urn:b> } } }"),
                                      [](const auto&) {});
    require(profile.algebra.minus_excluded == 1 && profile.algebra.values_rows == 4 &&
            profile.plan.operators == std::vector<std::string>{"values", "minus", "values"},
            "MINUS and VALUES diagnostics report evaluated rows");
    const auto indexed = disk.profile(parse("SELECT ?s { ?s <urn:p> ?o MINUS { ?s <urn:q> ?o } }"),
                                      [](const auto&) {});
    require(indexed.algebra.scans.opens == 3 && indexed.algebra.scans.rows == 3 &&
            indexed.algebra.minus_excluded == 1, "plain MINUS groups probe the disk with shared bindings");
    // A UNION branch may share a different subset of the left binding.
    // The disjoint branch must not exclude either row. Duplicate left
    // rows keep their multiplicity, and a matching branch short-circuits.
    check("SELECT ?s { VALUES (?s ?o) { (<urn:a> <urn:x>) (<urn:b> <urn:y>) (<urn:b> <urn:y>) } "
          "MINUS { { ?s <urn:q> ?o } UNION { ?other <urn:q> ?value } } }", {{"<urn:b>"}, {"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { { ?s <urn:q> ?value } UNION { ?other <urn:q> ?o } } }", {});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { { ?other <urn:q> ?o } UNION { ?s <urn:missing> ?v } } }",
          {{"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { { ?s <urn:q> ?o } UNION { ?s <urn:q> ?value FILTER(?s = <urn:a>) } } }",
          {{"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o MINUS { {} UNION { ?other <urn:q> ?value } } }",
          {{"<urn:a>"}, {"<urn:b>"}});
    const auto union_minus = disk.profile(parse("SELECT ?s { ?s <urn:p> ?o "
        "MINUS { { ?s <urn:q> ?o } UNION { ?other <urn:q> ?value } } }"), [](const auto&) {});
    require(union_minus.algebra.scans.opens == 3 && union_minus.algebra.scans.rows == 3 &&
        union_minus.algebra.minus_excluded == 1 && union_minus.algebra.union_branches == 3 &&
        union_minus.algebra.union_rows == 1, "MINUS UNION probes only branch-specific shared bindings");
    std::istringstream update(
        "INSERT { ?s <urn:new> ?o } WHERE { VALUES (?s ?o) { (<urn:a> <urn:x>) (<urn:b> <urn:y>) } "
        "MINUS { VALUES ?s { <urn:a> } } }");
    require(Store::sparql_update(path, update).inserted == 1 &&
            Store::open(path).ask(parse("ASK { <urn:b> <urn:new> <urn:y> }")), "update WHERE supports MINUS and VALUES");
}

void bind_and_membership() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "bind.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:v> .\n<urn:b> <urn:p> <urn:w> .\n<urn:v> <urn:q> \"label\" .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 256 * 1024);
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        if (run(eager, query) != expected || run(disk, query) != expected) {
            throw std::runtime_error("BIND or IN result mismatch for " + std::string(text));
        }
    };
    check("SELECT * { ?s <urn:p> ?o BIND (STR(?o) AS ?text) FILTER(?text IN (\"urn:v\", \"other\")) }",
          {{"<urn:a>", "<urn:v>", "\"urn:v\""}});
    check("SELECT ?label { BIND (<urn:v> AS ?s) ?s <urn:q> ?label }", {{"\"label\""}});
    check("SELECT ?text { BIND (STR(?missing) AS ?text) }", {{""}});
    check("SELECT ?label { BIND (STR(?missing) AS ?label) <urn:v> <urn:q> ?label }", {{"\"label\""}});
    check("SELECT ?v { { BIND (1 AS ?v) } UNION { BIND (2 AS ?v) } }",
          {{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}, {"\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    check("SELECT ?s ?label { ?s <urn:p> ?o OPTIONAL { ?o <urn:q> ?v BIND (STR(?v) AS ?label) } }",
          {{"<urn:a>", "\"label\""}, {"<urn:b>", ""}});
    check("SELECT ?n { VALUES ?n { 1 2 3 } FILTER(?n IN (?missing, 2.0)) }",
          {{"\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    check("SELECT ?n { VALUES ?n { 1 2 3 } FILTER(?n NOT IN (1, 3.0)) }",
          {{"\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    require(disk.ask(parse("ASK { FILTER(2 NOT IN ()) }")) && !disk.ask(parse("ASK { FILTER(2 IN ()) }")) &&
            !disk.ask(parse("ASK { FILTER(2 NOT IN (3, ?missing)) }")), "empty lists and membership errors");
    require(disk.ask(parse("ASK { FILTER(false || 2 IN (1, 2) && 4 NOT IN (5)) }")), "membership precedes boolean operators");
    for (const auto text : {"SELECT * { ?s <urn:p> ?v BIND (1 AS ?s) }",
                            "SELECT * { { BIND (1 AS ?s) } BIND (2 AS ?s) }",
                            "SELECT * { VALUES ?s { UNDEF } BIND (1 AS ?s) }",
                            "ASK { FILTER(1 IN (1,)) }", "ASK { FILTER(1 NOT (2)) }"}) {
        require_error([&] { parse(text); }, "invalid BIND or IN syntax is rejected");
    }
    const auto profile = disk.profile(parse("SELECT ?x { BIND (1 AS ?x) BIND (?missing AS ?y) }"),
                                      [](const auto&) {});
    require(profile.algebra.bind_rows == 1 && profile.algebra.bind_errors == 1 && profile.output_rows == 1 &&
            profile.plan.operators == std::vector<std::string>{"bind", "bind"}, "BIND profile counts assignments and errors");
    std::istringstream update("INSERT { ?s <urn:text> ?text } WHERE { ?s <urn:p> ?o BIND (STR(?o) AS ?text) FILTER(?s IN (<urn:a>)) }");
    require(Store::sparql_update(path, update).inserted == 1 &&
            Store::open(path).ask(parse("ASK { <urn:a> <urn:text> \"urn:v\" }")), "updates can use BIND and IN");
}

void exists_filters() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "exists.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .\n"
                             "<urn:a> <urn:q> <urn:x> .\n<urn:a> <urn:q> <urn:y> .\n"
                             "<urn:z> <urn:r> <urn:b> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 256 * 1024);
    const auto check = [&](const char* text, const Rows& expected) {
        const auto query = parse(text);
        require(run(eager, query) == expected && run(disk, query) == expected, text);
    };
    check("SELECT * { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:q> ?local } }", {{"<urn:a>", "<urn:b>"}});
    check("SELECT ?s { FILTER NOT EXISTS { ?s <urn:q> ?local } ?s <urn:p> ?o }", {{"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> ?o FILTER NOT EXISTS { ?other <urn:q> ?local } }", {});
    check("SELECT ?s { ?s <urn:p> ?o FILTER(EXISTS { ?s <urn:p>/<urn:p> ?end } && NOT EXISTS {}) }", {});
    check("SELECT ?s { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:p>/<urn:p> ?end } }", {{"<urn:a>"}});
    check("SELECT ?s { ?s <urn:p> ?o FILTER EXISTS { "
          "{ ?x <urn:r> ?y FILTER(?y = ?o) } UNION { ?x <urn:missing> ?y } "
          "FILTER EXISTS { ?s <urn:q> ?tag } } }", {{"<urn:a>"}});
    check("SELECT ?s { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:q> ?x MINUS { ?s <urn:q> ?y } } }",
          {{"<urn:a>"}});
    check("SELECT ?local { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:q> ?local } }", {{""}});
    const auto profile = disk.profile(parse(
        "SELECT ?s { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:q> ?local } }"), [](const auto&) {});
    require(profile.algebra.exists_checks == 2 && profile.algebra.exists_matches == 1 &&
            profile.algebra.scans.rows == 3 &&
            std::find(profile.plan.operators.begin(), profile.plan.operators.end(), "exists") != profile.plan.operators.end(),
            "profile reports EXISTS and stops scanning at the first inner match");
    const auto short_circuit = eager.profile(parse(
        "SELECT ?s { ?s <urn:p> ?o FILTER(true || EXISTS { ?s <urn:q> ?local }) }"), [](const auto&) {});
    require(short_circuit.algebra.exists_checks == 0 && short_circuit.output_rows == 2,
            "boolean short-circuit skips the inner pattern");

    const auto named = build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .\n<urn:b> <urn:q> <urn:tag> .");
    Dataset dataset(disk);
    dataset.add_graph("<urn:g>", named);
    for (const auto text : {
            "SELECT ?s { GRAPH <urn:g> { ?s <urn:p> ?o FILTER EXISTS { ?s <urn:q> ?tag } } }",
            "SELECT ?s { ?s <urn:p> ?o FILTER EXISTS { GRAPH ?g { ?s <urn:q> ?tag } } }"}) {
        Rows rows;
        dataset.select(parse(text), [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        require(rows == Rows{{"<urn:b>"}}, "EXISTS uses the active graph and can select a named graph");
    }
    std::istringstream forbidden("INSERT { ?s <urn:selected> ?o } WHERE { ?s <urn:p> ?o "
                                 "FILTER EXISTS { GRAPH <urn:g> { ?s <urn:q> ?tag } } }");
    require_error([&] { Store::sparql_update(path, forbidden); }, "update GRAPH restriction applies inside EXISTS");
    std::istringstream update("INSERT { ?s <urn:selected> ?o } WHERE { ?s <urn:p> ?o "
                              "FILTER NOT EXISTS { ?s <urn:q> ?tag } }");
    require(Store::sparql_update(path, update, 1024 * 1024).inserted == 1 &&
            Store::open_disk(path, 1024 * 1024).ask(parse("ASK { <urn:b> <urn:selected> <urn:c> }")),
            "bounded SPARQL Update supports correlated filters");
}

void bind_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "bind-exists.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n"
                             "<urn:a> <urn:q> <urn:x> .\n<urn:a> <urn:q> <urn:y> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const std::string yes = "\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const std::string no = "\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto check = [&](const char* text, const Rows& expected) {
        const auto query = parse(std::string(text));
        require(run(eager, query) == expected && run(disk, query) == expected, text);
    };
    const auto exact = parse("SELECT * { VALUES ?s { <urn:a> <urn:a> <urn:b> UNDEF } "
                             "BIND (EXISTS { ?s <urn:q> ?local } AS ?has) }");
    require(exact.projection == std::vector<std::string>{"s", "has"}, "EXISTS local names never become SELECT * columns");
    const Rows expected{{"",yes},{"<urn:a>",yes},{"<urn:a>",yes},{"<urn:b>",no}};
    require(run(eager, exact) == expected && run(disk, exact) == expected,
            "BIND EXISTS keeps left duplicates and unbound outer variables, with typed booleans");
    check("SELECT ?s ?has { ?s <urn:p> ?o BIND (NOT EXISTS { ?s <urn:q> ?local } AS ?has) } ORDER BY ?s",
          {{"<urn:a>",no},{"<urn:b>",yes}});
    check("SELECT ?a ?b ?c { BIND(EXISTS {} AS ?a) BIND(NOT EXISTS {} AS ?b) "
          "BIND(NOT EXISTS { ?s <urn:missing> ?v } AS ?c) }", {{yes,no,yes}});
    check("SELECT ?s ?flag { ?s <urn:p> ?o BIND(EXISTS { ?s <urn:q> ?local "
          "FILTER EXISTS { ?s <urn:p> ?o } } AS ?flag) } ORDER BY ?s",
          {{"<urn:a>",yes},{"<urn:b>",no}});
    check("SELECT ?flag { BIND(EXISTS { BIND(EXISTS {} AS ?inner) FILTER(?inner) } AS ?flag) }", {{yes}});
    check("SELECT ?flag { BIND(IF(false, EXISTS { ?x ?y ?z }, true) AS ?flag) }", {{yes}});
    check("SELECT ?flag { BIND(IF(true, ?missing, EXISTS {}) AS ?flag) }", {{""}});
    const auto profile = disk.profile(exact, [](const auto&) {});
    require(profile.algebra.exists_checks == 4 && profile.algebra.exists_matches == 3 &&
            profile.algebra.bind_rows == 4 &&
            std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists") != profile.plan.operators.end(),
            "BIND existence appears in EXPLAIN and PROFILE, one check per left solution");
    const auto skipped = disk.profile(parse("SELECT ?flag { BIND(true || EXISTS { ?x ?y ?z } AS ?flag) }"),
                                      [](const auto&) {});
    require(skipped.algebra.exists_checks == 0 && skipped.output_rows == 1, "BIND short circuit does not open inner scan");
    const auto named_path = temp.path / "named.tb";
    const auto named = build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n"
                             "<urn:b> <urn:q> <urn:tag> .\n");
    named.save(named_path);
    Dataset ds(disk);
    ds.add_graph("<urn:g>", Store::open_disk(named_path, 1024 * 1024));
    const auto scoped = [&](const char* q, const Rows& truth) {
        Rows rows;
        ds.select(parse(q), [&](const auto& row) { rows.emplace_back(row.begin(),row.end()); });
        require(rows == truth,q);
    };
    scoped("SELECT ?s ?has { GRAPH <urn:g> { ?s <urn:p> ?o BIND(EXISTS { ?s <urn:q> ?tag } AS ?has) } } ORDER BY ?s",
           {{"<urn:a>",no},{"<urn:b>",yes}});
    scoped("SELECT ?g ?s ?has { GRAPH ?g { ?s <urn:p> ?o BIND(EXISTS { ?s <urn:q> ?tag } AS ?has) } } ORDER BY ?s",
           {{"<urn:g>","<urn:a>",no},{"<urn:g>","<urn:b>",yes}});
    scoped("SELECT ?s ?has { ?s <urn:p> ?o BIND(EXISTS { GRAPH <urn:g> { ?s <urn:q> ?tag } } AS ?has) } ORDER BY ?s",
           {{"<urn:a>",no},{"<urn:b>",yes}});
    scoped("SELECT ?has { BIND(EXISTS { GRAPH <urn:missing> {} } AS ?has) }", {{no}});
    for (const auto text : {"SELECT ?s { ?s <urn:p> ?o } HAVING (EXISTS {})",
                            "SELECT ?s { ?s <urn:p> ?o BIND(EXISTS {} AS ?s) }"}) {
        require_error([&] { parse(text); }, "unimplemented expression context or reused BIND alias stays rejected");
    }
    std::stop_source stop;
    std::size_t emitted = 0;
    bool cancelled = false;
    try {
        disk.select_parallel(exact, [&](const auto&) { ++emitted; stop.request_stop(); }, 1, stop.get_token());
    } catch (const std::runtime_error& error) { cancelled = std::string_view(error.what()) == "query cancelled"; }
    require(cancelled && emitted == 1, "BIND EXISTS cancellation stops subsequent rows");
    // Deliberately constrain a deeply nested assignment's cursor reservation.
    const auto small = Store::open_disk(path, 64 * 1024);
    const auto deep = parse("SELECT ?f { BIND(EXISTS { ?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . "
                            "?d <urn:p> ?e . ?e <urn:p> ?g . ?g <urn:p> ?h } AS ?f) }");
    require_error([&] { run(small, deep); }, "BIND EXISTS includes inner cursor reservation in disk workspace");
    const auto corrupted_path = temp.path / "bind-exists-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-existence-object-marker\" .").save(corrupted_path);
    auto raw = read(corrupted_path);
    const auto at = raw.find("unique-corrupt-existence-object-marker");
    require(at != std::string::npos && raw.find("unique-corrupt-existence-object-marker",at+1)==std::string::npos,
            "unique inner dictionary marker");
    raw[at] ^= 1;
    write(corrupted_path,raw);
    const auto damaged = Store::open_disk(corrupted_path,1024*1024);
    require_error([&] { run(damaged,parse("SELECT ?f { BIND(EXISTS { <urn:a> <urn:q> ?v } AS ?f) }")); },
                  "BIND EXISTS rejects touched corrupt dictionary record");
    require(run(damaged,parse("SELECT ?f { BIND(true || EXISTS { <urn:a> <urn:q> ?v } AS ?f) }")) == Rows{{yes}},
            "short-circuit does not access corrupt inner dictionary data");
    const auto root = temp.path / "bind-exists-managed";
    Dataset initial(eager);
    initial.add_graph("<urn:g>",named);
    DatasetStore::create(root,initial);
    const auto old = DatasetStore::open(root);
    const auto head = read(root / "HEAD");
    const auto update = "INSERT { ?s <urn:flag> ?has } WHERE { ?s <urn:p> ?o "
                        "BIND(EXISTS { GRAPH <urn:g> { ?s <urn:q> ?tag } } AS ?has) }";
    const auto verify = parse("SELECT ?s ?has { ?s <urn:flag> ?has } ORDER BY ?s");
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream bad(std::string(update) + "; CLEAR GRAPH <urn:missing>");
        require_error<std::exception>([&]{tx.apply_sparql(bad);},"failed later update aborts BIND result");
        require_error<std::logic_error>([&]{tx.commit();},"failed BIND update cannot publish");
        require(read(root/"HEAD")==head,"failed BIND update leaves HEAD unchanged");
    }
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream request(update);
        require(tx.apply_sparql(request).inserted == 2 && tx.commit().inserted == 2,"managed BIND EXISTS commits exactly two flags");
    }
    Rows current,previous;
    DatasetStore::open(root).select(verify,[&](const auto& r){current.emplace_back(r.begin(),r.end());});
    old.select(verify,[&](const auto& r){previous.emplace_back(r.begin(),r.end());});
    require(previous.empty() && current==Rows{{"<urn:a>",no},{"<urn:b>",yes}},
            "reopened dataset has exact flags and old reader unchanged");
    std::istringstream forbidden(update);
    require_error([&]{Store::sparql_update(path,forbidden);},"single-graph write rejects unavailable GRAPH inside BIND");
    require(run(Store::open(path),verify).empty(),"rejected single-graph update never publishes");
    std::istringstream allowed("INSERT { ?s <urn:flag> ?has } WHERE { ?s <urn:p> ?o "
                               "BIND(EXISTS { ?s <urn:q> ?tag } AS ?has) }");
    require(Store::sparql_update(path,allowed,1024*1024).inserted == 2 &&
            run(Store::open_disk(path,1024*1024),verify)==Rows{{"<urn:a>",yes},{"<urn:b>",no}},
            "bounded single-graph update persists exact local BIND EXISTS");
    std::cout << "BIND EXISTS and NOT EXISTS preserve typed bags, active graphs, limits, cancellation, CRC and update atomicity\n";
}

void select_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "select-exists.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n"
                             "<urn:a> <urn:q> <urn:x> .\n<urn:a> <urn:q> <urn:y> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const std::string yes = "\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const std::string no = "\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto check = [&](const char* text, const Rows& truth) {
        const auto query = parse(text);
        require(run(eager,query)==truth && run(disk,query)==truth,text);
    };
    const auto q = parse("SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?flag) ?local "
                         "{ VALUES ?s { <urn:a> <urn:a> <urn:b> UNDEF } }");
    const Rows exact{{"",yes,""},{"<urn:a>",yes,""},{"<urn:a>",yes,""},{"<urn:b>",no,""}};
    require(run(eager,q)==exact && run(disk,q)==exact,"SELECT EXISTS typed bag, unbound and hidden local");
    check("SELECT ?s (NOT EXISTS { ?s <urn:q> ?local } AS ?flag) {} VALUES ?s { <urn:a> <urn:b> }",
          {{"<urn:a>",no},{"<urn:b>",yes}});
    check("SELECT (EXISTS {} AS ?has) (NOT EXISTS {} AS ?missing) {}",{{yes,no}});
    check("SELECT (IF(false,EXISTS { ?a ?b ?c },true) AS ?flag) {}",{{yes}});
    check("SELECT (IF(true,?missing,EXISTS {}) AS ?flag) {}",{{""}});
    check("SELECT ?s (EXISTS { ?s <urn:q> ?local FILTER EXISTS { ?s <urn:p> ?o } } AS ?flag) "
          "{ ?s <urn:p> ?o }",{{"<urn:a>",yes},{"<urn:b>",no}});
    const auto ordered = parse("SELECT DISTINCT ?s (EXISTS { ?s <urn:q> ?local } AS ?flag) "
                               "{ VALUES ?s { <urn:a> <urn:a> <urn:b> } } ORDER BY DESC(?flag) ?s LIMIT 1 OFFSET 1");
    Rows eordered,dordered;
    eager.select(ordered,[&](const auto& r){eordered.emplace_back(r.begin(),r.end());});
    disk.select(ordered,[&](const auto& r){dordered.emplace_back(r.begin(),r.end());});
    require(eordered==Rows{{"<urn:b>",no}} && dordered==eordered,"SELECT EXISTS aliases, DISTINCT, ORDER/LIMIT/OFFSET");
    check("SELECT ?s ?flag { { SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?flag) "
          "{ VALUES ?s { <urn:a> <urn:b> } } } }",{{"<urn:a>",yes},{"<urn:b>",no}});
    const auto profile=disk.profile(q,[](const auto&){});
    require(profile.algebra.exists_checks==4 && profile.algebra.exists_matches==3 &&
            std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
            "SELECT EXISTS profile/explain includes nested patterns");
    const auto subprofile=disk.profile(parse("SELECT ?flag { { SELECT (EXISTS {} AS ?flag) {} } }"),[](const auto&){});
    require(std::find(subprofile.plan.operators.begin(),subprofile.plan.operators.end(),"exists")!=subprofile.plan.operators.end(),
            "nested SELECT projection contributes an EXPLAIN existence operator");
    const auto skipped=disk.profile(parse("SELECT (true || EXISTS { ?a ?b ?c } AS ?flag) {}"),[](const auto&){});
    require(skipped.algebra.exists_checks==0 && skipped.output_rows==1,"SELECT expression short circuit skips inner graph");
    const auto named_path=temp.path/"named.tb";
    build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n"
          "<urn:b> <urn:q> <urn:tag> .\n").save(named_path);
    Dataset ds(disk);
    ds.add_graph("<urn:g>",Store::open_disk(named_path,1024*1024));
    const auto scoped=[&](const char* text,const Rows& truth){
        Rows rows;ds.select(parse(text),[&](const auto& r){rows.emplace_back(r.begin(),r.end());});
        std::sort(rows.begin(),rows.end());require(rows==truth,text);
    };
    scoped("SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?flag) { GRAPH <urn:g> { ?s <urn:p> ?o } }",
           {{"<urn:a>",yes},{"<urn:b>",no}});
    scoped("SELECT ?s (EXISTS { GRAPH <urn:g> { ?s <urn:q> ?local } } AS ?flag) { ?s <urn:p> ?o }",
           {{"<urn:a>",no},{"<urn:b>",yes}});
    scoped("SELECT ?s ?flag { GRAPH ?g { { SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?flag) "
           "{ ?s <urn:p> ?o } } } }",{{"<urn:a>",no},{"<urn:b>",yes}});
    scoped("SELECT (EXISTS { GRAPH <urn:missing> {} } AS ?flag) {}",{{no}});
    for(const auto text:{"SELECT (EXISTS { ?local <urn:p> <urn:o> } AS ?f) (COUNT(*) AS ?n) {}",
                         "SELECT (EXISTS { ?s <urn:p> ?local } AS ?f) WHERE { ?s <urn:p> ?o } GROUP BY ?s",
                         "SELECT (COUNT(EXISTS {}) AS ?n) {}",
                         "SELECT (SUM(IF(EXISTS {},ABS(1),0)) AS ?n) {}",
                         "SELECT (EXISTS {} AS ?f) {} HAVING(true)",
                         "SELECT ?s { ?s <urn:p> ?o } HAVING(EXISTS {})",
                         "SELECT (EXISTS {} AS ?s) { ?s <urn:p> ?o }"})
        require_error([&]{parse(text);},"aggregate/modifier EXISTS or conflicting projection alias remains rejected");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(q,[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"SELECT EXISTS cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string body="?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . ?d <urn:p> ?e . ?e <urn:p> ?g . ?g <urn:p> ?h";
    const auto deep=parse("SELECT (EXISTS { "+body+" } AS ?flag) {}");
    const auto subdeep=parse("SELECT ?flag { { SELECT (EXISTS { "+body+" } AS ?flag) {} } }");
    require_error([&]{run(small,deep);},"SELECT EXISTS reserves inner cursors at root");
    require_error([&]{run(small,subdeep);},"nested SELECT EXISTS reserves inner cursors in enclosing budget");
    const auto damaged_path=temp.path/"select-exists-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-select-existence-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-corrupt-select-existence-marker";auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique SELECT EXISTS CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT (EXISTS { <urn:a> <urn:q> ?v } AS ?f) {}"));},
                  "SELECT EXISTS rejects touched corrupt dictionary record");
    require(run(damaged,parse("SELECT (true || EXISTS { <urn:a> <urn:q> ?v } AS ?f) {}"))==Rows{{yes}},
            "SELECT EXISTS short circuit does not access untouched corruption");
    std::cout << "Non-aggregate SELECT EXISTS projections preserve typed bags, scopes, modifiers, workspace, cancellation and CRC\n";
}

void grouped_select_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"grouped-select-exists.tb";
    const auto eager=build("<urn:a> <urn:p> <urn:x> .\n<urn:a> <urn:p> <urn:y> .\n"
                           "<urn:b> <urn:p> <urn:x> .\n<urn:a> <urn:q> <urn:w> .\n"
                           "<urn:count> <urn:number> \"2\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    eager.save(path);const auto disk=Store::open_disk(path,1024*1024);
    const std::string a="<urn:a>",b="<urn:b>";
    const std::string yes="\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>", no="\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto integer=[](int n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string where=" { ?s <urn:p> ?v } GROUP BY ?s",order=" ORDER BY ?s", witness="EXISTS { ?s <urn:q> <urn:w> }";
    const std::string query="SELECT ?s (COUNT(*) AS ?n) ("+witness+" AS ?f)"+where;
    const auto check=[&](const std::string& q,const Rows& truth){
        const auto parsed=parse(q);Rows x,y;
        eager.select(parsed,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        disk.select(parsed,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,q.c_str());
    };
    check(query+order,{{a,integer(2),yes},{b,integer(1),no}});
    check("SELECT ?s (NOT "+witness+" AS ?f)"+where+order,{{a,no},{b,yes}});
    check("SELECT ?s (IF("+witness+",COUNT(*),0) AS ?n)"+where+order,{{a,integer(2)},{b,integer(0)}});
    check("SELECT ?s (COUNT(*) AS ?n) (EXISTS { <urn:count> <urn:number> ?n } AS ?f)"+where+order,
          {{a,integer(2),yes},{b,integer(1),no}});
    check("SELECT ?s (?s AS ?alias) (EXISTS { ?alias <urn:q> <urn:w> } AS ?f)"+where+order,{{a,a,yes},{b,b,no}});
    check("SELECT ?s (COUNT(*) AS ?n) ("+witness+" AS ?f)"+where+" HAVING(COUNT(*)=1)"+order,{{b,integer(1),no}});
    check(query+" HAVING(EXISTS { ?s <urn:q> ?local })"+order,{{a,integer(2),yes}});
    check("SELECT ?s ("+witness+" AS ?f)"+where+order+" VALUES ?s { <urn:a> <urn:a> <urn:b> }",{{a,yes},{a,yes},{b,no}});
    check("SELECT DISTINCT ?s ("+witness+" AS ?f)"+where+" ORDER BY DESC(?f) ?s LIMIT 1 OFFSET 1 VALUES ?s { <urn:a> <urn:a> <urn:b> }",{{b,no}});
    check("SELECT ?s (COUNT(*) AS ?n) ("+witness+" AS ?f) { VALUES ?s { <urn:b> UNDEF } } GROUP BY ?s ORDER BY ?s",
          {{"",integer(1),yes},{b,integer(1),no}});
    check("SELECT (COUNT(*) AS ?n) (EXISTS { <urn:a> <urn:q> <urn:w> } AS ?f) { ?s <urn:absent> ?v }",{{integer(0),yes}});
    check("SELECT (EXISTS {} AS ?f) (COUNT(*) AS ?n) {}",{{yes,integer(1)}});
    check("SELECT (EXISTS { <urn:a> <urn:q> <urn:w> } AS ?f) (COUNT(*) AS ?n) { ?s <urn:absent> ?v } GROUP BY ?s",{});
    check("SELECT ?key (EXISTS { ?key <urn:q> <urn:w> } AS ?f) { ?s <urn:p> ?v } GROUP BY (?s AS ?key) ORDER BY ?key",{{a,yes},{b,no}});
    check("SELECT ?s (IF(true,1/0,"+witness+") AS ?f)"+where+order,{{a,""},{b,""}});
    const auto profile=disk.profile(parse(query),[](const auto&){});
    require(profile.algebra.exists_checks==2 && profile.algebra.exists_matches==1 &&
        std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
        "grouped SELECT projection checks each group and appears in explain");
    const auto skipped=disk.profile(parse("SELECT ?s (true || "+witness+" AS ?f)"+where),[](const auto&){});
    require(skipped.algebra.exists_checks==0 && skipped.output_rows==2,"grouped projection short circuit");
    const auto np=temp.path/"grouped-select-named.tb";
    build("<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:x> .\n<urn:b> <urn:q> <urn:w> .\n").save(np);
    Dataset ds(eager),dd(disk);ds.add_graph("<urn:g>",Store::open(np));dd.add_graph("<urn:g>",Store::open_disk(np,1024*1024));
    auto scoped=[&](const std::string& text,const Rows& truth){
        Rows x,y;const auto q=parse(text);ds.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        dd.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});require(x==truth && y==truth,text.c_str());
    };
    scoped("SELECT ?s (EXISTS { GRAPH <urn:g> { ?s <urn:q> <urn:w> } } AS ?f)"+where+order,{{a,no},{b,yes}});
    scoped("SELECT ?s ("+witness+" AS ?f) { GRAPH <urn:g> { ?s <urn:p> ?v } } GROUP BY ?s"+order,{{a,yes},{b,no}});
    for(const auto graph:{"<urn:g>","?g"})
        scoped(std::string("SELECT ?s ?f { GRAPH ")+graph+" { { SELECT ?s ("+witness+" AS ?f)"+where+" } } }"+order,{{a,no},{b,yes}});
    scoped("SELECT ?s (EXISTS { GRAPH <urn:missing> { ?s <urn:q> <urn:w> } } AS ?f)"+where+order,{{a,no},{b,no}});
    for(const auto text:{
        "SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?v <urn:q> <urn:w> } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?later <urn:q> <urn:w> } AS ?f) (?s AS ?later) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?f <urn:q> <urn:w> } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?s <urn:q> <urn:w> FILTER(true) } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?s <urn:q>+ <urn:w> } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?s <urn:q> [] } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s (EXISTS { ?s <urn:q> <urn:w> } AS ?f) { ?s <urn:p> ?v } GROUP BY ?s VALUES ?new { <urn:a> }",
        "SELECT ?s (COUNT(EXISTS { ?s <urn:q> <urn:w> }) AS ?n) { ?s <urn:p> ?v } GROUP BY ?s",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> ?local }"})
        require_error([&]{parse(text);},"grouped SELECT witness scope remains fail closed");
    auto manual=parse("SELECT ?s (EXISTS { ?s <urn:q> ?local } AS ?f) { ?s <urn:p> ?v }");
    manual.group_by={"s"};
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic grouped SELECT witness with local rejected");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(parse(query),[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"grouped projection cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string body="<urn:a> <urn:p> <urn:x> . <urn:a> <urn:p> <urn:y> . <urn:b> <urn:p> <urn:x> . "
                           "<urn:a> <urn:q> <urn:w> . <urn:x> <urn:q> <urn:y> . <urn:y> <urn:q> <urn:w>";
    require_error([&]{run(small,parse("SELECT (EXISTS { "+body+" } AS ?f) (COUNT(*) AS ?n) {}"));},"grouped projection reserves witness cursors");
    require_error([&]{run(small,parse("SELECT ?f { { SELECT (EXISTS { "+body+" } AS ?f) (COUNT(*) AS ?n) {} } }"));},"nested grouped projection reserves witness cursors");
    const auto damaged_path=temp.path/"grouped-select-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-grouped-select-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-corrupt-grouped-select-marker";auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique grouped SELECT CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT (EXISTS { <urn:a> <urn:q> ?v } AS ?f) (COUNT(*) AS ?n) { VALUES ?v { UNDEF } } GROUP BY ?v"));},"grouped SELECT validates touched CRC");
    require(run(damaged,parse("SELECT (true || EXISTS { <urn:a> <urn:q> ?v } AS ?f) (COUNT(*) AS ?n) { VALUES ?v { UNDEF } } GROUP BY ?v"))==Rows{{yes,integer(1)}},
        "grouped SELECT skips corrupt witness in short circuit");
    std::cout<<"Grouped SELECT scalar EXISTS profile preserves exact group keys, ordered aliases, scope, budgets, cancellation and CRC\n";
}

void conditional_aggregate_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"conditional-aggregate-exists.tb";
    const auto eager=build("<urn:l1> <urn:factory> <urn:f1> .\n<urn:l1> <urn:qty> \"3\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                           "<urn:l2> <urn:factory> <urn:f1> .\n<urn:l2> <urn:qty> \"4\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                           "<urn:l3> <urn:factory> <urn:f2> .\n<urn:l3> <urn:qty> \"5\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                           "<urn:l4> <urn:factory> <urn:f2> .\n<urn:l4> <urn:qty> \"6\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                           "<urn:l1> <urn:flag> <urn:yes> .\n<urn:l3> <urn:flag> <urn:yes> .\n"
                           "<urn:l3> <urn:flag> <urn:other> .\n"
                           "_:same <urn:blankFactory> <urn:f1> .\n_:same <urn:flag> <urn:yes> .\n");
    eager.save(path);const auto disk=Store::open_disk(path,1024*1024);
    const std::string f1="<urn:f1>",f2="<urn:f2>";
    const auto integer=[](int n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string where=" { ?line <urn:factory> ?f ; <urn:qty> ?qty }";
    const std::string group=" GROUP BY ?f ORDER BY ?f";
    const std::string witness="EXISTS { ?line <urn:flag> <urn:yes> }";
    const std::string selected="SUM(IF("+witness+",?qty,0))";
    const std::string counted="COUNT(IF("+witness+",?line,?missing))";
    auto check=[&](const std::string& text,const Rows& truth){
        const auto q=parse(text);Rows x,y;
        eager.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        disk.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,text.c_str());
    };
    const auto query="SELECT ?f ("+selected+" AS ?sum) ("+counted+" AS ?n)"+where+group;
    check(query,{{f1,integer(3),integer(1)},{f2,integer(5),integer(1)}});
    check("SELECT ("+selected+" AS ?sum) ("+counted+" AS ?n)"+where,{{integer(8),integer(2)}});
    check("SELECT ?f (SUM(IF("+witness+",1,0)) AS ?n)"+where+group,{{f1,integer(1)},{f2,integer(1)}});
    check("SELECT ?f (COUNT(IF(NOT "+witness+",?line,?missing)) AS ?n)"+where+group,{{f1,integer(1)},{f2,integer(1)}});
    check("SELECT (SUM(IF(EXISTS { ?line <urn:flag> ?local },1,0)) AS ?n)"+where,{{integer(2)}});
    check("SELECT (SUM(IF("+witness+",1,0)) AS ?sum) (COUNT(IF("+witness+",?line,?missing)) AS ?n) { VALUES ?line { <urn:l1> UNDEF } }",{{integer(2),integer(1)}});
    check("SELECT ?f ("+selected+" AS ?sum) ("+counted+" AS ?n) (COUNT(DISTINCT *) AS ?d) (COUNT(DISTINCT ?line) AS ?u) "
          "{ ?line <urn:factory> ?f ; <urn:qty> ?qty VALUES ?copy { 1 1 2 } }"+group,
          {{f1,integer(9),integer(3),integer(4),integer(2)},{f2,integer(15),integer(3),integer(4),integer(2)}});
    check("SELECT (SUM(IF("+witness+",?qty,0)) AS ?sum) (COUNT(IF("+witness+",?line,?missing)) AS ?n) { ?line <urn:absent> ?qty }",
          {{integer(0),integer(0)}});
    check("SELECT ?line (SUM(IF("+witness+",1,0)) AS ?sum) { ?line <urn:absent> ?qty } GROUP BY ?line",{});
    check("SELECT (COUNT(IF(EXISTS {},?missing,1)) AS ?n) {}",{{integer(0)}});
    check("SELECT (SUM(IF(EXISTS {},\"bad\",0)) AS ?sum) {}",{{""}});
    check("SELECT (SUM(IF(EXISTS {},?missing,0)) AS ?sum) {}",{{""}});
    check("SELECT ?k (SUM(IF(EXISTS { ?k <urn:flag> <urn:yes> },1,0)) AS ?n)"+where+" GROUP BY (?line AS ?k) ORDER BY ?k",
          {{"<urn:l1>",integer(1)},{"<urn:l2>",integer(0)},{"<urn:l3>",integer(1)},{"<urn:l4>",integer(0)}});
    check("SELECT ?f (COUNT(*) AS ?n)"+where+" GROUP BY ?f HAVING("+selected+" >= 5) ORDER BY ?f",{{f2,integer(2)}});
    check("SELECT ?f (COUNT(*) AS ?n)"+where+" GROUP BY ?f ORDER BY DESC("+selected+") ?f",{{f2,integer(2)},{f1,integer(2)}});
    const auto profile=disk.profile(parse(query),[](const auto&){});
    require(profile.algebra.exists_checks==8 && profile.algebra.exists_matches==4 &&
        std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
        "conditional aggregate checks every input solution for each qualifying witness");
    const auto np=temp.path/"conditional-aggregate-named.tb";
    build("<urn:l1> <urn:factory> <urn:f1> .\n<urn:l1> <urn:qty> \"3\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
          "<urn:l2> <urn:factory> <urn:f1> .\n<urn:l2> <urn:qty> \"4\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
          "<urn:l2> <urn:flag> <urn:yes> .\n_:same <urn:blankFactory> <urn:f1> .\n_:same <urn:flag> <urn:yes> .\n").save(np);
    Dataset ds(eager),dd(disk);ds.add_graph("<urn:g>",Store::open(np));dd.add_graph("<urn:g>",Store::open_disk(np,1024*1024));
    auto scoped=[&](const std::string& text,const Rows& truth){
        const auto q=parse(text);Rows x,y;ds.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        dd.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});require(x==truth && y==truth,text.c_str());
    };
    scoped("SELECT ?f (SUM(IF(EXISTS { GRAPH <urn:g> { ?line <urn:flag> <urn:yes> } },?qty,0)) AS ?sum)"+where+group,{{f1,integer(4)},{f2,integer(0)}});
    scoped("SELECT ?f ("+selected+" AS ?sum) { GRAPH <urn:g> { ?line <urn:factory> ?f ; <urn:qty> ?qty } }"+group,{{f1,integer(3)}});
    for(const auto graph:{"<urn:g>","?g"})
        scoped(std::string("SELECT ?f ?sum { GRAPH ")+graph+" { { SELECT ?f ("+selected+" AS ?sum)"+where+" GROUP BY ?f } } }",{{f1,integer(4)}});
    scoped("SELECT ?f (COUNT(IF(EXISTS { ?b <urn:flag> <urn:yes> },?b,?missing)) AS ?n) { ?b <urn:blankFactory> ?f } GROUP BY ?f",{{f1,integer(1)}});
    scoped("SELECT ?f (COUNT(IF(EXISTS { GRAPH <urn:g> { ?b <urn:flag> <urn:yes> } },?b,?missing)) AS ?n) { ?b <urn:blankFactory> ?f } GROUP BY ?f",{{f1,integer(0)}});
    scoped("SELECT ?f (COUNT(IF(EXISTS { ?b <urn:flag> <urn:yes> },?b,?missing)) AS ?n) { GRAPH <urn:g> { ?b <urn:blankFactory> ?f } } GROUP BY ?f",{{f1,integer(0)}});
    for(const auto text:{
        "SELECT (COUNT(EXISTS {}) AS ?n) {}",
        "SELECT (COUNT(DISTINCT EXISTS {}) AS ?n) {}",
        "SELECT (AVG(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (MIN(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (MAX(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (SAMPLE(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (GROUP_CONCAT(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (SUM(DISTINCT IF(EXISTS {},ABS(1),0)) AS ?n) {}",
        "SELECT (COUNT(DISTINCT IF(EXISTS { FILTER(true) },1,0)) AS ?n) {}",
        "SELECT (COUNT(DISTINCT IF(EXISTS { ?x <urn:q>+ ?y },1,0)) AS ?n) {}",
        "SELECT (SUM(DISTINCT IF(true,IF(EXISTS {},1,0),0)) AS ?n) {}",
        "SELECT (AVG(IF(EXISTS {},1,0)) AS ?n) {}",
        "SELECT (SUM(IF(EXISTS {},RAND(),0)) AS ?n) {}",
        "SELECT (SUM(IF(true,IF(EXISTS {},1,0),0)) AS ?n) {}",
        "SELECT (SUM(IF(EXISTS {} && true,1,0)) AS ?n) {}",
        "SELECT (COUNT(IF(EXISTS { FILTER(true) },1,0)) AS ?n) {}",
        "SELECT (COUNT(IF(EXISTS { ?x <urn:q>+ ?y },1,0)) AS ?n) {}",
        "SELECT (SUM(IF(EXISTS {},1,EXISTS {})) AS ?n) {}",
        "SELECT ?g { ?s <urn:p> ?o } GROUP BY (IF(EXISTS {},1,0) AS ?g)"})
        require_error([&]{parse(text);},"conditional aggregate rejects excluded expression scope");
    auto manual=parse("SELECT (COUNT(?s) AS ?n) { ?s <urn:p> ?o }");
    auto scalar=parse("SELECT (EXISTS {} AS ?f) {}");
    manual.aggregates.front().expression=scalar.select_expressions.front().expression;
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic direct aggregate EXISTS rejected");
    manual.aggregates.front().distinct=true;
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic DISTINCT direct aggregate EXISTS rejected");
    auto unsupported=parse("SELECT (SUM(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}");
    unsupported.aggregates.front().kind=triplebit::Query::Aggregate::Kind::Avg;
    require_error<std::invalid_argument>([&]{run(disk,unsupported);},"programmatic DISTINCT conditional AVG rejected");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(parse(query),[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"conditional aggregate cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string body="?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . ?d <urn:p> ?e . ?e <urn:p> ?g . ?g <urn:p> ?h";
    require_error([&]{run(small,parse("SELECT (SUM(IF(EXISTS { "+body+" },1,0)) AS ?n) {}"));},"aggregate reserves witness cursors");
    require_error([&]{run(small,parse("SELECT ?n { { SELECT (SUM(IF(EXISTS { "+body+" },1,0)) AS ?n) {} } }"));},"nested aggregate reserves witness cursors");
    const auto damaged_path=temp.path/"conditional-aggregate-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-conditional-aggregate-crc-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-conditional-aggregate-crc-marker";auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique aggregate CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT (SUM(IF(EXISTS { <urn:a> <urn:q> ?v },1,0)) AS ?n) { VALUES ?g { 1 } } GROUP BY ?g"));},"pre-spill aggregate witness validates touched CRC");
    require(run(damaged,parse("SELECT (SUM(IF(EXISTS {},1,0)) AS ?n) {}"))==Rows{{integer(1)}},"empty witness does not touch corrupt record");
    // Force external grouping and DISTINCT * companion spill. One witness
    // value per input (including repeated VALUES rows) precedes ordinary
    // row fields in the grouping sort record and must not enter its domain.
    const auto spill_path=temp.path/"conditional-aggregate-spill.tb";
    std::ostringstream data;
    constexpr int items=2400;
    for(int i=0;i<items;++i) {
        data<<"<urn:item:"<<i<<"> <urn:factory> <urn:f"<<(i%2+1)<<"> .\n";
        if(i%3==0) data<<"<urn:item:"<<i<<"> <urn:flag> <urn:yes> .\n";
    }
    const auto spill_eager=build(data.str());spill_eager.save(spill_path);
    const auto spill_disk=Store::open_disk(spill_path,256*1024);
    const auto spill_query=parse("SELECT ?f (SUM(IF(EXISTS { ?line <urn:flag> <urn:yes> },1,0)) AS ?n) (COUNT(DISTINCT *) AS ?d) "
                                 "{ ?line <urn:factory> ?f VALUES ?copy { 1 1 2 } } GROUP BY ?f ORDER BY ?f");
    Rows x,y;spill_eager.select(spill_query,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
    const auto p=spill_disk.profile(spill_query,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
    require(x==y && y==Rows{{f1,integer(1200),integer(2400)},{f2,integer(1200),integer(2400)}} &&
        p.algebra.exists_checks==7200 && p.algebra.exists_matches==2400 &&
        p.algebra.group_spill_runs>0 && p.algebra.aggregate_distinct_spill_runs>0,
        "forced grouping spill preserves witness prefix and exact DISTINCT solution domain");
    const auto error_query=parse("SELECT ?f (SUM(IF(EXISTS { ?line <urn:flag> <urn:yes> . ?line <urn:factory> <urn:f1> },?missing,0)) AS ?n) "
                                 "(COUNT(DISTINCT *) AS ?d) { ?line <urn:factory> ?f VALUES ?copy { 1 1 2 } } GROUP BY ?f ORDER BY ?f");
    Rows error_rows;
    const auto error_profile=spill_disk.profile(error_query,[&](const auto& r){error_rows.emplace_back(r.begin(),r.end());});
    require(error_rows==run(spill_eager,error_query) &&
        error_rows==Rows{{f1,"",integer(2400)},{f2,integer(0),integer(2400)}} &&
        error_profile.algebra.exists_checks==7200 && error_profile.algebra.exists_matches==1200 &&
        error_profile.algebra.group_spill_runs>0 && error_profile.algebra.aggregate_distinct_spill_runs>0,
        "spilled conditional SUM error field poisons only its group without changing DISTINCT solution domain");
    std::cout<<"Conditional aggregate EXISTS exact pre-group values, spill/DISTINCT, graph scopes, budget, cancel and CRC\n";
}

void conditional_arithmetic_aggregate_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    using Expr=triplebit::Query::Expression;
    using Op=Expr::Op;
    const TempDirectory temp;
    const auto path=temp.path/"arithmetic-default.tb", named=temp.path/"arithmetic-shipping.tb";
    const auto base=build("<urn:c> <urn:sent> <urn:cross-graph-decoy> .\n");
    const auto shipping=build("<urn:a> <urn:sent> <urn:w1> .\n<urn:a> <urn:sent> <urn:w2> .\n"
                              "<urn:b> <urn:sent> <urn:w3> .\n<urn:d> <urn:sent> <urn:w4> .\n"
                              "<urn:f> <urn:sent> <urn:w5> .\n");
    base.save(path);shipping.save(named);
    Dataset eager(base),disk(Store::open_disk(path,1024*1024));
    eager.add_graph("<urn:shipping>",shipping);disk.add_graph("<urn:shipping>",Store::open_disk(named,1024*1024));
    const auto integer=[](std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const auto decimal=[](std::string_view n){return "\""+std::string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#decimal>";};
    const std::string witness="EXISTS { GRAPH <urn:shipping> { ?line <urn:sent> ?local } }";
    const std::string input="VALUES (?g ?line ?qty ?price) { "
        "(<urn:g1> <urn:a> 2 3) (<urn:g1> <urn:a> 2 3) (<urn:g1> <urn:b> 3 2) "
        "(<urn:g1> <urn:c> 5 7) (<urn:g1> <urn:d> 4 2) "
        "(<urn:g2> <urn:e> 2 10) (<urn:g2> <urn:f> 2 5) }";
    const std::string expr="IF("+witness+",?qty * ?price,0)";
    const auto exact=[&](const std::string& text,const Rows& expected){
        const auto q=parse(text);Rows a,b;
        eager.select(q,[&](const auto& row){a.emplace_back(row.begin(),row.end());});
        disk.select(q,[&](const auto& row){b.emplace_back(row.begin(),row.end());});
        require(a==expected && b==expected,text.c_str());
    };
    const std::string grouped=" GROUP BY ?g ORDER BY ?g";
    exact("SELECT ?g (SUM("+expr+") AS ?sum) (SUM(DISTINCT "+expr+") AS ?ds) (COUNT("+expr+") AS ?n) "
          "(COUNT(DISTINCT "+expr+") AS ?dn) (COUNT(DISTINCT *) AS ?domain) {"+input+"}"+grouped,
          {{"<urn:g1>",integer(26),integer(14),integer(5),integer(3),integer(4)},
           {"<urn:g2>",integer(10),integer(10),integer(2),integer(2),integer(2)}});
    exact("SELECT ?g (SUM(?v) AS ?sum) (SUM(DISTINCT ?v) AS ?ds) (COUNT(?v) AS ?n) "
          "(COUNT(DISTINCT ?v) AS ?dn) {"+input+" BIND("+expr+" AS ?v)}"+grouped,
          {{"<urn:g1>",integer(26),integer(14),integer(5),integer(3)},{"<urn:g2>",integer(10),integer(10),integer(2),integer(2)}});
    exact("SELECT ?g (COUNT(DISTINCT *) AS ?domain) {"+input+"}"+grouped,
          {{"<urn:g1>",integer(4)},{"<urn:g2>",integer(2)}});
    exact("SELECT ?g (SUM(IF(NOT "+witness+",?qty * ?price,0)) AS ?sum) {"+input+"}"+grouped,
          {{"<urn:g1>",integer(35)},{"<urn:g2>",integer(20)}});
    exact("SELECT ?g (SUM(IF(EXISTS { ?line <urn:sent> ?local },?qty * ?price,0)) AS ?sum) {"+input+"}"+grouped,
          {{"<urn:g1>",integer(35)},{"<urn:g2>",integer(0)}});
    exact("SELECT ?g (COUNT(*) AS ?n) {"+input+"} GROUP BY ?g HAVING (SUM("+expr+") > 20) ORDER BY ?g",
          {{"<urn:g1>",integer(5)}});
    exact("SELECT ?g (COUNT(*) AS ?n) {"+input+"} GROUP BY ?g ORDER BY SUM(DISTINCT "+expr+") ?g",
          {{"<urn:g2>",integer(2)},{"<urn:g1>",integer(5)}});
    exact("SELECT (SUM(IF(EXISTS {},(3+2)*4-1,0)) AS ?v) {}",{{integer(19)}});
    exact("SELECT (SUM(IF(EXISTS {},1.5*3,0)) AS ?v) {}",{{decimal("4.5")}});
    exact("SELECT (SUM(IF(EXISTS {},3/2,0)) AS ?v) {}",{{decimal("1.5")}});
    exact("SELECT (COUNT(IF(EXISTS {},?x * 2,0)) AS ?n) (SUM(IF(EXISTS {},?x * 2,0)) AS ?v) "
          "{ VALUES ?x { 2 UNDEF 3 } }",{{integer(2),""}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?x * 2,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?x * 2,0)) AS ?v) "
          "{ VALUES ?x { 2 \"bad\" 2 } }",{{integer(1),""}});
    exact("SELECT (COUNT(IF(EXISTS {},1/?x,0)) AS ?n) (SUM(IF(EXISTS {},1/?x,0)) AS ?v) "
          "{ VALUES ?x { 0 2 } }",{{integer(1),""}});
    exact("SELECT (SUM(IF(EXISTS {},6*2,1/0)) AS ?v) (SUM(IF(NOT EXISTS {},?missing*2,8-1)) AS ?w) {}",
          {{integer(12),integer(7)}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?v*1,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v*1,0)) AS ?s) "
          R"({ VALUES ?v { "02"^^<http://www.w3.org/2001/XMLSchema#integer> "2"^^<http://www.w3.org/2001/XMLSchema#integer> } })",
          {{integer(1),integer(2)}});
    exact("SELECT (SUM(DISTINCT IF(EXISTS {},?x * 2,0)) AS ?v) { ?x <urn:absent> ?y }",{{integer(0)}});
    exact("SELECT ?x (SUM(IF(EXISTS {},?x * 2,0)) AS ?v) { ?x <urn:absent> ?y } GROUP BY ?x",{});
    exact("SELECT ?k (SUM(IF(EXISTS {},?k*2,0)) AS ?s) { VALUES ?v { 1 2 } } GROUP BY (?v+1 AS ?k) ORDER BY ?k",
          {{integer(2),integer(4)},{integer(3),integer(6)}});
    exact("SELECT ?k (SUM(IF(EXISTS {},?k*2,0)) AS ?s) { VALUES ?v { 1 2 } BIND(?v+1 AS ?k) } GROUP BY ?k ORDER BY ?k",
          {{integer(2),integer(4)},{integer(3),integer(6)}});

    // Explicit branches cap: exactly 8 nested binary levels accepted; one
    // more and an independently wide binary tree are rejected before execution.
    std::string deep="1";
    for(int i=0;i<8;++i) deep="("+deep+"+1)";
    exact("SELECT (SUM(IF(EXISTS {},"+deep+",0)) AS ?v) {}",{{integer(9)}});
    require_error([&]{parse("SELECT (SUM(IF(EXISTS {},("+deep+"+1),0)) AS ?v) {}");},"arithmetic branch depth cap");
    std::string wide="1";for(int i=0;i<5;++i)wide="("+wide+"+"+wide+")";
    require_error([&]{parse("SELECT (SUM(IF(EXISTS {},"+wide+",0)) AS ?v) {}");},"arithmetic branch operator cap");
    const auto valid=parse("SELECT (SUM(IF(EXISTS {},1+2,0)) AS ?v) {}");
    const auto check_invalid=[&](const auto& change){
        auto manual=valid;change(manual.aggregates.front().expression);
        require_error<std::invalid_argument>([&]{run(Store::open_disk(path,1024*1024),manual);},"malformed arithmetic aggregate AST");
    };
    check_invalid([](Expr& expr){expr.args[1].args.pop_back();});
    check_invalid([](Expr& expr){expr.args[1].args.push_back(expr.args[1].args.front());});
    check_invalid([](Expr& expr){expr.args[1].term={true,"hidden"};});
    check_invalid([](Expr& expr){expr.args[1].args[0].term.text.clear();});
    check_invalid([](Expr& expr){expr.args[1].op=Op::Rand;});
    check_invalid([](Expr& expr){expr.args[1].pattern=expr.args[0].pattern;});
    check_invalid([](Expr& expr){expr.args[0].term.text="unexpected";});
    check_invalid([](Expr& expr){expr.term.text="unexpected";});
    check_invalid([](Expr& expr){for(int i=0;i<9;++i){auto old=std::move(expr.args[1]);expr.args[1]={Op::Add,{}, {std::move(old),{Op::Term,{false,"1"},{}}}};}});

    // Force external group, RDF-term DISTINCT and original-ordinal replay
    // with real bounded disk work, not merely many input rows.
    std::ostringstream data;
    for(int i=0;i<10000;++i)
        data<<"<urn:line:"<<i<<"> <urn:number> \""<<(i%5000)<<"\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n";
    const auto large=build(data.str());const auto spill=temp.path/"arithmetic-spill.tb";large.save(spill);
    const auto bounded=Store::open_disk(spill,256*1024);
    const auto q=parse("SELECT ?g (SUM(DISTINCT IF(EXISTS { ?s <urn:number> 0 },1/0,?v * 2)) AS ?sum) "
        "(COUNT(DISTINCT IF(EXISTS { ?s <urn:number> 0 },1/0,?v * 2)) AS ?n) (COUNT(*) AS ?all) "
        "{ ?s <urn:number> ?v BIND(IF(?v<500,<urn:bad>,<urn:good>) AS ?g) } GROUP BY ?g ORDER BY ?g");
    Rows actual;
    const auto profile=bounded.profile(q,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==run(large,q) && actual==Rows{{"<urn:bad>","",integer(499),integer(1000)},
               {"<urn:good>",integer(24745500),integer(4500),integer(9000)}} &&
            profile.algebra.exists_checks==20000 && profile.algebra.exists_matches==4 &&
            profile.algebra.group_spill_runs>0 && profile.algebra.aggregate_distinct_spill_runs>0 &&
            profile.algebra.aggregate_replay_spill_runs>0 && profile.algebra.peak_workspace_bytes<=256*1024,
            "conditional arithmetic group + DISTINCT + replay spill and selected error");
    std::cout<<"Conditional arithmetic spill: groups="<<profile.algebra.group_spill_runs
             <<" distinct="<<profile.algebra.aggregate_distinct_spill_runs
             <<" replay="<<profile.algebra.aggregate_replay_spill_runs
             <<" checks="<<profile.algebra.exists_checks<<" peak_workspace_bytes="<<profile.algebra.peak_workspace_bytes<<"\n";
    std::stop_source stop;stop.request_stop();std::size_t emitted=0;bool cancelled=false;
    try{bounded.select_parallel(q,[&](const auto&){++emitted;},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&emitted==0,"conditional arithmetic pre-cancel emits no result");
    const auto damaged=temp.path/"arithmetic-damaged.tb";
    const std::string marker="unique-conditional-arithmetic-crc-marker";
    build("<urn:a> <urn:q> \""+marker+"\" .\n").save(damaged);
    auto bytes=read(damaged);const auto at=bytes.find(marker);
    require(at!=std::string::npos&&bytes.find(marker,at+1)==std::string::npos,"unique arithmetic CRC marker");
    bytes[at]^=1;write(damaged,bytes);const auto corrupt=Store::open_disk(damaged,1024*1024);
    bool crc=false;emitted=0;
    try{corrupt.select(parse("SELECT (SUM(IF(EXISTS { <urn:a> <urn:q> ?v },2*3,0)) AS ?s) {}"),[&](const auto&){++emitted;});}
    catch(const std::runtime_error& e){crc=std::string_view(e.what())=="invalid TripleBit snapshot: disk term checksum mismatch";}
    require(crc&&emitted==0,"conditional arithmetic checked witness CRC emits no partial result");
    require(run(corrupt,parse("SELECT (SUM(IF(EXISTS {},2*3,1/0)) AS ?s) {}"))==Rows{{integer(6)}},"untouched CRC remains unprobed");
}

void conditional_distinct_aggregate_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"conditional-distinct-default.tb", named=temp.path/"conditional-distinct-shipping.tb";
    const auto base=build("_:same <urn:blank> <urn:x> .\n_:same <urn:flag> <urn:yes> .\n");
    const auto shipping=build(R"(<urn:o1> <urn:step1> <urn:s1> .
<urn:o1> <urn:step1> <urn:s2> .
<urn:s1> <urn:step2> <urn:c> .
<urn:s2> <urn:step2> <urn:c> .
<urn:o2> <urn:step1> <urn:s3> .
<urn:s3> <urn:step2> <urn:c> .
<urn:c> <urn:step3> <urn:done> .
<urn:o3> <urn:step1> <urn:decoy> .
<urn:decoy> <urn:step2> <urn:other> .
<urn:other> <urn:step3> <urn:notdone> .
_:same <urn:flag> <urn:yes> .
)");
    base.save(path);shipping.save(named);
    Dataset eager(base),disk(Store::open_disk(path,1024*1024));
    eager.add_graph("<urn:shipping>",shipping);disk.add_graph("<urn:shipping>",Store::open_disk(named,1024*1024));
    const auto integer=[](std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string chain="?order <urn:step1> ?s . ?s <urn:step2> ?c . ?c <urn:step3> <urn:done>";
    const std::string witness="EXISTS { GRAPH <urn:shipping> { "+chain+" } }";
    const std::string input="VALUES (?order ?qty) { (<urn:o1> 2) (<urn:o1> 2) (<urn:o2> 2) (<urn:o3> 3) (UNDEF 4) }";
    const std::string count="COUNT(DISTINCT IF("+witness+",?order,?missing))";
    const std::string sum="SUM(DISTINCT IF("+witness+",?qty,0))";
    const auto exact=[&](const std::string& text,const Rows& expected){
        const auto q=parse(text);Rows a,b;
        eager.select(q,[&](const auto& row){a.emplace_back(row.begin(),row.end());});
        disk.select(q,[&](const auto& row){b.emplace_back(row.begin(),row.end());});
        require(a==expected && b==expected,text.c_str());
    };
    const std::string main_query="SELECT ("+count+" AS ?dc) ("+sum+" AS ?ds) (COUNT(IF("+witness+",?order,?missing)) AS ?c) "
        "(SUM(IF("+witness+",?qty,0)) AS ?total) (COUNT(*) AS ?rows) (COUNT(DISTINCT *) AS ?domain) { "+input+" }";
    exact(main_query,{{integer(2),integer(6),integer(3),integer(10),integer(5),integer(4)}});
    exact("SELECT ("+count+" AS ?dc) ("+sum+" AS ?ds) (COUNT(DISTINCT *) AS ?domain) { "+input+" VALUES ?g { <urn:g> } } GROUP BY ?g",
        {{integer(2),integer(6),integer(4)}});
    exact("SELECT (COUNT(DISTINCT ?value) AS ?dc) (SUM(DISTINCT ?amount) AS ?ds) { "+input+
        " BIND(IF("+witness+",?order,?missing) AS ?value) BIND(IF("+witness+",?qty,0) AS ?amount) }",{{integer(2),integer(6)}});
    // Separate original-domain control: adding a BIND variable must not alter
    // the precomputed aggregate's companion COUNT(DISTINCT *) domain.
    exact("SELECT (COUNT(DISTINCT *) AS ?domain) { "+input+" }",{{integer(4)}});
    exact("SELECT (COUNT(DISTINCT IF(NOT "+witness+",?order,?missing)) AS ?dc) (SUM(DISTINCT IF(NOT "+witness+",?qty,0)) AS ?ds) { "+input+" }",{{integer(1),integer(3)}});
    exact("SELECT ?g (COUNT(*) AS ?n) { "+input+" VALUES ?g { <urn:g> } } GROUP BY ?g HAVING ("+sum+" = 6) ORDER BY DESC("+count+") ?g",{{"<urn:g>",integer(5)}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) "
          R"({ VALUES ?v { "02"^^<http://www.w3.org/2001/XMLSchema#integer> "2"^^<http://www.w3.org/2001/XMLSchema#integer> "02"^^<http://www.w3.org/2001/XMLSchema#integer> } })",{{integer(2),integer(4)}});
    // The earliest occurrence order is essential for floating DISTINCT SUM:
    // 1e30 + (-1e30) + 1e0 = 1, whereas lexical sorting before sum can lose 1.
    exact("SELECT (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { VALUES ?v { 1e30 -1e30 1e0 1e30 } }",
        {{"\"1\"^^<http://www.w3.org/2001/XMLSchema#double>"}});
    exact("SELECT (SUM(DISTINCT ?v) AS ?s) { VALUES ?v { 1e30 -1e30 1e0 1e30 } }",
        {{"\"1\"^^<http://www.w3.org/2001/XMLSchema#double>"}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) { VALUES ?v { 2 UNDEF 2 } }",{{integer(1),""}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) { VALUES ?v { 2 \"bad\" 2 } }",{{integer(2),""}});
    exact("SELECT (COUNT(DISTINCT IF(NOT EXISTS {},?missing,2)) AS ?n) (SUM(DISTINCT IF(NOT EXISTS {},?missing,2)) AS ?s) { VALUES ?row { 1 1 2 } }",{{integer(1),integer(2)}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS {},?v,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { ?v <urn:absent> ?x }",{{integer(0),integer(0)}});
    exact("SELECT ?v (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { ?v <urn:absent> ?x } GROUP BY ?v",{});
    // Active graph remains local to the graph-scoped subquery; default graph
    // is deliberately devoid of shipment chains.
    const std::string implicit="COUNT(DISTINCT IF(EXISTS { "+chain+" },?order,?missing))";
    exact("SELECT ("+implicit+" AS ?n) { "+input+" }",{{integer(0)}});
    exact("SELECT ?n { GRAPH <urn:shipping> { { SELECT ("+implicit+" AS ?n) { "+input+" } } } }",{{integer(2)}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS { ?b <urn:flag> <urn:yes> },?b,?missing)) AS ?n) { ?b <urn:blank> <urn:x> VALUES ?copy { 1 1 2 } }",{{integer(1)}});
    exact("SELECT (COUNT(DISTINCT IF(EXISTS { GRAPH <urn:shipping> { ?b <urn:flag> <urn:yes> } },?b,?missing)) AS ?n) { ?b <urn:blank> <urn:x> }",{{integer(0)}});

    const auto spill_path=temp.path/"conditional-distinct-spill.tb";
    std::ostringstream rows;
    for(int i=0;i<10000;++i)rows<<"<urn:line:"<<i<<"> <urn:number> \""<<(i%5000)<<"\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n";
    const auto large=build(rows.str());large.save(spill_path);
    const auto bounded=Store::open_disk(spill_path,256*1024);
    const auto global=parse("SELECT (SUM(DISTINCT IF(EXISTS { ?s <urn:number> ?v },?v,?missing)) AS ?sum) "
        "(COUNT(DISTINCT IF(EXISTS { ?s <urn:number> ?v },?v,?missing)) AS ?n) { ?s <urn:number> ?v }");
    Rows actual;
    auto profile=bounded.profile(global,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==run(large,global) && actual==Rows{{integer(12497500),integer(5000)}} &&
        profile.algebra.exists_checks==20000 && profile.algebra.exists_matches==20000 &&
        profile.algebra.aggregate_distinct_spill_runs>0 && profile.algebra.aggregate_replay_spill_runs>0 && profile.algebra.peak_workspace_bytes<=256*1024,
        "conditional DISTINCT global spills lexical keys and SUM replay, one witness per input");
    const auto grouped=parse("SELECT ?g (SUM(DISTINCT IF(EXISTS { ?s <urn:number> 0 },?missing,?v)) AS ?sum) "
        "(COUNT(DISTINCT IF(EXISTS { ?s <urn:number> 0 },?missing,?v)) AS ?n) (COUNT(*) AS ?all) "
        "{ ?s <urn:number> ?v BIND(IF(?v<500,<urn:bad>,<urn:good>) AS ?g) } GROUP BY ?g ORDER BY ?g");
    actual.clear();profile=bounded.profile(grouped,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==run(large,grouped) && actual==Rows{{"<urn:bad>","",integer(499),integer(1000)},
        {"<urn:good>",integer(12372750),integer(4500),integer(9000)}} &&
        profile.algebra.exists_checks==20000 && profile.algebra.exists_matches==4 && profile.algebra.group_spill_runs>0 &&
        profile.algebra.aggregate_distinct_spill_runs>0 && profile.algebra.aggregate_replay_spill_runs>0 && profile.algebra.peak_workspace_bytes<=256*1024,
        "conditional DISTINCT grouped spill and SUM poison preserve valid group and COUNT");
    const auto late=parse("SELECT (SUM(DISTINCT IF(EXISTS { ?s <urn:number> ?v },?v,0)) AS ?sum) "
        "(COUNT(DISTINCT IF(EXISTS { ?s <urn:number> ?v },?v,0)) AS ?n) { { ?s <urn:number> ?v } UNION { VALUES ?v { UNDEF } } }");
    actual.clear();profile=bounded.profile(late,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==run(large,late) && actual==Rows{{"",integer(5000)}} && profile.algebra.exists_checks==20002 &&
        profile.algebra.aggregate_distinct_spill_runs>0 && profile.algebra.aggregate_replay_spill_runs>0 && profile.algebra.peak_workspace_bytes<=256*1024,
        "late unbound conditional SUM(DISTINCT) invalidates queued replay keys");
    std::stop_source stop; stop.request_stop(); std::size_t emitted=0; bool cancelled=false;
    try { bounded.select_parallel(global,[&](const auto&){++emitted;},1,stop.get_token()); }
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==0,"conditional DISTINCT pre-cancellation emits no partial result");
    std::stop_source after;cancelled=false;emitted=0;
    try { bounded.select_parallel(grouped,[&](const auto&){++emitted;after.request_stop();},1,after.get_token()); }
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"conditional DISTINCT external grouped result cancellation");
    const auto damaged_path=temp.path/"conditional-distinct-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-conditional-distinct-crc-marker\" .").save(damaged_path);
    auto bytes=read(damaged_path);const std::string marker="unique-conditional-distinct-crc-marker";
    const auto at=bytes.find(marker);require(at!=std::string::npos && bytes.find(marker,at+1)==std::string::npos,"unique conditional DISTINCT CRC marker");
    bytes[at]^=1;write(damaged_path,bytes);const auto corrupted=Store::open_disk(damaged_path,1024*1024);
    const auto crc_query=parse("SELECT (SUM(DISTINCT IF(EXISTS { <urn:a> <urn:q> ?v },1,0)) AS ?n) { VALUES ?g { 1 } } GROUP BY ?g");
    bool crc_failed=false;
    try {run(corrupted,crc_query);}
    catch(const std::runtime_error& error) {
        if(std::string_view(error.what())!="invalid TripleBit snapshot: disk term checksum mismatch")
            throw std::runtime_error("unexpected conditional DISTINCT witness diagnostic: "+std::string(error.what()));
        crc_failed=true;
    }
    require(crc_failed,"conditional DISTINCT validates touched witness CRC before spill");
    require(run(corrupted,parse("SELECT (SUM(DISTINCT IF(EXISTS {},1,0)) AS ?n) {}"))==Rows{{integer(1)}},"untouched CRC not probed by empty conditional DISTINCT witness");
    std::cout<<"Conditional DISTINCT COUNT/SUM exact RDF term keys, witness prefix, group/distinct/replay spill, scope, cancel and CRC\n";
}

void group_key_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto data=build(R"(<urn:t1> <urn:note> "x" .
<urn:t2> <urn:note> "y" .
<urn:o1> <urn:step1> <urn:ds> .
<urn:ds> <urn:step2> <urn:dc> .
<urn:dc> <urn:step3> <urn:done> .
_:same <urn:blank> <urn:x> .
_:same <urn:flag> <urn:yes> .
)");
    const auto ship=build(R"(<urn:o1> <urn:step1> <urn:s1> .
<urn:o1> <urn:step1> <urn:s2> .
<urn:s1> <urn:step2> <urn:c> .
<urn:s2> <urn:step2> <urn:c> .
<urn:c> <urn:step3> <urn:done> .
_:same <urn:flag> <urn:yes> .
)");
    const auto other=build(R"(<urn:o2> <urn:step1> <urn:os> .
<urn:os> <urn:step2> <urn:oc> .
<urn:oc> <urn:step3> <urn:done> .
)");
    const auto empty=build("");
    const auto path=temp.path/"group-key-exists.tb", sp=temp.path/"group-key-ship.tb",
        op=temp.path/"group-key-other.tb", ep=temp.path/"group-key-empty.tb";
    data.save(path);ship.save(sp);other.save(op);empty.save(ep);
    const auto disk=Store::open_disk(path,1024*1024);
    Dataset eager(data),stored(disk);
    eager.add_graph("<urn:ship>",ship);eager.add_graph("<urn:other>",other);eager.add_graph("<urn:empty>",empty);
    stored.add_graph("<urn:ship>",Store::open_disk(sp,1024*1024));stored.add_graph("<urn:other>",Store::open_disk(op,1024*1024));
    stored.add_graph("<urn:empty>",Store::open_disk(ep,1024*1024));
    const std::string yes="\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>",no="\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto integer=[](int n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string values=" VALUES (?order ?tag) { (<urn:o1> <urn:t1>) (<urn:o1> <urn:t1>) (<urn:o2> <urn:t2>) (UNDEF <urn:t3>) }";
    const std::string where=values+" OPTIONAL { ?tag <urn:note> ?note } ";
    const std::string hops="?order <urn:step1> ?s . ?s <urn:step2> ?c . ?c <urn:step3> <urn:done>";
    const std::string witness="EXISTS { GRAPH <urn:ship> { "+hops+" } }";
    const std::string select="SELECT ?sent (COUNT(*) AS ?n) (COUNT(?order) AS ?bound) (COUNT(DISTINCT *) AS ?unique) (COUNT(?note) AS ?notes)";
    const auto direct=[&](const std::string& w,const std::string& grouping=""){return select+" {"+where+"} GROUP BY "+grouping+" ("+w+" AS ?sent) ORDER BY ?sent";};
    const auto rewrite=[&](const std::string& w){return select+" {"+where+" BIND("+w+" AS ?sent) } GROUP BY ?sent ORDER BY ?sent";};
    const auto collect=[&](const Dataset& dataset,const triplebit::Query& q){Rows out;dataset.select(q,[&](const auto& r){out.emplace_back(r.begin(),r.end());});return out;};
    const auto compare=[&](const std::string& text,const Rows& truth){
        const auto q=parse(text);require(collect(eager,q)==truth && collect(stored,q)==truth,text.c_str());
    };
    const Rows positive{{no,integer(1),integer(1),integer(1),integer(1)},{yes,integer(3),integer(2),integer(2),integer(2)}};
    const Rows negative{{no,integer(3),integer(2),integer(2),integer(2)},{yes,integer(1),integer(1),integer(1),integer(1)}};
    compare(direct(witness),positive);compare(rewrite(witness),positive);
    compare(direct("NOT "+witness),negative);compare(rewrite("NOT "+witness),negative);
    compare(direct("EXISTS { "+hops+" }"),positive);
    compare(direct("EXISTS { GRAPH <urn:other> { "+hops+" } }"),{{no,integer(2),integer(2),integer(1),integer(2)},{yes,integer(2),integer(1),integer(2),integer(1)}});
    compare(direct("EXISTS { GRAPH <urn:empty> { "+hops+" } }"),{{no,integer(4),integer(3),integer(3),integer(3)}});
    compare("SELECT ?tag ?sent (COUNT(*) AS ?n) {"+where+"} GROUP BY ?tag ("+witness+" AS ?sent) ORDER BY ?tag",
        {{"<urn:t1>",yes,integer(2)},{"<urn:t2>",no,integer(1)},{"<urn:t3>",yes,integer(1)}});
    compare("SELECT ?sent (COUNT(*) AS ?n) {"+where+" FILTER(false)} GROUP BY ("+witness+" AS ?sent)",{});
    // Query-level witness uses the active graph of a subquery, not an
    // arbitrary named graph previously visited by its WHERE.
    compare("SELECT ?sent ?n { GRAPH <urn:other> { { SELECT ?sent (COUNT(*) AS ?n) {"+values+
        "} GROUP BY (EXISTS { "+hops+" } AS ?sent) } } } ORDER BY ?sent",
        {{no,integer(2)},{yes,integer(2)}});
    compare("SELECT ?sent (COUNT(*) AS ?n) { ?b <urn:blank> <urn:x> } GROUP BY (EXISTS { ?b <urn:flag> <urn:yes> } AS ?sent)",{{yes,integer(1)}});
    compare("SELECT ?sent (COUNT(*) AS ?n) { ?b <urn:blank> <urn:x> } GROUP BY (EXISTS { GRAPH <urn:ship> { ?b <urn:flag> <urn:yes> } } AS ?sent)",{{no,integer(1)}});

    for (const auto text:{
        "SELECT ?g { VALUES ?g { UNDEF } } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { BIND(1 AS ?g) } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { OPTIONAL { ?g <urn:p> ?x } } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { { SELECT ?g { VALUES ?g { UNDEF } } } } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g) ?g",
        "SELECT ?g { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g) (EXISTS { ?a <urn:q> ?b } AS ?g)",
        "SELECT ?g ?h { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g) (NOT EXISTS { ?g <urn:q> ?b } AS ?h)",
        "SELECT ?g ?x { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g) (1 AS ?x)",
        "SELECT (COUNT(*) AS ?g) { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT (1 AS ?g) { } GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { ?g <urn:p> ?b } AS ?g)",
        "SELECT (COUNT(*) AS ?n) {} GROUP BY (EXISTS { ?a <urn:p> ?b })",
        "SELECT ?g { } GROUP BY (IF(EXISTS { ?a <urn:p> ?b },1,0) AS ?g)",
        "SELECT ?g { } GROUP BY (!EXISTS { ?a <urn:p> ?b } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS {} AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { GRAPH <urn:ship> {} } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { [] <urn:p> ?b } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { ?a <urn:p>+ ?b } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { ?a <urn:p> ?b FILTER(true) } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { OPTIONAL { ?a <urn:p> ?b } } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { ?a <urn:p> ?b MINUS { ?a <urn:q> ?b } } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { { ?a <urn:p> ?b } UNION { ?a <urn:q> ?b } } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { { SELECT ?a { ?a <urn:p> ?b } } } AS ?g)",
        "SELECT ?g { } GROUP BY (EXISTS { GRAPH ?graph { ?a <urn:p> ?b } } AS ?g)",
        "ASK {} GROUP BY (EXISTS { ?a <urn:p> ?b } AS ?g)"
    }) require_error([&]{parse(text);},"excluded GROUP BY EXISTS profile stays rejected");
    const auto valid=parse("SELECT ?g (COUNT(*) AS ?n) { VALUES ?x { UNDEF } } GROUP BY (EXISTS { ?x <urn:step1> ?y } AS ?g)");
    auto manual=valid;manual.group.reset();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic group-less EXISTS rejected");
    manual=valid;manual.group_expressions.front().alias="x";
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic GROUP alias collides with UNDEF column");
    manual=valid;manual.form=triplebit::Query::Form::Ask;
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic non-SELECT GROUP witness rejected");
    manual=valid;manual.group_expressions.front().alias.clear();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic unaliased GROUP witness rejected");
    manual=valid;manual.group_expressions.front().expression.pattern.reset();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic missing witness rejected");
    manual=valid;manual.group_expressions.push_back(manual.group_expressions.front());
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic duplicate witness aliases rejected");
    manual=valid;manual.group_by.push_back("g");
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic duplicate GROUP alias rejected");
    manual=valid;manual.aggregates.front().alias="g";
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic GROUP/aggregate alias collision rejected");
    manual=valid;manual.group_expressions.front().expression.op=triplebit::Query::Expression::Op::If;
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic nested graph expression rejected");
    manual=valid;
    auto bad=std::make_shared<triplebit::Query::Group>();
    auto bad_graph=triplebit::Query::Step{};bad_graph.kind=triplebit::Query::Step::Kind::Graph;
    bad_graph.graph={true,"named"};bad_graph.group=manual.group_expressions.front().expression.pattern;
    bad->steps.push_back(std::move(bad_graph));manual.group_expressions.front().expression.pattern=std::move(bad);
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic variable GRAPH rejected");

    const auto small=Store::open_disk(path,64*1024);
    const std::string wide="?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . ?d <urn:p> ?e . ?e <urn:p> ?f";
    const auto cursor_query=parse("SELECT ?g (COUNT(*) AS ?n) {} GROUP BY (EXISTS { "+wide+" } AS ?g)");
    const auto nested_cursor=parse("SELECT ?g { { SELECT ?g (COUNT(*) AS ?n) {} GROUP BY (EXISTS { "+wide+" } AS ?g) } }");
    const auto exact_runtime_error=[&](const Store& reader,const triplebit::Query& query,std::string_view wanted){
        try {run(reader,query);}
        catch(const std::runtime_error& error) {
            if(std::string_view(error.what())==wanted) return;
            throw std::runtime_error("unexpected GROUP key runtime diagnostic: "+std::string(error.what()));
        }
        throw std::runtime_error("missing expected GROUP key runtime diagnostic: "+std::string(wanted));
    };
    exact_runtime_error(small,cursor_query,"query algebra memory budget exceeded by cursors");
    exact_runtime_error(small,nested_cursor,"query algebra memory budget exceeded by cursors");
    const auto corrupt_path=temp.path/"group-key-exists-corrupt.tb";
    build("<urn:x> <urn:p> \"unique-group-key-exists-crc-marker\" .").save(corrupt_path);
    auto raw=read(corrupt_path);const std::string marker="unique-group-key-exists-crc-marker";
    auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique GROUP key CRC marker");
    raw[at]^=1;write(corrupt_path,raw);
    const auto damaged=Store::open_disk(corrupt_path,1024*1024);
    const auto crc_query=parse("SELECT ?g (COUNT(*) AS ?n) {} GROUP BY (EXISTS { <urn:x> <urn:p> ?v } AS ?g)");
    exact_runtime_error(damaged,crc_query,"invalid TripleBit snapshot: disk term checksum mismatch");

    const auto spill_path=temp.path/"group-key-exists-spill.tb";
    constexpr int items=1600, hot=1200;
    std::ostringstream input;
    // One high-cardinality group forces DISTINCT companion spill; the
    // other groups independently force external group sorting.
    Rows truth{{"<urn:key:00000>",yes,integer(hot*3),integer(hot*2),integer(hot*4)}};
    for(int i=0;i<hot;++i) {
        const auto id="<urn:hot:"+std::to_string(10000+i)+">";
        input<<id<<" <urn:key> <urn:key:00000> .\n"<<id<<" <urn:flag> <urn:yes> .\n";
    }
    for(int i=0;i<items;++i) {
        const auto index=std::to_string(10000+i);
        const auto id="<urn:item:"+index+">",key="<urn:key:"+index+">";
        input<<id<<" <urn:key> "<<key<<" .\n";
        if(i%3==0) input<<id<<" <urn:flag> <urn:yes> .\n";
        truth.push_back({key,i%3==0?yes:no,integer(3),integer(2),integer(4)});
    }
    const auto spill_eager=build(input.str());spill_eager.save(spill_path);
    const auto spill_disk=Store::open_disk(spill_path,256*1024);
    const auto query=parse("SELECT ?key ?sent (COUNT(*) AS ?n) (COUNT(DISTINCT *) AS ?d) (SUM(?copy) AS ?sum) "
        "{ ?line <urn:key> ?key VALUES ?copy { 1 1 2 } } GROUP BY ?key "
        "(EXISTS { ?line <urn:flag> <urn:yes> } AS ?sent) ORDER BY ?key");
    const auto spilled_rewrite=parse("SELECT ?key ?sent (COUNT(*) AS ?n) (COUNT(DISTINCT *) AS ?d) (SUM(?copy) AS ?sum) "
        "{ ?line <urn:key> ?key VALUES ?copy { 1 1 2 } BIND(EXISTS { ?line <urn:flag> <urn:yes> } AS ?sent) } "
        "GROUP BY ?key ?sent ORDER BY ?key");
    require(run(spill_eager,query)==truth && run(spill_eager,spilled_rewrite)==truth && run(spill_disk,spilled_rewrite)==truth,
        "independent exact GROUP BY/BIND rewrite result including repeated rows");
    Rows actual;
    const auto p=spill_disk.profile(query,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==truth && p.algebra.exists_checks==(items+hot)*3 && p.algebra.exists_matches==((items+2)/3+hot)*3 &&
        p.algebra.group_spill_runs>0 && p.algebra.aggregate_distinct_spill_runs>0 &&
        std::find(p.plan.operators.begin(),p.plan.operators.end(),"exists")!=p.plan.operators.end(),
        "real group and distinct spill evaluates each GROUP witness exactly once");
    std::stop_source pre;pre.request_stop();std::size_t emitted=0;bool cancelled=false;
    try {spill_disk.select_parallel(query,[&](const auto&){++emitted;},1,pre.get_token());}
    catch(const std::runtime_error& error){cancelled=std::string_view(error.what())=="query cancelled";}
    require(cancelled && emitted==0,"pre-cancelled GROUP witness emits no rows");
    std::stop_source during;emitted=0;cancelled=false;
    try {spill_disk.select_parallel(query,[&](const auto&){++emitted;during.request_stop();},1,during.get_token());}
    catch(const std::runtime_error& error){cancelled=std::string_view(error.what())=="query cancelled";}
    require(cancelled && emitted==1,"GROUP witness external grouping output cancellation");
    std::cout<<"Aliased GROUP BY EXISTS exact pre-group typed keys, BIND equivalence, spill, scope and cancellation\n";
}

void multiple_group_key_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"multi-group-default.tb",ship_path=temp.path/"multi-group-ship.tb",bill_path=temp.path/"multi-group-bill.tb";
    const auto base=build("<urn:o4> <urn:shipment> <urn:default-decoy> .\n"
                          "<urn:o2> <urn:invoice> <urn:default-decoy> .\n"
                          "<urn:rule> <urn:sent> \"true\"^^<http://www.w3.org/2001/XMLSchema#boolean> .\n<urn:rule> <urn:billed> \"true\"^^<http://www.w3.org/2001/XMLSchema#boolean> .\n"
                          "_:same <urn:blank> <urn:x> .\n_:same <urn:shipment> <urn:proof> .\n");
    const auto ship=build("<urn:o1> <urn:shipment> <urn:s1> .\n<urn:o1> <urn:shipment> <urn:s2> .\n"
                          "<urn:o2> <urn:shipment> <urn:s3> .\n<urn:o3> <urn:invoice> <urn:decoy> .\n"
                          "_:same <urn:shipment> <urn:proof> .\n");
    const auto bill=build("<urn:o1> <urn:invoice> <urn:b1> .\n<urn:o3> <urn:invoice> <urn:b2> .\n"
                          "<urn:o2> <urn:shipment> <urn:decoy> .\n");
    base.save(path);ship.save(ship_path);bill.save(bill_path);
    Dataset eager(base),disk(Store::open_disk(path,1024*1024));
    eager.add_graph("<urn:ship>",ship);disk.add_graph("<urn:ship>",Store::open_disk(ship_path,1024*1024));
    eager.add_graph("<urn:bill>",bill);disk.add_graph("<urn:bill>",Store::open_disk(bill_path,1024*1024));
    const std::string no="\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>",yes="\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto integer=[](std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string s="EXISTS { GRAPH <urn:ship> { ?order <urn:shipment> ?proof } }";
    const std::string b="EXISTS { GRAPH <urn:bill> { ?order <urn:invoice> ?proof } }";
    const std::string input="VALUES (?order ?qty) { (<urn:o1> 2) (<urn:o1> 2) (<urn:o2> 3) "
        "(<urn:o3> 4) (<urn:o4> 5) (UNDEF 6) }";
    const std::string selection="SELECT ?sent ?billed (COUNT(*) AS ?n) (COUNT(?order) AS ?bound) "
        "(COUNT(DISTINCT *) AS ?domain) (SUM(?qty) AS ?sum)";
    const std::string keys=" GROUP BY ("+s+" AS ?sent) ("+b+" AS ?billed)";
    const std::string order=" ORDER BY ?sent ?billed";
    const Rows truth{{no,no,integer(1),integer(1),integer(1),integer(5)},
                     {no,yes,integer(1),integer(1),integer(1),integer(4)},
                     {yes,no,integer(1),integer(1),integer(1),integer(3)},
                     {yes,yes,integer(3),integer(2),integer(2),integer(10)}};
    const auto exact=[&](const std::string& text,const Rows& expected) {
        auto q=parse(text);Rows a,d;
        eager.select(q,[&](const auto& r){a.emplace_back(r.begin(),r.end());});
        disk.select(q,[&](const auto& r){d.emplace_back(r.begin(),r.end());});
        require(a==expected && d==expected,text.c_str());
    };
    exact(selection+" { "+input+" }"+keys+order,truth);
    exact(selection+" { "+input+" BIND("+s+" AS ?sent) BIND("+b+" AS ?billed) } GROUP BY ?sent ?billed"+order,truth);
    // Both witnesses deliberately use ?proof; they are independent and
    // cannot leak a chosen value into each other or COUNT(DISTINCT *).
    exact(selection+" { "+input+" } GROUP BY ("+b+" AS ?billed) ("+s+" AS ?sent)"+order,truth);
    exact("SELECT ?g ?sent ?billed (COUNT(*) AS ?n) { "+input+" VALUES ?g { <urn:g1> } } "
          "GROUP BY ?g ("+s+" AS ?sent) ("+b+" AS ?billed) ORDER BY ?g ?sent ?billed",
          {{"<urn:g1>",no,no,integer(1)},{"<urn:g1>",no,yes,integer(1)},
           {"<urn:g1>",yes,no,integer(1)},{"<urn:g1>",yes,yes,integer(3)}});
    exact("SELECT ?sent ?unbilled (COUNT(*) AS ?n) { "+input+" } GROUP BY ("+s+
          " AS ?sent) (NOT "+b+" AS ?unbilled) ORDER BY ?sent ?unbilled",
          {{no,no,integer(1)},{no,yes,integer(1)},{yes,no,integer(3)},{yes,yes,integer(1)}});
    exact("SELECT ?sent ?billed (COUNT(*) AS ?n) { "+input+" FILTER(false) }"+keys+order,{});
    exact("SELECT ?sent ?billed (COUNT(*) AS ?n) { "+input+" }"+keys+" HAVING (?sent && ?billed)"+order,
          {{yes,yes,integer(3)}});
    exact("SELECT ?sent ?billed (EXISTS { <urn:rule> <urn:sent> ?sent . <urn:rule> <urn:billed> ?billed } AS ?both) "
          "(COUNT(*) AS ?n) { "+input+" }"+keys+order,
          {{no,no,no,integer(1)},{no,yes,no,integer(1)},{yes,no,no,integer(1)},{yes,yes,yes,integer(3)}});
    exact("SELECT ?sent ?billed (COUNT(*) AS ?n) { "+input+" }"+keys+
          " ORDER BY DESC(EXISTS { <urn:rule> <urn:sent> ?sent . <urn:rule> <urn:billed> ?billed }) ?sent ?billed",
          {{yes,yes,integer(3)},{no,no,integer(1)},{no,yes,integer(1)},{yes,no,integer(1)}});
    // All four independent axes, and scalar arithmetic conditional witness
    // aggregates evaluated on the original per-input values.
    exact("SELECT ?sent ?billed ?defaultSent ?defaultBill (COUNT(*) AS ?n) { VALUES ?order { <urn:o1> } }"+keys+
          " (EXISTS { ?order <urn:shipment> ?proof } AS ?defaultSent) (NOT EXISTS { ?order <urn:invoice> ?proof } AS ?defaultBill)",
          {{yes,yes,no,yes,integer(1)}});
    exact("SELECT ?sent ?billed (SUM(IF("+s+",?qty*2,0)) AS ?value) { "+input+" }"+keys+order,
          {{no,no,integer(0)},{no,yes,integer(0)},{yes,no,integer(6)},{yes,yes,integer(20)}});
    exact("SELECT ?local ?cross (COUNT(*) AS ?n) { ?order <urn:blank> <urn:x> } "
          "GROUP BY (EXISTS { ?order <urn:shipment> ?proof } AS ?local) ("+s+" AS ?cross)",
          {{yes,no,integer(1)}});
    const auto valid=parse("SELECT ?sent ?billed (COUNT(*) AS ?n) { "+input+" }"+keys+order);
    for(const auto& text:{
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { ?a <urn:p> ?y } AS ?b)",
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?b <urn:p> ?y } AS ?a) (EXISTS { ?x <urn:p> ?y } AS ?b)",
        "SELECT ?a ?b { VALUES ?b { UNDEF } } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { ?x <urn:p> ?y } AS ?b)",
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { ?x <urn:p> ?b } AS ?b)",
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (1 AS ?b)",
        "SELECT ?a { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { ?x <urn:q> ?y })",
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { GRAPH ?x { ?y <urn:q> ?z } } AS ?b)",
        "SELECT ?a ?b { } GROUP BY (EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { ?x <urn:q>+ ?y } AS ?b)"})
        require_error([&]{parse(text);},"multiple GROUP witness rejected scope");
    std::string too_many="SELECT ?a { VALUES ?s { <urn:x> } } GROUP BY ";
    for(char c='a';c<='e';++c)too_many+="(EXISTS { ?s <urn:p> ?v } AS ?"+std::string(1,c)+") ";
    require_error([&]{parse(too_many);},"GROUP witness key cap");
    const auto invalid=[&](const auto& change){
        auto manual=valid;change(manual);
        require_error<std::invalid_argument>([&]{run(Store::open_disk(path,1024*1024),manual);},"programmatic independent GROUP validator");
    };
    invalid([](auto& q){q.group_expressions[1].alias=q.group_expressions[0].alias;});
    invalid([](auto& q){q.group_expressions[1].expression.pattern.reset();});
    invalid([](auto& q){q.group_expressions[1].expression.op=triplebit::Query::Expression::Op::Term;});
    invalid([](auto& q){q.group_by.push_back("billed");});
    invalid([](auto& q){q.aggregates[0].alias="sent";});
    invalid([](auto& q){q.group_expressions[1].alias="qty";});
    invalid([](auto& q){q.group_expressions.push_back(q.group_expressions[0]);q.group_expressions.push_back(q.group_expressions[0]);q.group_expressions.push_back(q.group_expressions[0]);});
    invalid([](auto& q){
        auto body=std::make_shared<triplebit::Query::Group>();
        triplebit::Query::Step edge;edge.pattern={{true,"sent"},{false,"<urn:q>"},{true,"v"}};
        body->steps.push_back(edge);q.group_expressions[1].expression.pattern=body;
    });
    // A corrupt record touched only by the second witness must not be
    // swallowed as false or yield any partially grouped result.
    const auto corrupt_path=temp.path/"multi-group-crc.tb";const std::string marker="unique-multi-group-second-witness-crc";
    build("<urn:x> <urn:q> \""+marker+"\" .\n").save(corrupt_path);
    auto bytes=read(corrupt_path);const auto at=bytes.find(marker);
    require(at!=std::string::npos && bytes.find(marker,at+1)==std::string::npos,"unique second witness CRC marker");
    bytes[at]^=1;write(corrupt_path,bytes);const auto damaged=Store::open_disk(corrupt_path,1024*1024);
    const auto crc_query=parse("SELECT ?a ?b (COUNT(*) AS ?n) {} GROUP BY (EXISTS { <urn:absent> <urn:p> ?v } AS ?a) "
        "(EXISTS { <urn:x> <urn:q> ?v } AS ?b)");
    bool crc=false;std::size_t emitted=0;
    try{damaged.select(crc_query,[&](const auto&){++emitted;});}
    catch(const std::runtime_error& e){crc=std::string_view(e.what())=="invalid TripleBit snapshot: disk term checksum mismatch";}
    require(crc&&emitted==0,"second GROUP witness validates CRC before output");
    const auto small=Store::open_disk(path,64*1024);
    const std::string wide="?v0 <urn:p> ?v1 . ?v1 <urn:p> ?v2 . ?v2 <urn:p> ?v3 . ?v3 <urn:p> ?v4 . ?v4 <urn:p> ?v5";
    const auto too_wide=parse("SELECT ?a ?b (COUNT(*) AS ?n) {} GROUP BY "
        "(EXISTS { ?x <urn:p> ?y } AS ?a) (EXISTS { "+wide+" } AS ?b)");
    bool budget_failed=false;
    try{run(small,too_wide);}
    catch(const std::runtime_error& e){budget_failed=std::string_view(e.what())=="query algebra memory budget exceeded by cursors";}
    require(budget_failed,"second GROUP witness reserves cursors");

    // Actual bounded external group, DISTINCT and SUM replay with two
    // boolean axes, high cardinality hot group and many other groups.
    const auto spill=temp.path/"multi-group-spill.tb";
    constexpr int hot=5000,items=1600;
    std::ostringstream data;
    Rows expected{{"<urn:key:00000>",yes,yes,integer(hot*3),integer(hot*2),integer(12497500)}};
    for(int i=0;i<hot;++i){
        const auto id="<urn:hot:"+std::to_string(10000+i)+">";
        data<<id<<" <urn:key> <urn:key:00000> .\n"<<id<<" <urn:qty> \""<<i<<"\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
            <<id<<" <urn:sent> <urn:yes> .\n"<<id<<" <urn:billed> <urn:yes> .\n";
    }
    for(int i=0;i<items;++i){
        const auto index=std::to_string(10000+i),id="<urn:item:"+index+">",key="<urn:key:"+index+">";
        data<<id<<" <urn:key> "<<key<<" .\n"<<id<<" <urn:qty> \""<<i<<"\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n";
        if(i%3==0)data<<id<<" <urn:sent> <urn:yes> .\n";
        if(i%2==0)data<<id<<" <urn:billed> <urn:yes> .\n";
        expected.push_back({key,i%3==0?yes:no,i%2==0?yes:no,integer(3),integer(2),integer(i)});
    }
    const auto large=build(data.str());large.save(spill);
    const auto bounded=Store::open_disk(spill,256*1024);
    const std::string sel="SELECT ?key ?sent ?billed (COUNT(*) AS ?n) (COUNT(DISTINCT *) AS ?domain) (SUM(DISTINCT ?qty) AS ?sum)";
    const std::string where=" { ?line <urn:key> ?key ; <urn:qty> ?qty VALUES ?copy { 1 1 2 } ";
    const std::string sw="EXISTS { ?line <urn:sent> <urn:yes> }",bw="EXISTS { ?line <urn:billed> <urn:yes> }";
    const auto q=parse(sel+where+"} GROUP BY ?key ("+sw+" AS ?sent) ("+bw+" AS ?billed) ORDER BY ?key");
    const auto rewrite=parse(sel+where+"BIND("+sw+" AS ?sent) BIND("+bw+" AS ?billed)} GROUP BY ?key ?sent ?billed ORDER BY ?key");
    require(run(large,q)==expected && run(large,rewrite)==expected && run(bounded,rewrite)==expected,"two GROUP axes exact BIND control");
    Rows actual;const auto profile=bounded.profile(q,[&](const auto& row){actual.emplace_back(row.begin(),row.end());});
    require(actual==expected && profile.algebra.exists_checks==39600 && profile.algebra.exists_matches==34002 &&
            profile.algebra.group_spill_runs>0 && profile.algebra.aggregate_distinct_spill_runs>0 &&
            profile.algebra.aggregate_replay_spill_runs>0 && profile.algebra.peak_workspace_bytes<=256*1024,
            "two GROUP axes bounded spill and once-per-row witness evaluation");
    std::cout<<"Multiple GROUP witness spill: group="<<profile.algebra.group_spill_runs<<" distinct="<<profile.algebra.aggregate_distinct_spill_runs
             <<" replay="<<profile.algebra.aggregate_replay_spill_runs<<" checks="<<profile.algebra.exists_checks
             <<" matches="<<profile.algebra.exists_matches<<" peak_workspace_bytes="<<profile.algebra.peak_workspace_bytes<<"\n";
    std::stop_source pre;pre.request_stop();bool cancelled=false;emitted=0;
    try{bounded.select_parallel(q,[&](const auto&){++emitted;},1,pre.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&emitted==0,"two GROUP axes pre-cancellation");
    std::stop_source during;cancelled=false;emitted=0;
    try{bounded.select_parallel(q,[&](const auto&){++emitted;during.request_stop();},1,during.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&emitted==1,"two GROUP axes output cancellation");
}

void grouped_order_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"grouped-order-exists.tb";
    const auto eager=build("<urn:a> <urn:p> <urn:x> .\n<urn:a> <urn:p> <urn:y> .\n"
                           "<urn:b> <urn:p> <urn:x> .\n<urn:c> <urn:p> <urn:x> .\n"
                           "<urn:b> <urn:q> <urn:w> .\n<urn:c> <urn:q> <urn:w> .\n"
                           "<urn:count> <urn:number> \"2\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    eager.save(path);const auto disk=Store::open_disk(path,1024*1024);
    const std::string a="<urn:a>",b="<urn:b>",c="<urn:c>";
    const std::string yes="\"true\"^^<http://www.w3.org/2001/XMLSchema#boolean>", no="\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>";
    const auto integer=[](int n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string where=" { ?s <urn:p> ?v } GROUP BY ?s",witness="EXISTS { ?s <urn:q> <urn:w> }";
    const std::string root="SELECT ?s (COUNT(*) AS ?n)"+where;
    const auto check=[&](const std::string& text,const Rows& truth){
        const auto q=parse(text);Rows x,y;
        eager.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        disk.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,text.c_str());
    };
    const auto query=root+" ORDER BY DESC("+witness+") ?s";
    check(query,{{b,integer(1)},{c,integer(1)},{a,integer(2)}});
    check(root+" ORDER BY ASC(NOT "+witness+") ?s",{{b,integer(1)},{c,integer(1)},{a,integer(2)}});
    check(root+" ORDER BY IF("+witness+",0,COUNT(*)) ?s",{{b,integer(1)},{c,integer(1)},{a,integer(2)}});
    check(root+" ORDER BY DESC(EXISTS { <urn:count> <urn:number> ?n }) DESC(?s)",{{a,integer(2)},{c,integer(1)},{b,integer(1)}});
    check("SELECT ?s (?s AS ?k)"+where+" ORDER BY DESC(EXISTS { ?k <urn:q> <urn:w> }) ?s",{{b,b},{c,c},{a,a}});
    check("SELECT ?s ("+witness+" AS ?has)"+where+" ORDER BY DESC(EXISTS { ?s <urn:q> <urn:w> }) ?s",{{b,yes},{c,yes},{a,no}});
    check(root+" HAVING(COUNT(*)=1) ORDER BY DESC("+witness+") ?s",{{b,integer(1)},{c,integer(1)}});
    check(root+" HAVING(EXISTS { ?s <urn:q> ?local }) ORDER BY ASC("+witness+") DESC(?s)",{{c,integer(1)},{b,integer(1)}});
    check(root+" ORDER BY DESC("+witness+") ?s VALUES ?s { <urn:a> <urn:b> <urn:b> }",{{b,integer(1)},{b,integer(1)},{a,integer(2)}});
    check("SELECT DISTINCT ?s { ?s <urn:p> ?v } GROUP BY ?s ?v ORDER BY DESC("+witness+") ?s LIMIT 2 OFFSET 1",{{c},{a}});
    check("SELECT ?s (COUNT(*) AS ?n) { VALUES ?s { <urn:a> <urn:b> UNDEF } } GROUP BY ?s ORDER BY DESC("+witness+") ?s",{{"",integer(1)},{b,integer(1)},{a,integer(1)}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:absent> ?v } ORDER BY EXISTS { <urn:b> <urn:q> <urn:w> }",{{integer(0)}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:absent> ?v } GROUP BY ?s ORDER BY EXISTS {}",{});
    check("SELECT ?key { ?s <urn:p> ?v } GROUP BY (?s AS ?key) ORDER BY DESC(EXISTS { ?key <urn:q> <urn:w> }) ?key",{{b},{c},{a}});
    check(root+" ORDER BY IF(false,"+witness+",0) ?s",{{a,integer(2)},{b,integer(1)},{c,integer(1)}});
    const auto profile=disk.profile(parse(query),[](const auto&){});
    require(profile.algebra.exists_checks==3 && profile.algebra.exists_matches==2 &&
        std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
        "grouped ORDER one witness per group and explain");
    const auto skipped=disk.profile(parse(root+" ORDER BY IF(false,"+witness+",0) ?s"),[](const auto&){});
    require(skipped.algebra.exists_checks==0 && skipped.output_rows==3,"grouped ORDER short circuit");
    const auto np=temp.path/"grouped-order-named.tb";
    build("<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:x> .\n<urn:a> <urn:q> <urn:w> .\n").save(np);
    Dataset ds(eager),dd(disk);ds.add_graph("<urn:g>",Store::open(np));dd.add_graph("<urn:g>",Store::open_disk(np,1024*1024));
    const auto scoped=[&](const std::string& text,const Rows& truth){
        const auto q=parse(text);Rows x,y;
        ds.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        dd.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,text.c_str());
    };
    scoped(root+" ORDER BY DESC(EXISTS { GRAPH <urn:g> { ?s <urn:q> <urn:w> } }) ?s",{{a,integer(2)},{b,integer(1)},{c,integer(1)}});
    scoped("SELECT ?s { GRAPH <urn:g> { ?s <urn:p> ?v } } GROUP BY ?s ORDER BY DESC("+witness+") ?s",{{b},{a}});
    for(const auto graph:{"<urn:g>","?g"})
        scoped(std::string("SELECT ?s ?n { GRAPH ")+graph+" { { "+query+" LIMIT 1 } } }",{{a,integer(1)}});
    scoped(root+" ORDER BY DESC(EXISTS { GRAPH <urn:missing> { ?s <urn:q> <urn:w> } }) ?s",{{a,integer(2)},{b,integer(1)},{c,integer(1)}});
    for(const auto text:{
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> ?local }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?v <urn:q> <urn:w> }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY IF(EXISTS { ?s <urn:q> <urn:w> },?v,0)",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?unknown <urn:q> <urn:w> }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> <urn:w> FILTER(true) }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q>+ <urn:w> }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> [] }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> <urn:w> } VALUES ?new { <urn:a> }",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s ORDER BY COUNT(EXISTS { ?s <urn:q> <urn:w> })",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY (EXISTS { ?s <urn:q> <urn:w> } AS ?key) ORDER BY ?s",
        "ASK {} ORDER BY EXISTS {}","CONSTRUCT { <urn:s> <urn:p> <urn:o> } WHERE {} ORDER BY EXISTS {}"})
        require_error([&]{parse(text);},"grouped ORDER witness scope remains fail closed");
    auto manual=parse("SELECT ?s { ?s <urn:p> ?v } ORDER BY EXISTS { ?s <urn:q> ?local }");
    manual.group_by={"s"};
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic grouped ORDER with local rejected");
    manual=parse(query);manual.group.reset();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic grouped ORDER requires group");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(parse(query),[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"grouped ORDER cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string body="<urn:a> <urn:p> <urn:x> . <urn:a> <urn:p> <urn:y> . <urn:b> <urn:p> <urn:x> . "
                           "<urn:a> <urn:q> <urn:w> . <urn:x> <urn:q> <urn:y> . <urn:y> <urn:q> <urn:w>";
    require_error([&]{run(small,parse("SELECT (COUNT(*) AS ?n) {} ORDER BY EXISTS { "+body+" }"));},"grouped ORDER reserves witness cursors");
    require_error([&]{run(small,parse("SELECT ?n { { SELECT (COUNT(*) AS ?n) {} ORDER BY EXISTS { "+body+" } } }"));},"nested grouped ORDER reserves witness cursors");
    const auto damaged_path=temp.path/"grouped-order-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-grouped-order-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-corrupt-grouped-order-marker";auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique grouped ORDER CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT (COUNT(*) AS ?n) { VALUES ?v { UNDEF } } GROUP BY ?v ORDER BY EXISTS { <urn:a> <urn:q> ?v }"));},"grouped ORDER validates touched CRC");
    require(run(damaged,parse("SELECT (COUNT(*) AS ?n) { VALUES ?v { UNDEF } } GROUP BY ?v ORDER BY true || EXISTS { <urn:a> <urn:q> ?v }"))==Rows{{integer(1)}},
        "grouped ORDER skips corrupt witness in short circuit");
    std::cout<<"Grouped ORDER scalar EXISTS profile preserves exact group order, projection aliases, active scope, budget, cancellation and CRC\n";
}

void having_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path=temp.path/"having-exists.tb";
    auto eager=build("<urn:a> <urn:p> <urn:x> .\n<urn:a> <urn:p> <urn:y> .\n"
                     "<urn:b> <urn:p> <urn:x> .\n<urn:c> <urn:p> <urn:x> .\n"
                     "<urn:a> <urn:q> <urn:w> .\n<urn:c> <urn:q> <urn:w> .\n"
                     "<urn:z> <urn:r> <urn:w> .\n");
    eager.save(path);
    const auto disk=Store::open_disk(path,1024*1024);
    const auto integer=[](int n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const std::string a="<urn:a>",b="<urn:b>",c="<urn:c>";
    const std::string root="SELECT ?s (COUNT(*) AS ?n) { ?s <urn:p> ?v } GROUP BY ?s HAVING ";
    const std::string witness="EXISTS { ?s <urn:q> ?local }";
    const std::string order=" ORDER BY ?s";
    const auto check=[&](const std::string& text,const Rows& truth){
        const auto query=parse(text);Rows x,y;
        eager.select(query,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        disk.select(query,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,text.c_str());
    };
    check(root+"("+witness+")"+order,{{a,integer(2)},{c,integer(1)}});
    check(root+"(NOT "+witness+")"+order,{{b,integer(1)}});
    check(root+"(COUNT(?v) >= 2 && "+witness+")"+order,{{a,integer(2)}});
    check(root+"(COUNT(?v) = 1) ("+witness+")"+order,{{c,integer(1)}});
    check(root+"(true || "+witness+")"+order,{{a,integer(2)},{b,integer(1)},{c,integer(1)}});
    check(root+"(false && "+witness+")"+order,{});
    // A member variable dropped by grouping is not an arbitrary member's
    // chosen binding. It remains local in the correlated pattern.
    check(root+"(EXISTS { ?v <urn:r> <urn:w> })"+order,{{a,integer(2)},{b,integer(1)},{c,integer(1)}});
    check("SELECT ?s (COUNT(*) AS ?n) { VALUES ?s { <urn:a> <urn:a> UNDEF } } GROUP BY ?s HAVING ("+witness+") ORDER BY DESC(?n) ?s",
          {{a,integer(2)},{"",integer(1)}});
    check("SELECT ?s { ?s <urn:p> ?v } GROUP BY ?s HAVING ("+witness+")"+order,{{a},{c}});
    check("SELECT ?s (COUNT(*) AS ?n) { ?s <urn:p> ?v } GROUP BY ?s HAVING ("+witness+") ORDER BY ?s LIMIT 1 OFFSET 1",
          {{c,integer(1)}});
    check("SELECT ?key (COUNT(*) AS ?n) { ?s <urn:p> ?v } GROUP BY (?s AS ?key) HAVING (EXISTS { ?key <urn:q> ?local }) ORDER BY ?key",
          {{a,integer(2)},{c,integer(1)}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?v } HAVING (EXISTS {})",{{integer(4)}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:absent> ?v } HAVING (EXISTS { <urn:a> <urn:q> ?local })",{{integer(0)}});
    check("SELECT (COUNT(*) AS ?n) { ?s <urn:absent> ?v } HAVING (NOT EXISTS { <urn:a> <urn:q> ?local })",{});
    check(root+"(EXISTS { ?s <urn:q> ?local FILTER EXISTS { ?s <urn:p> ?m } })"+order,{{a,integer(2)},{c,integer(1)}});
    const auto query=parse(root+"("+witness+")");
    const auto profile=disk.profile(query,[](const auto&){});
    require(profile.algebra.exists_checks==3 && profile.algebra.exists_matches==2 &&
            profile.algebra.having_passes==2 && profile.algebra.having_rejections==1 &&
            std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
            "HAVING evaluates one per group with exact explain and profile");
    const auto skipped=disk.profile(parse(root+"(true || "+witness+")"),[](const auto&){});
    require(skipped.algebra.exists_checks==0 && skipped.output_rows==3,"HAVING short circuit skips witness");
    const auto nested=disk.profile(parse("SELECT ?s { { "+root+"("+witness+") } }"),[](const auto&){});
    require(std::find(nested.plan.operators.begin(),nested.plan.operators.end(),"exists")!=nested.plan.operators.end(),
            "nested HAVING EXISTS visible in explain");
    const auto np=temp.path/"having-named.tb";
    build("<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:x> .\n<urn:b> <urn:q> <urn:w> .\n").save(np);
    Dataset ds(eager),dd(disk);ds.add_graph("<urn:g>",Store::open(np));dd.add_graph("<urn:g>",Store::open_disk(np,1024*1024));
    auto scoped=[&](const std::string& text,const Rows& truth){
        Rows x,y;const auto q=parse(text);
        ds.select(q,[&](const auto& r){x.emplace_back(r.begin(),r.end());});
        dd.select(q,[&](const auto& r){y.emplace_back(r.begin(),r.end());});
        require(x==truth && y==truth,text.c_str());
    };
    scoped(root+"(EXISTS { GRAPH <urn:g> { ?s <urn:q> ?local } })"+order,{{b,integer(1)}});
    scoped("SELECT ?s (COUNT(*) AS ?n) { GRAPH <urn:g> { ?s <urn:p> ?v } } GROUP BY ?s HAVING ("+witness+")"+order,{{a,integer(1)}});
    for(const auto graph:{"<urn:g>","?g"})
        scoped(std::string("SELECT ?s ?n { GRAPH ")+graph+" { { "+root+"("+witness+") } } }",{{b,integer(1)}});
    scoped(root+"(EXISTS { GRAPH <urn:absent> { ?s <urn:q> ?local } })"+order,{});
    for(const auto text:{"SELECT ?s { ?s <urn:p> ?v } HAVING(EXISTS {})",
        "ASK {} HAVING(EXISTS {})","SELECT (COUNT(EXISTS {}) AS ?n) {}",
        "SELECT (COUNT(*) AS ?n) {} HAVING(COUNT(EXISTS {}) > 0)",
        "SELECT ?s { ?s <urn:p> ?v } GROUP BY (EXISTS {} AS ?s)",
        "SELECT (COUNT(*) AS ?n) {} ORDER BY EXISTS { ?local <urn:p> <urn:o> }",
        "SELECT (EXISTS { ?local <urn:p> <urn:o> } AS ?e) (COUNT(*) AS ?n) {}"})
        require_error([&]{parse(text);},"out-of-scope EXISTS remains rejected");
    auto manual=query;manual.group_by.clear();manual.aggregates.clear();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic ungrouped HAVING EXISTS rejected");
    manual=query;manual.group.reset();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic HAVING EXISTS requires group");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(query,[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"HAVING EXISTS cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string body="?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . ?d <urn:p> ?e . ?e <urn:p> ?g . ?g <urn:p> ?h";
    require_error([&]{run(small,parse("SELECT (COUNT(*) AS ?n) {} HAVING(EXISTS { "+body+" })"));},
                  "HAVING reserves witness cursors");
    require_error([&]{run(small,parse("SELECT ?n { { SELECT (COUNT(*) AS ?n) {} HAVING(EXISTS { "+body+" }) } }"));},
                  "nested HAVING reserves witness cursors in enclosing budget");
    const auto damaged_path=temp.path/"having-exists-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-having-existence-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-corrupt-having-existence-marker";auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique HAVING CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT (COUNT(*) AS ?n) {} HAVING(EXISTS { <urn:a> <urn:q> ?v })"));},
                  "HAVING EXISTS checks touched CRC");
    require(run(damaged,parse("SELECT (COUNT(*) AS ?n) {} HAVING(true || EXISTS { <urn:a> <urn:q> ?v })"))==Rows{{integer(1)}},
            "HAVING short circuit does not touch corrupt record");
    std::cout<<"Grouped SELECT HAVING EXISTS preserves exact correlated group rows, graph scopes, workspace, cancellation and CRC\n";
}

void order_exists_expressions() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "order-exists.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n<urn:c> <urn:p> <urn:o> .\n"
                             "<urn:a> <urn:q> <urn:x> .\n<urn:a> <urn:q> <urn:y> .\n<urn:c> <urn:q> <urn:z> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const auto check = [&](const std::string& text, const Rows& truth) {
        const auto query = parse(text);
        Rows a,b;
        eager.select(query,[&](const auto& r){a.emplace_back(r.begin(),r.end());});
        disk.select(query,[&](const auto& r){b.emplace_back(r.begin(),r.end());});
        require(a==truth && b==truth,text.c_str());
    };
    const std::string values = "{ VALUES (?s ?i) { (<urn:a> 1) (<urn:a> 2) (<urn:b> 3) (<urn:c> 4) (UNDEF 5) } }";
    const std::string witness = "EXISTS { ?s <urn:q> ?local }";
    check("SELECT ?s "+values+" ORDER BY IF("+witness+",1,0) ?i",
          {{"<urn:b>"},{"<urn:a>"},{"<urn:a>"},{"<urn:c>"},{""}});
    check("SELECT ?s "+values+" ORDER BY DESC("+witness+") ?i",
          {{"<urn:a>"},{"<urn:a>"},{"<urn:c>"},{""},{"<urn:b>"}});
    check("SELECT ?s "+values+" ORDER BY ASC(NOT "+witness+") ?i",
          {{"<urn:a>"},{"<urn:a>"},{"<urn:c>"},{""},{"<urn:b>"}});
    check("SELECT DISTINCT ?s { VALUES ?s { <urn:a> <urn:a> <urn:b> <urn:c> } } ORDER BY "
          "IF(EXISTS { ?s <urn:q> ?local },1,0) ?s LIMIT 1 OFFSET 1",{{"<urn:a>"}});
    check("SELECT ?s {} ORDER BY IF("+witness+",1,0) ?s VALUES ?s { <urn:a> <urn:b> <urn:c> }",
          {{"<urn:b>"},{"<urn:a>"},{"<urn:c>"}});
    const auto hidden = parse("SELECT * { ?s <urn:p> <urn:o> } ORDER BY DESC("+witness+") ?s");
    require(hidden.projection==std::vector<std::string>{"s"},"ORDER EXISTS does not export local variables");
    check("SELECT * { ?s <urn:p> <urn:o> } ORDER BY DESC("+witness+") ?s",
          {{"<urn:a>"},{"<urn:c>"},{"<urn:b>"}});
    check("SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY IF(false,EXISTS { ?s <urn:q> ?x },0) ?s",
          {{"<urn:a>"},{"<urn:b>"},{"<urn:c>"}});
    const auto profile=disk.profile(hidden,[](const auto&){});
    require(profile.algebra.exists_checks==3 && profile.algebra.exists_matches==2 &&
            std::find(profile.plan.operators.begin(),profile.plan.operators.end(),"exists")!=profile.plan.operators.end(),
            "ORDER EXISTS evaluates each candidate sort key once and reports existence plan");
    const auto nested_profile=disk.profile(parse("SELECT ?s { { SELECT ?s { ?s <urn:p> <urn:o> } "
          "ORDER BY DESC(EXISTS { ?s <urn:q> ?local }) ?s LIMIT 1 } }"),[](const auto&){});
    require(std::find(nested_profile.plan.operators.begin(),nested_profile.plan.operators.end(),"exists")!=nested_profile.plan.operators.end(),
            "nested ORDER EXISTS appears in explain");
    check("SELECT ?s { { SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY DESC("+witness+") ?s LIMIT 1 } }",
          {{"<urn:a>"}});
    const auto skipped=disk.profile(parse("SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY "
          "IF(false,EXISTS { ?s <urn:q> ?local },0) ?s"),[](const auto&){});
    require(skipped.algebra.exists_checks==0 && skipped.output_rows==3,"unused order branch skips EXISTS");
    const auto named_path=temp.path/"order-named.tb";
    build("<urn:a> <urn:p> <urn:o> .\n<urn:b> <urn:p> <urn:o> .\n<urn:b> <urn:q> <urn:z> .\n").save(named_path);
    const auto named_eager=Store::open(named_path);
    Dataset ds(eager), dsd(disk);
    ds.add_graph("<urn:g>",named_eager);dsd.add_graph("<urn:g>",Store::open_disk(named_path,1024*1024));
    const auto scoped=[&](const std::string& text,const Rows& truth) {
        Rows a,b;const auto q=parse(text);
        ds.select(q,[&](const auto& r){a.emplace_back(r.begin(),r.end());});
        dsd.select(q,[&](const auto& r){b.emplace_back(r.begin(),r.end());});
        require(a==truth && b==truth,text.c_str());
    };
    scoped("SELECT ?s { GRAPH <urn:g> { ?s <urn:p> <urn:o> } } "
           "ORDER BY DESC("+witness+") ?s",{{"<urn:a>"},{"<urn:b>"}});
    scoped("SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY DESC(EXISTS { GRAPH <urn:g> { ?s <urn:q> ?local } }) ?s",
           {{"<urn:b>"},{"<urn:a>"},{"<urn:c>"}});
    scoped("SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY IF(EXISTS { GRAPH <urn:missing> { ?s <urn:q> ?local } },1,0) ?s",
           {{"<urn:a>"},{"<urn:b>"},{"<urn:c>"}});
    for(const auto graph:{"<urn:g>","?g"})
        scoped(std::string("SELECT ?s { GRAPH ")+graph+" { { SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY DESC("+witness+") ?s LIMIT 1 } } }",
               {{"<urn:b>"}});
    for(const auto text:{
        "SELECT ?s { ?s <urn:p> ?o } GROUP BY ?s ORDER BY EXISTS { ?s <urn:q> ?local }",
        "SELECT (COUNT(*) AS ?n) {} ORDER BY EXISTS { ?local <urn:p> <urn:o> }",
        "SELECT ?s { ?s <urn:p> ?o } HAVING(true) ORDER BY EXISTS {}",
        "SELECT (COUNT(*) AS ?n) {} ORDER BY COUNT(EXISTS {})",
        "SELECT ?s { ?s <urn:p> ?o } GROUP BY (EXISTS {} AS ?g)",
        "SELECT ?s { ?s <urn:p> ?o } HAVING(EXISTS {})",
        "ASK {} ORDER BY EXISTS {}",
        "CONSTRUCT { <urn:s> <urn:p> <urn:o> } WHERE {} ORDER BY EXISTS {}",
        "DESCRIBE <urn:s> WHERE {} ORDER BY EXISTS {}"})
        require_error([&]{parse(text);},"other modifier/group/graph-form EXISTS remains rejected");
    auto manual=hidden;manual.group.reset();
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic sort EXISTS requires explicit query group");
    manual=hidden;manual.group_by={"s"};
    require_error<std::invalid_argument>([&]{run(disk,manual);},"programmatic grouped sort with inner-only variable rejected");
    std::stop_source stop;std::size_t emitted=0;bool cancelled=false;
    try{disk.select_parallel(hidden,[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled && emitted==1,"ORDER EXISTS cooperative cancellation");
    const auto small=Store::open_disk(path,64*1024);
    const std::string deep="?a <urn:p> ?b . ?b <urn:p> ?c . ?c <urn:p> ?d . ?d <urn:p> ?e . ?e <urn:p> ?g . ?g <urn:p> ?h";
    require_error([&]{run(small,parse("SELECT ?s { VALUES ?s { <urn:a> } } ORDER BY EXISTS { "+deep+" }"));},
                  "ORDER EXISTS reserves inner cursors at root");
    require_error([&]{run(small,parse("SELECT ?s { { SELECT ?s { VALUES ?s { <urn:a> } } ORDER BY EXISTS { "+deep+" } } }"));},
                  "nested ORDER EXISTS reserves inner cursors in enclosing budget");
    const auto damaged_path=temp.path/"order-exists-corrupt.tb";
    build("<urn:a> <urn:q> \"unique-corrupt-order-existence-marker\" .").save(damaged_path);
    auto raw=read(damaged_path);const auto marker="unique-corrupt-order-existence-marker";const auto at=raw.find(marker);
    require(at!=std::string::npos && raw.find(marker,at+1)==std::string::npos,"unique ORDER EXISTS CRC marker");
    raw[at]^=1;write(damaged_path,raw);const auto damaged=Store::open_disk(damaged_path,1024*1024);
    require_error([&]{run(damaged,parse("SELECT ?s { VALUES ?s { <urn:a> } } ORDER BY EXISTS { ?s <urn:q> ?v }"));},
                  "ORDER EXISTS rejects touched corrupt dictionary record");
    require(run(damaged,parse("SELECT ?s { VALUES ?s { <urn:a> } } ORDER BY IF(false,EXISTS { ?s <urn:q> ?v },0)"))==Rows{{"<urn:a>"}},
            "ORDER EXISTS short circuit does not access untouched corruption");
    std::cout << "Non-aggregate SELECT ORDER EXISTS preserves exact ordered bags, scopes, workspace, cancellation and CRC\n";
}


void construct_queries() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "construct.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .\n"
                             "<urn:a> <urn:q> \"label\" .\n<urn:a> <urn:blank> _:template_0_x .");
    eager.save(path);
    const auto disk = Store::open_disk(path, 256 * 1024);
    const auto result = [](const auto& source, const auto& query) {
        Rows rows;
        source.construct(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        std::sort(rows.begin(), rows.end());
        return rows;
    };
    const auto check = [&](const char* text, const Rows& expected) {
        const auto query = parse(text);
        require(result(disk, query) == expected && result(eager, query) == expected, text);
    };
    check("CONSTRUCT WHERE { ?s <urn:p> ?o }",
          {{"<urn:a>", "<urn:p>", "<urn:b>"}, {"<urn:b>", "<urn:p>", "<urn:c>"}});
    check("CONSTRUCT { ?s <urn:copy> ?o . ?s <urn:copy> ?o . ?x <urn:p> ?o . ?label <urn:q> ?s . "
          "?s ?label ?o } WHERE { ?s <urn:p> ?o OPTIONAL { ?s <urn:q> ?label } }",
          {{"<urn:a>", "<urn:copy>", "<urn:b>"}, {"<urn:b>", "<urn:copy>", "<urn:c>"}});
    check("CONSTRUCT { ?s <urn:copy> ?o . ?o <urn:back> ?s } WHERE { ?s <urn:p> ?o } ORDER BY ?s LIMIT 1 OFFSET 1",
          {{"<urn:b>", "<urn:copy>", "<urn:c>"}, {"<urn:c>", "<urn:back>", "<urn:b>"}});
    check("CONSTRUCT { ?o <urn:target> <urn:constant> } WHERE { <urn:a> <urn:p> ?o } GROUP BY ?o LIMIT 1",
          {{"<urn:b>", "<urn:target>", "<urn:constant>"}});
    check("CONSTRUCT { ?s <urn:p> <urn:constant> } WHERE { VALUES ?s { <urn:a> <urn:a> <urn:b> } } LIMIT 2",
          {{"<urn:a>", "<urn:p>", "<urn:constant>"}});
    check("CONSTRUCT { <urn:a> <urn:p> <urn:b> } WHERE { ?s <urn:missing> ?o }", {});
    check("CONSTRUCT { <urn:a> <urn:p> <urn:b> } WHERE {} LIMIT 0", {});
    check("CONSTRUCT { <urn:a> <urn:p> <urn:b> } WHERE {} VALUES ?v { 1 2 }",
          {{"<urn:a>", "<urn:p>", "<urn:b>"}});
    const auto blanks = parse("CONSTRUCT { _:x <urn:in> ?node ; <urn:owner> ?s } "
                              "WHERE { VALUES ?s { <urn:a> <urn:a> } ?s <urn:blank> ?node }");
    const auto rows = result(disk, blanks);
    require(rows.size() == 4 && rows == result(eager, blanks) && rows[0][0] == rows[1][0] &&
            rows[2][0] == rows[3][0] && rows[0][0] != rows[2][0] && rows[0][2] == rows[2][2] &&
            rows[0][2] != rows[0][0] && rows[0][2] != rows[2][0],
            "one template blank per solution and one stable, separate input blank");
    Dataset dataset(disk);
    dataset.add_graph("<urn:named>", build("<urn:z> <urn:p> <urn:tag> ."));
    require(result(dataset, parse("CONSTRUCT { ?s ?p ?o } WHERE { GRAPH <urn:named> { ?s ?p ?o } }")) ==
            Rows{{"<urn:z>", "<urn:p>", "<urn:tag>"}}, "construct reads named graphs");
    require_error([&] { parse("CONSTRUCT WHERE { ?s <urn:p> ?o FILTER(BOUND(?o)) }"); },
                  "shorthand requires a basic triple pattern");
    require_error([&] { parse("CONSTRUCT { ?s <urn:p>/<urn:q> ?o } WHERE {}"); },
                  "templates reject property paths");
}

void describe_queries() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "describe.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .\n"
                             "<urn:a> <urn:node> _:shared .\n_:shared <urn:tag> \"default\" .");
    eager.save(path);
    const auto disk = Store::open_disk(path, 256 * 1024);
    const auto result = [](const auto& source, const auto& query) {
        Rows rows;
        source.describe(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        std::sort(rows.begin(), rows.end());
        return rows;
    };
    const auto check = [&](const char* text, const Rows& expected) {
        const auto query = parse(text);
        require(result(disk, query) == expected && result(eager, query) == expected, text);
    };
    const Rows a{{"<urn:a>", "<urn:node>", "_:input_shared"}, {"<urn:a>", "<urn:p>", "<urn:b>"}};
    check("PREFIX ex: <urn:> DESCRIBE ex:a ex:a <urn:absent>", a);
    check("DESCRIBE <urn:a> ?s WHERE { ?s <urn:missing> ?o }", a);
    check("DESCRIBE <urn:a> ?s WHERE { ?s <urn:p> ?o } LIMIT 0", a);
    check("DESCRIBE ?s { ?s <urn:p> ?o } ORDER BY ?s OFFSET 1 LIMIT 1",
          {{"<urn:b>", "<urn:p>", "<urn:c>"}});
    check("DESCRIBE * WHERE { VALUES (?x ?y) { (<urn:b> \"literal\") (<urn:b> UNDEF) } }",
          {{"<urn:b>", "<urn:p>", "<urn:c>"}});
    check("DESCRIBE ?node WHERE { <urn:a> <urn:node> ?node }", {{"_:input_shared", "<urn:tag>", "\"default\""}});
    check("DESCRIBE ?s WHERE { VALUES ?s { 123 UNDEF } }", {});
    require_error([&] { parse("DESCRIBE \"not a resource\""); }, "DESCRIBE rejects literal targets");
    const auto repeated = disk.profile(parse(
        "DESCRIBE <urn:b> ?s WHERE { VALUES ?s { <urn:b> <urn:b> <urn:b> } }"), [](const auto&) {});
    require(repeated.algebra.describe_resources == 1 && repeated.algebra.describe_candidates == 1 &&
            repeated.output_rows == 1 && repeated.plan.operators.back() == "external-describe",
            "profile shows one indexed expansion per distinct target");

    Dataset dataset(disk);
    dataset.add_graph("<urn:named>", build("<urn:a> <urn:p> <urn:b> .\n<urn:a> <urn:node> _:shared .\n"
                                          "_:shared <urn:tag> \"named\" .\n<urn:only> <urn:p> <urn:b> ."));
    const auto all = parse("DESCRIBE <urn:a> <urn:only>");
    const Rows combined{{"<urn:a>", "<urn:node>", "_:input_g0_shared"},
                        {"<urn:a>", "<urn:node>", "_:input_g1_shared"},
                        {"<urn:a>", "<urn:p>", "<urn:b>"}, {"<urn:only>", "<urn:p>", "<urn:b>"}};
    require(result(dataset, all) == combined && dataset.profile(all, [](const auto&) {}).output_rows == combined.size(),
            "explicit DESCRIBE reads named snapshots and deduplicates shared triples");
    require(result(dataset, parse("DESCRIBE ?node WHERE { GRAPH <urn:named> { <urn:a> <urn:node> ?node } }")) ==
            Rows{{"_:input_g1_shared", "<urn:tag>", "\"named\""}}, "blank targets stay in their source graph");
}

void numeric_expressions() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "arithmetic.tb";
    const auto eager = build("<urn:a> <urn:value> \"0.1\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n"
                             "<urn:b> <urn:value> \"0.2\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 256 * 1024);
    const auto typed = [](std::string_view value, std::string_view type) {
        return "\"" + std::string(value) + "\"^^<http://www.w3.org/2001/XMLSchema#" + std::string(type) + ">";
    };
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto parsed = parse(std::string(text));
        if (run(eager, parsed) != expected || run(disk, parsed) != expected) {
            throw std::runtime_error("arithmetic result mismatch for " + std::string(text));
        }
    };
    const std::string xsd = "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ";
    check(xsd + "SELECT (xsd:integer(-123456789012345678901234567890.99) AS ?i) {}",
          {{typed("-123456789012345678901234567890", "integer")}});
    check(xsd + "SELECT (xsd:boolean(\"NaN\"^^xsd:double) AS ?b) (xsd:integer(\"INF\"^^xsd:float) AS ?i) {}",
          {{typed("false", "boolean"), ""}});
    check(xsd + "SELECT (xsd:string(1E6) AS ?s) (xsd:string(0.001200) AS ?d) {}",
          {{"\"1.0E6\"", "\"0.0012\""}});
    const auto generated = parse("SELECT ?a ?b (BNODE(\"foo\") AS ?c) (NOW() AS ?time) { "
                                 "VALUES ?v { 1 1 } BIND(BNODE(\"foo\") AS ?a) BIND(BNODE(\"foo\") AS ?b) }");
    for (const auto& store : {eager, disk}) {
        Rows rows;
        store.select(generated, [&](const auto& row) {
            require(store.ask(parse("ASK { FILTER(isBlank(BNODE())) }")), "reentrant query generates its own blank");
            rows.emplace_back(row.begin(), row.end());
        });
        require(rows.size() == 2 && rows[0][0] != rows[1][0] && rows[0][3] == rows[1][3],
                "duplicate solutions have distinct blank scopes and share the enclosing NOW");
        for (const auto& row : rows)
            require(row[0] == row[1] && row[1] == row[2], "BIND and projection retain a solution's labeled blank");
    }
    check("SELECT (REPLACE(\"é😀\"@fr, \".\", \"x\") AS ?s) (REGEX(\"AbC\", \"abc\", \"i\") AS ?b) {}",
          {{"\"xx\"@fr", typed("true", "boolean")}});
    check("SELECT (REPLACE(\"abc\", \"z\", \"$bad\") AS ?bad) (REPLACE(\"abc\", \"a*\", \"x\") AS ?empty) "
          "(REGEX(\"abc\", \"[\") AS ?invalid) {}", {{"", "", ""}});
    check(xsd + "SELECT (DAY(?t) AS ?d) (HOURS(?t) AS ?h) (TIMEZONE(?t) AS ?tz) "
                "{ VALUES ?t { \"2024-02-29T24:00:00+05:30\"^^xsd:dateTime } }",
          {{typed("1", "integer"), typed("0", "integer"), typed("PT5H30M", "dayTimeDuration")}});
    check(xsd + "SELECT (SECONDS(?t) AS ?s) (TZ(?t) AS ?zone) (TIMEZONE(?t) AS ?missing) "
                "{ VALUES ?t { \"2024-02-29T12:03:04.0012\"^^xsd:dateTime } }",
          {{typed("4.0012", "decimal"), "\"\"", ""}});
    check(xsd + "SELECT (xsd:dateTime(\"2024-02-29T00:00:00Z\") AS ?t) (xsd:dateTime(\"bad\") AS ?bad) {}",
          {{typed("2024-02-29T00:00:00Z", "dateTime"), ""}});
    check("SELECT ?n { BIND (1+2*3-4 AS ?n) }", {{typed("3", "integer")}});
    check("SELECT ?n { VALUES ?x { 3 } BIND (-?x*+(2+1) AS ?n) }", {{typed("-9", "integer")}});
    check("SELECT ?n { BIND (9007199254740993*11 AS ?n) }", {{typed("99079191802150923", "integer")}});
    check("SELECT ?n { BIND (0.1+0.2-1.0 AS ?n) }", {{typed("-0.7", "decimal")}});
    check("SELECT ?n { BIND (-.125*.16 AS ?n) }", {{typed("-0.02", "decimal")}});
    check("SELECT ?n { BIND (1/8 AS ?n) }", {{typed("0.125", "decimal")}});
    check("SELECT ?n { BIND (1.2/0.03 AS ?n) }", {{typed("40.0", "decimal")}});
    check("SELECT ?n { BIND (1/3 AS ?n) }", {{typed("0." + std::string(64, '3'), "decimal")}});
    check("SELECT ?n { BIND (1/100000000000000000000 AS ?n) }",
          {{typed("0.00000000000000000001", "decimal")}});
    check("SELECT ?n { BIND (1/0 AS ?n) }", {{""}});
    check("SELECT ?n { BIND (1+\"1\" AS ?n) }", {{""}});
    check("SELECT ?n { BIND (1e0/0 AS ?n) }", {{typed("INF", "double")}});
    check("SELECT ?n { BIND (\"1\"^^<http://www.w3.org/2001/XMLSchema#float>+2 AS ?n) }", {{typed("3", "float")}});
    check("SELECT (SUM(?v*2) AS ?n) { ?s <urn:value> ?v } HAVING (SUM(?v*10)=3)", {{typed("0.6", "decimal")}});
    check("SELECT (COUNT(*) AS ?n) { VALUES ?x { 1 2 3 } } HAVING (COUNT(*) > 1)", {{typed("3", "integer")}});
    check("SELECT ?x { VALUES ?x { 0.3 -0.1 0.1 } FILTER(?x > 0.1 || ?x >= -0.3 && ?x < 0) }",
          {{typed("-0.1", "decimal")}, {typed("0.3", "decimal")}});
    check("SELECT ?x { VALUES ?x { \"NaN\"^^<http://www.w3.org/2001/XMLSchema#double> } FILTER(?x >= 0) }", {});
    require(disk.ask(parse("ASK { FILTER(8/2/2 = 2 && 1e-2 + .99 = 1e0) }")), "division associates to the left");
    require(disk.ask(parse("PREFIX my-pref: <urn:> ASK { my-pref:a my-pref:value ?v FILTER(?v*10=1) }")),
            "arithmetic retains hyphens in prefixes");
    std::istringstream update("INSERT { ?s <urn:scaled> ?n } WHERE { ?s <urn:value> ?v BIND (?v*10 AS ?n) }");
    require(Store::sparql_update(path, update).inserted == 2, "SPARQL Update WHERE supports arithmetic");
}

void blank_property_lists() {
    const TempDirectory temp;
    const auto path = temp.path / "properties.tb";
    auto store = build("<s> <p> <a> .\n<s> <p> <b> .\n<a> <q> <c> .\n<b> <q> <c> .\n<c> <r> <d> .");
    store.save(path);
    const auto disk = triplebit::Store::open_disk(path, 1024 * 1024);
    const auto check = [&](const char* sparql, const Rows& rows) {
        const auto query = parse(sparql);
        require(run(store, query) == rows && run(disk, query) == rows, sparql);
    };
    check("SELECT * { <s> <p> [<q> [<r> ?o]] }", {{"<d>"}, {"<d>"}});
    check("SELECT * { [ <q> ?o ; ] <q> ?o }", {{"<c>"}, {"<c>"}});
    check("SELECT * { [ <q> <c> ] }", {{}, {}});
    check("SELECT * { _:1 <q> ?o FILTER(?o = <c>) _:1 <q> ?o }", {{"<c>"}, {"<c>"}});
    check("SELECT $学生 { _:x <r> $学生 }", {{"<d>"}});
    check(R"(PREFIX ex.1: <urn:> SELECT (ex.1:a\?\#x\. AS ?a) (ex.1:b%3D:c AS ?b) {})",
          {{"<urn:a?#x.>", "<urn:b%3D:c>"}});
    require_error([&] { parse("ASK { _:x <q> ?v . OPTIONAL { _:x <r> ?o } }"); },
                  "a blank label cannot span two basic graph patterns");
    check("SELECT (COUNT(DISTINCT *) AS ?count) { <s> <p> [] }",
          {{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    require_error([&] { parse("ASK { [] }"); }, "empty anonymous node alone is not a triples block");
    require_error([&] { parse("ASK { <s> <p> [<q> <c> . }"); }, "unclosed property list fails");
    std::istringstream insert("INSERT DATA { <u> <p> [ <q> _:tbgen_1 , [ <r> <v> ] ] }");
    require(triplebit::Store::sparql_update(path, insert).inserted == 4, "nested property list instantiation");
    require(triplebit::Store::open(path).ask(parse("ASK { <u> <p> ?a . ?a <q> ?b, ?c . ?b <r> <v> "
        "FILTER(?a != ?b && ?a != ?c && ?b != ?c) }")), "explicit and generated template labels cannot collide");
    std::istringstream list_update("INSERT DATA { <doc> <list> (<a> [<q> <b>] (<c>)) ; <empty> () }");
    require(triplebit::Store::sparql_update(path, list_update).inserted == 11, "RDF collections expand into linked cells");
    const auto lists = triplebit::Store::open(path);
    require(run(lists, parse("SELECT * { <doc> <list> (?a [<q> ?b] (?c)) ; <empty> () }")) ==
            Rows{{"<a>", "<b>", "<c>"}}, "list matching projects only explicit variables");
    std::istringstream forbidden("DELETE DATA { <doc> <list> (<a>) }");
    require_error([&] { triplebit::Store::sparql_update(path, forbidden); }, "DELETE DATA excludes generated list blanks");
    std::istringstream bad("DELETE WHERE { <u> <p> [] }");
    require_error([&] { triplebit::Store::sparql_update(path, bad); }, "DELETE WHERE excludes blank syntax");
}

void select_subqueries() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "functions.tb";
    const auto eager = build("<urn:a> <urn:name> \"Alice\"@en .\n<urn:b> <urn:name> \"Bob\" .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        if (run(eager, query) != expected || run(disk, query) != expected) {
            throw std::runtime_error("expression function mismatch for " + std::string(text));
        }
    };
    check("SELECT REDUCED ?s { VALUES ?s { <b> <a> <a> <c> <c> } } ORDER BY ?s OFFSET 1 LIMIT 1", {{"<b>"}});
    check("SELECT * { VALUES ?hidden { <urn:outer> } { SELECT ?name { ?hidden <urn:name> ?name } } }",
          {{"<urn:outer>", "\"Alice\"@en"}, {"<urn:outer>", "\"Bob\""}});
    // Only projected, always-bound variables may restrict a plain SELECT
    // subquery. The hidden variable of the same spelling is independent.
    check("SELECT ?s ?hidden { VALUES (?s ?hidden) { (<urn:a> <urn:outer>) (<urn:a> <urn:outer>) (<urn:absent> <urn:outer>) } "
          "{ SELECT ?s { ?s <urn:name> ?hidden } } }",
          {{"<urn:a>", "<urn:outer>"}, {"<urn:a>", "<urn:outer>"}});
    check("SELECT ?s ?name { VALUES ?s { <urn:b> } { SELECT ?s ?name { ?s <urn:name> ?name } } }",
          {{"<urn:b>", "\"Bob\""}});
    check("SELECT ?s { VALUES ?s { <urn:b> } { SELECT ?s { ?s <urn:name> ?n } ORDER BY ?s LIMIT 1 } }", {});
    check("SELECT ?s { VALUES ?s { <urn:a> } { SELECT ?s ?hidden { ?s <urn:name> ?n } } }", {{"<urn:a>"}});
    check("SELECT ?s ?name { VALUES ?s { <urn:b> <urn:missing> } OPTIONAL "
          "{ SELECT ?s ?name { ?s <urn:name> ?name } } }",
          {{"<urn:b>", "\"Bob\""}, {"<urn:missing>", ""}});
    const auto seeded = disk.profile(parse("SELECT ?s { VALUES ?s { <urn:b> <urn:missing> } "
        "{ SELECT ?s { ?s <urn:name> ?n } } }"), [](const auto&) {});
    require(seeded.output_rows==1 && seeded.algebra.scans.rows==1, "plain subquery uses only projected shared binding probe");
    check("SELECT ?x { VALUES ?x { 1 2 } { SELECT ?x { VALUES ?x { 1 2 3 } } ORDER BY DESC(?x) LIMIT 1 } }", {});
    check("SELECT ?x { { SELECT ?x { VALUES ?x { UNDEF UNDEF } } } VALUES ?x { <urn:a> } }",
          {{"<urn:a>"}, {"<urn:a>"}});
    check("SELECT * { { SELECT DISTINCT ?s { { SELECT ?s { ?s <urn:name> ?n } } } ORDER BY ?s LIMIT 1 } }",
          {{"<urn:a>"}});
    check("SELECT ?s { VALUES ?s { <urn:a> <urn:b> } FILTER EXISTS { SELECT ?s { ?s <urn:name> ?n } "
          "ORDER BY ?s LIMIT 1 } }", {{"<urn:a>"}});
    check("SELECT ?hidden { { SELECT ?s { ?s <urn:name> ?hidden } } }", {{""}, {""}});
    check("SELECT ?s ?v (STR(?v) AS ?w) { ?s <urn:name> ?n } GROUP BY ?s ORDER BY ?s VALUES ?v { <urn:v> }",
          {{"<urn:a>", "<urn:v>", "\"urn:v\""}, {"<urn:b>", "<urn:v>", "\"urn:v\""}});
    check("PREFIX f: <urn:fn:> SELECT (COALESCE(f:missing(2), <urn:ok>) AS ?s) (<urn:missing>() AS ?t) {}",
          {{"<urn:ok>", ""}});
    require_error([&] { parse("SELECT * { { SELECT ?s FROM <urn:g> { ?s ?p ?o } } }"); },
                  "subselect grammar excludes dataset clauses");
}

void conditional_and_string_functions() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "functions.tb";
    const auto eager = build("<urn:a> <urn:name> \"Alice\"@en .\n<urn:b> <urn:name> \"Bob\" .\n");
    eager.save(path);
    const auto disk = Store::open_disk(path, 128 * 1024);
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        if (run(eager, query) != expected || run(disk, query) != expected) {
            throw std::runtime_error("expression function mismatch for " + std::string(text));
        }
    };
    check(R"rq(SELECT ('a"b\'c'@en AS ?x) ('''A
"B"''' AS ?y) ("""'q'""a""" AS ?z) {})rq",
          {{"\"a\\\"b'c\"@en", "\"A\\n\\\"B\\\"\"", "\"'q'\\\"\\\"a\""}});
    require_error([&] { parse(R"(ASK { FILTER('bad\q' = '') })"); }, "unknown SPARQL string escape");
    require_error([&] { parse(R"(ASK { FILTER('\uD800' = '') })"); }, "surrogates are not Unicode scalars");
    check("SELECT (IF(true, \"yes\", 1/0) AS ?a) (IF(false, ?missing, \"no\") AS ?b) "
          "(IF(<urn:iri>, \"yes\", \"no\") AS ?c) {}", {{"\"yes\"", "\"no\"", ""}});
    check("SELECT (COALESCE(?missing, 1/0, \"fallback\", ?also_missing) AS ?a) "
          "(COALESCE(?missing, 1/0) AS ?b) {}", {{"\"fallback\"", ""}});
    check("SELECT (COALESCE(?missing, false, true) AS ?v) {}",
          {{"\"false\"^^<http://www.w3.org/2001/XMLSchema#boolean>"}});
    check("SELECT (CONCAT(\"a\"@EN, \"b\"@en) AS ?a) (CONCAT(\"a\"@en, \"b\") AS ?b) "
          "(CONCAT(\"a\"@en, \"b\"@fr, \"c\"@en) AS ?c) (CONCAT(1, \"b\") AS ?d) {}",
          {{"\"ab\"@en", "\"ab\"", "\"abc\"", ""}});
    check(R"(SELECT (UCASE("Straße ﬃ 𐐨"@de) AS ?a) (LCASE("\u0130 𐐀"@tr) AS ?b) {})",
          {{"\"STRASSE FFI 𐐀\"@de", "\"i̇ 𐐨\"@tr"}});
    check(R"(SELECT (LCASE("ΟΣ ΟΣΑ Σ ΌΣ́ ΟΣ́Α ΣΣ") AS ?a) {})",
          {{"\"ος οσα σ ός́ οσ́α σς\""}});
    check(R"(SELECT (LCASE(<urn:a>) AS ?a) (UCASE(?missing) AS ?b) (LCASE(123) AS ?c) {})",
          {{"", "", ""}});
    check("SELECT (STRLEN(\"\\u4E2D\\U0001F600e\\u0301\"@zh) AS ?length) {}",
          {{"\"4\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    check("SELECT (STRBEFORE(\"abc\"@en, \"b\") AS ?a) (STRAFTER(\"abc\"@EN, \"b\"@en) AS ?b) "
          "(STRAFTER(\"abc\"@en, \"z\") AS ?c) (STRBEFORE(\"abc\"@en, \"\" ) AS ?d) "
          "(STRBEFORE(\"abc\", \"b\"@en) AS ?e) {}", {{"\"a\"@en", "\"c\"@en", "\"\"", "\"\"@en", ""}});
    check("SELECT ?s { ?s <urn:name> ?name FILTER(STRSTARTS(?name, \"A\") && CONTAINS(?name, \"li\") "
          "&& STRENDS(?name, \"ce\"@EN)) }", {{"<urn:a>"}});
    require(!disk.ask(parse("ASK { FILTER(!CONTAINS(\"abc\"@en,\"a\"@fr)) }")),
            "incompatible language tags produce an error rather than false");
    require_error([&] { parse("ASK { FILTER(IF(true, false)) }"); }, "IF requires three arguments");
    require_error([&] { parse("ASK { FILTER(STRLEN()) }"); }, "STRLEN requires a string argument");
    require_error([&] { parse("ASK { FILTER(CONTAINS(\"a\", \"b\", \"c\")) }"); }, "CONTAINS rejects extra arguments");
    std::istringstream update("INSERT { ?s <urn:title> ?title } WHERE { ?s <urn:name> ?name "
                              "BIND (CONCAT(\"Dr. \", STR(?name)) AS ?title) FILTER(STRSTARTS(?name, \"A\")) }");
    require(Store::sparql_update(path, update).inserted == 1 &&
            Store::open(path).ask(parse("ASK { <urn:a> <urn:title> \"Dr. Alice\" }")), "updates use conditional and string expressions");
}

void base_iris() {
    using triplebit::Dataset;
    using triplebit::Store;
    constexpr std::string_view base = "BASE <http://a/b/c/d;p?q> ";
    const std::pair<std::string_view, std::string_view> examples[]{
        {"g", "http://a/b/c/g"}, {"./g", "http://a/b/c/g"}, {"g/", "http://a/b/c/g/"},
        {"/g", "http://a/g"}, {"//host/g", "http://host/g"}, {"?", "http://a/b/c/d;p?"},
        {"#f", "http://a/b/c/d;p?q#f"}, {"", "http://a/b/c/d;p?q"},
        {"../../g", "http://a/g"}, {"../../../g", "http://a/g"},
        {"g/../h", "http://a/b/c/h"}, {"g?y/../x", "http://a/b/c/g?y/../x"},
        {"g#s/./x", "http://a/b/c/g#s/./x"}, {"%2e/g", "http://a/b/c/%2e/g"},
        {R"(\u0067)", "http://a/b/c/g"}, {"urn:g", "urn:g"},
        {"http://x/a/../b", "http://x/a/../b"},
    };
    for (const auto& [reference, expected] : examples) {
        const auto query = parse(std::string(base) + "ASK { <" + std::string(reference) + "> <urn:p> <urn:o> }");
        require(query.patterns.at(0).subject.text == "<" + std::string(expected) + ">",
                "BASE resolves RFC 3986 path, query and fragment cases");
    }
    require_error([&] { parse("BASE <relative> ASK {}"); }, "first BASE needs an absolute IRI");
    require_error([&] { parse("BASE \"literal\" ASK {}"); }, "BASE needs an IRI token");
    require(parse("BASE <http://a> ASK { <g> <urn:p> <urn:o> }").patterns[0].subject.text == "<http://a/g>",
            "relative path below an authority with no path starts at its root");
    require(parse("ASK { <legacy> <urn:p> <urn:o> }").patterns[0].subject.text == "<legacy>",
            "queries without BASE preserve lexical compatibility");

    const TempDirectory temp;
    const auto path = temp.path / "base.tb";
    const auto graph = build("<http://a/b/s> <http://a/b/ns/p> \"ok\"^^<http://a/b/type> .");
    graph.save(path);
    for (const auto& store : {graph, Store::open_disk(path, 256 * 1024)}) {
        require(store.ask(parse("BASE <http://a/b/> PREFIX ex: <ns/> BASE <../next/> "
                                "ASK { <../b/s> ex:p \"ok\"^^<../b/type> }")),
                "relative PREFIX keeps its declaration base and typed literals resolve their datatype");
        Dataset dataset(build(""));
        dataset.add_graph("<http://a/graphs/one>", store);
        require(dataset.ask(parse("BASE <http://a/> ASK FROM <graphs/one> { <b/s> <b/ns/p> ?o }")),
                "relative FROM resolves to a registered snapshot IRI");
    }
    std::istringstream update("BASE <http://a/b/> INSERT DATA { <x> <p> \"new\"^^<type> }; "
                              "BASE <../c/> INSERT DATA { <x> <p> <../b/x> }");
    require(Store::sparql_update(path, update, 1024 * 1024).inserted == 2 &&
            Store::open_disk(path, 1024 * 1024).ask(parse(
                "BASE <http://a/> ASK { <c/x> <c/p> <b/x> . <b/x> <b/p> \"new\"^^<b/type> }")),
            "bounded update resolves BASE in every operation and persists absolute terms");
}

void dataset_clauses() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "from.tb";
    const auto original = build("<urn:original> <urn:p> <urn:o> .");
    const auto first = build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .");
    first.save(path);
    for (const auto& selected : {first, Store::open_disk(path, 256 * 1024)}) {
        Dataset dataset(original);
        dataset.add_graph("<urn:g1>", selected);
        dataset.add_graph("<urn:g2>", build("<urn:b> <urn:tag> \"included\" ."));
        dataset.add_graph("<urn:g3>", build("<urn:b> <urn:tag> \"excluded\" ."));
        const auto select = [&](const char* text) {
            Rows rows;
            dataset.select(parse(text), [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
            std::sort(rows.begin(), rows.end());
            return rows;
        };
        require(select("PREFIX ex: <urn:> SELECT ?s FROM ex:g1 FROM ex:g1 { ?s ex:p ?o }") ==
                Rows{{"<urn:a>"}, {"<urn:b>"}}, "FROM selects the registered graph as the default");
        require(dataset.ask(parse("ASK { <urn:original> <urn:p> ?o }")), "the configured default remains available");
        require(!dataset.ask(parse("ASK FROM NAMED <urn:g1> { ?s <urn:p> ?o }")) &&
                dataset.ask(parse("ASK FROM NAMED <urn:g1> { GRAPH <urn:g1> { ?s <urn:p> ?o } }")),
                "FROM NAMED starts with an empty default graph");
        require(!dataset.ask(parse("ASK FROM <urn:g1> { GRAPH <urn:g1> { ?s <urn:p> ?o } }")),
                "FROM alone does not expose named graphs");
        require(select("SELECT ?tag FROM <urn:g1> FROM NAMED <urn:g2> FROM NAMED <urn:g2> WHERE { "
                       "<urn:a> <urn:p> ?s . GRAPH ?g { ?s <urn:tag> ?tag } }") ==
                Rows{{"\"included\""}}, "FROM and FROM NAMED join while excluding unlisted and duplicate graphs");
        require(select("SELECT ?g FROM NAMED <urn:g3> FROM NAMED <urn:g2> { GRAPH ?g { <urn:b> <urn:tag> ?tag } }") ==
                Rows{{"<urn:g2>"}, {"<urn:g3>"}}, "multiple FROM NAMED clauses remain visible once each");
        const auto path_query = parse("ASK FROM <urn:g1> { <urn:a> <urn:p>/<urn:p> <urn:c> }");
        require(dataset.ask(path_query) && dataset.profile(path_query, {}).output_rows == 1 &&
                dataset.explain(path_query).strategy == triplebit::QueryPlan::Strategy::Algebra,
                "property paths, explain and profile use the selected graph");
        Rows triples;
        const auto emit = [&](const auto& row) { triples.emplace_back(row.begin(), row.end()); };
        dataset.construct(parse("CONSTRUCT FROM <urn:g1> WHERE { <urn:a> <urn:p> ?o }"), emit);
        require(triples == Rows{{"<urn:a>", "<urn:p>", "<urn:b>"}}, "CONSTRUCT shorthand accepts a dataset clause");
        triples.clear();
        dataset.describe(parse("DESCRIBE <urn:b> FROM NAMED <urn:g2>"), emit);
        require(triples == Rows{{"<urn:b>", "<urn:tag>", "\"included\""}}, "DESCRIBE uses the selected dataset");
        bool rejected = false;
        try {
            dataset.explain(parse("ASK FROM NAMED <urn:unknown> {}"));
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "unregistered graph references fail during planning");
    }
    bool rejected = false;
    try {
        original.ask(parse("ASK FROM <urn:g1> {}"));
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "Store cannot silently ignore a dataset clause");
    require_error([&] { parse("ASK FROM NAMED ?g {}"); }, "dataset sources must be IRIs");

    const auto left = build("<urn:x> <urn:p> <urn:y> .\n<urn:a> <urn:node> _:b .");
    const auto right = build("<urn:x> <urn:p> <urn:y> .\n<urn:y> <urn:p> <urn:z> .\n"
                             "<urn:c> <urn:node> _:b .\n_:b <urn:tag> \"local\" .");
    left.save(path);
    for (const auto& source : {left, Store::open_disk(path, 256 * 1024)}) {
        Dataset dataset(original);
        dataset.add_graph("<urn:left>", source);
        dataset.add_graph("<urn:right>", right);
        const auto query = parse("SELECT ?end FROM <urn:left> FROM <urn:right> { <urn:x> <urn:p> ?hop . ?hop <urn:p> ?end }");
        Rows rows;
        auto profile = dataset.profile(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        require(rows == Rows{{"<urn:z>"}} && profile.dataset_merge_ns != 0,
                "RDF merge deduplicates triples and allows cross-source joins");
        require(dataset.ask(parse("ASK FROM <urn:left> FROM <urn:right> { <urn:x> <urn:p>/<urn:p> <urn:z> }")),
                "a property path can cross source graphs in the merged default");
        require(!dataset.ask(parse("ASK FROM <urn:left> FROM <urn:right> { <urn:a> <urn:node> ?b . ?b <urn:tag> ?tag }")) &&
                dataset.ask(parse("ASK FROM <urn:left> FROM <urn:right> { <urn:c> <urn:node> ?b . ?b <urn:tag> ?tag }")),
                "RDF merge standardizes blank nodes apart");
    }
}

void paths_and_named_graphs() {
    const auto store = build(
        "<urn:a> <urn:p> <urn:b> .\n<urn:a> <urn:p> <urn:c> .\n"
        "<urn:b> <urn:p> <urn:d> .\n<urn:c> <urn:p> <urn:d> .\n"
        "<urn:d> <urn:p> <urn:a> .\n");
    require(run(store, parse("SELECT ?x { <urn:a> <urn:p>/<urn:p> ?x }")) ==
        Rows{{"<urn:d>"}, {"<urn:d>"}}, "fixed-length path preserves intermediate multiplicity");
    require(run(store, parse("PREFIX ex: <urn:> SELECT ?x { ex:a ex:p+ ?x }")) ==
        Rows{{"<urn:a>"}, {"<urn:b>"}, {"<urn:c>"}, {"<urn:d>"}}, "cyclic path emits endpoints once");
    require(run(store, parse("PREFIX ex: <urn:> SELECT ?x { ex:a ex:p? ?x }")) ==
        Rows{{"<urn:a>"}, {"<urn:b>"}, {"<urn:c>"}}, "zero-or-one QName path");
    require(run(store, parse("SELECT ?x { <urn:d> ^<urn:p> ?x }")) ==
        Rows{{"<urn:b>"}, {"<urn:c>"}}, "inverse path");
    require(!store.ask(parse("ASK { VALUES ?v { <urn:p> } ?v <urn:p>? ?v }")),
            "a predicate-only IRI is outside the variable zero-length path domain");
    require(store.ask(parse("ASK { <urn:absent> <urn:p>* <urn:absent> }")), "zero-length bound path");
    triplebit::Dataset dataset(store);
    dataset.add_graph("<urn:g1>", build("<urn:a> <urn:p> _:x .\n<urn:b> <urn:p> <urn:d> .\n"));
    dataset.add_graph("<urn:g2>", build("<urn:a> <urn:p> _:x .\n<urn:c> <urn:p> <urn:d> .\n"));
    require(dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:b> <urn:p> <urn:d> } }")), "named graph constant");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g2> { <urn:b> <urn:p> <urn:d> } }")), "graphs remain isolated");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:a> <urn:p> ?x } "
                               "GRAPH <urn:g2> { <urn:a> <urn:p> ?x } }")), "blank nodes have graph-local scope");
    require(dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:a> <urn:p> ?x } "
                              "MINUS { GRAPH <urn:g2> { <urn:a> <urn:p> ?x } } }")),
            "MINUS does not equate blank nodes from different graphs");
    Rows rows;
    dataset.select(parse("SELECT ?g { GRAPH ?g { ?s <urn:p> <urn:d> } } ORDER BY ?g"),
                   [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:g1>"}, {"<urn:g2>"}}, "GRAPH variable enumerates named graphs");
    rows.clear();
    dataset.select(parse("SELECT ?g { { GRAPH ?g { <urn:b> <urn:p> <urn:d> } } "
                         "UNION { GRAPH ?g { <urn:c> <urn:p> <urn:d> } } } ORDER BY ?g"),
                   [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:g1>"}, {"<urn:g2>"}}, "UNION preserves named graph bindings");

    const TempDirectory temp;
    const auto path = temp.path / "named.tb";
    build("<urn:a> <urn:p> _:x .\n_:x <urn:q> <urn:b> .\n_:x <urn:r> _:x .\n").save(path);
    dataset.add_graph("<urn:g3>", triplebit::Store::open_disk(path, 1024 * 1024));
    require(dataset.ask(parse("ASK { GRAPH <urn:g3> { <urn:a> <urn:p> ?x "
                              "OPTIONAL { ?x <urn:q> ?v . ?x <urn:r> ?x } FILTER(BOUND(?v)) } }")),
            "disk BGP resolves scoped input blanks and enforces a repeated variable");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:a> <urn:p> ?x } "
                               "GRAPH <urn:g3> { <urn:a> <urn:p> ?x . ?x <urn:q> <urn:b> } }")),
            "disk BGP keeps blank nodes isolated across graphs");
    require(dataset.ask(parse("ASK { GRAPH <urn:g3> { <urn:a> <urn:p> ?x } "
                              "GRAPH <urn:g3> { ?x <urn:q> <urn:b> . ?x <urn:r> ?x } }")),
            "seeded GRAPH probes a blank from the same graph");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g3> { <urn:a> <urn:p> ?x } "
                               "GRAPH <urn:g3> { FILTER(BOUND(?x)) } }")),
            "GRAPH branch FILTER retains independent local domain");
    rows.clear();
    dataset.select(parse("SELECT ?g ?v { VALUES (?g ?s) { (<urn:g3> <urn:a>) (<urn:g3> <urn:a>) } "
                         "GRAPH ?g { ?s <urn:p> ?x . ?x <urn:q> ?v } }"),
                   [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:g3>", "<urn:b>"}, {"<urn:g3>", "<urn:b>"}},
            "named GRAPH indexed shared inputs retain duplicate rows and graph binding");
    require(!dataset.ask(parse("ASK { VALUES ?s { <urn:c> } GRAPH <urn:g3> { ?s <urn:p> ?x } }")),
            "named GRAPH rejects incompatible seeded IRI");
    const auto scoped_path = parse(
        "SELECT ?g { GRAPH ?g { <urn:a> (<urn:p>/<urn:r>* / <urn:q>) <urn:b> } }");
    rows.clear();
    dataset.select(scoped_path, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:g3>"}}, "compound paths use only the active named graph");

    const auto default_path = temp.path / "default.tb";
    store.save(default_path);
    triplebit::Dataset disk_dataset(triplebit::Store::open_disk(default_path, 1024 * 1024));
    disk_dataset.add_graph("<urn:g3>", triplebit::Store::open_disk(path, 1024 * 1024));
    const auto optional_named = parse("SELECT ?s ?v { VALUES ?s { <urn:a> <urn:a> <urn:c> } "
        "OPTIONAL { GRAPH <urn:g3> { ?s <urn:p> ?x . ?x <urn:q> ?v } } }");
    rows.clear();
    disk_dataset.select(optional_named, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:a>", "<urn:b>"}, {"<urn:a>", "<urn:b>"}, {"<urn:c>", ""}},
            "constant named OPTIONAL retains repeated left rows and unbound fallback");
    std::stop_source stop;
    std::size_t emitted = 0;
    bool cancelled = false;
    try {
        disk_dataset.select(optional_named, [&](const auto&) { ++emitted; stop.request_stop(); }, 1, stop.get_token());
    } catch (const std::runtime_error& error) {
        cancelled = std::string_view(error.what()) == "query cancelled";
    }
    require(cancelled && emitted == 1, "seeded named OPTIONAL preserves cooperative cancellation");
}

void property_path_expressions() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto store = build(
        "<urn:a> <urn:p> <urn:b> .\n<urn:a> <urn:q> <urn:b> .\n<urn:a> <urn:q> <urn:c> .\n"
        "<urn:b> <urn:r> <urn:d> .\n<urn:c> <urn:r> <urn:d> .\n"
        "<urn:d> <urn:p> <urn:e> .\n<urn:d> <urn:q> <urn:e> .\n<urn:e> <urn:r> <urn:a> .\n"
        "<urn:a> <urn:t> \"leaf\" .\n<urn:a> <urn:s> <urn:b> .\n"
        "<urn:x> <urn:p> <urn:a> .\n<urn:y> <urn:q> <urn:a> .\n<urn:z> <urn:r> <urn:a> .\n");
    const auto path = temp.path / "paths.tb";
    store.save(path);
    const auto disk = Store::open_disk(path, 128 * 1024);
    const auto query = [](std::string_view text) {
        return parse("PREFIX ex: <urn:> " + std::string(text));
    };
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto parsed = query(text);
        require(run(store, parsed) == expected && run(disk, parsed) == expected,
                ("path result mismatch for " + std::string(text)).c_str());
    };
    check("SELECT ?x { ex:a ex:p|ex:q ?x }", {{"<urn:b>"}, {"<urn:b>"}, {"<urn:c>"}});
    check("SELECT ?x { ex:a ex:p|ex:q/ex:r ?x }", {{"<urn:b>"}, {"<urn:d>"}, {"<urn:d>"}});
    check("SELECT ?x { ?x (ex:p|ex:q)/ex:r ex:d }", {{"<urn:a>"}, {"<urn:a>"}, {"<urn:a>"}});
    check("SELECT ?x { ex:d ^(ex:p/ex:r) ?x }", {{"<urn:a>"}});
    check("SELECT ?x { ex:a ((ex:p|ex:q)/ex:r)+ ?x }", {{"<urn:a>"}, {"<urn:d>"}});
    check("SELECT ?x { ex:a ((ex:p|ex:q)/ex:r)? ?x }", {{"<urn:a>"}, {"<urn:d>"}});
    check("SELECT ?x { ex:a ((ex:p|ex:q)?)+ ?x }", {{"<urn:a>"}, {"<urn:b>"}, {"<urn:c>"}});
    // A sequence's intermediate is a fresh variable. For the absent
    // term the second variable-variable segment cannot start there.
    check("SELECT ?x { ex:outside (ex:p*/ex:r?) ?x }", {});
    check("SELECT ?x { ex:outside ex:p* ?mid . ?mid ex:r? ?x }", {});
    check("SELECT ?x { ?x ex:p*/ex:r? ex:outside }", {});
    check("SELECT ?x { ex:outside ex:p* ?x }", {{"<urn:outside>"}});
    check("SELECT ?x { ex:outside (ex:p*/ex:r?)? ?x }", {{"<urn:outside>"}});
    check("SELECT ?x { ex:outside (ex:p*/ex:r?)+ ?x }", {});
    check("SELECT ?x { ex:outside (ex:p*/ex:r?)* ?x }", {{"<urn:outside>"}});
    check("SELECT ?x { ex:outside ((ex:p*/ex:r?)|ex:q*) ?x }", {{"<urn:outside>"}});
    require(disk.ask(query("ASK { ex:outside ex:p*/ex:r? ex:outside }")), "two fixed-end segments may match absent identity");
    require(!disk.ask(query("ASK { ex:outside ex:p*/ex:q*/ex:r? ex:outside }")), "three segments have an internal variable-variable domain");
    check("SELECT ?x { \"leaf\" ^(ex:t|ex:q) ?x }", {{"<urn:a>"}});
    check("SELECT ?x { ex:a !(ex:p|^ex:q) ?x }",
          {{"\"leaf\""}, {"<urn:b>"}, {"<urn:c>"}, {"<urn:e>"}, {"<urn:x>"}, {"<urn:z>"}});
    check("SELECT ?x { ?x !(ex:p|^ex:q) ex:a }",
          {{"\"leaf\""}, {"<urn:b>"}, {"<urn:e>"}, {"<urn:y>"}, {"<urn:z>"}});
    check("SELECT ?x { ex:a !^ex:q ?x }", {{"<urn:e>"}, {"<urn:x>"}, {"<urn:z>"}});
    check("SELECT ?x { ex:a !() ?x }", {{"\"leaf\""}, {"<urn:b>"}, {"<urn:c>"}});
    check("SELECT ?x { ?x (ex:p|ex:q)* ?x }",
          {{"\"leaf\""}, {"<urn:a>"}, {"<urn:b>"}, {"<urn:c>"}, {"<urn:d>"}, {"<urn:e>"},
           {"<urn:x>"}, {"<urn:y>"}, {"<urn:z>"}});
    require(disk.ask(query("ASK { ex:a ex:q/ex:r? ex:b }")), "path modifiers bind to the preceding operand");
    require(!disk.ask(query("ASK { ex:outside (ex:p?)* ex:unknown }")), "distinct absent endpoints do not alias");
    const auto profile = disk.profile(query("SELECT ?x { ex:a ((ex:p|ex:q)/ex:r)+ ?x }"), [](const auto&) {});
    require(profile.algebra.path_rows == 2 && profile.algebra.scans.disk_reads != 0 &&
            profile.plan.operators.front() == "property-path", "compound paths retain diagnostics");
    std::stop_source cancellation;
    std::size_t emitted = 0;
    require_error([&] {
        disk.select_parallel(query("SELECT ?x { ex:a (ex:p|ex:q)+ ?x }"), [&](const auto&) {
            ++emitted;
            cancellation.request_stop();
        }, 1, cancellation.get_token());
    }, "compound path traversal checks query cancellation");
    require(emitted == 1, "cancelled path emits no further results");
    std::stop_source absent_cancel;
    std::size_t absent_emitted = 0;
    require_error([&] {
        disk.select_parallel(query("SELECT ?x { ex:outside ((ex:p*/ex:r?)|ex:q*|ex:s*) ?x }"),
            [&](const auto&) { ++absent_emitted; absent_cancel.request_stop(); },
            1, absent_cancel.get_token());
    }, "absent-node path alternative checks query cancellation");
    require(absent_emitted == 1, "cancelled absent-node identity emits no further duplicate");
    for (const auto text : {"ASK { ex:a ex:p||ex:q ex:b }", "ASK { ex:a ex:p** ex:b }",
                            "ASK { ex:a !(ex:p/ex:q) ex:b }", "ASK { ex:a (ex:p|?p) ex:b }"}) {
        require_error([&] { query(text); }, "invalid property path is rejected");
    }
    std::istringstream bad_template("INSERT DATA { <urn:a> (<urn:p>|<urn:q>) <urn:b> }");
    require_error([&] { Store::sparql_update(path, bad_template); }, "update templates reject property paths");
    std::istringstream path_update(
        "PREFIX ex: <urn:> INSERT { ex:a ex:reaches ?x } WHERE { ex:a ((ex:p|ex:q)/ex:r)+ ?x }");
    require(Store::sparql_update(path, path_update).inserted == 2, "update WHERE evaluates compound paths");
    const auto before_absent_update = Store::verify(path);
    std::istringstream absent_update(
        "PREFIX ex: <urn:> INSERT { ex:outside ex:reaches ?x } WHERE { ex:outside ex:p*/ex:r? ?x }");
    require(Store::sparql_update(path, absent_update).inserted == 0 &&
            Store::verify(path) == before_absent_update,
            "absent sequence does not invent a resource in an update WHERE clause");
}

void transactional_sparql() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "transactional-update.tb";
    build("<urn:before> <urn:p> <urn:o> .").save(path);
    const auto before = read(path);
    auto transaction = Store::begin(path);
    std::istringstream first("INSERT DATA { <urn:intermediate> <urn:p> <urn:o> }; CLEAR SILENT DEFAULT");
    const auto staged = transaction.apply_sparql(first);
    require(staged.inserted == 1 && staged.deleted == 2 && transaction.view().size() == 0 &&
            Store::open(path).size() == 1, "SPARQL CLEAR sees staged writes without publishing them");
    std::istringstream second("INSERT DATA { <urn:after> <urn:p> <urn:o> }");
    transaction.apply_sparql(second);
    require(transaction.commit().inserted == 2 && read(path) == before &&
            Store::open(path).ask(parse("ASK { <urn:after> <urn:p> <urn:o> }")), "one commit publishes both SPARQL requests");
    auto rollback = Store::begin(path);
    std::istringstream drop("DROP DEFAULT");
    rollback.apply_sparql(drop);
    require(rollback.view().size() == 0, "DROP DEFAULT clears the staged graph");
    rollback.rollback();
    require(Store::open(path).size() == 1, "rollback preserves the committed graph");
    auto invalid = Store::begin(path);
    std::istringstream clear("CLEAR DEFAULT");
    invalid.apply_sparql(clear);
    std::istringstream wrong_graph("CLEAR SILENT GRAPH <urn:unsupported>");
    bool wrong_target = false;
    try { invalid.apply_sparql(wrong_graph); }
    catch (const std::invalid_argument&) { wrong_target = true; }
    require(wrong_target, "named CLEAR requires a writable graph binding");
    require(Store::open(path).size() == 1, "a failed request publishes no clears");
    try {
        invalid.commit();
        throw std::runtime_error("failed request left an open transaction");
    } catch (const std::logic_error&) {}
    std::istringstream standalone("DROP SILENT DEFAULT; CLEAR DEFAULT");
    require(Store::sparql_update(path, standalone).deleted == 1 &&
            Store::open_disk(path, 1024 * 1024).size() == 0, "standalone DROP publishes a durable cleared graph");
}

void sparql_updates() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "updates.tb";
    build("<urn:a> <urn:p> <urn:b> .").save(path);
    const auto base = read(path);
    std::istringstream request(
        "PREFIX ex: <urn:> INSERT DATA { ex:b ex:p ex:c } ; "
        "DELETE { ?x ex:p ?y } INSERT { ?x ex:q ?y } WHERE { ?x ex:p ?y FILTER(?x = ex:a) } ; "
        "DELETE WHERE { ex:b ex:p ?y }");
    const auto result = Store::sparql_update(path, request);
    require(result.inserted == 2 && result.deleted == 2 && base == read(path),
            "SPARQL request publishes one incremental transaction");
    const auto disk = Store::open_disk(path, 1024 * 1024);
    require(disk.size() == 1 && disk.ask(parse("ASK { <urn:a> <urn:q> <urn:b> }")),
            "updates are visible through disk WAL overlay");
    std::istringstream invalid("INSERT DATA { <urn:c> <urn:p> <urn:d> }; INSERT DATA { ?x <urn:p> <urn:z> }");
    require_error([&] { Store::sparql_update(path, invalid); }, "invalid multi-operation update is atomic");
    require(Store::open(path).size() == 1, "invalid request publishes no changes");
    for (int i = 0; i < 2; ++i) {
        std::istringstream blank("INSERT DATA { _:x <urn:p> <urn:y> ; <urn:q> <urn:z> }");
        require(Store::sparql_update(path, blank).inserted == 2, "INSERT DATA allocates fresh blank nodes");
    }
    require(run(Store::open(path), parse("SELECT ?x { ?x <urn:p> <urn:y> ; <urn:q> <urn:z> }")).size() == 2,
            "blank labels are shared inside an operation and fresh across requests");
}

void update_datasets() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto target = temp.path / "target.tb";
    const auto left = build("<urn:a> <urn:p> <urn:b> .\n_:shared <urn:keep> <urn:o> .");
    const auto right = build("<urn:b> <urn:p> <urn:c> .");
    Dataset sources(Store{});
    sources.add_graph("<urn:left>", left);
    sources.add_graph("<urn:right>", right);
    for (const auto budget : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        build("<urn:a> <urn:old> <urn:gone> .\n_:shared <urn:keep> <urn:o> .").save(target);
        auto tx = budget ? Store::begin_disk(target, budget) : Store::begin(target);
        std::istringstream request(
            "DELETE { <urn:a> <urn:old> <urn:gone> } INSERT { <urn:a> <urn:reaches> ?end } "
            "USING <urn:left> USING <urn:right> WHERE { <urn:a> <urn:p>/<urn:p> ?end }; "
            "INSERT { ?b <urn:copy> ?o ; <urn:also> ?o } "
            "USING NAMED <urn:left> WHERE { GRAPH <urn:left> { ?b <urn:keep> ?o } }; "
            "DELETE { ?b <urn:keep> ?o } USING <urn:left> WHERE { ?b <urn:keep> ?o }; "
            "INSERT { ?s <urn:next> ?o } WHERE { ?s <urn:reaches> ?o }");
        const auto result = tx.apply_sparql(request, sources);
        require(result.deleted == 1 && result.inserted == 4, "USING dataset drives templates on the target");
        tx.commit();
        const auto saved = Store::open(target);
        require(saved.ask(parse("ASK { <urn:a> <urn:next> <urn:c> }")), "normal WHERE sees writes from USING");
        require(!saved.ask(parse("ASK { ?s <urn:old> ?o }")), "USING can delete matching target triples");
        const auto kept = run(saved, parse("SELECT ?b { ?b <urn:keep> <urn:o> }"));
        const auto copied = run(saved, parse("SELECT ?b { ?b <urn:copy> <urn:o> ; <urn:also> <urn:o> }"));
        require(kept == Rows{{"_:shared"}} && copied.size() == 1 && copied[0][0] != "_:shared",
                "external blank identities stay separate from target blanks and remain shared within the import");
        auto failed = budget ? Store::begin_disk(target, budget) : Store::begin(target);
        std::istringstream invalid("INSERT DATA { <urn:x> <urn:p> <urn:y> }; "
                                   "INSERT { ?s <urn:q> ?o } USING <urn:missing> WHERE { ?s <urn:p> ?o }");
        try {
            failed.apply_sparql(invalid, sources);
            throw std::runtime_error("unregistered source accepted");
        } catch (const std::invalid_argument&) {}
        require(!Store::open(target).ask(parse("ASK { <urn:x> <urn:p> <urn:y> }")),
                "unknown USING source rolls back earlier statements");
        try {
            failed.commit();
            throw std::runtime_error("failed update did not close the transaction");
        } catch (const std::logic_error&) {}
    }
}

void named_write_target() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto target = temp.path / "named.tb";
    build("<urn:a> <urn:p> <urn:b> .").save(target);
    Dataset sources(Store{});
    sources.add_graph("<urn:source>", build("<urn:a> <urn:external> <urn:c> ."));
    auto tx = Store::begin_disk(target, 1024 * 1024);
    std::istringstream update(
        "WITH <urn:target> DELETE { ?s <urn:p> ?o } INSERT { ?s <urn:q> ?o } WHERE { ?s <urn:p> ?o }; "
        "WITH <urn:target> INSERT { ?s <urn:next> ?o } WHERE { ?s <urn:q> ?o }; "
        "WITH <urn:target> INSERT { ?s <urn:copied> ?o } USING <urn:source> WHERE { ?s <urn:external> ?o }");
    const auto result = tx.apply_sparql_to_graph(update, "<urn:target>", sources);
    require(result.deleted == 1 && result.inserted == 3, "WITH writes to one target and USING overrides matching");
    require(!Store::open(target).ask(parse("ASK { <urn:a> <urn:q> <urn:b> }")), "WITH remains staged until commit");
    tx.commit();
    const auto saved = Store::open(target);
    require(saved.ask(parse("ASK { <urn:a> <urn:q> <urn:b> ; <urn:next> <urn:b> ; <urn:copied> <urn:c> }")) &&
            !saved.ask(parse("ASK { <urn:a> <urn:p> <urn:b> }")), "WITH commits all target operations atomically");

    for (const auto suffix : {
        "WITH <urn:other> INSERT { <urn:x> <urn:p> <urn:o> } WHERE {}",
        "INSERT DATA { <urn:x> <urn:p> <urn:o> }"}) {
        auto failed = Store::begin(target);
        std::istringstream bad(std::string("WITH <urn:target> INSERT { <urn:a> <urn:abort> <urn:b> } WHERE {}; ") + suffix);
        bool rejected = false;
        try { failed.apply_sparql_to_graph(bad, "<urn:target>", sources); }
        catch (const std::invalid_argument&) { rejected = true; }
        require(rejected && !Store::open(target).ask(parse("ASK { ?s <urn:abort> ?o }")),
                "mixed named or default targets fail before publishing");
    }
    auto implicit = Store::begin(target);
    std::istringstream with("WITH <urn:target> INSERT { <urn:a> <urn:abort> <urn:b> } WHERE {}");
    bool rejected = false;
    try { implicit.apply_sparql(with); }
    catch (const std::invalid_argument&) { rejected = true; }
    require(rejected, "WITH requires an explicit graph binding");

    for (const auto budget : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        auto explicit_tx = budget ? Store::begin_disk(target, budget) : Store::begin(target);
        std::istringstream request(
            "INSERT DATA { GRAPH <urn:target> { <urn:a> <urn:temp> <urn:b> } }; "
            "DELETE DATA { GRAPH <urn:target> { <urn:a> <urn:temp> <urn:b> } }; "
            "INSERT { GRAPH <urn:target> { <urn:a> <urn:temp> <urn:b> } } WHERE {}; "
            "DELETE WHERE { GRAPH <urn:target> { ?s <urn:temp> ?o } }; "
            "WITH <urn:source> INSERT { GRAPH <urn:target> { ?s <urn:override> ?o } } "
            "USING <urn:source> WHERE { ?s <urn:external> ?o }");
        const auto changed = explicit_tx.apply_sparql_to_graph(request, "<urn:target>", sources);
        require(changed.deleted == 2 && changed.inserted >= 2 &&
                !explicit_tx.view().ask(parse("ASK { ?s <urn:temp> ?o }")),
                "fixed GRAPH DATA and DELETE WHERE reuse the target transaction");
        explicit_tx.commit();
        require(Store::open(target).ask(parse("ASK { <urn:a> <urn:override> <urn:c> }")),
                "explicit GRAPH overrides WITH for writes while USING selects the read graph");
    }
    for (const auto* bad : {
        "INSERT DATA { GRAPH <urn:target> { <urn:a> <urn:p> <urn:b> } <urn:a> <urn:p> <urn:c> }",
        "INSERT { GRAPH ?g { ?s <urn:p> ?o } } WHERE {}",
        "INSERT { GRAPH <urn:target> { ?s <urn:p> ?o } } WHERE { ?s <urn:q> ?o }"}) {
        auto bad_tx = Store::begin(target);
        std::istringstream request(bad);
        require_error([&] { bad_tx.apply_sparql_to_graph(request, "<urn:target>", sources); },
                      "multi-target, variable-target and unbound read-graph requests are rejected");
    }
}

std::array<Rows, 3> dataset_contents(const triplebit::Dataset& dataset) {
    std::array<Rows, 3> result;
    const std::array queries{
        "SELECT ?s ?p ?o { ?s ?p ?o }",
        "SELECT ?g ?s ?p ?o { GRAPH ?g { ?s ?p ?o } }",
        "SELECT ?g { GRAPH ?g {} }"
    };
    for (std::size_t i = 0; i < queries.size(); ++i) {
        auto& rows = result[i];
        dataset.select(parse(queries[i]), [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
        std::sort(rows.begin(), rows.end());
    }
    return result;
}

void w3c_update(int argc, char** argv) {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    if (argc < 5 || (argc - 5) % 3 != 0) throw std::invalid_argument("invalid W3C update fixture arguments");
    const auto load = [](std::string_view file) {
        return file == "-" ? triplebit::Store{} : build(read(std::filesystem::path(file)));
    };
    Dataset initial(load(argv[3])), expected(load(argv[4]));
    for (int i = 5; i < argc; i += 3) {
        if (std::string_view(argv[i + 1]) != "-") initial.add_graph(argv[i], load(argv[i + 1]));
        if (std::string_view(argv[i + 2]) != "-") expected.add_graph(argv[i], load(argv[i + 2]));
    }
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    DatasetStore::create(path, initial);
    auto tx = DatasetStore::begin(path);
    std::istringstream request(read(argv[2]));
    tx.apply_sparql(request);
    tx.commit();
    if (dataset_contents(DatasetStore::open(path)) != dataset_contents(expected))
        throw std::runtime_error(std::string(argv[2]) + ": reopened dataset differs from W3C result");
}

void managed_dataset_load() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "load";
    DatasetStore::create(root, Dataset(build("<old> <p> <o> .")));
    const auto resolver = [](std::string_view iri) {
        if (iri == "<doc>") return build("_:one <p> <o> .\n_:one <q> <x> .");
        if (iri == "<empty>") return triplebit::Store{};
        throw std::runtime_error("document unavailable");
    };
    auto tx = DatasetStore::begin(root);
    std::istringstream request("LOAD <doc> INTO GRAPH <doc>; LOAD <doc> INTO GRAPH <doc>; LOAD <doc>; "
        "LOAD SILENT <missing> INTO GRAPH <missing>; LOAD <empty> INTO GRAPH <empty>; "
        "INSERT { <seen> <p> <ok> } WHERE { GRAPH <doc> { ?b <p> <o>; <q> <x> } }");
    require(tx.apply_sparql(request, resolver).inserted == 7 && tx.commit().inserted == 7,
            "LOAD merges source graphs and exposes staged rows to later operations");
    const auto reopened = DatasetStore::open(root);
    require(reopened.ask(parse("ASK { <seen> <p> <ok> . GRAPH <empty> {} GRAPH <doc> { "
        "?a <p> <o>; <q> <x>. ?b <p> <o>; <q> <x> FILTER(?a != ?b) } }")) &&
        !reopened.ask(parse("ASK { GRAPH <missing> {} }")), "LOAD creates empty graphs and fresh blanks per load");
    for (const auto malformed : {"CLEAR CREATE GRAPH <g>", "CLEAR LOAD <doc>"}) {
        auto invalid = DatasetStore::begin(root);
        std::istringstream request(malformed);
        require_error([&] { invalid.apply_sparql(request, resolver); }, "graph management verbs cannot be concatenated");
    }
    auto bad = DatasetStore::begin(root);
    std::istringstream fail("CLEAR ALL; LOAD <missing> INTO GRAPH <ghost>");
    require_error([&] { bad.apply_sparql(fail, resolver); }, "failed LOAD aborts request");
    require(DatasetStore::open(root).ask(parse("ASK { <old> <p> <o> }")), "failed LOAD rolls back staged clears");
}

void managed_parallel_graph_edits() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset initial(Store{});
    initial.add_graph("<urn:a>", Store{});
    initial.add_graph("<urn:b>", Store{});
    DatasetStore::create(path, initial);
    const auto insert = [](auto& tx, const char* graph, const char* triples) {
        std::istringstream input(triples);
        return tx.apply(graph, input, Store::Edit::Insert);
    };
    const auto attach_edits = [&](auto tx, const char* graph) {
        require(insert(tx, graph, "<urn:s> <urn:p> <urn:o> .") == 1, "prepare a graph edit");
        return tx;
    };
    const auto ack = parse("ASK { GRAPH <urn:a> { <urn:s> <urn:p> <urn:o> } "
                           "GRAPH <urn:b> { <urn:s> <urn:p> <urn:o> } }");
    const auto initial_head = read(path / "HEAD");
    crash_at(RecoveryStage::DatasetGraphEditsStaged, [&] {
        attach_edits(DatasetStore::begin_graph_edits(path, 1024 * 1024), "<urn:a>").commit();
    });
    require(read(path / "HEAD") == initial_head &&
            !DatasetStore::open(path).ask(parse("ASK { GRAPH <urn:a> { ?s ?p ?o } }")) &&
            DatasetStore::vacuum(path) == 1, "interrupted staging leaves one reclaimable WAL file");

    const auto pinned = DatasetStore::open(path);
    auto prep_a = std::async(std::launch::async, attach_edits, DatasetStore::begin_graph_edits(path), "<urn:a>");
    auto prep_b = std::async(std::launch::async, attach_edits, DatasetStore::begin_graph_edits(path, 1024 * 1024), "<urn:b>");
    auto a = prep_a.get(), b = prep_b.get();
    std::promise<void> staged, resume;
    auto staged_done = staged.get_future();
    auto resume_commit = resume.get_future();
    auto wa = std::async(std::launch::async, [&] {
        static thread_local std::function<void()> after_stage;
        after_stage = [&] {
            staged.set_value();
            resume_commit.wait();
        };
        triplebit::detail::recovery_test_hook = [](RecoveryStage stage) {
            if (stage == RecoveryStage::DatasetGraphEditsStaged) after_stage();
        };
        return a.commit().inserted;
    });
    const auto stage_status = staged_done.wait_for(std::chrono::seconds(10));
    auto wb = std::async(std::launch::async, [&] { return b.commit().inserted; });
    const auto second_status = wb.wait_for(std::chrono::seconds(10));
    resume.set_value();
    require(stage_status == std::future_status::ready && second_status == std::future_status::ready &&
            wa.get() == 1 && wb.get() == 1,
            "another graph commits while a fully synced WAL still awaits publication");
    require(!pinned.ask(ack) && DatasetStore::open(path).ask(ack) && DatasetStore::verify(path) == 3,
            "old reader unchanged; reopened catalog includes both acknowledged writes");

    auto conflicted = DatasetStore::begin_graph_edits(path, 1024 * 1024);
    require(insert(conflicted, "<urn:a>", "<urn:s> <urn:p> <urn:o> .") == 0,
            "an edit that observes an existing row still establishes a graph dependency");
    insert(conflicted, "<urn:b>", "<urn:lost> <urn:p> <urn:o> .");
    auto choice = DatasetStore::begin_graph_edits(path, 1024 * 1024);
    std::istringstream deletion("<urn:s> <urn:p> <urn:o> .");
    choice.apply("<urn:a>", deletion, Store::Edit::Delete);
    choice.commit();
    const auto head = read(path / "HEAD");
    require_error([&] { conflicted.commit(); }, "same-graph change aborts an entire multi-graph transaction");
    require(read(path / "HEAD") == head && DatasetStore::vacuum(path) == 0 &&
            !DatasetStore::open(path).ask(parse("ASK { GRAPH <urn:b> { <urn:lost> <urn:p> <urn:o> } }")),
            "the invalidated transaction publishes no unrelated graph writes");

    auto strict = DatasetStore::begin(path);
    require(!strict.view().ask(ack), "normal transactions may read across graphs");
    insert(strict, "<urn:a>", "<urn:strict> <urn:p> <urn:o> .");
    auto unrelated = DatasetStore::begin_graph_edits(path, 1024 * 1024);
    require_error<std::logic_error>([&] { unrelated.view(); }, "graph edit mode cannot expose a read view");
    insert(unrelated, "<urn:b>", "<urn:other> <urn:p> <urn:o> .");
    unrelated.commit();
    require_error([&] { strict.commit(); }, "normal transactions still require the complete catalog to match");

    auto bad = DatasetStore::begin_graph_edits(path, 1024 * 1024);
    std::istringstream forbidden("DELETE WHERE { ?s ?p ?o }");
    require_error<std::logic_error>([&] { bad.apply_sparql(forbidden); }, "graph edit mode cannot execute SPARQL");
    auto replaced = DatasetStore::begin_graph_edits(path, 1024 * 1024);
    insert(replaced, "<urn:a>", "<urn:stale> <urn:p> <urn:o> .");
    auto drop = DatasetStore::begin(path);
    std::istringstream replace("DROP GRAPH <urn:a>; CREATE GRAPH <urn:a>");
    drop.apply_sparql(replace);
    drop.commit();
    require_error([&] { replaced.commit(); }, "an identically named replacement is a different graph");

    // Install the crash hook only after the first writer has published.
    const auto publish_stale = [&](RecoveryStage stage) {
        crash_at(stage, [&] {
            auto hook = triplebit::detail::recovery_test_hook;
            triplebit::detail::recovery_test_hook = nullptr;
            auto stale = DatasetStore::begin_graph_edits(path, 1024 * 1024);
            insert(stale, "<urn:a>", "<urn:after> <urn:p> <urn:o> .");
            auto other = DatasetStore::begin_graph_edits(path, 1024 * 1024);
            insert(other, "<urn:b>", stage == RecoveryStage::DatasetBeforePublish ?
                "<urn:ack-before> <urn:p> <urn:o> ." : "<urn:ack-after> <urn:p> <urn:o> .");
            other.commit();
            triplebit::detail::recovery_test_hook = hook;
            stale.commit();
        });
    };
    const auto after = parse("ASK { GRAPH <urn:a> { <urn:after> <urn:p> <urn:o> } }");
    publish_stale(RecoveryStage::DatasetBeforePublish);
    require(!DatasetStore::open(path).ask(after) && DatasetStore::open(path).ask(parse(
        "ASK { GRAPH <urn:b> { <urn:ack-before> <urn:p> <urn:o> } }")), "interrupted rebase preserves earlier commit");
    publish_stale(RecoveryStage::DatasetPublished);
    require(DatasetStore::open(path).ask(after) && DatasetStore::open(path).ask(parse(
        "ASK { GRAPH <urn:b> { <urn:ack-before> <urn:p> <urn:o> . <urn:ack-after> <urn:p> <urn:o> } }")) &&
        DatasetStore::verify(path) == 3, "reopened catalog contains both acknowledged writes after interrupted publication");
}

void managed_version_guarded_graph_edits() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::StaleDatasetVersion;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset initial(Store{});
    initial.add_graph("<urn:target>", Store{});
    initial.add_graph("<urn:other>", Store{});
    DatasetStore::create(root, initial);
    const auto version = DatasetStore::committed_version(root);
    const auto insert = [](auto& tx, std::string_view graph, const char* triples) {
        std::istringstream input(triples);
        return tx.apply(graph, input, Store::Edit::Insert);
    };
    const auto entries = [&] {
        std::set<std::filesystem::path> names;
        for (const auto& item : std::filesystem::directory_iterator(root))
            names.insert(item.path().filename());
        return names;
    };

    auto strict = DatasetStore::begin_graph_edits_at(root, version, 1024 * 1024);
    require(insert(strict, "", "<urn:default> <urn:p> <urn:o> .") == 1 &&
            insert(strict, "<urn:target>", "<urn:named> <urn:p> <urn:o> .") == 1, "stage writes to two graphs");
    auto unrelated = DatasetStore::begin_graph_edits(root);
    insert(unrelated, "<urn:other>", "<urn:winner> <urn:p> <urn:o> .");
    require(unrelated.commit().inserted == 1, "a disjoint writer commits while the guarded batch is pinned");
    const auto head = read(root / "HEAD");
    const auto files = entries();
    require_error<StaleDatasetVersion>([&] { strict.commit(); }, "guard checks the whole catalog, not just touched graphs");
    require(read(root / "HEAD") == head && entries() == files && DatasetStore::verify(root) == 3,
            "stale guard leaves the catalog and directory unchanged, including staged WAL cleanup");
    {
        const auto result = DatasetStore::open(root);
        require(!result.ask(parse("ASK { <urn:default> <urn:p> <urn:o> }")) &&
                !result.ask(parse("ASK { GRAPH <urn:target> { <urn:named> <urn:p> <urn:o> } }")) &&
                result.ask(parse("ASK { GRAPH <urn:other> { <urn:winner> <urn:p> <urn:o> } }")),
                "no partial graph changes and the other write is durable");
    }
    require_error<StaleDatasetVersion>([&] { DatasetStore::begin_graph_edits_at(root, version); },
                                       "old guard also fails at begin");
    const auto before_checkpoint = DatasetStore::committed_version(root);
    auto noop = DatasetStore::begin_graph_edits_at(root, before_checkpoint);
    require(DatasetStore::checkpoint(root) > 0 && DatasetStore::committed_version(root) != before_checkpoint,
            "checkpoint moves the local catalog version without changing RDF");
    const auto checkpoint_head = read(root / "HEAD");
    require_error<StaleDatasetVersion>([&] { noop.commit(); }, "even an empty guarded batch checks under the lock");
    auto current_noop = DatasetStore::begin_graph_edits_at(root, DatasetStore::committed_version(root));
    const auto result = current_noop.commit();
    require(result.inserted == 0 && result.deleted == 0 && read(root / "HEAD") == checkpoint_head,
            "a matching no-op succeeds without publishing another version");
    std::cout << "Managed version guard rejects disjoint commits and checkpoint-stale no-ops\n";
}

void managed_version_guarded_sparql_update() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::StaleDatasetVersion;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset initial(build("<urn:input> <urn:p> <urn:old> ."));
    initial.add_graph("<urn:result>", Store{});
    DatasetStore::create(root, initial);
    const auto reviewed = DatasetStore::committed_version(root);
    auto guarded = DatasetStore::begin_at(root, reviewed);
    std::istringstream derive("INSERT { GRAPH <urn:result> { <urn:derived> <urn:p> ?o } } "
                             "WHERE { <urn:input> <urn:p> ?o }");
    require(guarded.apply_sparql(derive).inserted == 1, "staged normal update reads the reviewed input");
    auto noop = DatasetStore::begin_at(root, reviewed);
    auto concurrent = DatasetStore::begin(root);
    std::istringstream replace("DELETE DATA { <urn:input> <urn:p> <urn:old> }; "
                                "INSERT DATA { <urn:input> <urn:p> <urn:new> }");
    concurrent.apply_sparql(replace);
    require(concurrent.commit().inserted == 1, "competing input change commits");
    const auto head = read(root / "HEAD");
    require_error<StaleDatasetVersion>([&] { guarded.commit(); }, "staged derived result cannot publish on a later catalog");
    require_error<StaleDatasetVersion>([&] { noop.commit(); }, "guarded normal no-op rechecks at commit");
    require_error<StaleDatasetVersion>([&] { DatasetStore::begin_at(root, reviewed); }, "stale version rejected at begin");
    require(read(root / "HEAD") == head && DatasetStore::verify(root) == 2 &&
            !DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:result> { ?s ?p ?o } }")),
            "failed publishes leave the independent commit and empty result graph intact");
    auto current = DatasetStore::begin_at(root, DatasetStore::committed_version(root));
    std::istringstream retry("INSERT { GRAPH <urn:result> { <urn:derived> <urn:p> ?o } } "
                             "WHERE { <urn:input> <urn:p> ?o }");
    current.apply_sparql(retry);
    require(current.commit().inserted == 1 &&
            DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:result> { <urn:derived> <urn:p> <urn:new> } }")),
            "explicit retry against a reviewed current version derives the new value");
    std::cout << "Guarded managed SPARQL Update rejects a stale staged derived write and no-op\n";
}

void managed_graph_edit_commit_receipt() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::StaleDatasetVersion;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset initial(build("<urn:old> <urn:p> <urn:o> ."));
    initial.add_graph("<urn:target>", Store{});
    DatasetStore::create(root, initial);
    const auto first_version = DatasetStore::committed_version(root);
    auto first = DatasetStore::begin_graph_edits_at(root, first_version);
    std::istringstream removal("<urn:old> <urn:p> <urn:o> .");
    std::istringstream addition("<urn:new> <urn:p> <urn:o> .");
    require(first.apply("", removal, Store::Edit::Delete) == 1 &&
            first.apply("<urn:target>", addition, Store::Edit::Insert) == 1,
            "prepare cross-graph receipt fixture");
    auto stale = DatasetStore::begin_graph_edits_at(root, first_version);
    const auto first_receipt = first.commit_with_receipt();
    require(first_receipt.previous_version == first_version &&
            first_receipt.committed_version != first_version &&
            first_receipt.changes.inserted == 1 && first_receipt.changes.deleted == 1,
            "receipt matches the guarded transaction");
    require_error<StaleDatasetVersion>([&] { stale.commit_with_receipt(); },
                                       "a stale guarded commit cannot return a receipt");

    auto second = DatasetStore::begin_graph_edits_at(root, first_receipt.committed_version, 1024 * 1024);
    std::istringstream later("<urn:later> <urn:p> <urn:o> .");
    require(second.apply("", later, Store::Edit::Insert) == 1, "stage a later independent commit");
    const auto second_receipt = second.commit_with_receipt();
    require(second_receipt.previous_version == first_receipt.committed_version &&
            DatasetStore::committed_version(root) == second_receipt.committed_version &&
            first_receipt.committed_version != second_receipt.committed_version,
            "the first receipt identifies its own version, not the later HEAD");

    auto empty = DatasetStore::begin_graph_edits_at(root, second_receipt.committed_version);
    const auto empty_receipt = empty.commit_with_receipt();
    require(empty_receipt.previous_version == second_receipt.committed_version &&
            empty_receipt.previous_version == empty_receipt.committed_version &&
            empty_receipt.changes.inserted == 0 && empty_receipt.changes.deleted == 0 &&
            DatasetStore::committed_version(root) == empty_receipt.committed_version,
            "a matched no-op reports the same verified version");
    auto ordinary = DatasetStore::begin_graph_edits(root);
    require_error<std::logic_error>([&] { ordinary.commit_with_receipt(); }, "receipts require the explicit version guard");
    std::cout << "Guarded graph edit receipts keep each transaction's own committed catalog version\n";
}

void managed_durable_write_receipt() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    DatasetStore::create(root, Dataset(Store{}));
    const std::string id(32, 'a'), noop_id(32, 'b'), normal_id(32, 'c'), digest(64, 'd'), other(64, 'e');
    const auto initial = DatasetStore::committed_version(root);
    const auto initial_head = read(root / "HEAD");
    require(initial_head.starts_with("TBDSET03") && !DatasetStore::recorded_write(root, id),
            "unrecorded request preserves old catalog format");
    auto submit = [&](const std::string& request_id, const std::string& fingerprint = std::string(64, 'd')) {
        auto tx = DatasetStore::begin(root);
        std::istringstream request("INSERT DATA { _:b <urn:property> <urn:value> }");
        tx.apply_sparql(request);
        return tx.commit_recorded(request_id, fingerprint);
    };
    const auto data = parse("SELECT ?s WHERE { ?s <urn:property> <urn:value> }");
    const auto count_data = [&](const auto& path) {
        std::size_t rows = 0;
        DatasetStore::open(path).select(data, [&](const auto&) { ++rows; });
        return rows;
    };
    crash_at(RecoveryStage::DatasetBeforePublish, [&] { submit(id); });
    require(read(root / "HEAD") == initial_head && !DatasetStore::recorded_write(root, id) &&
            count_data(root) == 0, "no receipt or data before HEAD publish");
    crash_at(RecoveryStage::DatasetPublished, [&] { submit(id); });
    const auto stored = DatasetStore::recorded_write(root, id);
    require(stored && stored->digest == digest && stored->previous_version == initial &&
            stored->committed_version == DatasetStore::committed_version(root) && stored->changes.inserted == 1 &&
            count_data(root) == 1, "lost response is queryable after restart");
    const auto first_head = read(root / "HEAD");
    require(first_head.starts_with("TBDSET05"), "incompatible readers can reject the opt-in format");
    require(submit(id).committed_version == stored->committed_version && read(root / "HEAD") == first_head &&
            count_data(root) == 1, "same digest never replays a blank-node write");
    require_error<std::invalid_argument>([&] { submit(id, other); }, "changed digest rejects duplicate key");
    require(read(root / "HEAD") == first_head, "digest mismatch does not publish");
    auto noop = DatasetStore::begin(root);
    const auto noop_receipt = noop.commit_recorded(noop_id, digest);
    require(noop_receipt.changes.inserted == 0 && noop_receipt.changes.deleted == 0 &&
            noop_receipt.previous_version != noop_receipt.committed_version &&
            DatasetStore::recorded_write(root, noop_id).has_value(), "no-op success still publishes its receipt");
    auto stale = DatasetStore::begin(root);
    auto unrecorded = DatasetStore::begin(root);
    std::istringstream input("INSERT DATA { <urn:plain> <urn:tag> <urn:x> }");
    unrecorded.apply_sparql(input);
    unrecorded.commit();
    require_error([&] { stale.commit_recorded(normal_id, digest); }, "stale new ID cannot publish");
    require(!DatasetStore::recorded_write(root, normal_id), "stale write left no receipt");
    DatasetStore::checkpoint(root);
    DatasetStore::vacuum(root);
    const auto backup = temp.path / "backup", restored = temp.path / "restored";
    DatasetStore::backup(root, backup);
    DatasetStore::restore(backup, restored);
    for (const auto& path : {root, restored}) {
        const auto r = DatasetStore::recorded_write(path, id);
        require(r && r->committed_version == stored->committed_version && r->changes.inserted == 1 &&
                count_data(path) == 1 && DatasetStore::open(path).ask(
                    parse("ASK { <urn:plain> <urn:tag> <urn:x> }")), "maintenance and restore preserve receipts and RDF");
    }
    std::cout << "Managed durable write receipts co-publish with graph data and survive copy/reopen\n";
}

void managed_version_fenced_receipt_quota() {
    using namespace triplebit;
    const TempDirectory temp;
    const auto root = temp.path / "quota";
    DatasetStore::create(root, Dataset(Store{}));
    const auto policy = DatasetStore::enable_fenced_receipts(root, DatasetStore::committed_version(root));
    const auto expanded = DatasetStore::set_write_receipt_limit_at(root, 4096, policy.usage.version);
    require(expanded.limit == 4096 && expanded.used == 0 && expanded.version != policy.usage.version,
            "current fence publishes expanded quota");
    const std::string id1(32, 'a'), id2(32, 'b'), digest1(64, 'c'), digest2(64, 'd');
    const std::string body1 = "INSERT DATA { <urn:a> <urn:p> <urn:o> }";
    const std::string body2 = "INSERT DATA { <urn:b> <urn:p> <urn:o> }";
    const auto submit = [&](const std::filesystem::path& path, const std::string& body, const std::string& id,
                            const std::string& digest, const std::string& version) {
        std::istringstream request(body);
        return DatasetStore::update_recorded_at(path, request, id, digest, version);
    };
    const auto first = submit(root, body1, id1, digest1, expanded.version);
    const auto reviewed = DatasetStore::write_receipt_usage(root);
    require(reviewed.version == first.committed_version && reviewed.used == 1 && reviewed.limit == 4096,
            "operator reviews committed receipt quota");
    // A real second recorded write publishes a different HEAD, between
    // operator review and attempted quota change (no clock or race sleeps).
    const auto second = submit(root, body2, id2, digest2, reviewed.version);
    const auto current = DatasetStore::write_receipt_usage(root);
    require(current.version == second.committed_version && current.used == 2 && current.limit == 4096,
            "intervening commit advances the exact reviewed catalog");
    const auto files = [](const auto& directory) {
        std::map<std::string, std::string> result;
        for (const auto& file : std::filesystem::directory_iterator(directory))
            if (file.is_regular_file()) result.emplace(file.path().filename().string(), read(file.path()));
        return result;
    };
    const auto before = files(root);
    for (const auto limit : {std::size_t{1024}, std::size_t{4096}}) {
        require_error<StaleDatasetVersion>([&] {
            DatasetStore::set_write_receipt_limit_at(root, limit, reviewed.version);
        }, "stale quota changing and same-limit requests reject");
        require(files(root) == before, "stale quota cannot publish HEAD, pages, graph files or lock changes");
    }
    require_error<std::invalid_argument>([&] {
        DatasetStore::set_write_receipt_limit_at(root, 1024, "");
    }, "empty quota fence");
    require_error<std::invalid_argument>([&] {
        DatasetStore::set_write_receipt_limit_at(root, 2048, current.version);
    }, "invalid quota with valid fence");
    require(files(root) == before, "invalid quota commands leave all files unchanged");
    const auto matching_noop = DatasetStore::set_write_receipt_limit_at(root, 4096, current.version);
    require(matching_noop.version == current.version && matching_noop.used == 2 && matching_noop.limit == 4096 &&
            files(root) == before, "current no-op retains exact catalog and files");
    const auto reduced = DatasetStore::set_write_receipt_limit_at(root, 1024, current.version);
    require(reduced.version != current.version && reduced.limit == 1024 && reduced.used == 2,
            "current fenced downgrade retains receipts");
    auto after = files(root), immutable = before;
    require(after.at("HEAD") != immutable.at("HEAD"), "quota change publishes a new catalog");
    after.erase("HEAD"); immutable.erase("HEAD");
    require(after == immutable, "fenced quota changes only HEAD, not graph/receipt components");
    const auto after_head = files(root);
    const auto repeat = DatasetStore::set_write_receipt_limit_at(root, 1024, reduced.version);
    require(repeat.version == reduced.version && repeat.limit == 1024 && repeat.used == 2 && files(root) == after_head,
            "reduced quota exact no-op");
    require_error<StaleDatasetVersion>([&] {
        DatasetStore::set_write_receipt_limit_at(root, 1024, current.version);
    }, "same-limit stale after successful downgrade refuses");
    const auto replay_first = submit(root, body1, id1, digest1, expanded.version);
    const auto replay_second = submit(root, body2, id2, digest2, reviewed.version);
    const auto exact = [](const DatasetStore::RecordedWrite& a, const DatasetStore::RecordedWrite& b) {
        return a.digest == b.digest && a.previous_version == b.previous_version &&
               a.committed_version == b.committed_version && a.changes.inserted == b.changes.inserted &&
               a.changes.deleted == b.changes.deleted;
    };
    require(exact(first, replay_first) && exact(second, replay_second) && files(root) == after_head,
            "old original requests retain their respective recorded receipts without further publication");
    const auto legacy = DatasetStore::set_write_receipt_limit(root, 4096);
    require(legacy.version != reduced.version && legacy.limit == 4096 && legacy.used == 2,
            "legacy unversioned quota still works");
    require(DatasetStore::set_write_receipt_limit(root, 4096).version == legacy.version,
            "legacy same-limit behavior unchanged");
    const auto backup = temp.path / "backup", restored = temp.path / "restored";
    DatasetStore::backup(root, backup);
    DatasetStore::restore(backup, restored);
    const auto restored_usage = DatasetStore::write_receipt_usage(restored);
    require(restored_usage.limit == 1024 && restored_usage.used == 2 &&
            restored_usage.version != legacy.version, "restore keeps receipts and defaults admission quota");
    for (const auto& path : {root, restored}) {
        const auto r1 = DatasetStore::recorded_write(path, id1), r2 = DatasetStore::recorded_write(path, id2);
        require(r1 && r2 && exact(first, *r1) && exact(second, *r2), "reopened and restored receipt identities");
        require(DatasetStore::open(path).ask(parse("ASK { <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> }")),
                "exact committed RDF survives quota change and restore");
        std::size_t rows = 0;
        DatasetStore::open(path).select(parse("SELECT ?s ?p ?o { ?s ?p ?o }"), [&](const auto&) { ++rows; });
        require(rows == 2, "no extra triples after quota change and restore");
        require(DatasetStore::verify(path) == 1, "full structural verification after quota changes");
    }
    std::cout << "Fenced receipt quota rejects stale changes/no-ops and preserves exact receipts, model and restore policy\n";
}

void eager_managed_wal_folds_canonical_batches() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "eager-folded-wal";
    constexpr std::size_t workspace = 16 * 1024 * 1024;
    DatasetStore::create(root, Dataset(build("<urn:base> <urn:p> <urn:o> .\n"
        "<urn:untouched> <urn:q> \"ok\" .\n<urn:alias> <urn:p> \"hello\"@en .")));
    const auto apply = [&](const std::string& deleted, const std::string& inserted) {
        auto tx = DatasetStore::begin_graph_edits(root, workspace);
        if (!deleted.empty()) {
            std::istringstream input(deleted);
            tx.apply("", input, Store::Edit::Delete);
        }
        if (!inserted.empty()) {
            std::istringstream input(inserted);
            tx.apply("", input, Store::Edit::Insert);
        }
        tx.commit();
    };
    apply("<urn:base> <urn:p> <urn:o> .", "<urn:cancel> <urn:p> <urn:o> .");
    apply("<urn:cancel> <urn:p> <urn:o> .", "<urn:base> <urn:p> <urn:o> .");
    apply("<urn:alias> <urn:p> \"hello\"@EN .", "<urn:alias> <urn:p> \"hello\"@en .");
    std::ostringstream expected;
    expected << "<urn:base> <urn:p> <urn:o> .\n<urn:untouched> <urn:q> \"ok\" .\n"
                "<urn:alias> <urn:p> \"hello\"@en .\n";
    // More than the bounded pending tag count in small batches.
    for (unsigned group = 0; group < 18; ++group) {
        std::ostringstream batch;
        for (unsigned i = 0; i < 1000; ++i) {
            batch << "<urn:row:" << group << ":" << i << "> <urn:p> <urn:o> .\n";
        }
        apply("", batch.str());
        expected << batch.str();
    }
    // Large batch drains pending tags before the original eager path.
    std::ostringstream large;
    for (unsigned i = 0; i < 2600; ++i)
        large << "<urn:long-row:" << i << "> <urn:p> <urn:large-object> .\n";
    require(large.str().size() > 64 * 1024, "large fallback fixture exceeds fold limit");
    apply("", large.str());
    expected << large.str();
    apply("", "<urn:tail> <urn:p> <urn:o> .");
    expected << "<urn:tail> <urn:p> <urn:o> .\n";
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto expected_rows = run(build(expected.str()), all);
    const auto eager = DatasetStore::open_graph(root, "");
    require(run(eager, all) == expected_rows &&
            run(DatasetStore::open_graph(root, "", workspace), all) == expected_rows &&
            eager.size() == 20604 && DatasetStore::verify(root) == 1,
            "bounded eager canonical fold agrees with disk replay and exact final RDF across flushes");
    std::cout << "Eager WAL folds canonical small batches, preserving cancels, aliases and large fallback\n";
}

void managed_recorded_small_and_spilled_payloads() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "recorded-payload";
    DatasetStore::create(root, Dataset(build("<urn:old> <urn:p> <urn:o> .")));
    constexpr std::size_t budget = 1024 * 1024;
    auto submit = [&](const std::string& update, char key) {
        std::istringstream body(update);
        return DatasetStore::update_recorded(root, body, std::string(32, key),
            std::string(64, key), std::chrono::milliseconds(5000), budget);
    };
    const std::string small = "DELETE DATA { <urn:old> <urn:p> <urn:o> }; "
                              "INSERT DATA { <urn:small> <urn:p> <urn:o> }";
    auto first = submit(small, 'a');
    require(first.changes.deleted == 1 && first.changes.inserted == 1 &&
            submit(small, 'a').committed_version == first.committed_version,
            "inline multi-batch WAL records exact changes and idempotent receipt");
    const auto pinned = DatasetStore::open_graph(root, "", budget);
    std::ostringstream larger, expected;
    larger << "DELETE DATA { <urn:small> <urn:p> <urn:o> }; INSERT DATA { ";
    for (unsigned i = 0; i < 128; ++i) {
        larger << "<urn:large:" << i << "> <urn:p> <urn:value> . ";
        if (i != 7) expected << "<urn:large:" << i << "> <urn:p> <urn:value> .\n";
    }
    larger << "}; DELETE DATA { <urn:large:7> <urn:p> <urn:value> }; "
              "INSERT DATA { <urn:final> <urn:p> <urn:value> }";
    expected << "<urn:final> <urn:p> <urn:value> .";
    auto second = submit(larger.str(), 'b');
    const auto query = parse("SELECT * { ?s ?p ?o }");
    require(second.changes.deleted == 2 && second.changes.inserted == 129 &&
            run(DatasetStore::open_graph(root, "", budget), query) == run(build(expected.str()), query) &&
            pinned.size() == 1 && pinned.ask(parse("ASK { <urn:small> <urn:p> <urn:o> }")),
            "spilling preserves earlier and later batch offsets and pinned read view");
    auto saved = DatasetStore::recorded_write(root, std::string(32, 'b'));
    require(saved && saved->committed_version == second.committed_version &&
            saved->changes.inserted == 129 && saved->changes.deleted == 2 &&
            submit(larger.str(), 'b').committed_version == second.committed_version,
            "spilled recorded receipt survives reopen and retry");
    const auto head = read(root / "HEAD");
    require_error([&] { submit(larger.str() + "; INSERT DATA { <urn:unfinished>", 'c'); },
                  "malformed transaction cannot publish spilled payload");
    require(read(root / "HEAD") == head && !DatasetStore::recorded_write(root, std::string(32, 'c')) &&
            run(DatasetStore::open_graph(root, "", budget), query) == run(build(expected.str()), query) &&
            DatasetStore::verify(root) == 1,
            "failed payload did not advance HEAD or change durable RDF");
    std::cout << "Managed recorded payloads preserve multi-batch offsets across inline spill and retries\n";
}

void bounded_recorded_wal_staging() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "recorded-stage";
    DatasetStore::create(root, Dataset(build("<urn:s> <urn:p> <urn:old> .\n")));
    const std::string request_id(32, 'a'), digest(64, 'b');
    const auto before = read(root / "HEAD");
    const auto submit = [&] {
        std::istringstream update("DELETE DATA { <urn:s> <urn:p> <urn:old> }; "
                                  "INSERT DATA { <urn:s> <urn:p> <urn:new> }");
        return DatasetStore::update_recorded(root, update, request_id, digest,
                                             std::chrono::milliseconds(5000), 1024 * 1024);
    };
    crash_at(RecoveryStage::DatasetGraphEditsStaged, [&] { submit(); });
    require(read(root / "HEAD") == before && !DatasetStore::recorded_write(root, request_id) &&
            DatasetStore::open(root).ask(parse("ASK { <urn:s> <urn:p> <urn:old> }")) &&
            !DatasetStore::open(root).ask(parse("ASK { <urn:s> <urn:p> <urn:new> }")) &&
            DatasetStore::vacuum(root) == 1,
            "pre-staged recorded WAL crash leaves no receipt or visible data and one reclaimable file");

    std::promise<void> staged, resume;
    auto stage = staged.get_future();
    auto release = resume.get_future();
    auto worker = std::async(std::launch::async, [&] {
        static thread_local std::function<void()> after_stage;
        after_stage = [&] { staged.set_value(); release.wait(); };
        triplebit::detail::recovery_test_hook = [](RecoveryStage point) {
            if (point == RecoveryStage::DatasetGraphEditsStaged) after_stage();
        };
        return submit();
    });
    const auto ready = stage.wait_for(std::chrono::seconds(10));
    auto reader = std::async(std::launch::async, [&] {
        return !DatasetStore::recorded_write(root, request_id) &&
            DatasetStore::open_disk(root, 1024 * 1024).ask(parse("ASK { <urn:s> <urn:p> <urn:old> }"));
    });
    const auto read_ready = reader.wait_for(std::chrono::seconds(10));
    resume.set_value();
    require(ready == std::future_status::ready && read_ready == std::future_status::ready && reader.get(),
            "recorded WAL is synced without excluding old-catalog receipt or graph readers");
    const auto committed = worker.get();
    const auto stored = DatasetStore::recorded_write(root, request_id);
    require(stored && stored->committed_version == committed.committed_version &&
            committed.changes.inserted == 1 && committed.changes.deleted == 1 &&
            DatasetStore::open_disk(root, 1024 * 1024).ask(parse("ASK { <urn:s> <urn:p> <urn:new> }")) &&
            !DatasetStore::open(root).ask(parse("ASK { <urn:s> <urn:p> <urn:old> }")),
            "bounded recorded WAL and receipt publish together exactly once");
    require(submit().committed_version == committed.committed_version && DatasetStore::verify(root) == 1,
            "same request ID replays the committed receipt without a second write");
    // The second receipt uses a paged catalog. A crash after syncing the
    // replacement page but before publication cannot expose the new receipt.
    const std::string next_id(32, 'd');
    const auto before_page = read(root / "HEAD");
    const auto next_submit = [&] {
        std::istringstream update("INSERT DATA { <urn:next> <urn:p> <urn:value> }");
        return DatasetStore::update_recorded(root, update, next_id, digest,
                                             std::chrono::milliseconds(5000), 1024 * 1024);
    };
    crash_at(RecoveryStage::DatasetRecordedReceiptStaged, [&] { next_submit(); });
    require(read(root / "HEAD") == before_page && !DatasetStore::recorded_write(root, next_id) &&
            DatasetStore::recorded_write(root, request_id)->committed_version == committed.committed_version &&
            !DatasetStore::open(root).ask(parse("ASK { <urn:next> <urn:p> <urn:value> }")) &&
            DatasetStore::vacuum(root) == 2,
            "pre-staged receipt crash leaves original page and data intact; reclaims WAL and new page");
    crash_at(RecoveryStage::DatasetRecordedHeadStaged, [&] { next_submit(); });
    require(read(root / "HEAD") == before_page && !DatasetStore::recorded_write(root, next_id) &&
            DatasetStore::recorded_write(root, request_id)->committed_version == committed.committed_version &&
            !DatasetStore::open(root).ask(parse("ASK { <urn:next> <urn:p> <urn:value> }")) &&
            DatasetStore::vacuum(root) == 3,
            "pre-staged HEAD crash leaves original catalog and reclaims WAL, receipt page and HEAD temp");

    std::promise<void> page_stage, page_release;
    auto page_ready = page_stage.get_future(), page_resume = page_release.get_future();
    auto page_worker = std::async(std::launch::async, [&] {
        static thread_local std::function<void()> after_stage;
        static thread_local std::size_t lookups = 0;
        after_stage = [&] { page_stage.set_value(); page_resume.wait(); };
        triplebit::detail::recovery_test_hook = [](RecoveryStage point) {
            if (point == RecoveryStage::DatasetRecordedHeadStaged) after_stage();
            if (point == RecoveryStage::DatasetReceiptLookup) ++lookups;
        };
        auto result = next_submit();
        require(lookups == 3, "fresh bounded write uses preflight, pinned and locked lookups only");
        return result;
    });
    const auto page_status = page_ready.wait_for(std::chrono::seconds(10));
    auto page_reader = std::async(std::launch::async, [&] {
        const auto previous = DatasetStore::recorded_write(root, request_id);
        return previous && previous->committed_version == committed.committed_version &&
            !DatasetStore::recorded_write(root, next_id) &&
            !DatasetStore::open_disk(root, 1024 * 1024).ask(parse("ASK { <urn:next> <urn:p> <urn:value> }"));
    });
    const auto page_read_status = page_reader.wait_for(std::chrono::seconds(10));
    page_release.set_value();
    require(page_status == std::future_status::ready && page_read_status == std::future_status::ready &&
            page_reader.get(), "HEAD sync does not exclude old-catalog graph or receipt readers");
    const auto page_committed = page_worker.get();
    require(page_committed.changes.inserted == 1 &&
            next_submit().committed_version == page_committed.committed_version &&
            DatasetStore::recorded_write(root, next_id)->committed_version == page_committed.committed_version &&
            DatasetStore::open(root).ask(parse("ASK { <urn:next> <urn:p> <urn:value> }")),
            "prepared HEAD publishes receipt and data atomically and replays exactly");

    // An uncoordinated writer can advance the catalog during staging. A
    // recorded request validated against the old catalog must not adopt
    // its staged WAL or publish a receipt.
    const std::string stale_id(32, 'c');
    std::promise<void> stale_stage, stale_release;
    auto stale_ready = stale_stage.get_future(), stale_resume = stale_release.get_future();
    auto stale_worker = std::async(std::launch::async, [&] {
        static thread_local std::function<void()> after_stage;
        after_stage = [&] { stale_stage.set_value(); stale_resume.wait(); };
        triplebit::detail::recovery_test_hook = [](RecoveryStage point) {
            if (point == RecoveryStage::DatasetRecordedHeadStaged) after_stage();
        };
        std::istringstream update("INSERT DATA { <urn:stale> <urn:p> <urn:value> }");
        try {
            DatasetStore::update_recorded(root, update, stale_id, digest,
                                          std::chrono::milliseconds(5000), 1024 * 1024);
        } catch (const std::runtime_error& error) {
            return std::string_view(error.what()).starts_with("dataset transaction conflict");
        }
        return false;
    });
    const auto stale_status = stale_ready.wait_for(std::chrono::seconds(10));
    auto advance = std::async(std::launch::async, [&] {
        auto tx = DatasetStore::begin(root);
        std::istringstream update("INSERT DATA { <urn:other> <urn:p> <urn:value> }");
        tx.apply_sparql(update);
        return tx.commit().inserted;
    });
    const auto advance_status = advance.wait_for(std::chrono::seconds(10));
    stale_release.set_value();
    require(stale_status == std::future_status::ready && advance_status == std::future_status::ready &&
            advance.get() == 1 && stale_worker.get() &&
            !DatasetStore::recorded_write(root, stale_id) &&
            !DatasetStore::open(root).ask(parse("ASK { <urn:stale> <urn:p> <urn:value> }")),
            "advancing the catalog rejects a pre-staged stale HEAD, receipt and WAL");
    // A concurrent uncoordinated transaction may publish the same request.
    // The early absence proof must never replace the final locked lookup.
    const std::string race_id(32, 'e');
    std::promise<void> race_stage, race_release;
    auto race_ready = race_stage.get_future(), race_resume = race_release.get_future();
    auto race_worker = std::async(std::launch::async, [&] {
        static thread_local std::function<void()> after_stage;
        after_stage = [&] { race_stage.set_value(); race_resume.wait(); };
        triplebit::detail::recovery_test_hook = [](RecoveryStage point) {
            if (point == RecoveryStage::DatasetRecordedHeadStaged) after_stage();
        };
        std::istringstream update("INSERT DATA { <urn:race> <urn:p> <urn:value> }");
        return DatasetStore::update_recorded(root, update, race_id, digest,
                                             std::chrono::milliseconds(5000), 1024 * 1024);
    });
    const auto race_status = race_ready.wait_for(std::chrono::seconds(10));
    auto race_writer = std::async(std::launch::async, [&] {
        auto tx = DatasetStore::begin(root);
        std::istringstream update("INSERT DATA { <urn:race> <urn:p> <urn:value> }");
        tx.apply_sparql(update);
        return tx.commit_recorded(race_id, digest);
    });
    const auto race_write_status = race_writer.wait_for(std::chrono::seconds(10));
    race_release.set_value();
    require(race_status == std::future_status::ready && race_write_status == std::future_status::ready,
            "uncoordinated same-ID writer can publish while HEAD is staged");
    const auto winner = race_writer.get(), replay = race_worker.get();
    const auto saved_race = DatasetStore::recorded_write(root, race_id);
    require(saved_race && winner.committed_version == replay.committed_version &&
            saved_race->committed_version == winner.committed_version && winner.changes.inserted == 1 &&
            DatasetStore::verify(root) == 1,
            "final locked lookup returns concurrently published receipt without duplicate mutation");
    std::cout << "Bounded recorded WAL, receipt and HEAD pre-staging preserve crash, reader and duplicate semantics\n";
}

void managed_paged_receipt_roundtrip() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "dataset", backup = temp.path / "archive", restored = temp.path / "restored";
    DatasetStore::create(root, Dataset(Store{}));
    const std::string digest(64, 'd');
    const auto key = [](unsigned value) {
        constexpr std::string_view hex = "0123456789abcdef";
        auto id = std::string(32, '0');
        id[30] = hex[(value >> 4) & 15];
        id[31] = hex[value & 15];
        return id;
    };
    const auto submit_noop = [&](const auto& directory, unsigned n) {
        auto tx = DatasetStore::begin(directory);
        return tx.commit_recorded(key(n), digest);
    };
    const auto pages = [](const auto& directory) {
        std::set<std::filesystem::path> result;
        for (const auto& entry : std::filesystem::directory_iterator(directory))
            if (entry.path().extension() == ".tbp") result.insert(entry.path());
        return result;
    };
    std::map<unsigned, std::string> versions;
    // Fill one page using disjoint, out-of-order IDs, then grow each side.
    for (unsigned i = 1; i <= 32; ++i) {
        const auto n = 2 * ((11 * i) % 32) + 2;
        versions.emplace(n, submit_noop(root, n).committed_version);
    }
    DatasetStore::vacuum(root);
    require(pages(root).size() == 1, "vacuum removes obsolete single-page versions");
    versions.emplace(33, submit_noop(root, 33).committed_version);
    require(pages(root).size() == 3, "a full page splits into two new immutable pages");
    DatasetStore::vacuum(root);
    const auto split = pages(root);
    require(split.size() == 2, "vacuum preserves only the two referenced pages");
    versions.emplace(1, submit_noop(root, 1).committed_version);
    DatasetStore::vacuum_with_policy(root, DatasetStore::VacuumPolicy::VerifyBeforeExclusiveLocks);
    const auto grown = pages(root);
    std::vector<std::filesystem::path> shared;
    std::set_intersection(split.begin(), split.end(), grown.begin(), grown.end(), std::back_inserter(shared));
    require(grown.size() == 2 && shared.size() == 1, "growth rewrites only the selected page");
    require(DatasetStore::write_receipt_usage(root).used == versions.size(), "paged catalog reports receipt total");
    for (const auto& [n, version] : versions) {
        const auto receipt = DatasetStore::recorded_write(root, key(n));
        require(receipt && receipt->committed_version == version, "all committed IDs survive partitioning");
    }
    require(!DatasetStore::recorded_write(root, key(3)), "gap within a valid page is an ordinary miss");
    DatasetStore::backup(root, backup);
    require(read(backup / "BACKUP").starts_with("TBDBAK03") && pages(backup).empty(),
            "paged data exports to compatible self-contained archive format");
    DatasetStore::restore(backup, restored);
    require(read(restored / "HEAD").starts_with("TBDSET04"), "restore still emits compatible inline receipts");
    const auto migrated = submit_noop(restored, 66);
    require(read(restored / "HEAD").starts_with("TBDSET05"), "next recorded write migrates inline receipts");
    require(DatasetStore::recorded_write(restored, key(33))->committed_version == versions.at(33) &&
            migrated.previous_version != migrated.committed_version &&
            DatasetStore::write_receipt_usage(restored).used == versions.size() + 1,
            "restore and migration preserve prior IDs and append exactly once");

    std::filesystem::remove(shared.front());  // right page (33 lives here)
    require_error([&] { (void)DatasetStore::recorded_write(root, key(33)); },
                  "missing referenced receipt page is not a receipt miss");
    require_error([&] { (void)DatasetStore::verify(root); }, "verify detects lost receipt page");
    require_error([&] { (void)DatasetStore::vacuum(root); }, "vacuum fails closed on lost receipt page");
    const auto broken_backup = temp.path / "broken";
    require_error([&] { (void)DatasetStore::backup(root, broken_backup); }, "backup rejects incomplete receipt catalog");
    require(!std::filesystem::exists(broken_backup), "incomplete archive not exposed");
    // The boundary append path must preserve a complete old page without
    // rewriting it. Interior insert/split and its corruption checks above
    // remain exercised independently.
    const auto append_root = temp.path / "append";
    DatasetStore::create(append_root, Dataset(Store{}));
    std::map<unsigned, DatasetStore::RecordedWrite> appended;
    for (unsigned i = 1; i <= 32; ++i) appended.emplace(i, submit_noop(append_root, i));
    DatasetStore::vacuum(append_root);
    const auto first_page = pages(append_root);
    require(first_page.size() == 1, "append fixture full page");
    appended.emplace(33, submit_noop(append_root, 33));
    const auto two = pages(append_root);
    require(two.size() == 2 && two.contains(*first_page.begin()), "greatest ID preserves full immutable tail");
    for (unsigned i = 34; i <= 64; ++i) appended.emplace(i, submit_noop(append_root, i));
    DatasetStore::vacuum(append_root);
    const auto full = pages(append_root);
    require(full.size() == 2 && full.contains(*first_page.begin()), "two packed trailing pages");
    std::filesystem::path tail;
    for (const auto& path : full) if (!first_page.contains(path)) tail = path;
    const auto saved_head = read(append_root / "HEAD");
    const auto tail_bytes = read(tail);
    std::filesystem::remove(tail);
    require_error([&] { (void)submit_noop(append_root, 65); }, "missing full tail refuses boundary append");
    require(read(append_root / "HEAD") == saved_head && !DatasetStore::recorded_write(append_root, key(65)),
            "failed boundary append does not change catalog or observe ID");
    { std::ofstream out(tail, std::ios::binary); out.write(tail_bytes.data(), tail_bytes.size()); }
    const auto tail_submit = [&] {
        std::istringstream update("INSERT DATA { <urn:tail> <urn:p> <urn:published> }");
        return DatasetStore::update_recorded(append_root, update, key(65), digest,
                                             std::chrono::milliseconds(5000), 1024 * 1024);
    };
    using triplebit::detail::RecoveryStage;
    crash_at(RecoveryStage::DatasetRecordedHeadStaged, [&] { tail_submit(); });
    require(read(append_root / "HEAD") == saved_head &&
            !DatasetStore::recorded_write(append_root, key(65)) &&
            !DatasetStore::open(append_root).ask(parse("ASK { <urn:tail> <urn:p> <urn:published> }")),
            "crash before full-tail append publication leaves no receipt or RDF");
    require(DatasetStore::vacuum(append_root) == 3 && pages(append_root) == full,
            "vacuum reclaims only unpublished tail page, WAL and HEAD temp");
    crash_at(RecoveryStage::DatasetPublished, [&] { tail_submit(); });
    const auto observed = DatasetStore::recorded_write(append_root, key(65));
    require(observed && observed->changes.inserted == 1 &&
        DatasetStore::open(append_root).ask(parse("ASK { <urn:tail> <urn:p> <urn:published> }")),
        "full-tail append graph and receipt survive publication crash");
    const auto replayed = tail_submit();
    require(replayed.committed_version == observed->committed_version &&
        replayed.changes.inserted == 1, "full-tail append recovery replays original receipt");
    appended.emplace(65, replayed);
    require(pages(append_root).size() == 3, "boundary append resumes after tail repair");
    for (const auto& [n, expected] : appended) {
        const auto found = DatasetStore::recorded_write(append_root, key(n));
        require(found && found->digest == expected.digest && found->previous_version == expected.previous_version &&
            found->committed_version == expected.committed_version && found->changes.inserted == expected.changes.inserted &&
            found->changes.deleted == expected.changes.deleted, "packed append preserves all exact receipts");
    }
    require(DatasetStore::write_receipt_usage(append_root).used == 65, "packed append exact count");
    std::cout << "Managed receipt pages split, share untouched pages, append full tails, and survive backup/migration; missing pages fail closed\n";
}

void managed_dataset_transactions() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset initial(build("<urn:old> <urn:p> <urn:o> ."));
    initial.add_graph("<urn:a>", build("<urn:old> <urn:p> <urn:o> ."));
    initial.add_graph("<urn:b>", Store{});
    DatasetStore::create(root, initial);
    require_error([&] { DatasetStore::create(root, initial); }, "create cannot replace an existing dataset");
    const auto old = parse("ASK { <urn:old> <urn:p> <urn:o> . GRAPH <urn:a> { <urn:old> <urn:p> <urn:o> } }");
    const auto multi = parse("ASK { <urn:new> <urn:p> <urn:o> . "
                             "GRAPH <urn:a> { <urn:new> <urn:p> <urn:o> } "
                             "GRAPH <urn:b> { <urn:new> <urn:p> <urn:o> } }");
    const auto original_head = read(root / "HEAD");
    const auto edit = [](auto& tx) {
        std::istringstream deletion("<urn:old> <urn:p> <urn:o> .");
        tx.apply("<urn:a>", deletion, Store::Edit::Delete);
        for (const auto* name : {"", "<urn:a>", "<urn:b>"}) {
            std::istringstream insertion("<urn:new> <urn:p> <urn:o> .");
            tx.apply(name, insertion, Store::Edit::Insert);
        }
    };
    auto stale = DatasetStore::begin(root);
    const auto pinned = DatasetStore::open(root);
    auto rolled_back = DatasetStore::begin(root);
    edit(rolled_back);
    require(rolled_back.view().ask(multi) && pinned.ask(old) && !DatasetStore::open(root).ask(multi),
            "dataset transaction has a private read-your-writes view");
    rolled_back.rollback();
    require(read(root / "HEAD") == original_head, "dataset rollback leaves the head unchanged");

    auto invalid = DatasetStore::begin(root);
    edit(invalid);
    std::istringstream bad("<urn:s> <urn:p> .");
    require_error([&] { invalid.apply("<urn:b>", bad, Store::Edit::Insert); },
                  "a malformed edit aborts the entire dataset transaction");
    bool closed = false;
    try { invalid.commit(); }
    catch (const std::logic_error&) { closed = true; }
    require(closed && read(root / "HEAD") == original_head, "invalid edits leave all graphs unchanged");

    const auto publish = [&] {
        auto tx = DatasetStore::begin(root);
        edit(tx);
        tx.commit();
    };
    crash_at(RecoveryStage::DatasetBeforePublish, publish);
    require(read(root / "HEAD") == original_head && DatasetStore::open(root).ask(old) &&
            !DatasetStore::open(root).ask(multi), "crash before head publication hides all staged deltas");
    crash_at(RecoveryStage::DatasetPublished, publish);
    const auto committed = DatasetStore::open(root);
    require(committed.ask(multi) && !committed.ask(old) && pinned.ask(old) && stale.view().ask(old),
            "crash after head publication recovers every graph and preserves old views");
    auto head = read(root / "HEAD");
    edit(stale);
    require_error([&] { stale.commit(); }, "stale dataset transaction conflicts");
    require(read(root / "HEAD") == head, "stale writer cannot publish deltas");

    auto no_change = DatasetStore::begin(root);
    std::istringstream duplicate("<urn:new> <urn:p> <urn:o> .");
    require(no_change.apply("<urn:b>", duplicate, Store::Edit::Insert) == 0 &&
            no_change.commit().inserted == 0 && read(root / "HEAD") == head,
            "no-op dataset commit leaves the head unchanged");

    std::map<std::filesystem::path, std::string> bases;
    for (const auto& file : std::filesystem::directory_iterator(root)) {
        if (file.path().extension() == ".tb") bases.emplace(file.path(), read(file.path()));
    }
    auto next = DatasetStore::begin(root);
    std::istringstream later("<urn:later> <urn:p> <urn:o> .");
    require(next.apply("<urn:b>", later, Store::Edit::Insert) == 1 && next.commit().inserted == 1,
            "successive commits extend the graph delta chain");
    require(DatasetStore::open(root).ask(multi) &&
            DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:b> { <urn:later> <urn:p> <urn:o> } }")),
            "recovery replays successive deltas in order");
    require(bases.size() == 3, "dataset creates one base file per graph");
    for (const auto& [base, bytes] : bases) {
        require(read(base) == bytes, "dataset commits keep the immutable base bytes");
    }
    head = read(root / "HEAD");
    bool removed = false;
    for (const auto& file : std::filesystem::directory_iterator(root)) {
        if (file.path().extension() == ".txn" && head.find(file.path().filename().string()) != std::string::npos) {
            removed = std::filesystem::remove(file.path());
            break;
        }
    }
    require(removed, "test removes a referenced dataset delta");
    require_error([&] { DatasetStore::open(root); }, "missing committed dataset delta is rejected");
    write(root / "HEAD", head.substr(0, head.size() - 1));
    require_error([&] { DatasetStore::open(root); }, "truncated dataset head is rejected");
}

bool vacuum_busy(const std::filesystem::path& root) {
    try {
        triplebit::DatasetStore::vacuum(root);
    } catch (const std::system_error& error) {
        return error.code() == std::error_code(EWOULDBLOCK, std::generic_category());
    }
    return false;
}

void managed_named_graph_store_status() {
    using triplebit::DatasetStore;
    using Mode = DatasetStore::Transaction::NamedGraphMutation;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    DatasetStore::create(root, triplebit::Dataset(triplebit::Store{}));
    auto a = DatasetStore::begin(root), b = DatasetStore::begin(root);
    std::istringstream first("CREATE SILENT GRAPH <urn:g>; INSERT DATA { GRAPH <urn:g> { <urn:a> <urn:p> <urn:o> } }");
    std::istringstream second("CREATE SILENT GRAPH <urn:g>; INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }");
    require(!a.apply_named_graph_store("<urn:g>", Mode::Append, first) &&
            !b.apply_named_graph_store("<urn:g>", Mode::Append, second),
            "both initial transactions capture missing graph metadata");
    a.commit();
    const auto head = read(root / "HEAD");
    require_error([&] { b.commit(); }, "competing named graph creation must conflict before publication");
    require(read(root / "HEAD") == head &&
            DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:g> { <urn:a> <urn:p> <urn:o> } }")) &&
            !DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }")),
            "losing Graph Store transaction cannot publish content");
    auto invalid = DatasetStore::begin(root);
    std::istringstream wrong("CREATE SILENT GRAPH <urn:g>; INSERT DATA { GRAPH <urn:wrong> { <urn:b> <urn:p> <urn:o> } }");
    require_error<std::invalid_argument>([&] { invalid.apply_named_graph_store("<urn:g>", Mode::Append, wrong); },
                  "mismatched target rejected before changes");
    require(read(root / "HEAD") == head, "invalid frame leaves catalog unchanged");
    auto missing = DatasetStore::begin(root);
    std::istringstream drop_missing("DROP GRAPH <urn:missing>");
    require(!missing.apply_named_graph_store("<urn:missing>", Mode::Delete, drop_missing),
            "missing DELETE is a metadata-only absence observation");
    missing.commit();
    require(read(root / "HEAD") == head, "missing DELETE does not publish");
    auto drop = DatasetStore::begin(root);
    std::istringstream drop_present("DROP GRAPH <urn:g>");
    require(drop.apply_named_graph_store("<urn:g>", Mode::Delete, drop_present), "existing DELETE captures presence");
    auto append = DatasetStore::begin(root);
    std::istringstream append_data("CREATE SILENT GRAPH <urn:g>; INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }");
    require(append.apply_named_graph_store("<urn:g>", Mode::Append, append_data), "existing POST captures presence");
    append.commit();
    const auto appended = read(root / "HEAD");
    require_error([&] { drop.commit(); }, "stale DELETE cannot remove the newer graph contents");
    require(read(root / "HEAD") == appended &&
            DatasetStore::open(root).ask(parse("ASK { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }")),
            "stale DELETE leaves committed append intact");
    std::cout << "Named Graph Store status is transaction-local and conflicts never publish\n";
}

void managed_dataset_sparql_updates() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset initial(build("<urn:s> <urn:p> <urn:old> ."));
    initial.add_graph("<urn:g>", build("_:b <urn:label> \"one\" ."));
    DatasetStore::create(root, initial);
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream noop("PREFIX unused: <urn:> # no operations\n");
        require(tx.apply_sparql(noop).inserted == 0 && tx.commit().deleted == 0, "prologue-only request is a no-op");
        auto bad = DatasetStore::begin(root);
        std::istringstream duplicate("INSERT DATA { _:b <p> <one> }; INSERT DATA { _:b <p> <two> }");
        require_error([&] { bad.apply_sparql(duplicate); }, "a blank label cannot be reused across INSERT DATA blocks");
        require(!DatasetStore::open(root).ask(parse("ASK { ?node <p> <one> }")), "invalid second block publishes no data");
    }
    const auto old_head = read(root / "HEAD");
    const auto old = DatasetStore::open(root);
    const std::string edits =
        "PREFIX : <urn:> CLEAR SILENT GRAPH :absent; "
        "INSERT DATA { GRAPH :g { :s :p :new } }; "
        "WITH :g DELETE { ?s :p :new } INSERT { ?s :seen :new } WHERE { ?s :p :new }; "
        "WITH :g DELETE { ?b :label ?v } INSERT { ?b :renamed ?v } WHERE { ?b :label ?v }; "
        "DELETE WHERE { ?s :p ?o }; INSERT DATA { :s :ready :yes }";
    const auto visible = parse("PREFIX : <urn:> ASK { :s :ready :yes . GRAPH :g { :s :seen :new . ?b :renamed \"one\" } }");
    const auto publish = [&] {
        auto tx = DatasetStore::begin(root);
        std::istringstream request(edits);
        const auto changes = tx.apply_sparql(request);
        require(changes.deleted == 3 && changes.inserted == 4 && tx.view().ask(visible),
                "managed WHERE sees earlier operations and preserves local blank bindings");
        const auto committed = tx.commit();
        require(committed.deleted == 3 && committed.inserted == 4, "managed counters are published once");
    };
    for (const auto* bad : {"INSERT DATA { <x> <p> <o> }; CLEAR GRAPH <absent>",
                            "INSERT DATA { <x> <p> <o> }; BAD"}) {
        auto tx = DatasetStore::begin(root);
        std::istringstream prior("<urn:x> <urn:p> <urn:o> ."), request(bad);
        tx.apply("", prior, Store::Edit::Insert);
        require_error<std::exception>([&] { tx.apply_sparql(request); }, "invalid managed SPARQL request aborts");
        require_error<std::logic_error>([&] { tx.commit(); }, "invalid managed request rolls back earlier N-Triples edits");
        require(read(root / "HEAD") == old_head, "failed managed update preserves the commit head");
    }
    crash_at(RecoveryStage::DatasetBeforePublish, publish);
    require(read(root / "HEAD") == old_head && !DatasetStore::open(root).ask(visible), "crash leaves prior dataset");
    auto stale = DatasetStore::begin(root);
    std::istringstream stale_edit("INSERT DATA { <x> <p> <o> }");
    stale.apply_sparql(stale_edit);
    crash_at(RecoveryStage::DatasetPublished, publish);
    require_error([&] { stale.commit(); }, "stale managed SPARQL writer conflicts");
    const auto current = DatasetStore::open(root);
    require(current.ask(visible) && !old.ask(visible) &&
            !current.ask(parse("ASK { ?s <urn:p> ?o }")) &&
            !current.ask(parse("ASK { GRAPH <urn:g> { ?b <urn:label> ?v } }")),
            "one dataset head publishes all graph changes while old readers stay isolated");
    auto multi = DatasetStore::begin(root);
    std::istringstream data(
        "PREFIX : <urn:> INSERT DATA { :s :p :default . GRAPH :g { _:b :q :x } "
        "GRAPH :g { _:b :r :y } :s :p :default . GRAPH :g { :s :p :named } }; "
        "DELETE DATA { GRAPH :g { :s :p :named } :s :ready :yes }");
    const auto counts = multi.apply_sparql(data);
    require(counts.inserted == 4 && counts.deleted == 2, "multi-target DATA deduplicates within each graph");
    multi.commit();
    const auto after = DatasetStore::open(root);
    require(after.ask(parse("PREFIX : <urn:> ASK { :s :p :default . GRAPH :g { ?b :q :x . ?b :r :y } }")) &&
            !after.ask(parse("PREFIX : <urn:> ASK { GRAPH :g { :s :p :named } }")) &&
            !after.ask(parse("PREFIX : <urn:> ASK { :s :ready :yes }")),
            "multi-target DATA preserves graph membership and local blank identity across GRAPH blocks");
    const auto captured = read(root / "HEAD");
    for (const auto* request : {"INSERT DATA { <s> <p> <o> . GRAPH <absent> { <s> <p> <o> } }; CLEAR GRAPH <missing>",
                                "INSERT DATA { _:b <p> <o> . GRAPH <urn:g> { _:b <q> <v> } }; CLEAR GRAPH <missing>"}) {
        auto invalid = DatasetStore::begin(root);
        std::istringstream input(request);
        require_error<std::exception>([&] { invalid.apply_sparql(input); }, "unrepresentable DATA request fails");
        require_error<std::logic_error>([&] { invalid.commit(); }, "failed multi-target DATA transaction is closed");
        require(read(root / "HEAD") == captured, "failed multi-target DATA leaves all graphs untouched");
    }
    auto clear = DatasetStore::begin(root);
    std::istringstream clear_request(
        "PREFIX : <urn:> CLEAR SILENT NAMED; INSERT DATA { GRAPH :g { :s :p :temp } }; "
        "CLEAR ALL; INSERT DATA { GRAPH :g { :s :p :final } }");
    const auto previous = dataset_contents(DatasetStore::open(root));
    const auto cleared = clear.apply_sparql(clear_request);
    require(cleared.deleted == previous[0].size() + previous[1].size() + 1 && cleared.inserted == 2,
            "aggregate CLEAR includes edits earlier in the same request");
    clear.commit();
    const auto emptied = dataset_contents(DatasetStore::open(root));
    require(emptied[0].empty() && emptied[1] == Rows{{"<urn:g>", "<urn:s>", "<urn:p>", "<urn:final>"}} &&
            emptied[2] == previous[2], "CLEAR keeps named graphs writable and preserves their names");
    auto noop = DatasetStore::begin(root);
    std::istringstream silent("CLEAR SILENT GRAPH <absent>");
    const auto head = read(root / "HEAD");
    noop.apply_sparql(silent);
    require(noop.commit().deleted == 0 && read(root / "HEAD") == head, "silent clear of absent graph is a no-op");
}

void managed_graph_transfers() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    Dataset d(build("<s> <p> <d> ."));
    d.add_graph("<src>", build("_:same <p> <s> . _:same <edge> _:same ."));
    d.add_graph("<dst>", build("_:same <p> <old> ."));
    DatasetStore::create(root, d);
    auto tx = DatasetStore::begin(root);
    std::istringstream edits("ADD SILENT GRAPH <missing> TO GRAPH <never>; ADD GRAPH <src> TO GRAPH <dst>; "
                             "COPY <dst> TO GRAPH <fresh>; MOVE <fresh> TO DEFAULT; MOVE DEFAULT TO DEFAULT");
    tx.apply_sparql(edits);
    tx.commit();
    const auto actual = DatasetStore::open(root);
    const auto contents = dataset_contents(actual);
    require(contents[0].size() == 3 && contents[1].size() == 5 && contents[2] == Rows{{"<dst>"}, {"<src>"}},
            "MOVE transfers the graph and removes its named slot; SILENT does not create a destination");
    require(actual.ask(parse("ASK { ?x <p> <s> . ?x <edge> ?x . ?y <p> <old> . FILTER(!sameTerm(?x, ?y)) "
                             "GRAPH <dst> { ?a <p> <s> . ?a <edge> ?a . ?b <p> <old> . FILTER(!sameTerm(?a, ?b)) } }")),
            "graph transfers keep blank-node structure without aliasing preexisting destination labels");
    auto failed = DatasetStore::begin(root);
    std::istringstream bad("CLEAR ALL; MOVE GRAPH <missing> TO <dst>");
    require_error<std::invalid_argument>([&] { failed.apply_sparql(bad); }, "failed transfer aborts earlier operations");
    require(dataset_contents(DatasetStore::open(root)) == contents, "failed transfer retains committed graph membership");
}

void managed_shared_blanks() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "db";
    Dataset initial(build("_:x <original> <default> ."));
    initial.add_graph("<a>", build("_:x <original> <a> ."));
    initial.add_graph("<b>", build("_:x <original> <b> ."));
    DatasetStore::create(root, initial);
    const auto update = [&](std::string request) {
        auto tx = DatasetStore::begin(root);
        std::istringstream input(std::move(request));
        tx.apply_sparql(input);
        return tx.commit();
    };
    const auto connected = parse("ASK { ?d <original> <default> . GRAPH <a> { ?a <original> <a> } "
                                 "GRAPH <b> { ?a <original> <a> . ?b <original> <b> } "
                                 "FILTER(!sameTerm(?d, ?a) && !sameTerm(?a, ?b) && !sameTerm(?b, ?d)) }");
    auto pinned = DatasetStore::begin(root);
    require(update("ADD <a> TO <b>").inserted == 1 && update("ADD <a> TO <b>").inserted == 0,
            "repeated ADD across separate commits is idempotent for blank subjects");
    require(!pinned.view().ask(connected) && DatasetStore::open(root).ask(connected),
            "cross-graph blank joins respect graph membership at the pinned generation");
    pinned.rollback();
    require(DatasetStore::checkpoint(root) == 1, "checkpoint imported blank subject");
    DatasetStore::vacuum(root);
    std::string physical;
    for (const auto& file : std::filesystem::directory_iterator(root)) {
        if (file.path().extension() != ".tb") continue;
        const auto store = Store::open(file.path());
        if (store.ask(parse("ASK { ?s <original> <b> }"))) {
            const auto rows = run(store, parse("SELECT ?s { ?s <original> <a> }"));
            require(rows.size() == 1, "destination snapshot contains the imported subject");
            physical = rows[0][0];
        }
    }
    require(physical.starts_with("_:"), "imported subject is stored as a blank node");
    auto raw = DatasetStore::begin_graph_edits(root, 1024 * 1024);
    std::istringstream collision(physical + " <original> <a> .");
    require(raw.apply("<b>", collision, Store::Edit::Insert) == 1 && raw.commit().inserted == 1,
            "a local raw label can spell the storage encoding of a different node");
    const auto captured = dataset_contents(DatasetStore::open(root));
    require_error([&] { DatasetStore::open_disk(root, 64 * 1024); },
                  "an undersized disk read fails instead of falling back to the eager reader");
    const auto disk_view = DatasetStore::open_disk(root, 1024 * 1024);
    require(dataset_contents(disk_view) == captured && disk_view.ask(connected),
            "disk-indexed views preserve shared and separately scoped blank identities");
    const auto archive = temp.path / "archive", restored = temp.path / "restored", copy = temp.path / "copy";
    DatasetStore::backup(root, archive);
    DatasetStore::restore(archive, restored);
    DatasetStore::create(copy, DatasetStore::open(root));
    for (const auto& path : {restored, copy}) {
        require(dataset_contents(DatasetStore::open(path)) == captured && DatasetStore::open(path).ask(connected),
                "backup and managed dataset copies preserve cross-graph blank identities");
    }
    require(update("DELETE { GRAPH <b> { ?s <original> <a> } } WHERE { GRAPH <a> { ?s <original> <a> } }").deleted == 1,
            "a blank bound by a different graph can delete exactly its own target triple");
    require(!DatasetStore::open(root).ask(connected), "the similarly spelled local node does not satisfy the join");
    auto local = DatasetStore::begin_graph_edits(root, 1024 * 1024);
    std::istringstream remove_collision(physical + " <original> <a> .");
    require(local.apply("<b>", remove_collision, Store::Edit::Delete) == 1 && local.commit().deleted == 1,
            "raw deletion resolves the escaped local label after reopening");
    update("ADD <a> TO <b>; DROP GRAPH <a>; CREATE GRAPH <a>");
    auto recreated = DatasetStore::begin(root);
    std::istringstream native("_:x <original> <a> .");
    recreated.apply("<a>", native, Store::Edit::Insert);
    recreated.commit();
    require(!DatasetStore::open(root).ask(connected), "a recreated graph has a fresh namespace for raw labels");
    DatasetStore::checkpoint(root);
    require(DatasetStore::vacuum(root) != 0, "vacuum can unlink superseded indexed files");
    const auto current = DatasetStore::open_disk(root, 1024 * 1024);
    require(dataset_contents(current) == dataset_contents(DatasetStore::open(root)) && !current.ask(connected),
            "fresh disk views see the current graph catalog after checkpoint and vacuum");
    require(dataset_contents(disk_view) == captured && disk_view.ask(connected),
            "pinned indexed view keeps old graph data and WAL state after checkpoint and vacuum");
}

void managed_implicit_graphs() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "ds";
    DatasetStore::create(root, Dataset(build("<s> <p> <dynamic> .")));
    auto tx = DatasetStore::begin(root);
    std::istringstream request(
        "DELETE DATA { GRAPH <absent> { <x> <p> <o> } }; DELETE WHERE { GRAPH <absent> { ?s ?p ?o } }; "
        "INSERT { GRAPH <no-match> { ?s <p> ?o } } WHERE { ?s <absent> ?o }; "
        "INSERT { GRAPH <unbound> { ?bad <p> ?x } } WHERE {}; "
        "DELETE { GRAPH <missing> { ?s <p> ?g } } INSERT { GRAPH ?g { ?s <seed> ?g } } WHERE { ?s <p> ?g }; "
        "INSERT { GRAPH <fixed> { ?s <copy> ?o } } WHERE { GRAPH <dynamic> { ?s <seed> ?o } }");
    const auto changes = tx.apply_sparql(request);
    require(changes.deleted == 0 && changes.inserted == 2, "only instantiated insert quads create named graphs");
    tx.commit();
    const auto after = dataset_contents(DatasetStore::open(root));
    require(after[2] == Rows{{"<dynamic>"}, {"<fixed>"}} &&
            after[1] == Rows{{"<dynamic>", "<s>", "<seed>", "<dynamic>"}, {"<fixed>", "<s>", "<copy>", "<dynamic>"}},
            "reopened dataset contains exactly the populated graph targets");
}

void managed_drop_graph() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "ds";
    Dataset initial(build("<s> <p> <default> ."));
    initial.add_graph("<a>", build("<s> <p> <old> ."));
    initial.add_graph("<empty>", triplebit::Store{});
    DatasetStore::create(root, initial);
    const auto before = dataset_contents(DatasetStore::open(root));
    auto pinned = DatasetStore::begin(root);
    const auto replace = [&] {
        auto tx = DatasetStore::begin(root);
        std::istringstream changes("DROP NAMED; CREATE GRAPH <a>; INSERT DATA { GRAPH <a> { <s> <p> <new> } }; DROP SILENT GRAPH <missing>");
        const auto count = tx.apply_sparql(changes);
        require(count.deleted == 1 && count.inserted == 1, "DROP counts removed data and recreates an independent graph");
        tx.commit();
    };
    crash_at(RecoveryStage::DatasetBeforePublish, replace);
    require(dataset_contents(DatasetStore::open(root)) == before, "prepublication DROP cannot hide either graph");
    crash_at(RecoveryStage::DatasetPublished, replace);
    const auto now = dataset_contents(DatasetStore::open(root));
    require(now[0] == before[0] && now[2] == Rows{{"<a>"}} && now[1] == Rows{{"<a>", "<s>", "<p>", "<new>"}},
            "DROP and recreation publish a single catalog");
    require(vacuum_busy(root) && dataset_contents(pinned.view()) == before, "pinned reader retains retired bases");
    pinned.rollback();
    require(DatasetStore::vacuum(root) >= 3 && DatasetStore::vacuum(root) == 0, "drop vacuum reclaims old and aborted graph bases");
    const auto archive = temp.path / "archive", restored = temp.path / "restored";
    DatasetStore::backup(root, archive);
    DatasetStore::restore(archive, restored);
    require(dataset_contents(DatasetStore::open(restored)) == now, "backup captures graph removals and replacement identities");
    auto unknown = DatasetStore::begin(root);
    std::istringstream bad("DROP ALL; DROP GRAPH <missing>");
    require_error<std::invalid_argument>([&] { unknown.apply_sparql(bad); }, "unknown unsilenced DROP aborts");
    require(dataset_contents(DatasetStore::open(root)) == now, "failed DROP rolls back removed graph membership");
}

void managed_create_graph() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    DatasetStore::create(path, Dataset(triplebit::Store{}));
    const auto before = read(path / "HEAD");
    const auto create = [&] {
        auto tx = DatasetStore::begin(path);
        std::istringstream request("CREATE GRAPH <new>; CREATE GRAPH <empty>; "
                                   "INSERT DATA { GRAPH <new> { <s> <p> <o> } }; CREATE SILENT GRAPH <new>");
        tx.apply_sparql(request);
        require(dataset_contents(tx.view())[2] == Rows{{"<empty>"}, {"<new>"}}, "new graph names are transaction-local");
        tx.commit();
    };
    crash_at(RecoveryStage::DatasetBeforePublish, create);
    require(read(path / "HEAD") == before && dataset_contents(DatasetStore::open(path))[2].empty(),
            "crash before CREATE publication leaves no new graph");
    require(DatasetStore::vacuum(path) >= 2 && DatasetStore::vacuum(path) == 0,
            "vacuum recognizes unpublished graph bases after a killed creator");
    auto old = DatasetStore::begin(path);
    crash_at(RecoveryStage::DatasetPublished, create);
    require(dataset_contents(old.view())[2].empty(), "old catalog excludes both new graphs");
    const auto after = dataset_contents(DatasetStore::open(path));
    require(after[2] == Rows{{"<empty>"}, {"<new>"}} && after[1] == Rows{{"<new>", "<s>", "<p>", "<o>"}},
            "reopened catalog contains the empty graph and new graph data");
    old.rollback();
    auto duplicate = DatasetStore::begin(path);
    std::istringstream fail("CREATE GRAPH <never>; CREATE GRAPH <new>");
    require_error<std::invalid_argument>([&] { duplicate.apply_sparql(fail); }, "duplicate CREATE aborts prior staged creation");
    require(dataset_contents(DatasetStore::open(path)) == after, "rejected CREATE leaves catalog unchanged");
    auto empty_only = DatasetStore::begin(path);
    std::istringstream empty("CREATE GRAPH <alone>");
    empty_only.apply_sparql(empty);
    require(empty_only.commit().inserted == 0 && dataset_contents(DatasetStore::open(path))[2].size() == 3,
            "CREATE with zero triple edits still commits its catalog");
    const auto head = read(path / "HEAD");
    auto silent = DatasetStore::begin(path);
    std::istringstream noop("CREATE SILENT GRAPH <alone>");
    silent.apply_sparql(noop);
    silent.commit();
    require(read(path / "HEAD") == head, "silent duplicate preserves generation");
    const auto ledger = read(path / "GRAPH-OWNERS");
    auto broken = ledger;
    broken.back() ^= 1;
    write(path / "GRAPH-OWNERS", broken);
    require_error([&] { DatasetStore::vacuum(path); }, "damaged graph ownership file blocks vacuum");
    write(path / "GRAPH-OWNERS", ledger);
    require(DatasetStore::vacuum(path) == 0 && !std::filesystem::exists(path / "GRAPH-OWNERS"),
            "vacuum retires ownership metadata after syncing cleanup");
}

void managed_named_where() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset d(build("<s> <enabled> <yes> . <t> <enabled> <yes> . _:b <default> <yes> ."));
    d.add_graph("<a>", build("<s> <p> <v> . <t> <p> <w> . _:b <tag> <a> ."));
    d.add_graph("<b>", build("<s> <q> <v> . _:b <tag> <b> ."));
    DatasetStore::create(path, d);
    auto tx = DatasetStore::begin(path);
    std::istringstream request(
        "DELETE WHERE { ?s <enabled> <yes> . GRAPH <a> { ?s <p> ?v } GRAPH <b> { ?s <q> ?v } }; "
        "DELETE { ?d <default> <yes> . GRAPH <a> { ?x <tag> <a> } GRAPH <b> { ?y <tag> <b> } } "
        "INSERT { ?d <kept> <d> . GRAPH <a> { ?x <kept> <a> } GRAPH <b> { ?y <kept> <b> } } "
        "WHERE { ?d <default> <yes> . GRAPH <a> { ?x <tag> <a> } GRAPH <b> { ?y <tag> <b> } "
        "FILTER(!sameTerm(?d, ?x) && !sameTerm(?x, ?y)) }; "
        "WITH <a> INSERT { GRAPH <b> { ?s <gate> ?o } } WHERE { ?s <p> ?o FILTER NOT EXISTS { GRAPH <b> { ?s <q> ?o } } }");
    const auto result = tx.apply_sparql(request);
    require(result.deleted == 6 && result.inserted == 4, "joined graph patterns select the exact quads to delete");
    tx.commit();
    const auto graphs = DatasetStore::open(path);
    const auto rows = dataset_contents(graphs);
    require(rows[0].size() == 2 && rows[1].size() == 4 && graphs.ask(parse(
        "ASK { <t> <enabled> <yes> . ?d <kept> <d> . GRAPH <a> { <t> <p> <w> . ?x <kept> <a> } "
        "GRAPH <b> { <t> <gate> <w> . ?y <kept> <b> } }")), "reopened graph bindings and blank scopes survive updates");
}

void managed_variable_write_graphs() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset initial(build("<a> <target> <yes> . <b> <target> <yes> ."));
    initial.add_graph("<a>", build("_:x <p> <a> ."));
    initial.add_graph("<b>", build("_:x <p> <b> ."));
    DatasetStore::create(path, initial);
    auto tx = DatasetStore::begin(path);
    std::istringstream update(
        "DELETE { GRAPH ?g { ?s <p> ?g } } INSERT { GRAPH ?g { ?s <changed> ?g } } "
        "WHERE { ?g <target> <yes> . GRAPH ?g { ?s <p> ?g } }; "
        "INSERT { GRAPH ?g { _:n <one> ?v } GRAPH <a> { _:n <two> ?v } GRAPH ?missing { ?v <bad> <x> } } "
        "WHERE { VALUES (?g ?v) { (<a> <v1>) (<a> <v2>) } }; "
        "INSERT { GRAPH ?g { <ok> <p> ?v } } WHERE { VALUES (?g ?v) { (<b> <good>) (UNDEF <bad>) (\"bad\" <bad>) } }");
    const auto result = tx.apply_sparql(update);
    require(result.deleted == 2 && result.inserted == 7, "variable write targets route only bound graph IRIs");
    tx.commit();
    auto persisted = DatasetStore::open(path);
    require(dataset_contents(persisted)[1].size() == 7 && persisted.ask(parse(
        "ASK { GRAPH <a> { ?s <changed> <a> . ?n <one> <v1> . ?n <two> <v1> . ?m <one> <v2> . ?m <two> <v2> . "
        "FILTER(!sameTerm(?n, ?m)) } GRAPH <b> { ?x <changed> <b> . <ok> <p> <good> } }")),
        "variable and fixed aliases share template blanks in the same destination");
    auto staged = DatasetStore::begin(path);
    std::istringstream cross("CLEAR DEFAULT; INSERT { GRAPH ?g { _:n <p> <o> } GRAPH <a> { _:n <q> <o> } } "
                             "WHERE { VALUES ?g { <a> <b> } }");
    staged.apply_sparql(cross);
    require(staged.view().ask(parse("ASK { GRAPH <a> { ?b <q> <o> } GRAPH <b> { ?b <p> <o> } }")),
            "one template blank is shared across variable and fixed graph writes in the same solution");
    staged.rollback();
    require(dataset_contents(DatasetStore::open(path)) == dataset_contents(persisted), "rollback retains the previous graph identities");
    auto erase = DatasetStore::begin(path);
    std::istringstream short_form("DELETE WHERE { GRAPH ?g { ?s <changed> ?g } }");
    erase.apply_sparql(short_form);
    require(erase.commit().deleted == 2 && dataset_contents(DatasetStore::open(path))[1].size() == 5,
            "DELETE WHERE routes local blank bindings back to their source graphs");
}

void managed_multi_target_templates() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset initial(build("<s> <p> <x> . <t> <p> <y> ."));
    initial.add_graph("<g>", build("<s> <p> <x> ."));
    initial.add_graph("<h>", triplebit::Store{});
    DatasetStore::create(path, initial);
    const auto old = DatasetStore::open(path);
    std::istringstream request(
        "DELETE { ?s <p> ?v . GRAPH <g> { ?s <p> ?v } } "
        "INSERT { ?s <done> ?v . GRAPH <h> { ?s <copy> ?v } "
        "GRAPH <g> { ?s <p> ?v . _:b <owner> ?s } GRAPH <g> { _:b <value> ?v } } "
        "WHERE { ?s <p> ?v }; "
        "WITH <g> INSERT { GRAPH <h> { ?s <after> ?v } ?s <seen> ?v } WHERE { ?s <p> ?v }");
    auto tx = DatasetStore::begin(path);
    const auto counts = tx.apply_sparql(request);
    require(counts.deleted == 3 && counts.inserted == 14, "one solution set drives every delete and insert target");
    const auto pending = dataset_contents(tx.view());
    require(pending[0].size() == 2 && pending[1].size() == 12, "read own staged multi-target results");
    require(dataset_contents(old) == dataset_contents(DatasetStore::open(path)), "pending graph updates are private");
    tx.commit();
    const auto reopened = DatasetStore::open(path);
    require(dataset_contents(reopened) == pending && reopened.ask(parse(
        "ASK { <s> <done> <x> . <t> <done> <y> . GRAPH <g> { <s> <p> <x> . <t> <seen> <y> . "
        "?b <owner> <s> . ?b <value> <x> . ?c <owner> <t> . ?c <value> <y> . FILTER(!sameTerm(?b, ?c)) } "
        "GRAPH <h> { <s> <copy> <x> . <s> <after> <x> . <t> <copy> <y> . <t> <after> <y> } }")),
        "reopen preserves each graph and creates a fresh template blank per solution");
    const auto head = read(path / "HEAD");
    auto invalid = DatasetStore::begin(path);
    std::istringstream bad("CLEAR ALL; INSERT { GRAPH <g> { ?s <p> ?v } GRAPH <unknown> { ?s <p> ?v } } WHERE { ?s <p> ?v }; CLEAR GRAPH <missing>");
    require_error<std::invalid_argument>([&] { invalid.apply_sparql(bad); }, "unknown CLEAR target aborts the request");
    require_error<std::logic_error>([&] { invalid.commit(); }, "multi-target failure closes transaction");
    require(head == read(path / "HEAD") && dataset_contents(DatasetStore::open(path)) == pending,
            "failed request cannot publish any prior operation");
}

void managed_update_sources() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset d(build("<urn:default> <urn:tag> <urn:original> ."));
    d.add_graph("<urn:dest>", build("_:g1_local <urn:tag> <urn:local> . _:g1_local <urn:value> <urn:old> . "
                                    "_:g1_local <urn:protected> <urn:yes> ."));
    d.add_graph("<urn:src>", build("_:g1_local <urn:tag> <urn:foreign> ."));
    DatasetStore::create(path, d);
    auto tx = DatasetStore::begin(path);
    std::istringstream update(
        "PREFIX : <urn:> INSERT DATA { GRAPH :src { :s :added :inRequest } }; "
        "WITH :dest DELETE { ?b :protected :yes } USING NAMED :src WHERE { GRAPH :src { ?b :tag :foreign } }; "
        "WITH :dest DELETE { ?b :value :old } INSERT { ?b :merged :yes } "
        "USING :src USING :dest USING NAMED :src WHERE { ?b :tag :local }; "
        "WITH :dest INSERT { ?b :named :yes } USING :src USING NAMED :src USING NAMED :dest "
        "WHERE { GRAPH :dest { ?b :merged :yes } }; "
        "WITH :dest INSERT { ?b :direct :yes } USING :dest WHERE { ?b :named :yes }; "
        "WITH :dest INSERT { ?b :copy :foreign . ?b :also :foreign } USING NAMED :src "
        "WHERE { GRAPH :src { ?b :tag :foreign } }; "
        "INSERT { ?s :seen ?o } USING :src WHERE { ?s :added ?o }");
    const auto result = tx.apply_sparql(update);
    require(result.deleted == 1 && result.inserted == 7, "managed USING reads staged default and named sources");
    tx.commit();
    const auto actual = DatasetStore::open(path);
    require(actual.ask(parse("PREFIX : <urn:> ASK { :s :seen :inRequest . GRAPH :dest { "
                             "?b :tag :local . ?b :protected :yes . ?b :merged :yes . ?b :named :yes . ?b :direct :yes . "
                             "?c :copy :foreign . ?c :also :foreign . FILTER(!sameTerm(?b, ?c)) } }")),
            "local blank identity survives direct, merged and named views; imported blank stays distinct");
    require(!actual.ask(parse("PREFIX : <urn:> ASK { GRAPH :dest { ?b :value :old } }")),
            "a target-local blank binding can delete the original triple");
    auto cross = DatasetStore::begin(path);
    std::istringstream request(
        "PREFIX : <urn:> INSERT { GRAPH :dest { ?s :snapshot ?o } } WHERE { ?s :tag ?o }; "
        "WITH :src INSERT { GRAPH :dest { ?b :fromSource :yes } } WHERE { ?b :tag :foreign }; "
        "WITH :src DELETE { GRAPH :dest { ?b :protected :yes } } WHERE { ?b :tag :foreign }; "
        "WITH :dest INSERT { GRAPH :src { ?s :fromDest ?o } } WHERE { ?s :snapshot ?o }");
    const auto cross_result = cross.apply_sparql(request);
    require(cross_result.deleted == 0 && cross_result.inserted == 3, "separate WHERE and write graphs use staged reads");
    cross.commit();
    require(DatasetStore::open(path).ask(parse("PREFIX : <urn:> ASK { GRAPH :dest { :default :snapshot :original . "
              "?b :fromSource :yes . ?c :protected :yes . FILTER(!sameTerm(?b, ?c)) } "
              "GRAPH :src { :default :fromDest :original } }")),
            "explicit template graph overrides WITH for writing while preserving the active WHERE graph");
    auto failed = DatasetStore::begin(path);
    std::istringstream missing("PREFIX : <urn:> CLEAR ALL; INSERT { ?s :p ?o } USING :missing WHERE { ?s :p ?o }");
    const auto before = read(path / "HEAD");
    require_error<std::invalid_argument>([&] { failed.apply_sparql(missing); }, "unknown USING source aborts the request");
    require_error<std::logic_error>([&] { failed.commit(); }, "failed USING closes the transaction");
    require(read(path / "HEAD") == before, "missing source rolls back earlier graph clears");
}

void managed_protocol_update_scope() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "scoped-update";
    Dataset initial(build("<urn:outside> <urn:kind> <urn:old> ."));
    initial.add_graph("<urn:source>", build("<urn:order> <urn:kind> <urn:old> ."));
    DatasetStore::create(root, initial);

    auto tx = DatasetStore::begin(root);
    std::istringstream update("INSERT { GRAPH <urn:result> { ?s <urn:matched> ?v } } WHERE { ?s <urn:kind> ?v }");
    require(tx.apply_protocol_update(update, {"<urn:source>", "<urn:source>"}, {}).inserted == 1,
            "protocol update reads only the selected source, deduplicating repeated selectors");
    require(tx.commit().inserted == 1, "protocol selection does not replace the template write target");
    const auto saved = DatasetStore::open(root);
    require(saved.ask(parse("ASK { GRAPH <urn:result> { <urn:order> <urn:matched> <urn:old> } }")) &&
            !saved.ask(parse("ASK { GRAPH <urn:result> { <urn:outside> <urn:matched> <urn:old> } }")),
            "reopened dataset uses only the chosen read scope");

    const auto before = read(root / "HEAD");
    auto conflict = DatasetStore::begin(root);
    std::istringstream conflicting("CLEAR ALL; WITH <urn:source> INSERT { ?s <urn:new> ?v } WHERE { ?s <urn:kind> ?v }");
    require_error<std::invalid_argument>([&] { conflict.apply_protocol_update(conflicting, {}, {"<urn:source>"}); },
                                         "protocol selection and WITH conflict");
    require_error<std::logic_error>([&] { conflict.commit(); }, "protocol conflict closes the transaction");
    auto missing = DatasetStore::begin(root);
    std::istringstream absent("CLEAR ALL; INSERT { ?s <urn:new> ?v } WHERE { ?s <urn:kind> ?v }");
    require_error<std::invalid_argument>([&] { missing.apply_protocol_update(absent, {"<urn:missing>"}, {}); },
                                         "missing selected source aborts earlier edits");
    require_error<std::logic_error>([&] { missing.commit(); }, "missing source closes the transaction");
    require(read(root / "HEAD") == before, "rejected scoped updates never publish edits");
    std::cout << "Managed protocol update isolates WHERE sources and rolls back rejected requests\n";
}

void managed_dataset_vacuum() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "live";
    Dataset initial(build("<urn:s> <urn:p> <urn:old> ."));
    initial.add_graph("<urn:named>", Store{});
    DatasetStore::create(root, initial);
    require(DatasetStore::vacuum(root) == 0, "fresh dataset has no garbage");
    const auto insert = [&](const char* object) {
        auto tx = DatasetStore::begin(root);
        for (const auto* graph : {"", "<urn:named>"}) {
            std::istringstream data(std::string("<urn:s> <urn:p> ") + object + " .");
            tx.apply(graph, data, Store::Edit::Insert);
        }
        tx.commit();
    };
    auto pinned = DatasetStore::begin(root);
    const auto eager = DatasetStore::open(root);
    const auto both = parse("ASK { <urn:s> <urn:p> <urn:new> . GRAPH <urn:named> { <urn:s> <urn:p> <urn:new> } }");
    insert("<urn:new>");
    crash_at(RecoveryStage::SnapshotBeforeReplace, [&] { DatasetStore::checkpoint(root); });
    require(DatasetStore::checkpoint(root) == 2, "checkpoint both graphs");
    require(vacuum_busy(root) && !pinned.view().ask(both), "lazy transaction pins its original files");
    require(DatasetStore::list_graphs(root) == std::vector<std::string>{"", "<urn:named>"},
            "list includes default and named graphs while a reader pins older files");
    const auto info = DatasetStore::info(root);
    require(info.size() == 2 && info[0].name.empty() && info[0].triples == 2 && info[0].wal_segments == 0 &&
            info[1].name == "<urn:named>" && info[1].triples == 1 && info[1].wal_segments == 0,
            "info reads the current generation even while an older one is pinned");
    require(DatasetStore::verify(root) == 2, "verify shares its reader lock without changing the head");
    const auto verified_version = DatasetStore::committed_version(root);
    const auto verified = DatasetStore::verify_versioned(root, verified_version);
    require(verified.version == verified_version && verified.graphs == 2,
            "verify reports its pinned live catalog even while another reader holds an older generation");
    pinned.rollback();
    crash_at(RecoveryStage::DatasetBeforePublish, [&] { insert("<urn:aborted>"); });
    insert("<urn:committed>");
    const auto head = read(root / "HEAD");
    std::filesystem::path base, segment;
    for (const auto& entry : std::filesystem::directory_iterator(root)) {
        if (head.find(entry.path().filename().string()) == head.npos) continue;
        if (entry.path().extension() == ".tb") base = entry.path();
        if (entry.path().extension() == ".txn") segment = entry.path();
    }
    require(!base.empty() && !segment.empty(), "vacuum fixture has live bases and deltas");
    auto stem = base.stem().string();
    stem.erase(stem.find('-', stem.find('-', 6) + 1));
    std::filesystem::create_symlink(base.filename(), root / (stem + "-1-1-1.tb"));
    const std::vector<std::string> private_files = {
        "graph-0-0-1-2-3.tb", stem + "-01-1-0.tb", ".triplebit-ABC123", "user-notes"
    };
    for (const auto& file : private_files) write(root / file, "preserve");
    const auto count = [&] {
        return std::distance(std::filesystem::directory_iterator(root), std::filesystem::directory_iterator{});
    };
    const auto before = count();
    for (const auto& path : {base, segment}) {
        const auto bytes = read(path);
        auto corrupt = bytes;
        corrupt.at(corrupt.size() - (path == base ? 9 : 1)) ^= 1;
        write(path, corrupt);
        require_error([&] { DatasetStore::verify(root); }, "read-only verification rejects damaged index or WAL");
        require_error<triplebit::StaleDatasetVersion>([&] {
            (void)DatasetStore::verify_versioned(root, verified_version);
        }, "stale whole-dataset verification rejects before touching the damaged component");
        require_error([&] {
            (void)DatasetStore::verify_versioned(root, DatasetStore::committed_version(root));
        }, "the matching pin still verifies payload integrity, not just metadata");
        require(read(root / "HEAD") == head && read(path) == corrupt && before == count(),
                "failed read-only verification leaves all files alone");
        require_error([&] { DatasetStore::vacuum(root); }, "vacuum rejects damaged snapshot index or WAL");
        require(before == count(), "verification failure preserves all obsolete files");
        write(path, bytes);
    }
    std::cout << "Versioned whole-dataset verification rejects stale catalogs before replay and detects live corruption\n";
    const auto pid = ::fork();
    require(pid >= 0, "fork vacuum reader");
    if (pid == 0) {
        try {
            const auto tx = DatasetStore::begin(root);
            ::raise(SIGSTOP);
        } catch (...) { ::_exit(1); }
        ::_exit(0);
    }
    int status = 0;
    require(::waitpid(pid, &status, WUNTRACED) == pid && WIFSTOPPED(status), "child acquired dataset reader lock");
    const bool busy = vacuum_busy(root);
    ::kill(pid, SIGKILL);
    require(::waitpid(pid, &status, 0) == pid && WIFSIGNALED(status) && busy, "active reader blocks cross-process vacuum");
    crash_at(RecoveryStage::DatasetVacuumUnlinked, [&] { DatasetStore::vacuum(root); });
    require(count() == before - 1 && DatasetStore::open(root).ask(both), "interrupted vacuum preserves committed data");
    // Two old bases, two checkpointed deltas, two unpublished deltas, two staged
    // checkpoint files from the interrupted compaction, and one temporary HEAD.
    using Phase = DatasetStore::VacuumProgress::Phase;
    std::vector<Phase> progress;
    const auto removed = DatasetStore::vacuum(root, [&](const auto& event) {
        progress.push_back(event.phase);
        if (event.phase == Phase::Reclaiming) throw std::runtime_error("observer stopped");
    });
    require(removed == 8 && count() == before - 9 && DatasetStore::vacuum(root) == 0 &&
            progress == std::vector<Phase>{Phase::WaitingForWriter, Phase::CheckingReaders, Phase::Verifying,
                                          Phase::GraphVerified, Phase::GraphVerified, Phase::Reclaiming},
            "vacuum safely retries reclamation even when the progress observer fails");
    const auto current = DatasetStore::open(root);
    require(read(root / "HEAD") == head && !eager.ask(both) && current.ask(both) &&
            current.ask(parse("ASK { GRAPH <urn:named> { <urn:s> <urn:p> <urn:committed> } }")) &&
            !current.ask(parse("ASK { <urn:s> <urn:p> <urn:aborted> }")), "vacuum preserves eager and current views");
    for (const auto& file : private_files) require(read(root / file) == "preserve", "unowned file preserved");
    require(std::filesystem::is_symlink(root / (stem + "-1-1-1.tb")), "matching symlink preserved");
    insert("<urn:after>");
    std::filesystem::remove(root / "READERS");
    require_error([&] { DatasetStore::open(root); }, "missing v2 reader lock rejects new transactions");
    require_error([&] { DatasetStore::vacuum(root); }, "missing v2 reader lock prevents deletion");
}

void sequential_disk_export_pins_catalog() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "sequential";
    Dataset initial(build("<urn:s> <urn:p> <urn:default> ."));
    initial.add_graph("<urn:empty>", Store{});
    initial.add_graph("<urn:named>", Store{});
    DatasetStore::create(root, initial);
    auto commit = [&](const char* triple) {
        auto tx = DatasetStore::begin(root);
        std::istringstream input(triple);
        tx.apply("<urn:named>", input, Store::Edit::Insert);
        tx.commit();
    };
    commit("<urn:s> <urn:p> <urn:older-wal> .");
    const auto before = DatasetStore::committed_version(root);
    const auto old = parse("ASK { <urn:s> <urn:p> <urn:older-wal> }");
    const auto newer = parse("ASK { <urn:s> <urn:p> <urn:newer-wal> }");
    std::vector<std::string> names;
    DatasetStore::visit_versioned_disk_graphs(root, 1024 * 1024, before,
        [&](std::string_view name, const Store& graph) {
            names.emplace_back(name);
            if (name.empty()) {
                commit("<urn:s> <urn:p> <urn:newer-wal> .");
                require(DatasetStore::checkpoint(root) > 0, "checkpoint advances live files during export");
                require(vacuum_busy(root), "sequential visitor defers reclamation until its pin is released");
                require(graph.ask(parse("ASK { <urn:s> <urn:p> <urn:default> }")), "default view is readable");
            } else if (name == "<urn:named>") {
                require(graph.ask(old) && !graph.ask(newer), "late graph reads only the original pinned WAL");
            } else {
                require(name == "<urn:empty>" && graph.size() == 0, "visit registered empty graph");
            }
        });
    require(names == std::vector<std::string>{"", "<urn:empty>", "<urn:named>"}, "visit exact catalog order");
    require(DatasetStore::vacuum(root) > 0 && DatasetStore::open_graph(root, "<urn:named>").ask(newer),
            "release export pin so reclamation preserves the newer catalog");
    bool visited = false;
    require_error<triplebit::StaleDatasetVersion>([&] {
        DatasetStore::visit_versioned_disk_graphs(root, 1024 * 1024, before,
            [&](std::string_view, const Store&) { visited = true; });
    }, "reject stale sequential export pin");
    require(!visited, "stale pin invokes no graph consumer");
    std::cout << "Sequential disk graph visitor retains the old WAL while checkpoint advances HEAD\n";
}

void sequential_disk_export_cancel_after_staging() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto root = temp.path / "sequential-cancel";
    const auto destination = temp.path / "previous.nq";
    Dataset initial(build("<urn:s> <urn:p> <urn:default> ."));
    initial.add_graph("<urn:empty>", Store{});
    initial.add_graph("<urn:named>", build("<urn:s> <urn:p> <urn:old> ."));
    DatasetStore::create(root, initial);
    write(destination, "previous export\n");
    const auto pinned = DatasetStore::committed_version(root);
    const auto destination_text = destination.string();
    const auto select = parse("SELECT ?s ?p ?o { ?s ?p ?o }");
    std::stop_source cancel;
    unsigned visited = 0;
    bool emitted = false, held_pin = false;
    require_error([&] {
        triplebit::detail::write_export(root, destination_text, [&](std::ostream& out) {
            DatasetStore::visit_versioned_disk_graphs(root, 1024 * 1024, pinned,
                [&](std::string_view name, const Store& graph) {
                    ++visited;
                    require(name.empty(), "only the first graph should emit before cancellation");
                    graph.select(select, [&](const Store::Row& row) {
                        out << row[0] << ' ' << row[1] << ' ' << row[2] << " .\n";
                    });
                    out.flush();
                    require(bool(out), "first graph flushed into private export stage");
                    for (const auto& file : std::filesystem::directory_iterator(temp.path)) {
                        if (file.path().filename().string().starts_with(".triplebit-export-")) {
                            require(read(file.path() / "rdf") == "<urn:s> <urn:p> <urn:default> .\n",
                                    "staged output contains the first graph");
                            emitted = true;
                        }
                    }
                    require(emitted && read(destination) == "previous export\n", "preserve previous file before rename");
                    auto tx = DatasetStore::begin(root);
                    std::istringstream input("<urn:s> <urn:p> <urn:new> .");
                    tx.apply("<urn:named>", input, Store::Edit::Insert);
                    tx.commit();
                    require(DatasetStore::checkpoint(root) > 0, "retire previous components under an active visitor");
                    held_pin = vacuum_busy(root);
                    require(held_pin, "visitor pin prevents reclamation while output is staged");
                    cancel.request_stop();
                }, cancel.get_token());
        }, cancel.get_token());
    }, "cancel sequential export after first graph and before rename");
    require(visited == 1 && emitted && held_pin && cancel.stop_requested() &&
            read(destination) == "previous export\n", "late cancellation leaves old destination and no later graph");
    for (const auto& file : std::filesystem::directory_iterator(temp.path))
        require(!file.path().filename().string().starts_with(".triplebit-export-"), "cancel removes export stage");
    require(DatasetStore::vacuum(root) > 0 &&
            DatasetStore::open_graph(root, "<urn:named>").ask(parse("ASK { <urn:s> <urn:p> <urn:old> }")) &&
            DatasetStore::open_graph(root, "<urn:named>").ask(parse("ASK { <urn:s> <urn:p> <urn:new> }")) &&
            DatasetStore::committed_version(root) != pinned,
            "cancel releases pin; vacuum reclaims obsolete components and preserves current data");
    std::cout << "Sequential export cancellation after staging preserves prior destination and releases reader pin\n";
}

void managed_dataset_backup_restore() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto source = temp.path / "source";
    const auto archive = temp.path / "backup";
    const auto restored = temp.path / "restored";
    Dataset initial(build("<urn:s> <urn:p> <urn:old> ."));
    initial.add_graph("<urn:empty>", Store{});
    initial.add_graph("<urn:named>", build("_:a <urn:label> \"name\"@en ."));
    DatasetStore::create(source, initial);
    const auto change = [&](const char* object) {
        auto tx = DatasetStore::begin(source);
        for (const auto* name : {"", "<urn:named>"}) {
            std::istringstream input(std::string("<urn:s> <urn:p> ") + object + " .");
            tx.apply(name, input, Store::Edit::Insert);
        }
        tx.commit();
    };
    const auto stale = DatasetStore::committed_version(source);
    change("<urn:committed>");
    auto tx = DatasetStore::begin(source);
    std::istringstream removed("<urn:s> <urn:p> <urn:old> .");
    tx.apply("", removed, Store::Edit::Delete);
    tx.commit();
    const auto version = DatasetStore::committed_version(source);
    bool rejected = false;
    try { (void)DatasetStore::backup_versioned(source, archive, stale); }
    catch (const triplebit::StaleDatasetVersion&) { rejected = true; }
    require(rejected && !std::filesystem::exists(archive),
            "a stale source version never publishes a backup");
    const auto committed = dataset_contents(DatasetStore::open(source));
    require(committed[0].size() == 1 && committed[1].size() == 2 &&
            committed[2] == Rows{{"<urn:empty>"}, {"<urn:named>"}},
            "capture default triples, named quads and the empty named graph");
    crash_at(RecoveryStage::DatasetCopyBeforePublish, [&] { DatasetStore::backup(source, archive); });
    require(!std::filesystem::exists(archive), "crash before backup publication leaves destination free");
    const std::function<void()> advance = [&] {
        change("<urn:later>");
        DatasetStore::checkpoint(source);
        require(vacuum_busy(source), "backup pins the captured catalog across concurrent checkpoints");
    };
    static const std::function<void()>* commit_change;
    commit_change = &advance;
    triplebit::detail::recovery_test_hook = [](RecoveryStage stage) {
        if (stage != RecoveryStage::SnapshotBeforeReplace) return;
        triplebit::detail::recovery_test_hook = nullptr;
        (*commit_change)();
    };
    const auto receipt = DatasetStore::backup_with_archive_id(source, archive, version);
    commit_change = nullptr;
    require(receipt.source_version == version && receipt.graphs == 3 &&
            DatasetStore::committed_version(source) != version,
            "backup reports the pinned source even when a writer and checkpoint advance HEAD during copy");
    const auto verified = DatasetStore::verify_backup_archive(archive, receipt.archive_id);
    require(verified.archive_id == receipt.archive_id && verified.archive_id != receipt.source_version &&
            verified.graphs == receipt.graphs,
            "one receipt identifies both the pinned source and the independently verified archive");
    std::cout << "Versioned backup retains its pinned source across a concurrent write and checkpoint\n";
    require(std::filesystem::is_regular_file(archive / "BACKUP") &&
            std::distance(std::filesystem::directory_iterator(archive), std::filesystem::directory_iterator{}) == 4,
            "backup contains its own catalog and one snapshot per graph");
    require_error([&] { DatasetStore::backup(source, archive); }, "existing backup is protected");
    require_error([&] { DatasetStore::restore(source, restored); }, "restore rejects live datasets");
    require_error([&] { DatasetStore::open(archive); }, "backup has no live catalog");
    const auto moved = temp.path / "moved";
    std::filesystem::rename(archive, moved);
    std::filesystem::remove_all(source);
    const auto catalog = read(moved / "BACKUP");
    auto broken = catalog;
    broken.back() ^= 1;
    write(moved / "BACKUP", broken);
    require_error([&] { DatasetStore::restore(moved, restored); }, "archive catalog checksum is checked");
    write(moved / "BACKUP", catalog);
    std::filesystem::path last;
    for (const auto& file : std::filesystem::directory_iterator(moved)) {
        if (file.path().filename().string().ends_with("-2.tb")) last = file.path();
    }
    require(!last.empty(), "backup contains the final graph");
    const auto bytes = read(last);
    broken = bytes;
    broken.at(bytes.size() - 9) ^= 1;
    write(last, broken);
    require_error([&] { DatasetStore::restore(moved, restored); }, "damaged graph index aborts restore");
    require(!std::filesystem::exists(restored), "partial restore stays private");
    std::filesystem::remove(last);
    require_error([&] { DatasetStore::restore(moved, restored); }, "missing graph aborts restore");
    write(last, bytes);
    crash_at(RecoveryStage::DatasetCopyBeforePublish, [&] {
        (void)DatasetStore::restore_with_receipt(moved, restored, receipt.archive_id);
    });
    require(!std::filesystem::exists(restored), "interrupted restore can retry");
    crash_at(RecoveryStage::DatasetCopyPublished, [&] {
        (void)DatasetStore::restore_with_receipt(moved, restored, receipt.archive_id);
    });
    const auto confirmed = temp.path / "restored-with-receipt";
    const auto restored_receipt = DatasetStore::restore_with_receipt(moved, confirmed, receipt.archive_id);
    const auto restored_check = DatasetStore::verify_versioned(confirmed, restored_receipt.restored_version);
    require(restored_receipt.archive_id == receipt.archive_id &&
            restored_receipt.restored_version != receipt.source_version &&
            restored_receipt.restored_version != receipt.archive_id &&
            restored_receipt.restored_version != DatasetStore::committed_version(restored) &&
            restored_check.version == restored_receipt.restored_version && restored_receipt.graphs == 3 &&
            restored_check.graphs == restored_receipt.graphs,
            "restore receipt names the exact new catalog only after publication");
    std::cout << "Restore receipt matches a newly verified catalog and the selected archive after publication\n";
    const auto view = DatasetStore::open(restored);
    require(dataset_contents(view) == committed,
            "restore reproduces every triple, graph name and blank-node binding in the captured generation");
    require(view.ask(parse("ASK { <urn:s> <urn:p> <urn:committed> . GRAPH <urn:named> { "
                           "<urn:s> <urn:p> <urn:committed> . ?b <urn:label> \"name\"@en } }")) &&
            !view.ask(parse("ASK { <urn:s> <urn:p> <urn:old> }")) &&
            !view.ask(parse("ASK { <urn:s> <urn:p> <urn:later> }")) &&
            !view.ask(parse("ASK { GRAPH <urn:named> { <urn:s> <urn:p> <urn:later> } }")),
            "restore preserves graph membership, RDF terms and the captured generation");
    require_error([&] { DatasetStore::restore(moved, restored); }, "restore cannot replace the live dataset");
    auto next = DatasetStore::begin(restored);
    std::istringstream addition("<urn:s> <urn:p> <urn:o> .");
    next.apply("<urn:empty>", addition, Store::Edit::Insert);
    require(next.commit().inserted == 1 && DatasetStore::checkpoint(restored) == 1 &&
            read(moved / "BACKUP") == catalog && read(last) == bytes,
            "restored empty graph is writable independently of the archive");
}

void managed_dataset_checkpoint() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    for (const std::size_t budget : {0, 1024 * 1024}) {
        const TempDirectory temp;
        const auto root = temp.path / "dataset";
        Dataset initial(build("<urn:a> <urn:p> <urn:old> ."));
        initial.add_graph("<urn:changed>", Store{});
        initial.add_graph("<urn:kept>", build("<urn:a> <urn:p> <urn:original> ."));
        DatasetStore::create(root, initial);
        auto original = DatasetStore::begin(root);
        const auto all = parse("ASK { <urn:a> <urn:p> <urn:new> . "
                               "GRAPH <urn:changed> { <urn:a> <urn:p> <urn:new> } "
                               "GRAPH <urn:kept> { <urn:a> <urn:p> <urn:original> } }");
        const auto old = parse("ASK { <urn:a> <urn:p> <urn:old> }");
        auto edit = DatasetStore::begin(root);
        std::istringstream deletion("<urn:a> <urn:p> <urn:old> .");
        edit.apply("", deletion, Store::Edit::Delete);
        for (const auto* name : {"", "<urn:changed>"}) {
            std::istringstream input("<urn:a> <urn:p> <urn:new> .");
            edit.apply(name, input, Store::Edit::Insert);
        }
        edit.commit();
        const auto before = read(root / "HEAD");
        auto stale = DatasetStore::begin(root);
        std::filesystem::path second_delta;
        std::vector<std::string> bases;
        for (const auto& file : std::filesystem::directory_iterator(root)) {
            const auto name = file.path().filename().string();
            if (name.ends_with("-1.txn")) second_delta = file.path();
            if (name.ends_with(".tb")) bases.push_back(name);
        }
        require(!second_delta.empty() && bases.size() == 3, "fixture has two changed graphs and one unchanged graph");
        const auto file_count = [&] {
            return std::distance(std::filesystem::directory_iterator(root), std::filesystem::directory_iterator{});
        };
        const auto count = file_count();
        const auto saved = read(second_delta);
        auto damaged = saved;
        damaged.back() ^= 1;
        write(second_delta, damaged);
        require_error([&] { DatasetStore::checkpoint(root, budget); }, "damaged second graph aborts checkpoint");
        require(read(root / "HEAD") == before && file_count() == count,
                "failed checkpoint discards already prepared replacements");
        write(second_delta, saved);
        require_error([&] { DatasetStore::checkpoint(root, 65536); }, "dataset checkpoint enforces graph budget");
        require(read(root / "HEAD") == before, "budget failure keeps original catalog");
        const auto compact = [&] { DatasetStore::checkpoint(root, budget); };
        crash_at(RecoveryStage::DatasetBeforePublish, compact);
        require(read(root / "HEAD") == before && DatasetStore::open(root).ask(all),
                "checkpoint crash before publication leaves original graph delta chains readable");
        crash_at(RecoveryStage::DatasetPublished, compact);
        const auto after = read(root / "HEAD");
        const auto recovered = DatasetStore::open(root);
        require(after != before && after.find(".txn") == std::string::npos &&
                std::count_if(bases.begin(), bases.end(), [&](const auto& name) {
                    return after.find(name) != std::string::npos;
                }) == 1 && recovered.ask(all) && !recovered.ask(old),
                "checkpoint publishes both compacted graphs and reuses untouched base");
        require(original.view().ask(old) && !original.view().ask(all) && stale.view().ask(all),
                "lazy transactions retain their pre-checkpoint catalog");
        const auto post_count = file_count();
        require(DatasetStore::checkpoint(root, budget) == 0 && read(root / "HEAD") == after &&
                file_count() == post_count, "repeating a completed checkpoint is a no-op");

        std::istringstream lost("<urn:later> <urn:p> <urn:new> .");
        stale.apply("", lost, Store::Edit::Insert);
        require_error([&] { stale.commit(); }, "checkpoint invalidates writers based on the old head");
        auto next = DatasetStore::begin(root);
        std::istringstream addition("<urn:later> <urn:p> <urn:new> .");
        next.apply("", addition, Store::Edit::Insert);
        next.commit();
        std::vector<DatasetStore::CheckpointProgress::Phase> progress;
        const auto count_with_progress = DatasetStore::checkpoint(root, budget, [&](const auto& event) {
            progress.push_back(event.phase);
            if (event.phase == DatasetStore::CheckpointProgress::Phase::GraphStaged)
                throw std::runtime_error("observer stopped");
        });
        using Phase = DatasetStore::CheckpointProgress::Phase;
        require(count_with_progress == 1 &&
                progress == std::vector<Phase>{Phase::WaitingForLock, Phase::Started, Phase::GraphStaged} &&
                DatasetStore::open(root).ask(parse("ASK { <urn:later> <urn:p> <urn:new> }")),
                "an observer failure stops reporting without aborting checkpoint publication");
    }
}

void managed_checkpoint_rejects_a_stale_version_at_publication() {
    using namespace triplebit;
    using namespace std::chrono_literals;
    using Phase = DatasetStore::CheckpointProgress::Phase;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    DatasetStore::create(root, Dataset(Store{}));
    const auto append = [&](const char* line) {
        auto tx = DatasetStore::begin_graph_edits(root);
        std::istringstream body(line);
        tx.apply("", body, Store::Edit::Insert);
        return tx.commit().inserted;
    };
    require(append("<urn:first> <urn:p> <urn:v> .") == 1, "checkpoint starts with WAL");
    const auto expected = DatasetStore::verify_versioned(root).version;
    std::promise<void> staged, release;
    auto stage_ready = staged.get_future();
    auto resume = release.get_future();
    auto maintenance = std::async(std::launch::async, [&] {
        try {
            DatasetStore::checkpoint_at(root, expected, 1024 * 1024, [&](const auto& event) {
                if (event.phase == Phase::GraphStaged) {
                    staged.set_value();
                    resume.wait();
                }
            });
        } catch (const StaleDatasetVersion&) {
            return true;
        }
        return false;
    });
    const bool reached_stage = stage_ready.wait_for(10s) == std::future_status::ready;
    if (!reached_stage) {
        release.set_value();
        (void)maintenance.get();
        require(false, "version-pinned checkpoint must reach optimistic staging");
        return;
    }
    auto writer = std::async(std::launch::async, [&] {
        if (append("<urn:later> <urn:p> <urn:v> .") != 1) throw std::runtime_error("writer did not append");
        return read(root / "HEAD");
    });
    const bool committed_before_release = writer.wait_for(10s) == std::future_status::ready;
    release.set_value();
    const auto committed_head = writer.get();
    require(maintenance.get() && committed_before_release && read(root / "HEAD") == committed_head,
            "a concurrent append must make the strict checkpoint stale without replacing HEAD");
    const auto current = DatasetStore::verify_versioned(root).version;
    require(current != expected && DatasetStore::checkpoint_at(root, current).compacted_graphs == 1 &&
            DatasetStore::open(root).ask(parse("ASK { <urn:first> <urn:p> <urn:v> . <urn:later> <urn:p> <urn:v> }")),
            "a retry with a fresh version must preserve both committed writes");
}

void managed_checkpoint_allows_concurrent_commits() {
    using namespace triplebit;
    using Phase = DatasetStore::CheckpointProgress::Phase;
    using namespace std::chrono_literals;
    using Policy = DatasetStore::CheckpointPolicy;
    struct Run { unsigned suffix; bool second_wave, no_locked_rebuild; };
    for (const auto& [suffix, double_wave, no_locked_rebuild] : std::array<Run, 8>{
             {{0U, false, false}, {3U, false, false}, {33U, false, false}, {129U, false, false},
              {257U, false, false}, {257U, true, false}, {3U, false, true}, {257U, true, true}}}) {
        const bool same_graph = suffix != 0;
        const bool restage = suffix > 256;
        const TempDirectory temp;
        const auto root = temp.path / "dataset";
        Dataset initial(Store{});
        initial.add_graph("<urn:other>", Store{});
        DatasetStore::create(root, initial);
        const auto edit = [&](const char* graph, const char* triple, Store::Edit op = Store::Edit::Insert) {
            auto tx = DatasetStore::begin_graph_edits(root, 1024 * 1024);
            std::istringstream input(triple);
            tx.apply(graph, input, op);
            const auto result = tx.commit();
            return op == Store::Edit::Insert ? result.inserted : result.deleted;
        };
        require(edit("", "<urn:initial> <urn:p> <urn:value> .") == 1, "initial WAL for managed checkpoint");
        const auto query = parse(same_graph ? "ASK { <urn:new> <urn:p> <urn:value> }" :
                                              "ASK { GRAPH <urn:other> { <urn:new> <urn:p> <urn:value> } }");
        const auto pinned = DatasetStore::open_disk(root, 1024 * 1024);
        std::promise<void> at_stage, release;
        auto staged = at_stage.get_future();
        auto resume = release.get_future();
        bool paused = false, second_wave = false;
        const bool deferred = double_wave && no_locked_rebuild;
        const bool fallback = double_wave && !no_locked_rebuild;
        unsigned retries = 0, restages = 0, deferrals = 0;
        std::string last_writer_head;
        std::atomic<unsigned> writer_progress{0};
        const auto append_wave = [&](const char* marker, std::atomic<unsigned>* progress = nullptr) {
            for (unsigned i = 0; i < suffix; ++i) {
                if (edit("", marker, i % 2 == 0 ? Store::Edit::Insert : Store::Edit::Delete) != 1)
                    return false;
                if (progress) progress->fetch_add(1, std::memory_order_relaxed);
            }
            return true;
        };
        auto checkpoint = std::async(std::launch::async, [&] {
            return DatasetStore::checkpoint_with_policy(root, 1024 * 1024,
                no_locked_rebuild ? Policy::NoLockedRebuild : Policy::EnsureProgress, [&](const auto& event) {
                if (event.phase == Phase::Retrying) ++retries;
                if (event.phase == Phase::Restaging) ++restages;
                if (event.phase == Phase::Deferred) ++deferrals;
                if (event.phase != Phase::GraphStaged) return;
                if (paused) {
                    if (double_wave && restages == 1 && retries == 0 && !second_wave)
                        second_wave = std::async(std::launch::async, [&] {
                            const auto success = append_wave("<urn:second> <urn:p> <urn:value> .");
                            last_writer_head = read(root / "HEAD");
                            return success;
                        }).get();
                    return;
                }
                paused = true;
                at_stage.set_value();
                resume.wait();
            });
        });
        if (staged.wait_for(5s) != std::future_status::ready) {
            release.set_value();
            checkpoint.get();
            require(false, "managed checkpoint never staged");
        }
        auto writer = std::async(std::launch::async, [&] {
            if (!vacuum_busy(root)) return false;
            constexpr auto marker = "<urn:new> <urn:p> <urn:value> .";
            if (!same_graph) {
                if (edit("<urn:other>", marker) != 1) return false;
                writer_progress.fetch_add(1, std::memory_order_relaxed);
            }
            if (!append_wave(marker, &writer_progress)) return false;
            return DatasetStore::open_disk(root, 1024 * 1024).ask(query);
        });
        // The 257-commit wave can exceed five seconds on instrumented storage.
        // Watch for a stalled writer, not total time spent making progress.
        const auto hard_deadline = std::chrono::steady_clock::now() + 2min;
        auto idle_deadline = std::chrono::steady_clock::now() + 5s;
        auto observed = 0U;
        bool completed_while_staged = false;
        while (true) {
            if (writer.wait_for(50ms) == std::future_status::ready) {
                completed_while_staged = true;
                break;
            }
            const auto now = std::chrono::steady_clock::now();
            const auto count = writer_progress.load(std::memory_order_relaxed);
            if (count != observed) {
                observed = count;
                idle_deadline = now + 5s;
            }
            if (now >= idle_deadline || now >= hard_deadline) break;
        }
        release.set_value();
        if (!completed_while_staged) {
            // Once the checkpoint is released for cleanup, a late writer may
            // legitimately conflict; keep the earlier stalled-progress error.
            writer.wait();
            checkpoint.wait();
            throw std::runtime_error("managed writer did not finish while checkpoint was staged (" +
                                     std::to_string(observed) + " commits, suffix " + std::to_string(suffix) + ")");
        }
        require(writer.get(), "a managed writer and reader finish before checkpoint publication");
        const auto result = checkpoint.get();
        const auto& timing = result.timing;
        require(result.deferred == deferred && deferrals == static_cast<unsigned>(deferred) &&
                timing.compacted_graphs == static_cast<unsigned>(!deferred) &&
                retries == static_cast<unsigned>(fallback) && restages == static_cast<unsigned>(restage) &&
                timing.attempt_count == 1 + restages + retries &&
                !timing.attempts[0].locked_rebuild && second_wave == double_wave,
                "over-limit append restages once before any lock-held fallback");
        const auto& first = timing.attempts[0];
        require(first.staged_graphs == 1 && first.encode_ns <= timing.total_ns &&
                first.writer_wait_ns + first.writer_hold_ns <= timing.total_ns,
                "first attempt records encoding and writer lock separately");
        if (restage) {
            const auto& second = timing.attempts[1];
            require(first.install_ns == 0 && first.catalog_publish_ns == 0 && !second.locked_rebuild &&
                    second.staged_graphs == 1, "restage stays outside writer lock and discards stale output");
            if (deferred) {
                require(second.install_ns == 0 && second.catalog_publish_ns == 0 &&
                        read(root / "HEAD") == last_writer_head,
                        "opting out of the final locked rebuild preserves the exact committed HEAD");
            }
            if (fallback) {
                const auto& rebuild = timing.attempts[2];
                require(second.install_ns == 0 && second.catalog_publish_ns == 0 && rebuild.locked_rebuild &&
                        rebuild.staged_graphs == 1 &&
                        rebuild.encode_ns + rebuild.snapshot_sync_ns <= rebuild.writer_hold_ns,
                        "only final attempt encodes under writer lock");
            }
        }
        const auto reopened = DatasetStore::open(root);
        require(reopened.ask(query) && reopened.ask(parse("ASK { <urn:initial> <urn:p> <urn:value> }")) &&
                !pinned.ask(query) &&
                reopened.ask(parse("ASK { <urn:second> <urn:p> <urn:value> }")) == double_wave, "checkpoint preserves the new commit and the old read snapshot");
        const auto info = DatasetStore::info(root);
        require(info[0].wal_segments == (deferred ? 1U + 2 * suffix : restage ? 0U : (suffix > 32 ? 1U : suffix)) &&
                info[1].wal_segments == static_cast<std::size_t>(!same_graph),
                "checkpoint compacts the prefix and retains only the rebound or unrelated tail");
        require(DatasetStore::verify(root) == 2 &&
                DatasetStore::open_disk(root, 1024 * 1024).ask(query),
                "rebound WAL headers, checksums and ordered effects survive a fresh disk open");
        if (deferred) {
            const auto retry = DatasetStore::checkpoint_with_policy(root, 1024 * 1024, Policy::NoLockedRebuild);
            require(!retry.deferred && retry.timing.compacted_graphs == 1 &&
                    DatasetStore::info(root)[0].wal_segments == 0 &&
                    dataset_contents(DatasetStore::open(root)) == dataset_contents(reopened),
                    "the same policy can compact exact committed data after writers quiet down");
        }
        for (const auto& entry : std::filesystem::directory_iterator(root))
            require(!entry.path().filename().string().starts_with(".triplebit-"),
                    "retry and success both clean their temporary snapshots");
    }
    std::cout << "Managed checkpoint progress watchdog preserves concurrent writer and reader assertions\n";
}

void managed_wal_only_compaction() {
    using namespace triplebit;
    using detail::RecoveryStage;
    constexpr std::size_t budget = 4 * 1024 * 1024;
    const auto original = parse("ASK { <urn:original> <urn:p> <urn:o> }");
    const auto net = parse("ASK { <urn:net> <urn:p> <urn:o> }");
    const auto cross = parse("ASK { ?b <urn:shared> <urn:o> . GRAPH <urn:other> { ?b <urn:shared> <urn:o> } }");
    for (const auto stage : {RecoveryStage::DatasetBeforePublish, RecoveryStage::DatasetPublished}) {
        const TempDirectory temp;
        const auto root = temp.path / "dataset";
        Dataset initial(build("<urn:original> <urn:p> <urn:o> ."));
        initial.add_graph("<urn:other>", Store{});
        DatasetStore::create(root, initial);
        const auto original_view = DatasetStore::open_disk(root, budget);
        const auto apply = [&](const char* update) {
            auto txn = DatasetStore::begin(root);
            std::istringstream text(update);
            txn.apply_sparql(text);
            txn.commit();
        };
        apply("INSERT DATA { <urn:transient> <urn:p> <urn:o> }");
        apply("DELETE DATA { <urn:original> <urn:p> <urn:o> }; INSERT DATA { <urn:net> <urn:p> <urn:o> }");
        apply("DELETE DATA { <urn:transient> <urn:p> <urn:o> }");
        apply("INSERT DATA { _:b <urn:shared> <urn:o> . GRAPH <urn:other> { _:b <urn:shared> <urn:o> } }");
        apply("INSERT DATA { GRAPH <urn:other> { <urn:transient> <urn:p> <urn:o> } }");
        apply("DELETE DATA { GRAPH <urn:other> { <urn:transient> <urn:p> <urn:o> } }");
        const auto committed = DatasetStore::open_disk(root, budget);
        require(committed.ask(cross), "fixture shares a blank node across the two graphs");
        auto stale = DatasetStore::begin_graph_edits(root, budget);
        std::istringstream input("<urn:stale> <urn:p> <urn:o> .");
        stale.apply("", input, Store::Edit::Insert);

        std::map<std::filesystem::path, std::string> bases;
        for (const auto& entry : std::filesystem::directory_iterator(root)) {
            if (entry.path().extension() == ".tb") bases.emplace(entry.path(), read(entry.path()));
        }
        require(bases.size() == 2 && DatasetStore::health(root).wal_segments == 7,
                "WAL-only fixture has two bases and seven source segments");
        const auto before = read(root / "HEAD");
        crash_at(stage, [&] { DatasetStore::compact_wal(root, budget); });
        const bool visible = stage == RecoveryStage::DatasetPublished;
        require((before != read(root / "HEAD")) == visible &&
                DatasetStore::health(root).wal_segments == (visible ? 2U : 7U),
                "crash observes either complete old or complete compact net WAL");
        require(DatasetStore::compact_wal(root, budget) == (visible ? 0U : 2U),
                "continue after a pre-publication crash and skip already compacted graphs");
        const auto reopened = DatasetStore::open_disk(root, budget);
        require(!reopened.ask(original) && reopened.ask(cross) && reopened.ask(net) &&
                committed.ask(cross) && original_view.ask(original) && !original_view.ask(net),
                "WAL-only compaction preserves joined blank nodes and snapshot isolation");
        require(vacuum_busy(root), "old transaction pin prevents removal of old WALs");
        require_error([&] { stale.commit(); }, "WAL-only compaction invalidates old edited chains");
        require(DatasetStore::vacuum(root) >= 7 && DatasetStore::health(root).wal_segments == 2 &&
                DatasetStore::verify(root) == 2 && committed.ask(cross) && original_view.ask(original),
                "vacuum reclaims superseded WALs and previously opened views remain valid");
        for (const auto& [path, bytes] : bases) require(read(path) == bytes, "WAL compaction leaves the bases unchanged");
    }

    const TempDirectory temp;
    const auto root = temp.path / "empty-net";
    DatasetStore::create(root, Dataset(Store{}));
    for (const auto mode : {Store::Edit::Insert, Store::Edit::Delete}) {
        auto txn = DatasetStore::begin_graph_edits(root, budget);
        std::istringstream item("<urn:transient> <urn:p> <urn:o> .");
        txn.apply("", item, mode);
        txn.commit();
    }
    require(DatasetStore::compact_wal(root, budget) == 1 && DatasetStore::health(root).wal_segments == 0 &&
            !DatasetStore::open_disk(root, budget).ask(parse("ASK { ?a ?b ?c }")),
            "net-zero WAL needs no replacement file");

    const auto conflict = temp.path / "conflict";
    Dataset with_unrelated(Store{});
    with_unrelated.add_graph("<urn:other>", Store{});
    DatasetStore::create(conflict, with_unrelated);
    const auto append = [&](const char* value) {
        auto txn = DatasetStore::begin_graph_edits(conflict, budget);
        std::istringstream input(value);
        txn.apply("", input, Store::Edit::Insert);
        require(txn.commit().inserted == 1, "test writer commit acknowledged");
    };
    append("<urn:one> <urn:p> <urn:o> .");
    append("<urn:two> <urn:p> <urn:o> .");
    const auto while_staged = [&](const std::function<void()>& concurrent, const auto& compact) {
        static thread_local const std::function<void()>* staged_writer;
        staged_writer = &concurrent;
        detail::recovery_test_hook = [](RecoveryStage stage) {
            if (stage == RecoveryStage::DatasetWalCompactionStaged) (*staged_writer)();
        };
        const auto clear = [] {
            detail::recovery_test_hook = nullptr;
            staged_writer = nullptr;
        };
        try {
            const auto result = compact();
            clear();
            return result;
        } catch (...) {
            clear();
            throw;
        }
    };
    const auto guarded = temp.path / "guarded-wal";
    DatasetStore::create(guarded, Dataset(Store{}));
    const auto add_guarded = [&](const char* triple) {
        auto txn = DatasetStore::begin_graph_edits(guarded, budget);
        std::istringstream input(triple);
        txn.apply("", input, Store::Edit::Insert);
        require(txn.commit().inserted == 1, "guarded WAL writer committed");
    };
    const auto original_version = DatasetStore::committed_version(guarded);
    add_guarded("<urn:guard-one> <urn:p> <urn:o> .");
    add_guarded("<urn:guard-two> <urn:p> <urn:o> .");
    const auto selected = DatasetStore::committed_version(guarded);
    require_error<triplebit::StaleDatasetVersion>([&] {
        (void)DatasetStore::compact_wal_at(guarded, original_version, budget);
    }, "already stale WAL token rejected");
    std::string writer_head;
    require_error<triplebit::StaleDatasetVersion>([&] {
        (void)while_staged([&] {
            add_guarded("<urn:guard-tail> <urn:p> <urn:o> .");
            writer_head = read(guarded / "HEAD");
        }, [&] { return DatasetStore::compact_wal_at(guarded, selected, budget); });
    }, "guarded WAL compaction must not rebase after a concurrent write");
    require(!writer_head.empty() && read(guarded / "HEAD") == writer_head &&
            DatasetStore::health(guarded).wal_segments == 3, "stale WAL compaction published changes");
    auto latest = DatasetStore::committed_version(guarded);
    require(DatasetStore::compact_wal_at(guarded, latest, budget) == 1 &&
            DatasetStore::health(guarded).wal_segments == 1 &&
            DatasetStore::open_disk(guarded, budget).ask(parse("ASK { <urn:guard-one> <urn:p> <urn:o> . "
              "<urn:guard-two> <urn:p> <urn:o> . <urn:guard-tail> <urn:p> <urn:o> . }")),
            "verified WAL retry must preserve all committed RDF");
    latest = DatasetStore::committed_version(guarded);
    const auto final_head = read(guarded / "HEAD");
    require(DatasetStore::compact_wal_at(guarded, latest, budget) == 0 &&
            read(guarded / "HEAD") == final_head, "guarded WAL no-op must preserve HEAD");

    const auto before_append = DatasetStore::open_disk(conflict, budget);
    require(while_staged([&] {
        auto tx = DatasetStore::begin_graph_edits(conflict, budget);
        std::istringstream old("<urn:one> <urn:p> <urn:o> .");
        std::istringstream next("<urn:three> <urn:p> <urn:o> .");
        std::istringstream unrelated("<urn:unrelated> <urn:p> <urn:o> .");
        tx.apply("", old, Store::Edit::Delete);
        tx.apply("", next, Store::Edit::Insert);
        tx.apply("<urn:other>", unrelated, Store::Edit::Insert);
        const auto delta = tx.commit();
        require(delta.deleted == 1 && delta.inserted == 2, "concurrent append was acknowledged");
    }, [&] { return DatasetStore::compact_wal(conflict, budget); }) == 1, "rebase a concurrent WAL append");
    const auto reopened = DatasetStore::open_disk(conflict, budget);
    const auto removed = parse("ASK { <urn:one> <urn:p> <urn:o> }");
    require(DatasetStore::health(conflict).wal_segments == 3 && DatasetStore::verify(conflict) == 2 &&
            before_append.ask(removed) && !reopened.ask(removed) &&
            reopened.ask(parse("ASK { <urn:three> <urn:p> <urn:o> . GRAPH <urn:other> { <urn:unrelated> <urn:p> <urn:o> } }")),
            "ordered suffix and unrelated named-graph append both survive reopen");

    bool rejected = false;
    try {
        while_staged([&] { DatasetStore::checkpoint(conflict, budget); },
                     [&] { return DatasetStore::compact_wal(conflict, budget); });
    } catch (const std::runtime_error& error) {
        rejected = std::string_view(error.what()).find("staged graph chain changed") != std::string_view::npos;
    }
    require(rejected && DatasetStore::health(conflict).wal_segments == 0 &&
            DatasetStore::open_disk(conflict, budget).ask(parse("ASK { <urn:three> <urn:p> <urn:o> }")),
            "WAL-only staging rejects a structurally replaced base");

    append("<urn:four> <urn:p> <urn:o> .");
    append("<urn:five> <urn:p> <urn:o> .");
    bool capped = false;
    try {
        while_staged([&] {
            for (unsigned i = 0; i < 257; ++i) {
                const auto row = "<urn:limit:" + std::to_string(i) + "> <urn:p> <urn:o> .";
                append(row.c_str());
            }
        }, [&] { return DatasetStore::compact_wal(conflict, budget); });
    } catch (const std::runtime_error& error) {
        capped = std::string_view(error.what()).find("concurrent WAL tail exceeds bounds") != std::string_view::npos;
    }
    require(capped && DatasetStore::health(conflict).wal_segments == 259 &&
            DatasetStore::open_disk(conflict, budget).ask(parse("ASK { <urn:limit:256> <urn:p> <urn:o> }")),
            "append cap rejects the candidate without discarding acknowledged writes");

    const auto yielding = temp.path / "yielding";
    DatasetStore::create(yielding, Dataset(Store{}));
    const auto write_one = [&](std::string_view row) {
        auto txn = DatasetStore::begin_graph_edits(yielding, budget);
        std::istringstream input{std::string(row)};
        txn.apply("", input, Store::Edit::Insert);
        require(txn.commit().inserted == 1, "yield fixture acknowledged write");
    };
    write_one("<urn:yield:first> <urn:p> <urn:o> .");
    write_one("<urn:yield:second> <urn:p> <urn:o> .");
    const auto original_head = read(yielding / "HEAD");
    std::optional<DatasetStore::Transaction> in_flight;
    const auto deferred = while_staged([&] {
        in_flight.emplace(DatasetStore::begin(yielding));
        std::istringstream update("INSERT DATA { <urn:yield:writer> <urn:p> <urn:o> }");
        in_flight->apply_sparql(update);
    }, [&] { return DatasetStore::try_compact_wal(yielding, budget); });
    require(!deferred && read(yielding / "HEAD") == original_head &&
            DatasetStore::health(yielding).wal_segments == 2, "yield keeps catalog and WAL untouched");
    require(in_flight->commit().inserted == 1, "online WAL maintenance did not invalidate in-flight update");
    const auto committed_head = read(yielding / "HEAD");
    crash_at(RecoveryStage::DatasetBeforePublish, [&] { DatasetStore::try_compact_wal(yielding, budget); });
    require(read(yielding / "HEAD") == committed_head &&
            DatasetStore::health(yielding).wal_segments == 3, "pre-publish crash preserves writer and old WAL");
    write_one("<urn:yield:after-crash> <urn:p> <urn:o> .");
    // A read-only pinned view is not a writer and must not force deferral.
    const auto pinned_read = DatasetStore::open_disk(yielding, budget);
    require(DatasetStore::try_compact_wal(yielding, budget) == 1 &&
            DatasetStore::try_compact_wal(yielding, budget) == 0 &&
            DatasetStore::health(yielding).wal_segments == 1 &&
            DatasetStore::verify(yielding) == 1, "quiet retry makes progress after the crash");
    const auto both = parse("ASK { <urn:yield:writer> <urn:p> <urn:o> ."
                            " <urn:yield:after-crash> <urn:p> <urn:o> }");
    require(pinned_read.ask(both) && DatasetStore::open_disk(yielding, budget).ask(both),
            "old pinned views and reopened data retain acknowledged writes");

    // A publication retry must retain the staged net WAL, release both
    // gates while waiting for the admitted writer, and revalidate/rebase on
    // its actual committed catalog (unless an exact version was required).
    write_one("<urn:retry:first> <urn:p> <urn:o> .");
    for (const bool fenced : {false, true}) {
        write_one(fenced ? "<urn:retry:fenced> <urn:p> <urn:o> ." :
                           "<urn:retry:open> <urn:p> <urn:o> .");
        const auto pin = DatasetStore::committed_version(yielding);
        std::future<std::string> appended;
        const auto concurrent = [&] {
            auto tx = DatasetStore::begin_graph_edits_at(yielding, pin, budget);
            std::istringstream request(fenced ? "<urn:retry:stale> <urn:p> <urn:o> ." :
                                               "<urn:retry:tail> <urn:p> <urn:o> .");
            tx.apply("", request, Store::Edit::Insert);
            appended = std::async(std::launch::async, [&, tx=std::move(tx)]() mutable {
                // Keep the shared writer reservation through the retry loop.
                std::this_thread::sleep_for(std::chrono::milliseconds(30));
                const auto receipt = tx.commit_with_receipt();
                require(receipt.changes.inserted == 1, "publication retry admits the waiting writer");
                return receipt.committed_version;
            });
        };
        const auto compact = [&] {
            return DatasetStore::compact_wal_with_receipt(yielding, 2, budget, true,
                fenced ? std::optional<std::string_view>(pin) : std::nullopt, std::nullopt,
                std::stop_token{}, std::chrono::milliseconds(1000));
        };
        if (fenced) {
            require_error<triplebit::StaleDatasetVersion>([&] { (void)while_staged(concurrent, compact); },
                "retry must not silently refresh an exact version");
            require(DatasetStore::committed_version(yielding) == appended.get(),
                    "fenced retry must retain the writer catalog");
        } else {
            const auto result = while_staged(concurrent, compact);
            const auto writer = appended.get();
            require(result && result->captured_version == pin && result->previous_version == writer &&
                    result->preserved_tail_segments == 1 && result->compacted_graphs == 1,
                    "retry must publish from original stage and retain the appended tail");
        }
    }
    require(DatasetStore::verify(yielding) == 1 &&
            DatasetStore::open_disk(yielding, budget).ask(parse("ASK { <urn:retry:tail> <urn:p> <urn:o> . "
                "<urn:retry:stale> <urn:p> <urn:o> }")), "publication retry preserves both acknowledged writers");

    const auto large = temp.path / "large";
    DatasetStore::create(large, Dataset(Store{}));
    for (unsigned pass : {0U, 1U}) {
        auto txn = DatasetStore::begin_graph_edits(large, 64 * 1024 * 1024);
        std::ostringstream rows;
        for (unsigned i = 0; i < 55; ++i)
            rows << "<urn:s:" << pass << ':' << i << "> <urn:p> \"" << std::string(12000, 'x') << "\" .\n";
        std::istringstream input(rows.str());
        txn.apply("", input, Store::Edit::Insert);
        require(txn.commit().inserted == 55, "large net WAL fixture is durable");
    }
    const auto before_large = read(large / "HEAD");
    require_error([&] { DatasetStore::compact_wal(large, 64 * 1024 * 1024); },
                  "WAL-only mode rejects output beyond its lock-held write bound");
    require(read(large / "HEAD") == before_large && DatasetStore::health(large).wal_segments == 2 &&
            DatasetStore::verify(large) == 1, "large WAL refusal leaves original catalog intact");
}

void managed_replay_cache_colliding_terms() {
    using triplebit::Id;
    using triplebit::detail::ReplayTermCache;
    std::array<std::vector<std::string>, 32> buckets;
    const auto remember = [](ReplayTermCache& cache, const std::string& term, Id id, bool paired) {
        auto* slot = cache.slot(term, paired);
        require(slot && !slot->matches(term), "expected uncached replay term");
        std::copy(term.begin(), term.end(), slot->key.begin());
        slot->length = term.size();
        slot->id = id;
    };
    const auto lookup = [](ReplayTermCache& cache, const std::string& term, bool paired) -> Id {
        const auto* slot = cache.slot(term, paired);
        return slot && slot->matches(term) ? slot->id : 0;
    };
    // Generate a collision on this implementation's own std::hash.
    for (unsigned i = 0; i < 97; ++i) {
        auto term = "<urn:wal:cache:" + std::to_string(i) + ">";
        auto& bucket = buckets[std::hash<std::string_view>{}(term) % buckets.size()];
        bucket.push_back(std::move(term));
        if (bucket.size() < 3) continue;
        const auto& a = bucket[0];
        const auto& b = bucket[1];
        const auto& c = bucket[2];
        ReplayTermCache managed;
        remember(managed, a, 11, true);
        remember(managed, b, 17, true);
        require(lookup(managed, a, true) == 11 && lookup(managed, b, true) == 17,
                "managed replay cache must keep two colliding exact IDs");
        require(lookup(managed, a, true) == 11, "most recently used way should survive");
        remember(managed, c, 23, true);
        require(lookup(managed, c, true) == 23 && lookup(managed, a, true) == 11 &&
                    lookup(managed, b, true) == 0,
                "a third colliding replay term must evict only the less recent way");

        ReplayTermCache standalone;
        remember(standalone, a, 11, false);
        remember(standalone, b, 17, false);
        require(lookup(standalone, a, false) == 0 && lookup(standalone, b, false) == 17,
                "standalone replay retains original direct placement");
        require(!managed.slot(std::string(97, 'x'), true) &&
                    !standalone.slot(std::string(97, 'x'), false),
                "long replay terms must use the checked fallback");
        ReplayTermCache another;
        require(lookup(another, a, true) == 0, "replay caches are never shared across views");
        // The managed writer's global LRU keeps a recurrent base vocabulary
        // even when every term collides in the earlier two-way placement.
        ReplayTermCache writer;
        std::vector<std::string> hot;
        for (unsigned i = 0; hot.size() < 24 && i < 4096; ++i) {
            auto term = "<urn:managed:writer:hot:" + std::to_string(i) + ">";
            if (std::hash<std::string_view>{}(term) % 16 == 0) hot.push_back(std::move(term));
        }
        require(hot.size() == 24, "construct a colliding writer hot set");
        const auto remember_writer = [&](const std::string& term, Id id) {
            auto* slot = writer.managed_writer_slot(term);
            require(slot && !slot->matches(term), "expected writer cache miss");
            std::copy(term.begin(), term.end(), slot->key.begin());
            slot->length = term.size();
            slot->id = id;
        };
        for (std::size_t i = 0; i < hot.size(); ++i)
            remember_writer(hot[i], static_cast<Id>(i+1));
        for (unsigned round = 0; round < 256; ++round) {
            remember_writer("<urn:managed:writer:novel:" + std::to_string(round) + ">", round+100);
            for (std::size_t i = 0; i < hot.size(); ++i) {
                auto* slot = writer.managed_writer_slot(hot[i]);
                require(slot && slot->matches(hot[i]) && slot->id == i+1,
                        "the exact colliding hot vocabulary survives a stream of new terms");
            }
        }
        require(!writer.managed_writer_slot(std::string(97, 'x')), "long managed writer terms use checked lookup");
        ReplayTermCache writer_fresh;
        require(!writer_fresh.managed_writer_slot(hot.front())->matches(hot.front()),
                "managed writer LRU never survives its replay");
        std::cout << "Managed WAL replay preserves two colliding terms, bounded eviction and fallback\n";
        return;
    }
    throw std::runtime_error("could not construct three replay terms in one cache bucket");
}

void indexed_managed_writer_lru_matches_reference() {
    using triplebit::Id;
    using triplebit::detail::ReplayTermCache;
    ReplayTermCache cache;
    std::list<std::pair<std::string, Id>> model;
    std::vector<std::string> keys;
    for (unsigned i=0; i<512; ++i) keys.push_back("<urn:replay:cache:model:"+std::to_string(i)+">");
    std::mt19937 random(1024);
    for (unsigned i=0; i<100000; ++i) {
        const auto k = random()%keys.size();
        const auto& key = keys[k];
        const auto id = static_cast<Id>(k+1);
        auto pos = std::find_if(model.begin(), model.end(), [&](const auto& entry) { return entry.first == key; });
        auto* slot = cache.managed_writer_slot(key);
        const bool hit = pos != model.end();
        require(slot && slot->matches(key) == hit, "indexed cache exact LRU hit/miss matches model");
        if (hit) {
            require(slot->id == id, "indexed cache exact lexical ID");
            model.erase(pos);
        } else {
            std::copy(key.begin(),key.end(),slot->key.begin());
            slot->length = key.size();
            slot->id = id;
            if (model.size() == 32) model.pop_back();
        }
        model.emplace_front(key,id);
    }
    auto* legacy = cache.slot("legacy", false);
    require(legacy && !legacy->matches("legacy"), "legacy transition starts a new cache");
    std::copy_n("legacy",6,legacy->key.begin());
    legacy->length=6;
    legacy->id=1;
    auto* fresh=cache.managed_writer_slot("legacy");
    require(fresh && !fresh->matches("legacy"), "managed transition invalidates the legacy entry and index");
    require(!cache.managed_writer_slot(std::string(97,'x')), "indexed long term fallback");
    std::cout << "Indexed writer cache matches 100000 exact LRU reference operations and mode transitions\n";
}

void managed_disk_replay_reuses_exact_term_ids() {
    using namespace triplebit;
    constexpr std::size_t budget = 256 * 1024;
    const TempDirectory temp;
    const auto root = temp.path / "dataset";
    const std::string long_term = "<urn:" + std::string(120, 'x') + ">";
    const auto row = [&](const std::string& object) { return "<urn:marker> <urn:p> " + object + " .\n"; };
    std::string base = row(long_term);
    for (unsigned i = 0; i < 128; ++i) {
        base += "<urn:seed:" + std::to_string(i) + "> <urn:p> <urn:dict:" + std::to_string(i) + "> .\n";
    }
    DatasetStore::create(root, Dataset(build(base)));
    const auto pinned = DatasetStore::open_disk(root, budget);
    auto previous = long_term;
    std::optional<Dataset> intermediate;
    std::string intermediate_term;
    // More distinct spellings than cache slots; old/new terms alternate with
    // reused endpoints and a spelling that does not fit in the cache.
    for (unsigned i = 0; i < 75; ++i) {
        const auto next = i == 74 ? long_term :
            i == 1 ? std::string(R"("L\"ine\n\u4e2d"@en)") :
            i == 3 ? std::string(R"("42"^^<http://www.w3.org/2001/XMLSchema#integer>)") :
            (i % 2 == 0 ? "<urn:dict:" : "<urn:marker:") + std::to_string(i) + ">";
        auto tx = DatasetStore::begin_graph_edits(root, budget);
        std::istringstream deletion(row(previous)), insertion(row(next));
        tx.apply("", deletion, Store::Edit::Delete);
        tx.apply("", insertion, Store::Edit::Insert);
        const auto delta = tx.commit();
        require(delta.deleted == 1 && delta.inserted == 1, "WAL replay resolves exact terms");
        previous = next;
        if (i == 33) {
            intermediate = DatasetStore::open_disk(root, budget);
            intermediate_term = next;
            require(intermediate->ask(parse("ASK { <urn:marker> <urn:p> " + next + " }")),
                    "intermediate replay resolves exact spelling");
        }
    }
    const auto query = parse("ASK { <urn:marker> <urn:p> " + long_term + " }");
    const auto old = parse("ASK { <urn:marker> <urn:p> <urn:marker:73> }");
    std::stop_source cancelled;
    cancelled.request_stop();
    bool stopped = false;
    try {
        DatasetStore::open_disk(root, budget, cancelled.get_token());
    } catch (const std::runtime_error& error) {
        stopped = std::string_view(error.what()) == "query cancelled";
    }
    require(stopped, "pre-cancelled managed read cannot open a committed view");
    const auto reopened = DatasetStore::open_disk(root, budget);
    require(pinned.ask(query) && reopened.ask(query) && !reopened.ask(old) &&
            DatasetStore::verify(root) == 1 && dataset_contents(reopened) == dataset_contents(Dataset(build(base))),
            "long terms, checked lexical hits and misses, and pinned readers preserve exact state");
    require(intermediate && intermediate->ask(parse("ASK { <urn:marker> <urn:p> " + intermediate_term + " }")) &&
            !intermediate->ask(query) && !reopened.ask(parse("ASK { <urn:marker> <urn:p> " + intermediate_term + " }")),
            "intermediate pinned WAL dictionary retains distinct lexical state across later commits");
    for (const auto& entry : std::filesystem::directory_iterator(root)) {
        if (entry.path().extension() != ".tb") continue;
        const auto snapshot = read(entry.path());
        auto damaged = snapshot;
        const auto footer = snapshot.size() - 124;
        const auto field = [&](std::size_t at) {
            std::uint64_t result = 0;
            for (unsigned byte = 0; byte < 8; ++byte)
                result |= std::uint64_t{static_cast<unsigned char>(snapshot.at(at + byte))} << (8 * byte);
            return result;
        };
        const auto lexical = field(footer + 32);
        const auto length = field(footer + 40);
        require(length > 1, "managed snapshot has a lexical index to probe");
        // Every lookup starts at this midpoint. Even if a prior request
        // checked this probe, a fresh replay must recheck its record CRC.
        damaged.at(lexical + (length / 2) * 12 + 11) ^= 1;
        write(entry.path(), damaged);
        require_error([&] { DatasetStore::open_disk(root, budget); },
                      "lexical probe cache never bypasses a new view's record checksum");
        write(entry.path(), snapshot);
    }
    for (const auto& entry : std::filesystem::directory_iterator(root)) {
        if (entry.path().extension() != ".txn") continue;
        auto payload = read(entry.path());
        require(!payload.empty(), "managed WAL fixture has bytes to corrupt");
        payload.back() ^= 1;
        write(entry.path(), payload);
        require_error([&] { DatasetStore::open_disk(root, budget); }, "cached replay still validates every WAL checksum");
        const auto before = read(root / "HEAD");
        require_error([&] {
            auto tx = DatasetStore::begin_graph_edits(root, budget);
            std::istringstream input(row("<urn:should-not-publish>"));
            tx.apply("", input, Store::Edit::Insert);
            tx.commit();
        }, "managed writer rejects corrupt WAL before staging");
        require(read(root / "HEAD") == before, "corrupt managed replay must not publish HEAD");
        return;
    }
    require(false, "expected managed WAL segment");
}

void managed_checkpoint_rebound_tail_recovers() {
    using namespace triplebit;
    using detail::RecoveryStage;
    using Phase = DatasetStore::CheckpointProgress::Phase;
    for (const bool grouped : {false, true}) {
        for (const auto stage : {RecoveryStage::DatasetBeforePublish, RecoveryStage::DatasetPublished}) {
            const TempDirectory temp;
            const auto root = temp.path / "dataset";
            DatasetStore::create(root, Dataset(build("<urn:original> <urn:p> <urn:value> .")));
            auto change = [&](Store::Edit op, const char* data) {
                auto tx = DatasetStore::begin_graph_edits(root, 1024 * 1024);
                std::istringstream triples(data);
                tx.apply("", triples, op);
                return tx.commit();
            };
            require(change(Store::Edit::Insert, "<urn:prefix> <urn:p> <urn:value> .").inserted == 1,
                    "crash fixture begins with a compactable prefix");
            const auto pinned = DatasetStore::open_disk(root, 1024 * 1024);
            crash_at(stage, [&] {
                bool appended = false;
                DatasetStore::checkpoint(root, 1024 * 1024, [&](const auto& event) {
                    if (event.phase != Phase::GraphStaged || appended) return;
                    const auto hook = detail::recovery_test_hook;
                    detail::recovery_test_hook = nullptr;
                    try {
                        if (grouped) {
                            constexpr auto marker = "<urn:rebound-marker> <urn:p> <urn:value> .";
                            for (unsigned i = 0; i < 16; ++i) {
                                require(change(Store::Edit::Insert, marker).inserted == 1 &&
                                        change(Store::Edit::Delete, marker).deleted == 1,
                                        "grouped WAL fixture preserves alternating committed edits");
                            }
                        }
                        appended = change(Store::Edit::Delete, "<urn:original> <urn:p> <urn:value> .").deleted == 1;
                    } catch (...) {
                        detail::recovery_test_hook = hook;
                        throw;
                    }
                    detail::recovery_test_hook = hook;
                });
            });
            const auto original = parse("ASK { <urn:original> <urn:p> <urn:value> }");
            const auto prefix = parse("ASK { <urn:prefix> <urn:p> <urn:value> }");
            const auto reopened = DatasetStore::open_disk(root, 1024 * 1024);
            const auto marker = parse("ASK { <urn:rebound-marker> <urn:p> <urn:value> }");
            require(pinned.ask(original) && reopened.ask(prefix) && !reopened.ask(original) && !reopened.ask(marker),
                    "acknowledged deletion survives either checkpoint publication boundary");
            require(DatasetStore::health(root).wal_segments ==
                        (stage == RecoveryStage::DatasetBeforePublish ? (grouped ? 34U : 2U) : 1U),
                    "HEAD selects the entire old WAL or the correctly rebound suffix");
            DatasetStore::vacuum(root);
            const auto after_vacuum = DatasetStore::open_disk(root, 1024 * 1024);
            require(pinned.ask(original) && after_vacuum.ask(prefix) && !after_vacuum.ask(original),
                    "vacuum preserves both the live rebound WAL and the pinned reader");
        }
    }
}

void clear_named_graph() {
    using triplebit::Dataset;
    using triplebit::Store;
    const TempDirectory temp;
    const auto target = temp.path / "target.tb";
    const auto source = temp.path / "source.tb";
    build("<urn:a> <urn:p> <urn:b> .").save(source);
    Dataset sources(Store{});
    sources.add_graph("<urn:source>", Store::open(source));

    for (const auto budget : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        build("_:a <urn:p> <urn:b> .").save(target);
        const auto base = read(target);
        auto tx = budget ? Store::begin_disk(target, budget) : Store::begin(target);
        std::istringstream request(
            "PREFIX ex: <urn:> INSERT DATA { GRAPH ex:target { <urn:new> <urn:p> <urn:b> } }; "
            "CLEAR GRAPH ex:target; CLEAR SILENT GRAPH ex:target; "
            "INSERT DATA { GRAPH ex:target { <urn:kept> <urn:p> <urn:b> } }");
        const auto changed = tx.apply_sparql_to_graph(request, "<urn:target>", sources);
        require(changed.deleted == 2 && changed.inserted == 2 && Store::open(target).size() == 1 &&
                tx.view().ask(parse("ASK { <urn:kept> <urn:p> <urn:b> }")),
                "named CLEAR deletes staged and committed triples, including blank nodes");
        tx.commit();
        const auto saved = Store::open(target);
        require(read(target) == base && saved.size() == 1 &&
                saved.ask(parse("ASK { <urn:kept> <urn:p> <urn:b> }")) && Store::open(source).size() == 1,
                "named CLEAR publishes only the target WAL");

        for (const auto* invalid : {"CLEAR GRAPH <urn:source>", "CLEAR SILENT GRAPH <urn:source>",
                                    "CLEAR GRAPH ?g", "CLEAR NAMED", "CLEAR ALL", "DROP GRAPH <urn:target>"}) {
            auto failed = budget ? Store::begin_disk(target, budget) : Store::begin(target);
            std::istringstream bad(std::string("CLEAR GRAPH <urn:target>; ") + invalid);
            bool rejected = false;
            try { failed.apply_sparql_to_graph(bad, "<urn:target>", sources); }
            catch (const std::invalid_argument&) { rejected = true; }
            catch (const std::runtime_error&) { rejected = true; }
            require(rejected, "unsupported graph clearing scope is rejected");
            bool closed = false;
            try { failed.commit(); }
            catch (const std::logic_error&) { closed = true; }
            require(closed && Store::open(target).size() == 1, "invalid named CLEAR aborts the transaction");
        }
    }
}

void bounded_sparql_updates() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "bounded-sparql.tb";
    constexpr std::size_t budget = 256 * 1024;
    std::ostringstream data;
    for (int i = 0; i < 15000; ++i) data << "<urn:s:" << i << "> <urn:p> <urn:hub> .\n";
    build(data.str()).save(path);
    require(std::filesystem::file_size(path) > budget, "SPARQL Update fixture exceeds its workspace");
    const auto base = read(path);
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto raw = parse("ASK { <urn:raw> <urn:p> <urn:hub> }");
    const auto moved = parse("ASK { <urn:raw> <urn:new> <urn:hub> }");
    const auto summary = parse("ASK { <urn:summary> <urn:q> <urn:hub> }");
    auto transaction = Store::begin_disk(path, budget);
    std::istringstream input("<urn:raw> <urn:p> <urn:hub> .");
    transaction.apply(input, Store::Edit::Insert);
    std::istringstream request(
        "INSERT { <urn:summary> <urn:q> ?o } WHERE { ?s <urn:p> ?o }; "
        "DELETE { ?s <urn:p> ?o } INSERT { ?s <urn:new> ?o } "
        "WHERE { VALUES ?s { <urn:raw> } ?s <urn:p> ?o FILTER(?o = <urn:hub>) }; "
        "INSERT DATA { <urn:temp> <urn:p> <urn:hub> }; DELETE DATA { <urn:temp> <urn:p> <urn:hub> }");
    const auto changes = transaction.apply_sparql(request);
    const auto staged = transaction.view();
    require(changes.inserted == 3 && changes.deleted == 2 && staged.ask(summary) && staged.ask(moved) &&
            !staged.ask(raw) && !Store::open_disk(path, budget).ask(summary),
            "bounded SPARQL stages large template output and reads its own writes");
    require(transaction.commit().inserted == 4 && read(path) == base &&
            run(Store::open_disk(path, budget), all) == run(Store::open(path), all),
            "bounded SPARQL publishes an ordinary WAL readable by both modes");

    auto failed = Store::begin_disk(path, budget);
    std::istringstream clear_all("INSERT DATA { <urn:abort> <urn:p> <urn:o> }; CLEAR DEFAULT");
    const auto cleared = failed.apply_sparql(clear_all);
    require(cleared.inserted == 1 && cleared.deleted == 15003 && failed.view().size() == 0,
            "bounded CLEAR stages all deletions in a spilled overlay");
    std::istringstream oversized("# " + std::string(budget, 'x') + "\nCLEAR DEFAULT");
    require_error([&] { failed.apply_sparql(oversized); }, "oversized request aborts a transaction after spill");
    bool closed = false;
    try {
        failed.commit();
    } catch (const std::logic_error&) {
        closed = true;
    }
    require(closed && Store::open_disk(path, budget).size() == 15002 && read(path) == base,
            "budget failure in a later operation publishes none of the transaction");
    std::istringstream too_large_request("# " + std::string(budget, 'x') + "\nCLEAR DEFAULT");
    require_error([&] { Store::sparql_update(path, too_large_request, budget); }, "bounded parser rejects oversized input");

    const auto small = temp.path / "small-sparql.tb";
    build("<urn:a> <urn:p> <urn:b> .\n<urn:c> <urn:p> <urn:d> .").save(small);
    std::istringstream blanks("INSERT { _:x <urn:p> ?o ; <urn:q> ?o } WHERE { ?s <urn:p> ?o }");
    require(Store::sparql_update(small, blanks, budget).inserted == 4 &&
            run(Store::open_disk(small, budget), parse("SELECT ?s { ?s <urn:p> ?o ; <urn:q> ?o }")).size() == 2,
            "disk staging shares blank labels within each solution and allocates them freshly across solutions");
    std::istringstream clear("DROP SILENT DEFAULT");
    require(Store::sparql_update(small, clear, budget).deleted == 6 && Store::verify(small) == 0,
            "bounded DROP DEFAULT clears a graph that fits the change budget");
}

void snapshot_versions() {
    TempDirectory temp;
    const auto path = temp.path / "graph.tb";
    // Generated by the v1 writer from <urn:a> and <urn:c> pointing to <urn:b>.
    write(path, hex_bytes(
        "5452495042495401040000000100000007000000000000003c75726e3a61"
        "3e07000000000000003c75726e3a703e07000000000000003c75726e3a62"
        "3e07000000000000003c75726e3a633e0200000002000000000000000400"
        "000001840481b08786e3"));
    const auto legacy = triplebit::Store::open(path);
    const auto incoming = parse("SELECT ?s { ?s <urn:p> <urn:b> }");
    const Rows expected{{"<urn:a>"}, {"<urn:c>"}};
    require(run(legacy, incoming) == expected, "v1 inbound lookup");
    legacy.save(path);
    require(read(path).starts_with("TRIPLEBIT\x05"), "v1 snapshot upgrades on save");
    require(run(triplebit::Store::open(path), incoming) == expected, "v5 inbound lookup");

    write(path, hex_bytes(
        "5452495042495402040000000100000007000000000000003c75726e3a61"
        "3e07000000000000003c75726e3a703e07000000000000003c75726e3a62"
        "3e07000000000000003c75726e3a633e0200000002000000000000000400"
        "0000018404810400000083038302997b6640"));
    require(run(triplebit::Store::open(path), incoming) == expected, "v2 inbound lookup");

    // A v3 snapshot written before the branding change has the original signature.
    const auto legacy_v3 = hex_bytes(
        "545249504249540304000000010000000000000000073c75726e3a613e00"
        "073c75726e3a703e00073c75726e3a623e00073c75726e3a633e02000000"
        "0200000000000000040000000184048104000000830383020c9f4a0a");
    write(path, legacy_v3);
    require(run(triplebit::Store::open(path), incoming) == expected, "legacy v3 inbound lookup");
    std::istringstream no_change("<urn:a> <urn:p> <urn:b> .");
    require(triplebit::Store::edit_snapshot(path, no_change, triplebit::Store::Edit::Insert) == 0 &&
            read(path) == legacy_v3, "no-op edit preserves the legacy snapshot");
    std::istringstream addition("<urn:d> <urn:p> <urn:b> .");
    require(triplebit::Store::edit_snapshot(path, addition, triplebit::Store::Edit::Insert) == 1 &&
            read(path) == legacy_v3, "effective edit preserves the base snapshot");
    require(run(triplebit::Store::open(path), incoming) ==
            Rows{{"<urn:a>"}, {"<urn:c>"}, {"<urn:d>"}}, "WAL replays on a legacy snapshot");
    triplebit::Store::checkpoint(path);
    require(read(path).starts_with("TRIPLEBIT\x05"), "checkpoint upgrades legacy formats");

    // Valid CRC and ordering, but OS encodes a different subject for the second edge.
    write(path, hex_bytes(
        "5452495042495402040000000100000007000000000000003c75726e3a61"
        "3e07000000000000003c75726e3a703e07000000000000003c75726e3a62"
        "3e07000000000000003c75726e3a633e0200000002000000000000000400"
        "0000018404810400000083038300b51a68ae"));
    require_error([&] { triplebit::Store::open(path); }, "inconsistent dual directions rejected");
}

void canonical_identity_and_backup() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto db = temp.path / "live.tb";
    const auto archive = temp.path / "backup.tb";
    const auto copied_archive = temp.path / "moved-backup.tb";
    const auto restored = temp.path / "restored.tb";
    const auto moved = temp.path / "moved-live.tb";
    const auto fixture = temp.path / "old-v3.tb";
    const std::string xsd = "<http://www.w3.org/2001/XMLSchema#";
    const auto typed = [&](std::string_view value, std::string_view type) {
        return "\"" + std::string(value) + "\"^^" + xsd + std::string(type) + ">";
    };
    const auto build_input = "<urn:s> <urn:p> \"hello\" .\n<urn:s> <urn:p> " + typed("hello", "string") +
        " .\n<urn:s> <urn:p> \"h\\u0065llo\" .\n<urn:s> <urn:p> \"bonjour\"@FR .\n"
        "<urn:s> <urn:p> \"bonjour\"@fr .\n<urn:s> <urn:n> " + typed("01", "integer") +
        " .\n<urn:s> <urn:n> " + typed("1", "integer") + " .\n<urn:\\u0073> <urn:i> <urn:o> .\n";
    const auto in_memory = build(build_input);
    require(in_memory.size() == 5, "string aliases deduplicate while numeric lexical identities remain distinct");
    in_memory.save(db);
    const auto typed_match = parse("ASK { <urn:s> <urn:p> " + typed("hello", "string") + " }");
    const auto join = parse("SELECT DISTINCT ?o { <urn:s> <urn:p> ?o . <urn:s> <urn:p> ?o }");
    const auto same = parse("ASK { <urn:s> <urn:p> ?o FILTER(sameTerm(?o, " + typed("hello", "string") + ")) }");
    for (const auto& opened : {Store::open(db), Store::open_disk(db, 1024 * 1024)}) {
        require(opened.ask(typed_match) && opened.ask(same) && run(opened, join).size() == 2,
                "lookup and expression equality agree across execution paths");
        require(opened.ask(parse("ASK { <urn:s> <urn:i> <urn:o> }")), "escaped IRIs share their identity");
    }
    const auto profile = Store::open(db).profile(
        parse("SELECT ?o { <urn:s> <urn:p> ?o . <urn:s> <urn:i> <urn:o> FILTER(isLiteral(?o)) }"),
        [](const auto&) {});
    require(profile.bgp_subplans == 1 && profile.bgp_rows == 2 && profile.output_rows == 2,
            "advanced operators reuse an optimized basic graph pattern");
    std::istringstream deletion("<urn:s> <urn:p> " + typed("hello", "string") + " .");
    require(Store::edit_snapshot(db, deletion, Store::Edit::Delete) == 1, "delete resolves lexical aliases");
    std::istringstream update("INSERT DATA { <urn:s> <urn:q> \"new\" }");
    require(Store::sparql_update(db, update).inserted == 1 && Store::verify(db) == 5, "verify validates base and committed WAL");
    const auto old = Store::open(db);
    std::filesystem::copy_file(db, moved);
    std::filesystem::copy(db.string() + ".wal", moved.string() + ".wal", std::filesystem::copy_options::recursive);
    require(Store::verify(moved) == 5 && Store::open(moved).ask(parse("ASK { <urn:s> <urn:q> \"new\" }")),
            "v5 WAL belongs to a persistent identity even after inode changes");
    std::filesystem::path tail;
    for (const auto& entry : std::filesystem::directory_iterator(moved.string() + ".wal")) {
        if (entry.path().filename().string().ends_with(".2.txn")) tail = entry.path();
    }
    require(!tail.empty() && std::filesystem::remove(tail), "test removes committed WAL tail");
    require_error([&] { Store::verify(moved); }, "WAL head detects a missing tail");
    require_error([&] { Store::open_disk(moved, 1024 * 1024); }, "disk reader rejects a missing commit");
    Store::backup(db, archive);
    std::filesystem::copy_file(archive, copied_archive);
    Store::restore(copied_archive, restored);
    require(Store::verify(restored) == 5 && Store::open(restored).ask(parse("ASK { <urn:s> <urn:q> \"new\" }")),
            "portable backup carries committed state and restores with a fresh identity");
    require_error([&] { Store::restore(copied_archive, restored); }, "restore will not replace an existing database");
    require_error([&] { Store::restore(db, temp.path / "not-backup.tb"); }, "live snapshots are not restore archives");
    auto damaged = read(copied_archive);
    damaged[damaged.size() - 125] ^= 1;
    write(copied_archive, damaged);
    require_error([&] { Store::restore(copied_archive, temp.path / "damaged.tb"); },
                  "restore detects a corrupt disk index record");
    auto orphan_name = tail.filename().string();
    orphan_name.replace(orphan_name.size() - 6, 6, ".3.txn");
    write(std::filesystem::path(db.string() + ".wal") / orphan_name, "unpublished segment");
    require(Store::verify(db) == 5, "a renamed segment is invisible before commit head publication");
    std::istringstream later("<urn:s> <urn:r> <urn:o> .");
    require(Store::edit_snapshot(db, later, Store::Edit::Insert) == 1 && Store::verify(db) == 6,
            "a subsequent writer replaces an unpublished segment");
    Store::checkpoint(db);
    require(Store::verify(db) == old.size() + 1 && old.size() == 5, "checkpoint preserves committed results and pinned readers");

    // Historical v3 bytes contain both a plain string and its typed alias.
    write(fixture, hex_bytes(
        "545249504c454249540304000000010000000000000000073c75726e3a733e00073c75726e3a703e"
        "00072268656c6c6f2200322268656c6c6f225e5e3c687474703a2f2f7777772e77332e6f72672f323030312f"
        "584d4c536368656d6123737472696e673e02000000020000000000000004000000018401860400000083038405187c31fc"));
    require(Store::open(fixture).size() == 1 && Store::open(fixture).ask(typed_match), "legacy aliases collapse on eager load");
    std::istringstream remove_legacy("<urn:s> <urn:p> \"hello\" .");
    require(Store::edit_snapshot(fixture, remove_legacy, Store::Edit::Delete) == 1 && Store::open(fixture).size() == 0,
            "legacy base can replay canonical edits before upgrade");
}

void fitted_chunks() {
    TempDirectory temp;
    const auto path = temp.path / "fitted.tb";
    std::ostringstream data;
    for (int i = 0; i < 12300; ++i) {
        data << "<n" << i << "> <p> <hub> .\n";
        if (i % 4 == 0) data << "<hub> <p> <n" << i << "> .\n";
    }
    const auto check = [](const triplebit::Store& store) {
        require(run(store, parse("SELECT * { ?s <p> <hub> }")).size() == 12300,
                "fitted OS bounds cover duplicate keys across segments");
        require(run(store, parse("SELECT * { <hub> <p> ?o }")).size() == 3075,
                "fitted SO bounds cover duplicate keys across chunks");
        for (int i = 0; i < 12300; i += 47) {
            const auto node = "<n" + std::to_string(i) + ">";
            require(run(store, parse("SELECT * { " + node + " <p> ?o }")) == Rows{{"<hub>"}},
                    "fitted SO point lookup");
            const auto expected = i % 4 == 0 ? Rows{{"<hub>"}} : Rows{};
            require(run(store, parse("SELECT * { ?s <p> " + node + " }")) == expected,
                    "fitted OS point lookup");
        }
    };
    const auto store = build(data.str());
    check(store);
    store.save(path);
    check(triplebit::Store::open(path));
}

void restart_anchor_range_seeks() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "restart-seeks.tb";
    const std::string hub = "<urn:hub>", p = "<urn:p>", q = "<urn:q>", r = "<urn:r>";
    const auto subject = [](unsigned i) { return "<urn:s:" + std::to_string(10000 + i) + ">"; };
    const auto object = [](unsigned i) { return "<urn:o:" + std::to_string(10000 + i) + ">"; };
    std::ostringstream data;
    std::set<Triple> facts;
    const auto add = [&](const std::string& s, const std::string& pred, const std::string& o) {
        facts.insert({s,pred,o});
        data << s << ' ' << pred << ' ' << o << " .\n";
    };
    for (unsigned i = 0; i < 1200; ++i) {
        // Both SO and OS have repeated keys spanning complete blocks, as
        // well as sparse keys and partially filled final restart intervals.
        // All absent endpoint terms exist; missing exact pairs can still
        // have nonzero per-predicate degrees on both sides.
        add(subject(i),q,object(i));
        if (i % 7 != 0) add(hub,p,object(i));
        if (i % 9 != 0) add(subject(i),p,hub);
        if (i % 7 == 0 || i % 9 == 0) add(subject(i),p,object(i));
        if (i < 7) add(subject(i),r,object(i));
    }
    add(hub,p,object(8)); // duplicate input does not create a second pair
    const auto eager = build(data.str());
    eager.save(path);
    const auto pinned = Store::open_disk(path, 1024 * 1024);
    const auto select = [&](const std::string& text, const auto& view, const auto& expected) {
        const auto query = parse(text);
        require(run(view,query) == reference(expected,query),
                "restart-anchor indexed SELECT agrees with exact triple-set reference");
    };
    const auto ask = [&](const std::string& s, const std::string& pred, const std::string& o,
                         const auto& view, const auto& expected) {
        const auto query = parse("ASK { " + s + ' ' + pred + ' ' + o + " }");
        require(view.ask(query) == expected.contains(Triple{s,pred,o}),
                "restart-anchor exact pair lookup agrees with triple-set membership");
    };
    for (const auto& view : {eager, Store::open(path), pinned}) {
        select("SELECT ?o { " + hub + ' ' + p + " ?o }",view,facts);
        select("SELECT ?s { ?s " + p + ' ' + hub + " }",view,facts);
        for (const unsigned i : {0,1,6,7,8,9,15,16,17,63,64,65,1009,1010,1016,1023,1024,1025,1198,1199}) {
            const auto s=subject(i), o=object(i);
            select("SELECT ?o { " + s + ' ' + p + " ?o }",view,facts);
            select("SELECT ?s { ?s " + p + ' ' + o + " }",view,facts);
            select("SELECT ?p { " + s + " ?p " + o + " }",view,facts);
            ask(s,p,hub,view,facts);
            ask(hub,p,o,view,facts);
            ask(s,p,o,view,facts);
            ask(s,r,o,view,facts);
            // Fully bound pattern probes also gate the result of a BGP.
            select("SELECT ?x { " + s + ' ' + q + " ?x . " + hub + ' ' + p + ' ' + o +
                   " . " + s + ' ' + p + ' ' + hub + " }",view,facts);
            // Bind both endpoints while traversing overlapping predicates.
            select("SELECT ?s { ?s " + q + ' ' + o + " . ?s " + p + ' ' + hub + " }",view,facts);
        }
    }
    std::istringstream remove(hub + ' ' + p + ' ' + object(8) + " .\n");
    std::istringstream append(hub + ' ' + p + ' ' + object(7) + " .\n");
    require(Store::edit_snapshot(path, remove, Store::Edit::Delete) == 1 &&
            Store::edit_snapshot(path, append, Store::Edit::Insert) == 1,
            "restart-anchor fixture creates committed deletes and inserts");
    auto next_facts = facts;
    next_facts.erase({hub,p,object(8)});
    next_facts.insert({hub,p,object(7)});
    const auto current = Store::open_disk(path, 1024 * 1024);
    Store::checkpoint(path);
    const auto checkpointed = Store::open_disk(path, 1024 * 1024);
    for (const auto& view : {current,checkpointed}) {
        ask(hub,p,object(7),view,next_facts);
        ask(hub,p,object(8),view,next_facts);
        select("SELECT ?o { " + hub + ' ' + p + " ?o }",view,next_facts);
    }
    ask(hub,p,object(7),pinned,facts);
    ask(hub,p,object(8),pinned,facts);
    select("SELECT ?o { " + hub + ' ' + p + " ?o }",pinned,facts);

    // A full resident block with 32x32 distinct pairs uses one encoded
    // byte per key and one per delta (all IDs and zigzag deltas <128).
    // One exact point seek needs at most eight anchor comparisons, eight
    // finishing rows, eight rows to check equality and eight to emit it.
    // This bound detects returning to binary searches at arbitrary rows.
    std::ostringstream dense_data;
    for (unsigned s = 0; s < 32; ++s)
        for (unsigned o = 0; o < 32; ++o)
            dense_data << "<urn:n:" << s << "> <urn:p> <urn:n:" << o << "> .\n";
    const auto dense = build(dense_data.str());
    const auto profile = dense.profile_runtime(parse("ASK { <urn:n:13> <urn:p> <urn:n:21> }"), {});
    const auto& probe = profile.patterns.at(0).probe;
    require(profile.output_rows == 1 && probe.rows == 1 && probe.chunks == 1 &&
            probe.decoded_bytes <= 64, "restart-anchor exact seek bounds decoded prep work");
    std::cout << "Restart-anchor SO/OS seeks preserve sparse, skewed and pinned WAL results\n";
}

void edits() {
    using Store = triplebit::Store;
    TempDirectory temp;
    const auto path = temp.path / "graph.tb";
    const auto prefix = "https://example.org/very-long-shared-prefix/";
    const std::string alice = std::string("<") + prefix + "alice>";
    const std::string bob = std::string("<") + prefix + "bob>";
    const std::string carol = std::string("<") + prefix + "carol>";
    const auto old_edge = alice + " <knows> " + bob + " .\n";
    const auto new_edge = alice + " <knows> " + carol + " .\n";
    const auto link = carol + " <worksAt> \"Lab\"@en .\n";
    build(old_edge).save(path);
    const auto before = read(path);
    const auto position = before.find(prefix);
    require(position != std::string::npos && before.find(prefix, position + 1) == std::string::npos,
            "shared IRI prefix is stored once");

    std::istringstream duplicate(old_edge + old_edge);
    require(Store::edit_snapshot(path, duplicate, Store::Edit::Insert) == 0 && read(path) == before,
            "duplicate insertion preserves bytes");
    std::istringstream unknown(new_edge);
    require(Store::edit_snapshot(path, unknown, Store::Edit::Delete) == 0 && read(path) == before,
            "missing deletion preserves bytes");

    std::istringstream deletions(old_edge);
    std::istringstream invalid(link + "<broken>");
    require_error([&] { Store::update_snapshot(path, deletions, invalid); }, "invalid batch rejected");
    require(read(path) == before, "invalid insertion rolls back preceding deletion");

    const auto opened_before_update = Store::open(path);
    const auto reader = opened_before_update;
    std::istringstream remove_old(old_edge + old_edge);
    std::istringstream add_new(new_edge + link + new_edge);
    const auto changes = Store::update_snapshot(path, remove_old, add_new);
    require(changes.deleted == 1 && changes.inserted == 2, "atomic update counts distinct changes");
    require(read(path) == before, "atomic update leaves the complete snapshot untouched");
    const auto updated = Store::open(path);
    require(updated.size() == 2, "update persists correct triple count");
    require(updated.ask(parse("ASK { " + alice + " ?p ?x . ?x <worksAt> \"Lab\"@en }")),
            "updated graph rebuilds indexes and supports traversal");
    require(!updated.ask(parse("ASK { " + alice + " ?p " + bob + " }")), "deleted edge is absent");
    require(reader.ask(parse("ASK { " + alice + " ?p " + bob + " }")),
            "copied read handle retains the original snapshot");

    std::istringstream remove_all(new_edge + link);
    require(Store::edit_snapshot(path, remove_all, Store::Edit::Delete) == 2,
            "delete final predicate buckets");
    require(Store::open(path).size() == 0, "empty updated snapshot reopens");
}

void orphan_wal_cleanup() {
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "orphan.tb";
    const auto wal = temp.path / "orphan.tb.wal";
    const auto orphan = parse("ASK { <urn:orphan> <urn:p> <urn:b> }");
    for (const auto budget : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        build("<urn:a> <urn:p> <urn:b> .").save(path);
        const auto before = read(path);
        const auto stage = [&](const char* triple) {
            std::istringstream input(triple);
            Store::edit_snapshot(path, input, Store::Edit::Insert, budget);
        };
        crash_at(RecoveryStage::WalSegmentSynced, [&] { stage("<urn:orphan> <urn:p> <urn:b> ."); });
        const auto segment = std::filesystem::directory_iterator(wal)->path();
        require(segment.extension() == ".txn" && !Store::open(path).ask(orphan),
                "first unpublished WAL segment is invisible");

        auto damaged = before;
        damaged.at(54) ^= 1;
        write(path, damaged);
        require_error([&] { Store::checkpoint(path, budget); }, "orphan cleanup verifies the base");
        require(std::filesystem::exists(segment), "damaged base prevents orphan removal");
        write(path, before);

        const auto unrelated = wal / "v5-0-0-1.1.txn";
        write(unrelated, "unrelated");
        Store::checkpoint(path, budget);
        require(read(path) == before && !std::filesystem::exists(segment) &&
                std::filesystem::exists(unrelated) && Store::verify(path) == 1,
                "checkpoint removes only unpublished WAL without rewriting the base");

        stage("<urn:committed> <urn:p> <urn:b> .");
        crash_at(RecoveryStage::WalSegmentSynced, [&] { stage("<urn:orphan> <urn:p> <urn:b> ."); });
        Store::checkpoint(path, budget);
        require(Store::verify(path) == 2 && !Store::open(path).ask(orphan) &&
                std::distance(std::filesystem::directory_iterator(wal),
                              std::filesystem::directory_iterator{}) == 1,
                "checkpoint folds committed WAL and removes the unpublished tail");
        std::filesystem::remove(unrelated);
    }
}

void transactions_and_recovery() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "graph.tb";
    const auto wal = temp.path / "graph.tb.wal";
    const auto copy = temp.path / "copy.tb";
    build("<urn:a> <urn:p> <urn:b> .").save(path);
    const auto before = read(path);
    const auto pinned = Store::open(path);
    const auto pinned_disk = Store::open_disk(path, 1024 * 1024);
    const auto old_edge = parse("ASK { <urn:a> <urn:p> <urn:b> }");
    const auto new_edge = parse("ASK { <urn:b> <urn:q> <urn:c> }");

    auto transaction = Store::begin(path);
    auto conflicting = Store::begin(path);
    std::istringstream deletion("<urn:a> <urn:p> <urn:b> .");
    std::istringstream addition("<urn:b> <urn:q> <urn:c> .");
    transaction.apply(deletion, Store::Edit::Delete);
    transaction.apply(addition, Store::Edit::Insert);
    require(!transaction.view().ask(old_edge) && transaction.view().ask(new_edge), "transaction reads its own writes");
    require(Store::open(path).ask(old_edge) && !std::filesystem::exists(wal), "uncommitted transaction stays private");
    const auto result = transaction.commit();
    require(result.inserted == 1 && result.deleted == 1 && read(path) == before, "commit writes only a WAL segment");
    std::istringstream conflict("<urn:c> <urn:q> <urn:a> .");
    conflicting.apply(conflict, Store::Edit::Insert);
    require_error([&] { conflicting.commit(); }, "stale writer cannot commit over a newer transaction");
    const auto visible = Store::open_disk(path, 1024 * 1024);
    require(visible.size() == 1 && !visible.ask(old_edge) && visible.ask(new_edge),
            "bounded disk reader sees insertions and tombstones");
    const auto eager = Store::open(path);
    for (const auto text : {"SELECT * { ?s ?p ?o }", "SELECT * { <urn:b> ?p ?o }",
                            "SELECT * { ?s ?p <urn:c> }", "SELECT * { ?s <urn:q> ?o }"}) {
        const auto query = parse(text);
        require(run(visible, query) == run(eager, query), "disk WAL overlay matches eager recovery");
    }
    require_error([&] { Store::open_disk(path, 65536); }, "WAL overlay respects the memory budget");
    visible.save(copy);
    require(Store::open_disk(copy, 65536).ask(new_edge), "saved disk view includes the WAL overlay");
    require(pinned.ask(old_edge) && pinned_disk.ask(old_edge), "existing readers keep their versions");

    auto rollback = Store::begin(path);
    std::istringstream temporary("<urn:x> <urn:q> <urn:y> .");
    rollback.apply(temporary, Store::Edit::Insert);
    rollback.rollback();
    require(Store::open(path).size() == 1, "rollback does not publish its writes");

    using triplebit::detail::RecoveryStage;
    const auto insert = [&](const char* triple) {
        std::istringstream input(triple);
        Store::edit_snapshot(path, input, Store::Edit::Insert);
    };
    const auto orphan = parse("ASK { <urn:orphan> <urn:r> <urn:d> }");
    crash_at(RecoveryStage::WalSegmentSynced, [&] { insert("<urn:orphan> <urn:r> <urn:d> ."); });
    require(Store::open(path).size() == 1 && !Store::open_disk(path, 1024 * 1024).ask(orphan),
            "a synced transaction segment is invisible before head publication");
    crash_at(RecoveryStage::WalHeadSynced, [&] { insert("<urn:c> <urn:r> <urn:d> ."); });
    require(Store::open(path).size() == 2 && !Store::open_disk(path, 1024 * 1024).ask(orphan) &&
            Store::open_disk(path, 1024 * 1024).ask(parse("ASK { <urn:c> <urn:r> <urn:d> }")),
            "retry supersedes the unpublished segment and recovers the synced commit");

    std::vector<std::pair<std::filesystem::path, std::string>> committed;
    for (const auto& entry : std::filesystem::directory_iterator(wal)) {
        if (entry.path().extension() == ".txn") committed.emplace_back(entry.path(), read(entry.path()));
    }
    require(committed.size() == 2, "one segment per committed transaction");
    std::filesystem::remove(committed.front().first);
    require_error([&] { Store::open(path); }, "eager recovery rejects a missing committed segment");
    require_error([&] { Store::open_disk(path, 1024 * 1024); }, "bounded recovery rejects a missing committed segment");
    require_error([&] { Store::checkpoint(path); }, "checkpoint cannot skip a missing committed segment");
    write(committed.front().first, committed.front().second);
    auto corrupted = committed.front().second;
    corrupted.back() ^= 1;
    write(committed.front().first, corrupted);
    require_error([&] { Store::open(path); }, "corrupt published transaction fails recovery");
    write(committed.front().first, committed.front().second);
    crash_at(RecoveryStage::SnapshotBeforeReplace, [&] { Store::checkpoint(path, 1024 * 1024); });
    require(read(path) == before && Store::open_disk(path, 1024 * 1024).size() == 2,
            "interrupted checkpoint preserves the previous base and its committed WAL");
    crash_at(RecoveryStage::CheckpointPublished, [&] { Store::checkpoint(path); });
    const auto checkpointed = read(path);
    require(checkpointed != before && Store::open_disk(path, 65536).size() == 2 &&
            std::filesystem::exists(committed.front().first),
            "published checkpoint is visible while the previous WAL is still present");
    const auto segment_name = committed.front().first.filename().string();
    const auto database_prefix = segment_name.substr(0, segment_name.rfind('-') + 1);
    const auto future = wal / (database_prefix + "999.head");
    const auto unrelated = wal / "other.txt";
    write(future, "a future generation");
    write(unrelated, "unrelated");
    std::filesystem::remove(committed.front().first);
    Store::checkpoint(path, 65536);
    require(read(path) == checkpointed && std::filesystem::exists(future) &&
            std::filesystem::exists(unrelated) && std::distance(std::filesystem::directory_iterator(wal),
            std::filesystem::directory_iterator{}) == 2, "checkpoint retry removes only retired WAL without rewriting");
    std::istringstream after_checkpoint("<urn:d> <urn:r> <urn:e> .");
    require(Store::edit_snapshot(path, after_checkpoint, Store::Edit::Insert) == 1 &&
            Store::open_disk(path, 1024 * 1024).size() == 3, "new WAL generation continues after recovery");
}

void column_scan_batches() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "columns.tb";
    std::ostringstream data;
    std::set<Triple> triples;
    for (unsigned i = 0; i < 137; ++i) {
        const auto subject = "<n" + std::to_string(i) + ">";
        const auto object = i % 3 == 0 ? subject : "<m" + std::to_string(i) + ">";
        triples.insert({subject, "<p>", object});
        data << subject << " <p> " << object << " .\n";
    }
    build(data.str()).save(path);
    std::istringstream insertion("<p> <p> <p> .");
    Store::edit_snapshot(path, insertion, Store::Edit::Insert);
    triples.insert({"<p>", "<p>", "<p>"});
    const auto check = [&](const Store& store) {
        const auto diagonal = parse("SELECT ?s { ?s <p> ?s }");
        const auto counters = store.profile(diagonal, [](const auto&) {});
        require(counters.column_batches == 3 && counters.column_input_rows == 138 &&
                counters.column_selected_rows == 47 && counters.output_rows == 47,
                "column equality mask handles full and partial batches");
        for (const auto* text : {"SELECT ?s { ?s <p> ?s }", "SELECT ?v { ?v ?v ?v }",
                                 "SELECT ?o ?s { ?s <p> ?o }", "SELECT ?p ?v { ?v ?p ?v }"}) {
            const auto query = parse(text);
            require(run(store, query) == reference(triples, query), "column projection matches reference rows");
        }
        const auto window = store.profile(parse("SELECT ?s { ?s <p> ?o } LIMIT 3 OFFSET 2"), [](const auto&) {});
        require(window.column_input_rows == 5 && window.output_rows == 3, "small windows bound batch read-ahead");
    };
    std::string values = "SELECT (COUNT(*) AS ?all) (COUNT(?x) AS ?bound) (COUNT(1 / ?x) AS ?valid) { VALUES ?x { ";
    for (int i = 0; i < 33; ++i) values += "UNDEF 0 2 \"bad\" ";
    const auto counts = parse(values + "} }");
    for (const auto& reader : {Store::open(path), Store::open_disk(path, 1024 * 1024)}) {
        const auto profile = reader.profile(counts, [](const auto&) {});
        const auto integer = [](unsigned n) { return "\"" + std::to_string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>"; };
        require(run(reader, counts) == Rows{{integer(132), integer(99), integer(33)}} &&
                profile.algebra.count_batches == 3, "batched counts preserve unbound and error lanes");
    }
    std::string grouped_text = "SELECT ?g (COUNT(*) AS ?n) (COUNT(?x) AS ?b) (COUNT(1/?x) AS ?v) { VALUES (?g ?x) { ";
    for (unsigned i = 0; i < 70; ++i) grouped_text += "(<a> 2) (<b> 0) (UNDEF UNDEF) ";
    const auto grouped_query = parse(grouped_text + "} } GROUP BY ?g");
    const std::string seventy = "\"70\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const std::string zero = "\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const Rows grouped_expected{{"", seventy, zero, zero}, {"<a>", seventy, seventy, seventy},
                                {"<b>", seventy, seventy, zero}};
    for (const auto& reader : {Store::open(path), Store::open_disk(path, 1024 * 1024)}) {
        const auto profile = reader.profile(grouped_query, [](const auto&) {});
        require(run(reader, grouped_query) == grouped_expected && profile.algebra.count_batches >= 4 &&
                profile.algebra.aggregate_groups == 3, "group masks separate interleaved and unbound keys");
    }
    std::string wide = "SELECT ?alias ";
    for (unsigned i = 0; i < 11; ++i) {
        wide += std::string("(COUNT(") + (i % 2 ? "?absent" : "?x") + ") AS ?n" + std::to_string(i) + ") ";
    }
    const auto wide_query = parse(wide + "{ VALUES ?x { 1 1 UNDEF } } GROUP BY (STR(?x) AS ?alias) (BOUND(?x))");
    const auto wide_eager = run(Store::open(path), wide_query);
    require(wide_eager.size() == 2 && wide_eager == run(Store::open_disk(path, 1024 * 1024), wide_query),
            "packed grouped counts cross a byte boundary and restore expression keys");
    for (unsigned version = 0; version < 2; ++version) {
        check(Store::open(path));
        check(Store::open_disk(path, 1024 * 1024));
        if (version == 0) Store::checkpoint(path);
    }
}

void numeric_aggregate_batches() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "numeric.tb";
    build("<s> <p> <o> .").save(path);
    const auto value = [](std::string_view lexical, std::string_view type) {
        return "\"" + std::string(lexical) + "\"^^<http://www.w3.org/2001/XMLSchema#" + std::string(type) + ">";
    };
    std::string query = "SELECT ?g (SUM(?v) AS ?s) (AVG(?v) AS ?a) (COUNT(?v) AS ?n) { VALUES (?g ?v) { ";
    for (int i = 0; i < 70; ++i) query += "(<x> 9223372036854775807) (<y> -9223372036854775808) ";
    const auto valid_inputs = query + "(<x> 0.5) (<y> 1000000000000000000000) (<bad> 1) (<bad> \"invalid\") ";
    const auto grouped_valid = parse(valid_inputs + "} } GROUP BY ?g");
    const auto grouped = parse(valid_inputs + "(<x> UNDEF) } } GROUP BY ?g");
    for (const auto& store : {Store::open(path), Store::open_disk(path, 1024 * 1024)}) {
        const auto valid = run(store, grouped_valid);
        require(valid.size() == 3 && valid[0] == Rows::value_type{"<bad>", "", "", value("2", "integer")} &&
                valid[1][1] == value("645636042579834306490.5", "decimal") &&
                valid[2][1] == value("354363957420165693440", "integer") &&
                valid[1][3] == value("71", "integer") && valid[2][3] == value("71", "integer"),
                "batched exact totals preserve overflowing subtotals, promotion and invalid numeric terms");
        const auto rows = run(store, grouped);
        auto expected = valid;
        expected[1][1].clear();
        expected[1][2].clear();
        require(rows == expected, "SUM and AVG errors poison only their group, not COUNT or other groups");
        const auto p = store.profile(grouped, [](const auto&) {});
        require(p.algebra.numeric_batches >= 3, "mixed numeric aggregates execute typed batches");
        const auto q = parse("SELECT (SUM(?v) AS ?s) (AVG(?v) AS ?a) { VALUES ?v { 2 4 6 UNDEF } }");
        require(run(store, q) == Rows{{"", ""}},
                "SUM and AVG preserve unbound expression errors");
        require(run(store, parse("SELECT (AVG(?v) AS ?a) { VALUES ?v { 2 4 6 UNDEF } FILTER(BOUND(?v)) }")) ==
                Rows{{value("4.0", "decimal")}}, "bound-only variable AVG remains expressible");
        require(run(store, parse("SELECT (AVG(DISTINCT ?v) AS ?a) { VALUES ?v { 1 \"01\"^^<http://www.w3.org/2001/XMLSchema#integer> 4 } }")) ==
                Rows{{value("2.0", "decimal")}}, "AVG DISTINCT retains lexical RDF term identity");
        require(run(store, parse("SELECT (SUM(?v) AS ?s) (AVG(?v) AS ?a) { VALUES ?v { 2 4 6 } }")) ==
                Rows{{value("12", "integer"), value("4.0", "decimal")}}, "valid integer SUM/AVG control");
        std::string arithmetic = "SELECT (SUM(?x+?y) AS ?plus) (SUM(?x-?y) AS ?minus) (SUM(?x*?y) AS ?times) { VALUES (?x ?y) { ";
        for (int i = 0; i < 70; ++i) arithmetic += "(3 -2) ";
        arithmetic += "(2147483647 -2147483648) (2147483648 1) ";
        const auto expr_query = parse(arithmetic + "} }");
        require(run(store, expr_query) == Rows{{value("2147483718", "integer"), value("6442451292", "integer"),
                                                value("-4611686014132421028", "integer")}} &&
                store.profile(expr_query, [](const auto&) {}).algebra.integer_expression_rows == 213,
                "batched arithmetic preserves wide fallback values and exact pending integer lanes");
        require(run(store, parse(arithmetic + "(UNDEF 2) } }")) == Rows{{"", "", ""}},
                "missing narrow arithmetic operands poison SUM across an earlier flushed batch");
        require(run(store, parse(arithmetic + "(\"bad\" 1) } }")) == Rows{{"", "", ""}},
                "invalid generic arithmetic expressions poison SUM");
        std::string interleaved = "SELECT ?g (SUM(?x+?y) AS ?s) (COUNT(?x+?y) AS ?n) { VALUES (?g ?x ?y) { (<urn:bad> UNDEF 3) ";
        for (int i = 0; i < 70; ++i) interleaved += "(<urn:bad> 2 3) (<urn:good> 2 3) ";
        const auto mixed = parse(interleaved + "} } GROUP BY ?g ORDER BY ?g");
        require(run(store, mixed) == Rows{{"<urn:bad>", "", value("70", "integer")},
                                         {"<urn:good>", value("350", "integer"), value("70", "integer")}} &&
                store.profile(mixed, [](const auto&) {}).algebra.numeric_batches >= 2,
                "early SUM error and pending typed lanes cannot poison another group's accumulator");
        const auto floats = parse("SELECT (SUM(?v) AS ?s) { VALUES ?v { 3 2.5 1e0 4 5 } }");
        require(run(store, floats) == Rows{{value("15.5", "double")}},
                "floating-point promotion incorporates pending exact integer lanes in order");
    }
    const auto bounded = Store::open_disk(path, 65536);
    std::string scalar_query = "SELECT ";
    for (int i = 0; i < 8; ++i)
        scalar_query += "(SUM(?v+" + std::to_string(i) + ") AS ?s" + std::to_string(i) + ") ";
    scalar_query += "(COUNT(?v) AS ?n) { VALUES ?v { 1 UNDEF } }";
    Rows scalar_rows;
    const auto scalar_profile = bounded.profile(parse(scalar_query), [&](const auto& row) { scalar_rows.emplace_back(row.begin(), row.end()); });
    Rows::value_type scalar_expected(8, "");
    scalar_expected.push_back(value("1", "integer"));
    require(scalar_rows == Rows{scalar_expected} && scalar_profile.algebra.numeric_batches == 0,
            "bounded low workspace scalar SUM path poisons all independent errors without batching");
    std::string scalar_avg_query = "SELECT ";
    for (int i = 0; i < 8; ++i)
        scalar_avg_query += "(AVG(?v+" + std::to_string(i) + ") AS ?a" + std::to_string(i) + ") ";
    scalar_avg_query += "(COUNT(?v) AS ?n) { VALUES ?v { 1 UNDEF } }";
    Rows scalar_avg_rows;
    const auto scalar_avg_profile = bounded.profile(parse(scalar_avg_query), [&](const auto& row) { scalar_avg_rows.emplace_back(row.begin(), row.end()); });
    require(scalar_avg_rows == Rows{scalar_expected} && scalar_avg_profile.algebra.numeric_batches == 0,
            "bounded low workspace scalar AVG path poisons all independent errors without batching");
}

void lexical_aggregate_batches() {
    const TempDirectory temp;
    const auto path = temp.path / "terms.tb";
    build("<s> <p> <o> .").save(path);
    std::string select = "SELECT (MIN(?x) AS ?lo) (MAX(?x) AS ?hi) (SAMPLE(?x) AS ?s) "
                         "(GROUP_CONCAT(?x; separator=\",\") AS ?text) (COUNT(DISTINCT ?x) AS ?n) "
                         "(COUNT(DISTINCT *) AS ?rows) { VALUES ?x { UNDEF ";
    std::string joined;
    for (unsigned i = 0; i < 71; ++i) {
        const std::string word = i % 2 ? "a" : "b";
        select += "\"" + word + "\" ";
        if (i) joined += ",";
        joined += word;
    }
    const auto query = parse(select + "} }");
    const std::string integer = "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const Rows expected{{"\"a\"", "\"b\"", "\"b\"", "\"" + joined + "\"", "\"2" + integer, "\"3" + integer}};
    for (const auto& reader : {triplebit::Store::open(path), triplebit::Store::open_disk(path, 1024 * 1024)}) {
        auto counters = reader.profile(query, [](const auto&) {});
        require(run(reader, query) == expected && counters.algebra.term_batches == 2,
                "term columns retain input order, first sample, distinct bindings and unbound lanes");
    }
    const std::string huge = "\"" + std::string(70000, 'z') + "\"";
    const auto fallback = parse("SELECT (MAX(?x) AS ?m) (SAMPLE(?x) AS ?s) { VALUES ?x { \"a\" " + huge + " \"b\" } }");
    require(run(triplebit::Store::open_disk(path, 1024 * 1024), fallback) == Rows{{huge, "\"a\""}},
            "a term larger than the batch byte cap retains its place in the aggregate");
}

void parallel_id_counts() {
    const TempDirectory temp;
    const auto path = temp.path / "count-pool.tb";
    std::ostringstream nt;
    for (unsigned i = 0; i < 32768; ++i) {
        const auto s = "<s" + std::to_string(i) + ">";
        nt << s << " <p> " << (i % 4 ? "<other>" : s) << " .\n";
    }
    nt << "<p> <p> <p> .";
    const auto store = build(nt.str());
    store.save(path);
    const auto bounded = triplebit::Store::open_disk(path, 1024 * 1024);
    for (const auto& text : {"SELECT (COUNT(*) AS ?n) (COUNT(?x) AS ?b) (COUNT(?absent) AS ?u) { ?x <p> ?x }",
                             "SELECT (COUNT(*) AS ?n) { ?x ?x ?x } HAVING (COUNT(*) > 0)",
                             "SELECT (COUNT(?p) AS ?n) { ?s ?p ?p }",
                             "SELECT (COUNT(*) AS ?n) { ?p ?p ?o } OFFSET 1"}) {
        const auto q = parse(text);
        const auto expected = run(bounded, q);
        for (const unsigned workers : {1, 2, 4, 8}) {
            Rows actual;
            const auto profile = store.profile(q, [&](const auto& row) { actual.emplace_back(row.begin(), row.end()); }, workers);
            require(actual == expected && profile.algebra.scans.rows == 32769 && profile.algebra.count_batches == 513 &&
                    profile.workers == std::min(workers, std::max(1U, std::thread::hardware_concurrency())),
                    "ID counts match bounded cursor results for repeated variables and empty windows");
        }
    }
    for (const auto& text : {
            "SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o FILTER(sameTerm(?s,?o)) } GROUP BY ?p",
            "SELECT ?p (COUNT(?s) AS ?n) { ?s ?p ?o FILTER(sameTerm(<other>,?o)) } GROUP BY ?p",
            "SELECT ?p (COUNT(?s) AS ?n) { ?s ?p ?o FILTER(sameTerm(?p,<p>)) } GROUP BY ?p",
            "SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o FILTER(sameTerm(?p,?s) && sameTerm(?p,?o)) } GROUP BY ?p"}) {
        const auto q = parse(text);
        Rows actual;
        const auto profile = store.profile(q, [&](const auto& row) { actual.emplace_back(row.begin(), row.end()); }, 8);
        require(actual == run(bounded, q), "grouped ID scans preserve repeated variables, RDF constants and filters");
        if (std::string_view(text).find("&&") == std::string_view::npos)
            require(profile.algebra.scans.rows == 32769 && profile.algebra.aggregate_groups == 1 &&
                    std::find(profile.plan.operators.begin(), profile.plan.operators.end(), "count-id-scan") !=
                    profile.plan.operators.end(), "eligible filters and predicate groups use the ID reduction");
    }

    const auto query = parse("SELECT (COUNT(*) AS ?n) { ?x <p> ?x }");
    const auto capacity = triplebit::detail::query_worker_limit();
    if (capacity > 1) {
        std::stop_source stop;
        triplebit::detail::QueryWorkers occupied(capacity);
        std::latch ready(occupied.size());
        std::condition_variable_any wake;
        std::mutex mutex;
        const auto held = [&] {
            occupied.run_all([&](std::size_t, std::stop_token token) {
                ready.count_down();
                std::unique_lock lock(mutex);
                wake.wait(lock, token, [] { return false; });
            }, stop.get_token());
        };
        auto running = std::async(std::launch::async, held);
        ready.wait();
        // Release the occupied workers even if the concurrent query throws.
        try {
            const auto busy = store.profile(query, [](const auto&) {}, 8);
            require(busy.workers == 1 && busy.algebra.aggregate_input_rows == 8193,
                    "a saturated pool still completes a shared-snapshot count locally");
        } catch (...) {
            stop.request_stop();
            throw;
        }
        stop.request_stop();
        running.get();
    }
    if (capacity > 1) {
        triplebit::detail::QueryWorkers workers(2);
        std::condition_variable_any wake;
        std::mutex mutex;
        require_error([&] {
            workers.run_all([&](std::size_t id, std::stop_token token) {
                if (id == 1) throw std::runtime_error("worker failed");
                std::unique_lock lock(mutex);
                wake.wait(lock, token, [] { return false; });
            }, {});
        }, "worker errors wake peers and reach the query caller");
    }
    std::stop_source cancelled;
    require_error([&] {
        store.profile(query, [&](const auto&) { cancelled.request_stop(); }, 8, cancelled.get_token());
    }, "a cancelled aggregate does not report successful completion");
    require(store.profile(query, [](const auto&) {}, 8).workers == std::min<std::size_t>(8, capacity),
            "cancelled queries return their reservations to the shared pool");

}

void eager_metadata_counts() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "metadata-count.tb";
    std::ostringstream nt;
    // Many adjacent predicate IDs force compressed endpoint postings. The
    // per-predicate counts vary so a wrong count/iterator order is visible.
    for (unsigned p = 0; p < 200; ++p)
        for (unsigned o = 0; o < p % 7 + 1; ++o) {
            nt << "<urn:hub> <urn:p" << p << "> <urn:o" << o << "> .\n";
            nt << "<urn:s" << o << "> <urn:p" << p << "> <urn:target> .\n";
        }
    nt << "<urn:self> <urn:self> <urn:self> .\n";
    nt << "<urn:hub> <urn:p0> <urn:o0> .\n"; // duplicate must not count twice
    auto store = build(nt.str());
    store.save(path);
    const auto pinned = Store::open(path);
    std::istringstream deletion("<urn:hub> <urn:p0> <urn:o0> .");
    Store::edit_snapshot(path, deletion, Store::Edit::Delete);
    std::istringstream insertion("<urn:hub> <urn:new-p> <urn:o1> .");
    Store::edit_snapshot(path, insertion, Store::Edit::Insert);
    const auto integer = [](std::uint64_t n) {
        return "\"" + std::to_string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    };
    const auto verify = [&](const Store& eager, const Store& disk) {
        for (const auto* text : {
            "SELECT (COUNT(*) AS ?n) (COUNT(?s) AS ?b) (COUNT(?absent) AS ?u) { ?s ?p ?o }",
            "SELECT (COUNT(*) AS ?n) { ?s <urn:p1> ?o }",
            "SELECT (COUNT(?o) AS ?n) { <urn:hub> <urn:p1> ?o }",
            "SELECT (COUNT(?p) AS ?n) { <urn:hub> ?p ?o }",
            "SELECT (COUNT(?s) AS ?n) { ?s <urn:p1> <urn:target> }",
            "SELECT (COUNT(*) AS ?n) { ?s ?p <urn:target> }",
            "SELECT (COUNT(*) AS ?n) { ?s <urn:absent> ?o }",
            "SELECT (COUNT(*) AS ?n) { <urn:absent> ?p ?o }",
            "SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?p",
            "SELECT ?p (COUNT(?o) AS ?n) (COUNT(?absent) AS ?u) { <urn:hub> ?p ?o } GROUP BY ?p",
            "SELECT ?p (COUNT(?s) AS ?n) { ?s ?p <urn:target> } GROUP BY ?p HAVING (COUNT(*) > 1) ORDER BY DESC(?n) ?p LIMIT 5 OFFSET 2",
            "SELECT ?p (COUNT(*) AS ?n) { <urn:absent> ?p ?o } GROUP BY ?p",
            "SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?p LIMIT 2 OFFSET 1",
            "SELECT (COUNT(*) AS ?n) { ?s ?p ?o } HAVING (COUNT(*) > 500000)",
        }) {
            const auto query = parse(text);
            Rows result, expected;
            const auto profile = eager.profile(query, [&](const auto& row) { result.emplace_back(row.begin(), row.end()); }, 8);
            disk.select(query, [&](const auto& row) { expected.emplace_back(row.begin(), row.end()); });
            // Compare order too: implicit group ordering controls LIMIT.
            require(result == expected &&
                    std::find(profile.plan.operators.begin(), profile.plan.operators.end(), "eager-index-count") !=
                        profile.plan.operators.end() &&
                    profile.algebra.scans.rows == 0 && profile.algebra.count_batches == 0 && profile.workers == 1,
                    (std::string("exact eager metadata count: ") + text).c_str());
        }
        for (const auto* text : {
            "SELECT (COUNT(DISTINCT ?o) AS ?n) { ?s ?p ?o }",
            "SELECT (COUNT(*) AS ?n) { ?s ?p ?s }",
            "SELECT (COUNT(*) AS ?n) { ?s <urn:p1> <urn:target> FILTER(sameTerm(?s,<urn:s0>)) }",
            "SELECT (COUNT(*) AS ?n) { <urn:hub> ?p <urn:o0> }",
            "SELECT (COUNT(*) AS ?n) { ?s ?p ?o OPTIONAL { ?o <urn:next> ?x } }",
            "SELECT (COUNT(*) AS ?n) { ?s <urn:p1> ?o } VALUES ?unused { 2 }",
            "SELECT (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?s",
        }) {
            const auto query = parse(text);
            const auto profile = eager.profile(query, [](const auto&) {});
            require(std::find(profile.plan.operators.begin(), profile.plan.operators.end(), "eager-index-count") ==
                        profile.plan.operators.end() && run(eager, query) == run(disk, query),
                    (std::string("unsupported count retains fallback: ") + text).c_str());
        }
    };
    verify(Store::open(path), Store::open_disk(path, 1024 * 1024));
    require(run(pinned, parse("SELECT (COUNT(*) AS ?n) { <urn:hub> <urn:p0> ?o }")) == Rows{{integer(1)}} &&
            run(Store::open(path), parse("SELECT (COUNT(*) AS ?n) { <urn:hub> <urn:p0> ?o }")) == Rows{{integer(0)}},
            "eager counts remain isolated to the pinned generation across WAL delete/insert");
    Store::checkpoint(path);
    verify(Store::open(path), Store::open_disk(path, 1024 * 1024));
    const Store empty;
    require(run(empty, parse("SELECT (COUNT(*) AS ?n) (COUNT(?v) AS ?vcount) { ?s ?p ?o }")) ==
                Rows{{integer(0), integer(0)}} &&
            run(empty, parse("SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?p")).empty(),
            "empty global count has one zero row; explicit group has none");
    std::stop_source stopped;
    stopped.request_stop();
    require_error([&] { store.profile(parse("SELECT (COUNT(*) AS ?n) { ?s ?p ?o }"), [](const auto&) {},
                                      1, stopped.get_token()); }, "metadata count honors cancellation");
    std::ostringstream wide;
    for (unsigned p = 0; p < 4097; ++p) wide << "<urn:hub> <urn:wide" << p << "> <urn:o> .\n";
    auto wide_store = build(wide.str());
    const auto wide_query = parse("SELECT ?p (COUNT(*) AS ?n) { <urn:hub> ?p ?o } GROUP BY ?p");
    const auto wide_profile = wide_store.profile(wide_query, [](const auto&) {});
    require(wide_profile.output_rows == 4097 &&
            std::find(wide_profile.plan.operators.begin(), wide_profile.plan.operators.end(), "eager-index-count") ==
                wide_profile.plan.operators.end(), "wide grouping falls back rather than exceeding metadata cap");

    const auto dataset_path = temp.path / "dataset-count";
    Dataset initial(build("<urn:d> <urn:p> <urn:o> ."));
    initial.add_graph("<urn:g>", build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> ."));
    DatasetStore::create(dataset_path, initial);
    const auto old = DatasetStore::open(dataset_path);
    auto tx = DatasetStore::begin(dataset_path);
    std::istringstream add("<urn:c> <urn:p> <urn:d> .");
    tx.apply("<urn:g>", add, Store::Edit::Insert);
    tx.commit();
    const auto rows = [&](const Dataset& view, const char* query) {
        Rows result;
        view.select(parse(query), [&](const auto& row) { result.emplace_back(row.begin(), row.end()); });
        return result;
    };
    const auto current = DatasetStore::open(dataset_path);
    require(rows(old, "SELECT (COUNT(*) AS ?n) { GRAPH <urn:g> { ?s ?p ?o } }") == Rows{{integer(2)}} &&
            rows(current, "SELECT (COUNT(*) AS ?n) { GRAPH <urn:g> { ?s ?p ?o } }") == Rows{{integer(3)}} &&
            rows(current, "SELECT (COUNT(*) AS ?n) { ?s ?p ?o }") == Rows{{integer(1)}} &&
            rows(current, "SELECT (COUNT(*) AS ?n) FROM <urn:g> WHERE { ?s ?p ?o }") == Rows{{integer(3)}} &&
            rows(current, "SELECT ?g (COUNT(*) AS ?n) { GRAPH ?g { ?s ?p ?o } } GROUP BY ?g") ==
                Rows{{"<urn:g>", integer(3)}},
            "metadata and fallback retain default, FROM and GRAPH scope on pinned managed catalogs");
}

void resident_reader_snapshot() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "resident.tb";
    std::ostringstream before, after;
    for (int i = 0; i < 128; ++i) {
        before << "<s" << i << "> <version> <old> .\n";
        after << "<s" << i << "> <version> <new> .\n";
    }
    build(before.str()).save(path);
    triplebit::DiskReader reader(path, 1024 * 1024);
    const auto current = reader.view();
    const auto query = parse("SELECT ?v { ?s <version> ?v }");
    std::size_t count = 0;
    current.select(query, [&](const auto& row) {
        require(row.at(0) == "<old>", "in-flight read stays on its captured generation");
        if (++count == 1) {
            std::istringstream removed(before.str()), added(after.str());
            const auto committed = Store::update_snapshot(path, removed, added);
            require(committed.deleted == 128 && committed.inserted == 128, "writer replaces a live read generation");
            Store::checkpoint(path);
            std::size_t fresh = 0;
            reader.view().select(query, [&](const auto& new_row) {
                require(new_row.at(0) == "<new>", "post-commit read sees the complete new generation");
                ++fresh;
            });
            require(fresh == 128, "new reader sees all replacements");
        }
    });
    require(count == 128, "all rows delivered across checkpoint and cache refresh");
}

void vector_retrieval() {
    using triplebit::Store;
    using triplebit::VectorIndex;
    const TempDirectory temp;
    const auto path = temp.path / "vectors.tb";
    const auto embedding = [](std::string_view name, std::string_view coordinates) {
        return "<" + std::string(name) + "> <vector> \"" + std::string(coordinates) +
               "\"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .\n";
    };
    build(embedding("alpha", "[1,0]") + embedding("beta", "[2,0]") +
          embedding("north", "[0,1]") + embedding("west", "[-1,0]")).save(path);
    const auto query = triplebit::parse_vector("[1.0e0, -0]");
    const VectorIndex original(Store::open(path), "<vector>");
    const auto first = original.nearest(query, 2);
    require(first.examined == 4 && first.hits.size() == 2 && first.hits[0].resource == "<alpha>" &&
            first.hits[1].resource == "<beta>" && first.hits[0].score == 1 && original.dimensions() == 2,
            "exact cosine results break score ties by resource");
    auto concurrent = std::async(std::launch::async, [&] { return original.nearest_approximate(query, 2, 4); });
    const auto indexed = original.nearest_approximate(query, 2, 4);
    require(indexed.hits[0].resource == first.hits[0].resource &&
            concurrent.get().hits[1].resource == first.hits[1].resource, "concurrent first search shares one index");
    require_error<std::invalid_argument>([&] { original.nearest_approximate(query, 3, 2); }, "candidate budget fits top k");
    require(original.nearest(query, 0).hits.empty(), "zero requested results are empty");
    for (const auto* text : {"[]", "[0,]", "[01,2]", "[+1]", "[1.]", "[NaN]", "[1e999]", "[1] x"})
        require_error<std::invalid_argument>([&] { triplebit::parse_vector(text); }, "invalid JSON vector rejected");
    require_error<std::invalid_argument>([&] { original.nearest(std::array{0.0F, 0.0F}, 2); }, "zero query vector rejected");
    require_error<std::invalid_argument>([&] { original.nearest(std::array{1.0F}, 2); }, "wrong query width rejected");
    require_error<std::invalid_argument>([&] { VectorIndex duplicate(build(embedding("a","[1]") + embedding("a","[2]")), "<vector>"); },
                  "conflicting resource embeddings rejected");
    require_error<std::invalid_argument>([&] { VectorIndex invalid(build(embedding("a","[1]") + embedding("b","[1,0]")), "<vector>"); },
                  "mixed embedding dimensions rejected");
    std::istringstream removed(embedding("alpha", "[1,0]") + embedding("beta", "[2,0]"));
    std::istringstream added(embedding("beta", "[0,1]") + embedding("new", "[1,0]"));
    Store::update_snapshot(path, removed, added);
    const auto check = [&](const Store& view) {
        const VectorIndex current(view, "<vector>");
        const auto hits = current.nearest(query, 10).hits;
        const auto indexed = current.nearest_approximate(query, 1, current.size());
        require(indexed.hits.front().resource == "<new>", "approximate index sees the reopened vector view");
        require(hits.size() == 4 && hits.front().resource == "<new>" && hits.back().score == -1,
                "reopened vector view sees replacements and deletes");
    };
    check(Store::open_disk(path, 1024 * 1024));
    Store::checkpoint(path);
    check(Store::open(path));
    const auto archive = temp.path / "vectors.bak";
    const auto restored = temp.path / "restored.tb";
    Store::backup(path, archive);
    Store::restore(archive, restored);
    check(Store::open(restored));
    require(original.nearest(query, 1).hits.front().resource == "<alpha>", "captured vector index remains isolated");
}

void hybrid_retrieval() {
    const auto view = build(R"(<a> <label> "bus"@en .
<a> <title> "bus"@en .
<b> <label> "bus"@en .
<c> <label> "rail"@en .
<a> <vec> "[-1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
<b> <vec> "[1,1]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
<c> <vec> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
<b> <next> <hop> .
<hop> <next> <end> .
<end> <next> <b> .
)");
    const triplebit::HybridIndex index(view, "<vec>");
    triplebit::HybridOptions opts;
    opts.candidates = opts.limit = 2;
    opts.depth = opts.edges = 8;
    opts.expand_predicate = "<next>";
    const std::array vector{1.0F, 0.0F};
    const auto hits = index.search("bus", vector, opts);
    require(hits.size() == 2 && hits[0].resource == "<b>" && hits[1].resource == "<a>" &&
            hits[0].text_rank == 2 && hits[0].vector_rank == 2 && hits[0].text->predicate == "<label>" &&
            hits[0].embedding->object.starts_with("\"[1,1]\"") && hits[0].graph.size() == 3,
            "unique-resource fusion returns both provenance statements and terminates cycles");
    const auto& edge = hits[0].graph.back();
    require(edge.depth == 3 && edge.subject == "<end>" && edge.predicate == "<next>" && edge.object == "<b>",
            "expanded evidence preserves RDF terms and hop count");
    opts.edges = 1;
    opts.vector_budget = 3;
    auto filter = parse("SELECT ?label ?resource { ?resource <label> ?label . FILTER(?resource = <b>) }");
    opts.filter = &filter;
    const auto filtered = index.search("bus", vector, opts);
    require(filtered.size() == 1 && filtered[0].graph.size() == 1, "SPARQL intersection and expansion edge cap");
    opts.edges = 10;
    opts.depth = 1;
    require(index.search("bus", {}, opts).at(0).graph.size() == 1, "depth caps lexical-only search");
    opts.depth = 0;
    const auto dense = index.search("", vector, opts);
    require(dense.size() == 1 && dense[0].graph.empty() && !dense[0].text && dense[0].cosine > 0,
            "vector-only search and zero-depth expansion");
    filter = parse("ASK { ?s ?p ?o }");
    require_error<std::invalid_argument>([&] { index.search("bus", vector, opts); }, "invalid filter shape rejected");
}

void selective_hybrid_retrieval() {
    std::ostringstream triples;
    for (int i = 0; i < 60; ++i) {
        const bool eligible = i >= 48;
        // The first 48 subjects win unfiltered BM25 ties and also have better cosine.
        const auto subject = std::string(eligible ? "<z" : "<a") + std::to_string(i) + ">";
        triples << subject << " <label> \"train\" .\n"
                << subject << " <vec> \"" << (eligible ? "[0,1]" : "[1,0]")
                << "\"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .\n";
        if (eligible) triples << subject << " <eligible> <yes> .\n";
    }
    triples << "<no-vector> <eligible> <yes> .\n";
    const auto view = build(triples.str());
    const triplebit::HybridIndex index(view, "<vec>", "<label>");
    auto filter = parse("SELECT ?resource WHERE { ?resource <eligible> <yes> }");
    triplebit::HybridOptions opts;
    opts.filter = &filter;
    opts.candidates = opts.limit = 10;
    opts.depth = 0;
    const std::array vector{1.0F, 0.0F};
    for (const auto budget : {0u, 10u}) {
        opts.vector_budget = budget;
        for (const auto& hits : {index.search("train", {}, opts), index.search("", vector, opts),
                                 index.search("train", vector, opts)}) {
            require(hits.size() == 10, "selective search fills the requested window");
            std::set<std::string> distinct;
            for (const auto& hit : hits) {
                require(hit.resource.starts_with("<z") && (hit.text || hit.embedding), "eligible evidence returned");
                distinct.insert(hit.resource);
            }
            require(distinct.size() == hits.size(), "filtered resources remain distinct");
        }
    }
    opts.limit = opts.candidates = 13;
    opts.vector_budget = 12;
    require(index.search("", vector, opts).size() == 12, "non-vector resources consume no scoring budget");
    filter = parse("SELECT ?resource { ?resource <absent> <yes> }");
    require(index.search("train", vector, opts).empty(), "empty filter yields no candidates");
}

void text_retrieval() {
    using triplebit::Store;
    using triplebit::TextIndex;
    const TempDirectory temp;
    const auto path = temp.path / "text.tb";
    build(R"(<a> <label> "Café search"@fr .
<b> <label> "search"@en-US .
<c> <label> "search" .
<d> <label> "北京大学"@zh .
<e> <label> "大阪大学"@ja .
<f> <alt> "search" .
<g> <label> <search> .
<h> <label> "5"^^<http://www.w3.org/2001/XMLSchema#integer> .
<i> <label> "hello\nworld" .
)").save(path);
    const TextIndex captured(Store::open(path));
    const auto mixed = captured.search("search", 3);
    require(captured.size() == 7 && mixed.matched == 4 && mixed.hits.size() == 3 &&
            mixed.hits[0].resource == "<b>" && mixed.hits[1].resource == "<c>", "BM25 ties and result limits");
    const auto us = captured.search("SEARCH", 9, "EN");
    require(us.matched == 1 && us.hits[0].literal.starts_with("\"search\"@") &&
            us.hits[0].predicate == "<label>", "language-prefix matching and source statement");
    require(captured.search("search", 9, "*").matched == 2 && captured.search("CAFÉ", 2).hits.at(0).resource == "<a>",
            "Unicode case and tagged-only search");
    require(captured.search("北京", 1).hits.at(0).resource == "<d>" &&
            captured.search("大阪", 1).hits.at(0).resource == "<e>", "ideographic unigrams and bigrams");
    require(captured.search("world", 9).matched == 1 && captured.search("!?", 9).matched == 0 &&
            captured.search("search", 0).hits.empty(), "escapes, punctuation, zero result limit");
    require(TextIndex(Store::open(path), "<alt>").search("search", 4).hits.at(0).resource == "<f>", "predicate scope");
    std::istringstream del("<b> <label> \"search\"@en-US .\n");
    std::istringstream add("<z> <label> \"search engine\"@en .\n");
    Store::update_snapshot(path, del, add);
    const auto check = [&](const Store& view) {
        const auto hits = TextIndex(view).search("search", 9, "en").hits;
        require(hits.size() == 1 && hits[0].resource == "<z>", "text index tracks visible edits");
    };
    check(Store::open_disk(path, 1024 * 1024));
    Store::checkpoint(path);
    check(Store::open(path));
    Store::backup(path, temp.path / "archive");
    Store::restore(temp.path / "archive", temp.path / "copy");
    check(Store::open(temp.path / "copy"));
    require(captured.search("search", 9, "en").hits.at(0).resource == "<b>", "old text index retains its generation");
}

void persisted_predicate_statistics() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "skew.tb";
    std::ostringstream data;
    for (unsigned i = 0; i < 1100; ++i) data << "<hub> <p> <v" << i << "> .\n";
    data << "<s> <p> <v0> . <other> <q> <v0> .";
    build(data.str()).save(path);
    const auto query = parse("SELECT * { ?s <p> ?o }");
    const auto plan = [&](const Store& store) { return store.explain(query).patterns.at(0); };
    require(!plan(Store::open(path)).subjects && Store::analyze(path) == 2, "ANALYZE discovers predicates");
    const auto before = Store::open(path);
    for (const auto& store : {before, Store::open_disk(path, 1024 * 1024)}) {
        const auto pattern = plan(store);
        require(pattern.estimated_rows == 1101 && pattern.subjects && pattern.subjects->distinct == 2 &&
                pattern.subjects->peak == 1100 && pattern.objects && pattern.objects->distinct == 1100 &&
                pattern.objects->peak == 2, "persisted degree statistics include runs crossing a chunk boundary");
    }
    require(!plan(Store::open_disk(path, 65536)).subjects, "minimum workspace is available to queries");
    std::istringstream insert("<new> <p> <v0> .");
    Store::edit_snapshot(path, insert, Store::Edit::Insert);
    require(!plan(Store::open(path)).subjects && plan(before).subjects->peak == 1100,
            "a new WAL sequence invalidates statistics only for new readers");
    require(Store::analyze(path) == 2 && plan(Store::open_disk(path, 1024 * 1024)).objects->peak == 3,
            "analysis includes committed WAL changes");
    const auto cache = std::filesystem::path(path.string() + ".stats");
    auto damaged = read(cache);
    damaged.back() ^= 1;
    write(cache, damaged);
    require(!plan(Store::open(path)).subjects && Store::open(path).size() == 1103,
            "unusable optional statistics leave data accessible");
    Store::analyze(path);
    Store::checkpoint(path);
    require(!plan(Store::open(path)).subjects && Store::analyze(path) == 2,
            "checkpoint generation invalidates old statistics");
    const auto other = temp.path / "other.tb";
    build(data.str()).save(other);
    std::filesystem::copy_file(cache, other.string() + ".stats");
    require(!plan(Store::open(other)).subjects, "statistics from a different database are ignored");
}

void managed_predicate_statistics() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "managed";
    Dataset initial(build("<urn:hub> <urn:p> <urn:v1> . <urn:hub> <urn:p> <urn:v2> ."));
    initial.add_graph("<urn:named>", build("<urn:n> <urn:q> <urn:v1> ."));
    initial.add_graph("<urn:empty>", triplebit::Store{});
    DatasetStore::create(path, initial);
    const auto query = parse("SELECT * { ?s <urn:p> ?o }");
    const auto shape = [&](const Dataset& view) { return view.explain(query).patterns.at(0); };
    require(!shape(DatasetStore::open(path)).subjects, "no managed statistics before analyze");
    const auto head = read(path / "HEAD");
    require(DatasetStore::analyze(path) == 2 && read(path / "HEAD") == head, "analyze leaves HEAD unchanged");
    const auto pinned = DatasetStore::open(path);
    require(shape(pinned).subjects.value().peak == 2, "managed planner uses persisted statistics");
    auto tx = DatasetStore::begin(path);
    std::istringstream update("INSERT DATA { <urn:hub> <urn:p> <urn:v3> }");
    tx.apply_sparql(update);
    require(!shape(tx.view()).subjects, "committed statistics not applied to staged graphs");
    tx.commit();
    auto view = DatasetStore::open(path);
    require(!shape(view).subjects && shape(pinned).subjects.value().peak == 2, "statistics follow captured WAL");
    bool named_stats = false;
    view.visit_graphs([&](auto name, const auto& store) {
        if (name == "<urn:named>")
            named_stats = store.explain(parse("SELECT * { ?s <urn:q> ?o }")).patterns.at(0).subjects.has_value();
    });
    require(named_stats, "unchanged graph retains its cached statistics despite catalog update");
    require(DatasetStore::analyze(path) == 2 && shape(DatasetStore::open(path)).subjects.value().peak == 3,
            "analyze includes committed updates");

    const auto default_head = read(path / "HEAD");
    std::filesystem::path damaged;
    for (const auto& file : std::filesystem::directory_iterator(path)) {
        if (!file.path().filename().string().ends_with(".tb.stats")) continue;
        auto bytes = read(file.path());
        bytes.back() ^= 1;
        write(file.path(), bytes);
        if (!shape(DatasetStore::open(path)).subjects) { damaged = file.path(); break; }
        bytes.back() ^= 1;
        write(file.path(), bytes);
    }
    require(!damaged.empty() && read(path / "HEAD") == default_head && DatasetStore::verify(path) == 3,
            "a bad optional cache is ignored without affecting committed data");
    require(DatasetStore::checkpoint(path) == 1 && !shape(DatasetStore::open(path)).subjects,
            "checkpoint has a new graph base without statistics");
    DatasetStore::vacuum(path);
    require(!std::filesystem::exists(damaged), "vacuum reclaims obsolete graph statistics");
    require(DatasetStore::analyze(path) == 2 && shape(DatasetStore::open(path)).subjects.value().peak == 3,
            "statistics can be rebuilt on the new base");
}

void snapshot() {
    TempDirectory temp;
    const auto path = temp.path / "graph.tb";
    const auto copy = temp.path / "copy.tb";
    std::ostringstream triples;
    for (int i = 0; i < 2200; ++i) {
        triples << "<hub> <out> <node" << i << "> .\n";
        triples << "<node" << i << "> <in> <hub> .\n";
    }
    auto store = build(triples.str());
    store.save(path);
    const auto opened = triplebit::Store::open(path);
    require(opened.size() == 4400, "chunked snapshot row count");
    for (const auto query : {"SELECT * { <hub> <out> ?o }", "SELECT * { ?s <in> <hub> }"}) {
        require(run(opened, parse(query)).size() == 2200, "lookup across chunk boundaries");
    }
    require(run(opened, parse("SELECT * { <hub> <out> <node2048> }")) == Rows(1), "point lookup across chunks");
    require(run(opened, parse("SELECT * { <hub> <out> <hub> }")).empty(), "missing pair in multi-chunk bucket");
    opened.save(copy);
    const auto good = read(path);
    require(good.starts_with("TRIPLEBIT\x05"), "new snapshot signature");
    require(good.substr(38, good.size() - 38 - 128) == read(copy).substr(38, good.size() - 38 - 128) &&
            triplebit::Store::verify(copy) == 4400, "snapshot data round trip preserves contents");
    for (const auto length : {std::size_t{0}, good.size() / 2, good.size() - 1}) {
        write(copy, good.substr(0, length));
        require_error([&] { triplebit::Store::open(copy); }, "truncation rejected");
    }
    auto damaged = good;
    damaged[8] ^= 1;
    write(copy, damaged);
    require_error([&] { triplebit::Store::open(copy); }, "damaged signature rejected");
    damaged = good;
    damaged.back() ^= 1;
    write(copy, damaged);
    require_error([&] { triplebit::Store::open(copy); }, "checksum mismatch rejected");
    write(copy, good + "x");
    require_error([&] { triplebit::Store::open(copy); }, "trailing data rejected");
    require_error([&] { store.save(temp.path); }, "directory replacement rejected");
    for (const auto& item : std::filesystem::directory_iterator(temp.path)) {
        require(!item.path().filename().string().starts_with(".triplebit-"), "temp file cleaned");
    }
    build("").save(path);
    require(triplebit::Store::open(path).size() == 0, "empty graph atomically replaces snapshot");
}

void disk_queries() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "disk.tb";
    const auto copy = temp.path / "copy.tb";
    constexpr std::size_t budget = 128 * 1024;
    std::ostringstream data;
    for (int i = 0; i < 9000; ++i) {
        data << "<http://example.org/node/" << i << "> <urn:p> <urn:hub> .\n";
    }
    data << "<urn:hub> <urn:q> <urn:tail> .\n"
         << "<urn:hub> <urn:r> <http://example.org/node/17> .\n"
         << "<http://example.org/node/17> <urn:score> \"2\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
         << "<http://example.org/node/23> <urn:score> \"10\"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n";
    const auto eager = build(data.str());
    eager.save(path);
    require(std::filesystem::file_size(path) > budget, "disk fixture exceeds the query budget");
    const auto disk = Store::open_disk(path, budget);
    require(disk.size() == eager.size(), "disk count matches the in-memory graph");
    for (const auto text : {
        "SELECT * { ?s ?p ?o }",
        "SELECT * { <urn:hub> ?p ?o }",
        "SELECT * { ?s ?p <urn:hub> }",
        "SELECT * { <urn:hub> ?p <urn:tail> }",
        "SELECT * { ?s <urn:p> <urn:hub> }",
        "SELECT * { <http://example.org/node/17> <urn:p> ?x . ?x ?p ?y }",
        "SELECT * { <http://example.org/node/17> <urn:p> ?x . ?x <urn:r> ?s . ?s <urn:p> ?x }",
        "SELECT * { ?x ?p ?x }",
        "SELECT * { <http://example.org/node/17000> ?p ?o }",
        "SELECT DISTINCT ?o { ?s <urn:p> ?o }",
        "SELECT * {}",
        "SELECT * { ?s ?p ?o } LIMIT 4"
    }) {
        const auto query = parse(text);
        require(run(disk, query) == run(eager, query), "disk/eager query mismatch");
    }
    const auto wide_disk = Store::open_disk(path, 1024 * 1024);
    for (const auto text : {
        "SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o",
        "SELECT ?o (COUNT(*) AS ?n) (COUNT(?o) AS ?same) { ?s <urn:p> ?o } GROUP BY ?o HAVING (COUNT(?s) = 9000)",
        "SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o ORDER BY DESC(?n) LIMIT 1",
        "SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:missing> ?o } GROUP BY ?o",
        "SELECT ?s (COUNT(?o) AS ?n) { ?s <urn:p> ?o } GROUP BY ?s ORDER BY DESC(?s) LIMIT 7 OFFSET 1"
    }) {
        const auto query = parse(text);
        require(run(wide_disk, query) == run(eager, query), "bounded disk ID count or fallback differs from eager");
    }
    const auto grouped_id_profile = wide_disk.profile(
        parse("SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o"), [](const auto&) {});
    require(grouped_id_profile.algebra.aggregate_input_rows == 9000 &&
        grouped_id_profile.algebra.aggregate_groups == 1 && grouped_id_profile.algebra.group_peak_rows == 1 &&
        grouped_id_profile.algebra.group_spill_runs == 0 &&
        std::find(grouped_id_profile.plan.operators.begin(), grouped_id_profile.plan.operators.end(),
            "bounded-group-id-count") != grouped_id_profile.plan.operators.end(),
        "bounded disk ID count avoids intermediate binding spills");
    const auto grouped_fallback = wide_disk.profile(
        parse("SELECT ?s (COUNT(?o) AS ?n) { ?s <urn:p> ?o } GROUP BY ?s"), [](const auto&) {});
    require(grouped_fallback.algebra.aggregate_input_rows == 9000 &&
        grouped_fallback.algebra.aggregate_groups == 9000 && grouped_fallback.output_rows == 9000,
        "bounded ID count replays high-cardinality groups without loss");
    // Both cursor directions must include WAL insertions and tombstones, and
    // materialize RDF terms (not IDs) in the existing encoded group-key order.
    {
        using triplebit::Dataset;
        using triplebit::DatasetStore;
        const auto root = temp.path / "grouped-managed";
        constexpr std::size_t workspace = 1024 * 1024;
        const std::string base = "<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:x> .\n"
                                 "<urn:c> <urn:p> \"x\"@en .\n<urn:a> <urn:p> \"x\" .\n";
        const std::string new_rows = "<urn:b> <urn:p> <urn:x> .\n<urn:c> <urn:p> \"x\"@en .\n"
                                     "<urn:a> <urn:p> \"x\" .\n<urn:b> <urn:p> \"x\" .\n"
                                     "<urn:d> <urn:p> <urn:new> .\n";
        DatasetStore::create(root, Dataset(build(base)));
        const auto before = DatasetStore::open_disk(root, workspace);
        auto tx = DatasetStore::begin_graph_edits(root, workspace);
        std::istringstream remove("<urn:a> <urn:p> <urn:x> .\n");
        std::istringstream insert("<urn:b> <urn:p> \"x\" .\n<urn:d> <urn:p> <urn:new> .\n");
        tx.apply("", remove, Store::Edit::Delete);
        tx.apply("", insert, Store::Edit::Insert);
        const auto delta = tx.commit();
        require(delta.deleted == 1 && delta.inserted == 2, "group WAL fixture edits committed");
        const auto changed = DatasetStore::open_disk(root, workspace);
        for (const auto query_text : {
            "SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o",
            "SELECT ?s (COUNT(?o) AS ?n) { ?s <urn:p> ?o } GROUP BY ?s",
            "SELECT ?o (COUNT(?missing) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o",
            "SELECT ?o (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o",
            "SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o FILTER(isIRI(?o)) } GROUP BY ?o",
            "SELECT ?o (COUNT(* ) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o ORDER BY DESC(?n) OFFSET 1 LIMIT 2"
        }) {
            const auto query = parse(query_text);
            const auto ordered = [&](const Dataset& dataset) {
                Rows rows;
                dataset.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
                return rows;
            };
            require(ordered(before) == ordered(Dataset(build(base))) &&
                    ordered(changed) == ordered(Dataset(build(new_rows))),
                    "disk group IDs preserve exact pinned WAL and eager ordering");
        }
        std::stop_source stop;
        stop.request_stop();
        bool cancelled = false, emitted = false;
        try {
            changed.select(parse("SELECT ?o (COUNT(?s) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o"),
                           [&](const auto&) { emitted = true; }, 1, stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && !emitted, "cancelled ID group scan emits nothing");
    }
    const auto point = parse("SELECT ?o { <http://example.org/node/17> <urn:p> ?o }");
    const auto profile = disk.profile(point, [](const auto&) {}, 8);
    require(profile.workers == 1 && profile.output_rows == 1 &&
            profile.plan.patterns[0].so_chunks == 1 && profile.patterns[0].probe.disk_reads == 1,
            "a point lookup reads one candidate chunk on the calling thread");
    const auto reused = disk.profile(parse(
        "SELECT ?y { ?s <urn:p> ?x . ?s <urn:p> ?y } LIMIT 20"), [](const auto&) {});
    require(reused.output_rows == 20 && reused.patterns[1].probe.disk_hits != 0,
            "an indexed join reuses a chunk across repeated probes");
    require(disk.ask(parse("ASK { ?s <urn:p> <urn:hub> }")), "disk ASK stops on existence");
    const auto minimum_budget = Store::open_disk(path, 65536);
    const auto construct = parse("CONSTRUCT { ?s <urn:copy> ?o . ?s <urn:copy> ?o } WHERE { ?s <urn:p> ?o }");
    const auto constructed = minimum_budget.profile(construct, [](const auto&) {});
    require(constructed.solutions == 9000 && constructed.output_rows == 9000 &&
            constructed.algebra.construct_candidates == 18000 && constructed.algebra.construct_spill_runs > 2 &&
            constructed.algebra.construct_peak_triples < 9000 &&
            constructed.algebra.peak_workspace_bytes <= 32768 &&
            constructed.plan.operators.back() == "external-construct", "constructed graph deduplication spills");
    const auto described = minimum_budget.profile(
        parse("DESCRIBE ?s WHERE { ?s <urn:p> <urn:hub> }"), [](const auto&) {});
    require(described.algebra.describe_resources == 9000 && described.output_rows == 9002 &&
            described.algebra.describe_resource_sort.runs > 2 && described.algebra.describe_graph_sort.runs > 2 &&
            described.algebra.peak_workspace_bytes <= 16384, "DESCRIBE spills both resources and result triples");
    const auto unique_subjects = parse("SELECT DISTINCT ?s { ?s <urn:p> ?o }");
    Rows unique_rows;
    const auto unique_profile = minimum_budget.profile(unique_subjects, [&](const auto& row) {
        unique_rows.emplace_back(row.begin(), row.end());
    });
    std::sort(unique_rows.begin(), unique_rows.end());
    require(unique_rows == run(eager, unique_subjects) && unique_profile.algebra.distinct_input_rows == 9000 &&
            unique_profile.algebra.distinct_unique_rows == 9000 && unique_profile.algebra.sort_spill_runs > 2 &&
            unique_profile.algebra.peak_workspace_bytes <= 32768 &&
            unique_profile.plan.operators.back() == "external-distinct", "disk DISTINCT spills unique projections");
    const auto limited_distinct = minimum_budget.profile(
        parse("SELECT DISTINCT ?s { ?s <urn:p> ?o } LIMIT 2"), [](const auto&) {});
    require(limited_distinct.output_rows == 2 && limited_distinct.algebra.distinct_unique_rows == 2,
            "unordered disk DISTINCT applies LIMIT to unique projections");
    require(run(minimum_budget, parse("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?o }")) ==
            Rows{{"\"9000\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},
            "disk COUNT streams under the minimum memory budget");
    const std::string integer_type = "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const auto distinct_counts = parse(
        "SELECT (COUNT(DISTINCT STR(?s)) AS ?n) (COUNT(DISTINCT ?o) AS ?objects) "
        "(COUNT(DISTINCT (1 / 0)) AS ?errors) { ?s <urn:p> ?o }");
    const auto distinct_count_profile = minimum_budget.profile(distinct_counts, [&](const auto& row) {
        require(Rows{{row.begin(), row.end()}} ==
                    Rows{{"\"9000" + integer_type, "\"1" + integer_type, "\"0" + integer_type}},
                "disk distinct counts preserve overlapping runs and skip expression errors");
    });
    require(distinct_count_profile.output_rows == 1 &&
            distinct_count_profile.algebra.aggregate_distinct_spill_runs > 2 &&
            distinct_count_profile.algebra.aggregate_distinct_merge_passes > 1 &&
            distinct_count_profile.algebra.peak_workspace_bytes <= 32768,
            "COUNT(DISTINCT expression) spills for the implicit group");
    require(run(minimum_budget, parse("SELECT (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:missing> ?o }")) ==
            Rows{{"\"0" + integer_type}}, "empty implicit group has zero distinct values");
    const auto distinct_solutions = parse(
        "SELECT ?o (COUNT(DISTINCT *) AS ?n) (COUNT(*) AS ?rows) "
        "{ ?s <urn:p> ?o VALUES ?x { <urn:duplicate> <urn:duplicate> } } "
        "GROUP BY ?o HAVING (COUNT(DISTINCT *) = 9000)");
    const auto distinct_solution_profile = minimum_budget.profile(distinct_solutions, [&](const auto& row) {
        require(Rows{{row.begin(), row.end()}} ==
                    Rows{{"<urn:hub>", "\"9000" + integer_type, "\"18000" + integer_type}},
                "visible and hidden solution counts deduplicate repeated bindings across runs");
    });
    require(distinct_solution_profile.output_rows == 1 && distinct_solution_profile.algebra.group_spill_runs > 2 &&
            distinct_solution_profile.algebra.aggregate_distinct_spill_runs > 2,
            "COUNT(DISTINCT *) spills within an explicit group after grouping spills");
    const auto distinct_by_length = parse(
        "SELECT ?len (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:p> ?o } GROUP BY (STRLEN(STR(?s)) AS ?len) ORDER BY ?len");
    require(run(minimum_budget, distinct_by_length) == run(eager, distinct_by_length),
            "each group starts a new distinct count after the previous group spills");
    const auto grouped_page = parse("SELECT ?s (COUNT(*) AS ?n) { ?s <urn:p> ?o } "
                                    "GROUP BY ?s ORDER BY DESC(?s) LIMIT 7 OFFSET 1");
    Rows eager_groups, disk_groups;
    eager.select(grouped_page, [&](const auto& row) { eager_groups.emplace_back(row.begin(), row.end()); });
    const auto group_profile = minimum_budget.profile(grouped_page, [&](const auto& row) {
        disk_groups.emplace_back(row.begin(), row.end());
    });
    require(disk_groups == eager_groups && disk_groups.size() == 7 &&
            group_profile.algebra.aggregate_groups == 9000 && group_profile.algebra.group_spill_runs > 2 &&
            group_profile.algebra.group_merge_passes > 1 && group_profile.algebra.group_peak_rows < 9000 &&
            group_profile.algebra.sort_peak_rows == 8 && group_profile.algebra.peak_workspace_bytes <= 32768,
            "disk grouping spills thousands of groups before sorted pagination");
    require(group_profile.timing.nanoseconds(triplebit::QueryProfile::Phase::Group) != 0 &&
            group_profile.timing.nanoseconds(triplebit::QueryProfile::Phase::Sort) != 0,
            "profile times disk grouping and result ordering separately");
    const auto one_group = minimum_budget.profile(
        parse("SELECT ?o (COUNT(*) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o HAVING (COUNT(*) = 9000)"),
        [](const auto& row) {
            require(row[0] == "<urn:hub>" && row[1] == "\"9000\"^^<http://www.w3.org/2001/XMLSchema#integer>",
                    "one group combines contributions from all runs");
        });
    require(one_group.output_rows == 1 && one_group.algebra.group_spill_runs > 1,
            "merged group spans multiple runs");
    require(run(disk, parse("SELECT ?o (COUNT(DISTINCT *) AS ?n) { VALUES ?s { "
                            "<http://example.org/node/0> <http://example.org/node/0> <http://example.org/node/1> } "
                            "?s <urn:p> ?o } GROUP BY ?o")) ==
            Rows{{"<urn:hub>", "\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},
            "disk COUNT(DISTINCT *) keeps all input bindings");
    const auto full_sort = parse("SELECT ?s { ?s <urn:p> ?o } ORDER BY ?s");
    Rows full_rows, spilled_rows;
    eager.select(full_sort, [&](const auto& row) { full_rows.emplace_back(row.begin(), row.end()); });
    const auto spill_profile = minimum_budget.profile(full_sort, [&](const auto& row) {
        spilled_rows.emplace_back(row.begin(), row.end());
    });
    require(spilled_rows == full_rows && spill_profile.algebra.sort_spill_runs > 2 &&
            spill_profile.algebra.sort_merge_passes > 1 && spill_profile.algebra.sort_spill_bytes > 65536 &&
            spill_profile.algebra.sort_peak_rows < full_rows.size() &&
            spill_profile.algebra.peak_workspace_bytes <= 32768, "full disk sort merges runs under the query budget");
    const auto top = parse("SELECT ?s { ?s <urn:p> ?o } ORDER BY ?s LIMIT 3");
    Rows top_rows;
    const auto top_profile = minimum_budget.profile(top, [&](const auto& row) {
        top_rows.emplace_back(row.begin(), row.end());
    });
    require(top_rows.size() == 3 && std::equal(top_rows.begin(), top_rows.end(), full_rows.begin()),
            "bounded sorting returns the first three rows of a full eager sort");
    require(top_profile.algebra.sort_input_rows == 9000 && top_profile.algebra.sort_peak_rows == 3 &&
            top_profile.algebra.sort_spill_runs == 0 && top_profile.plan.operators.back() == "top-k-sort",
            "disk top-k stores small LIMIT results without spilling");
    const auto large_top = parse("SELECT ?s { ?s <urn:p> ?o } ORDER BY ?s LIMIT 1500 OFFSET 250");
    Rows large_top_rows;
    const auto large_top_profile = minimum_budget.profile(large_top, [&](const auto& row) {
        large_top_rows.emplace_back(row.begin(), row.end());
    });
    require(large_top_rows.size() == 1500 &&
            std::equal(large_top_rows.begin(), large_top_rows.end(), full_rows.begin() + 250) &&
            large_top_profile.offset_rows == 250 && large_top_profile.algebra.sort_spill_runs > 1,
            "oversized top-k merges spilled runs before applying OFFSET and LIMIT");
    const auto multiple_keys = parse("SELECT ?s { ?s <urn:p> ?o OPTIONAL { ?s <urn:score> ?v } } "
                                     "ORDER BY DESC(?v) DESC(?s)");
    Rows eager_keys, disk_keys;
    eager.select(multiple_keys, [&](const auto& row) { eager_keys.emplace_back(row.begin(), row.end()); });
    const auto key_profile = disk.profile(multiple_keys, [&](const auto& row) {
        disk_keys.emplace_back(row.begin(), row.end());
    });
    require(disk_keys == eager_keys && disk_keys[0] == Rows::value_type{"<http://example.org/node/23>"} &&
            disk_keys[1] == Rows::value_type{"<http://example.org/node/17>"} &&
            key_profile.algebra.sort_spill_runs > 1, "spilled sort preserves typed, unbound and hidden keys");
    const auto ordered_distinct = parse("SELECT DISTINCT ?o { ?s <urn:p> ?o } ORDER BY ?s");
    const auto distinct_profile = minimum_budget.profile(ordered_distinct, [](const auto&) {});
    require(distinct_profile.output_rows == 1 && distinct_profile.algebra.sort_spill_runs > 1 &&
            distinct_profile.algebra.distinct_input_rows == 9000 && distinct_profile.algebra.distinct_unique_rows == 1 &&
            distinct_profile.algebra.sort_input_rows == 1, "duplicates across runs collapse before final ordering");
    const auto best_rank = parse("SELECT DISTINCT ?o { ?s ?p ?o } ORDER BY ?s DESC(?p) LIMIT 2");
    Rows ranked, expected_ranked;
    eager.select(best_rank, [&](const auto& row) { expected_ranked.emplace_back(row.begin(), row.end()); });
    const auto rank_profile = minimum_budget.profile(best_rank, [&](const auto& row) {
        ranked.emplace_back(row.begin(), row.end());
    });
    require(ranked.size() == 2 && ranked.front() == Rows::value_type{"<urn:hub>"} &&
            ranked == expected_ranked && rank_profile.algebra.sort_spill_runs > 1 &&
            rank_profile.algebra.distinct_unique_rows > rank_profile.output_rows,
            "spilled DISTINCT keeps the best hidden order keys before ORDER BY and LIMIT");
    Rows ordered_unique;
    const auto ordered_unique_profile = minimum_budget.profile(
        parse("SELECT DISTINCT ?s { ?s <urn:p> ?o } ORDER BY DESC(?s)"),
        [&](const auto& row) { ordered_unique.emplace_back(row.begin(), row.end()); });
    require(ordered_unique == Rows(full_rows.rbegin(), full_rows.rend()) &&
            ordered_unique_profile.algebra.sort_input_rows == 9000 &&
            ordered_unique_profile.algebra.sort_spill_runs > unique_profile.algebra.sort_spill_runs,
            "ordered DISTINCT spills both projection deduplication and final ordering");
    const auto unbound = parse("SELECT DISTINCT ?v { ?s <urn:p> ?o OPTIONAL { ?s <urn:score> ?v } } ORDER BY ?v");
    Rows unbound_rows;
    const auto unbound_profile = disk.profile(unbound, [&](const auto& row) {
        unbound_rows.emplace_back(row.begin(), row.end());
    });
    require(unbound_rows == Rows{{""}, {"\"2\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
                                 {"\"10\"^^<http://www.w3.org/2001/XMLSchema#decimal>"}} &&
            unbound_profile.algebra.sort_spill_runs > 1, "disk DISTINCT deduplicates unbound values");
    std::stop_source cancellation;
    std::size_t rows_before_cancel = 0;
    require_error([&] {
        minimum_budget.select_parallel(full_sort, [&](const auto&) {
            ++rows_before_cancel;
            cancellation.request_stop();
        }, 1, cancellation.get_token());
    }, "cancellation stops reading a merged run");
    require(rows_before_cancel == 1, "cancellation arrives during merged output and stops further callbacks");
    const auto large_records_path = temp.path / "large-records.tb";
    const auto payload = [](char c) { return "\"" + std::string(12000, c) + "\""; };
    build("<urn:c> <urn:p> " + payload('c') + " .\n<urn:a> <urn:p> " + payload('a') +
          " .\n<urn:b> <urn:p> " + payload('b') + " .\n").save(large_records_path);
    const auto large_records = Store::open_disk(large_records_path, 65536);
    Rows records;
    const auto record_profile = large_records.profile(parse("SELECT ?o { ?s <urn:p> ?o } ORDER BY ?s"),
        [&](const auto& row) { records.emplace_back(row.begin(), row.end()); });
    require(records == Rows{{payload('a')}, {payload('b')}, {payload('c')}} &&
            record_profile.algebra.sort_spill_runs == 3, "large records bypass the run buffer and merge correctly");
    const auto selective = parse("SELECT ?s WHERE { ?s <urn:p> ?o . ?o <urn:r> ?s FILTER(isIRI(?s)) }");
    const auto advanced_join = disk.profile(selective, [](const auto&) {});
    require(run(disk, selective) == Rows{{"<http://example.org/node/17>"}} &&
            run(disk, selective) == run(eager, selective) && advanced_join.bgp_subplans == 1 &&
            advanced_join.bgp_rows == 1 && advanced_join.algebra.scans.opens == 2 &&
            advanced_join.algebra.scans.rows == 2, "disk algebra starts the indexed join from the selective triple");
    disk.save(copy);
    require(Store::verify(copy) == disk.size() && run(Store::open_disk(copy, budget), point) == run(disk, point),
            "a disk store can copy its pinned snapshot");

    std::istringstream removal("<urn:hub> <urn:q> <urn:tail> .");
    require(Store::edit_snapshot(path, removal, Store::Edit::Delete) == 1, "indexed snapshot remains editable");
    const auto ask = parse("ASK { <urn:hub> <urn:q> <urn:tail> }");
    require(disk.ask(ask) && !Store::open_disk(path, budget).ask(ask), "disk readers retain their snapshot inode");

    // Corrupt the first compressed SO payload without touching its persisted descriptor.
    auto corrupt = read(copy);
    const auto footer = corrupt.size() - 124;
    const auto u64 = [&](std::size_t at) {
        std::uint64_t value = 0;
        for (unsigned i = 0; i < 8; ++i) value |= std::uint64_t{static_cast<unsigned char>(corrupt[at + i])} << (i * 8);
        return value;
    };
    const auto chunk_table = u64(footer + (2 + 2 * 3) * 8);
    corrupt[u64(chunk_table + 16)] ^= 1;
    write(copy, corrupt);
    const auto damaged = Store::open_disk(copy, budget);
    require_error([&] { damaged.select(point, [](const auto&) {}); }, "disk query rejects corrupted chunk payload");
}

void bounded_disk_range_guards() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "range-guards.tb";
    constexpr std::string_view xsd = "http://www.w3.org/2001/XMLSchema#";
    std::ostringstream data;
    const auto typed = [&](const char* node, std::string_view value, std::string_view datatype) {
        data << "<urn:" << node << "> <urn:score> \"" << value << "\"^^<" << xsd << datatype << "> .\n";
    };
    const auto features = [&](const char* node) {
        data << "<urn:" << node << "> <urn:feature> <urn:a> .\n"
             << "<urn:" << node << "> <urn:feature> <urn:b> .\n"
             << "<urn:" << node << "> <urn:label> \"" << node << "\" .\n";
    };
    features("seed");
    typed("seed", "2147483647", "integer");
    for (auto node : {"good", "wide", "decimal", "boundary", "below", "error"}) features(node);
    typed("good", "+2147483646", "integer");
    typed("wide", "2147483648", "integer");
    typed("decimal", "2147483647.25", "decimal");
    typed("boundary", "2147483637", "integer");
    typed("below", "8", "integer");
    typed("error", "not-an-integer", "integer");

    const auto eager = build(data.str());
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const std::string body =
        "<urn:seed> <urn:feature> ?feature . ?s <urn:feature> ?feature . "
        "<urn:seed> <urn:score> ?original . ?s <urn:score> ?v . ?s <urn:label> ?label . "
        "FILTER(?s != <urn:seed>) ";
    const auto query = parse("SELECT ?s { " + body +
        "FILTER(?v < (?original + 10) && ?v > (?original - 10)) } ORDER BY ?s");
    // The reordered conjunction is equally safe; separate filters remain
    // a deliberately unoptimized control for this narrow guard.
    const auto reversed = parse("SELECT ?s { " + body +
        "FILTER(?v > (?original - 10) && ?v < (?original + 10)) } ORDER BY ?s");
    const auto control = parse("SELECT ?s { " + body +
        "FILTER(?v > (?original - 10)) FILTER(?v < (?original + 10)) } ORDER BY ?s");
    const Rows want{{"<urn:decimal>"}, {"<urn:decimal>"}, {"<urn:good>"},
                    {"<urn:good>"}, {"<urn:wide>"}, {"<urn:wide>"}};
    Rows observed, unpruned;
    const auto optimized = disk.profile(query, [&](const auto& row) { observed.emplace_back(row.begin(), row.end()); });
    const auto baseline = disk.profile(control, [&](const auto& row) { unpruned.emplace_back(row.begin(), row.end()); });
    Rows reverse_rows;
    const auto reverse_profile = disk.profile(reversed, [&](const auto& row) {
        reverse_rows.emplace_back(row.begin(), row.end());
    });
    const auto nested = parse(
        "SELECT ?s { <urn:seed> <urn:feature> ?feature . ?s <urn:feature> ?feature . "
        "<urn:seed> <urn:score> ?original . ?s <urn:score> ?v . ?s <urn:label> ?label . "
        "FILTER(?s != <urn:seed> && ?v > (?original - 10) && ?v < (?original + 10)) } ORDER BY ?s");
    Rows nested_rows;
    const auto nested_profile = disk.profile(nested, [&](const auto& row) {
        nested_rows.emplace_back(row.begin(), row.end());
    });
    require(observed == want && reverse_rows == want && nested_rows == want && unpruned == want &&
            run(eager, query) == want && run(eager, reversed) == want && run(eager, nested) == want &&
            optimized.bgp_rows == reverse_profile.bgp_rows && optimized.bgp_rows == nested_profile.bgp_rows &&
            optimized.bgp_rows < baseline.bgp_rows,
            "both integer range orders and nested pure conjunction preserve arithmetic, bag, errors and fallback");
    const auto unsafe = parse("SELECT ?s { " + body +
        "FILTER((?v > (?original - 10) && ?v < (?original + 10)) || isIRI(?s)) }");
    require(run(disk, unsafe) == run(eager, unsafe), "range guard cannot prune disjunction");
    // Multiple possible centers exercise ID-keyed cache refresh; the wide,
    // decimal and invalid terms must still reach the general evaluator.
    const auto multiple_centers = parse(
        "SELECT ?seed ?s ?v ?original { ?seed <urn:feature> ?f . ?s <urn:feature> ?f . "
        "?seed <urn:score> ?original . ?s <urn:score> ?v . "
        "FILTER(?s != ?seed) FILTER(?v > (?original - 10) && ?v < (?original + 10)) }");
    static thread_local std::size_t range_probes = 0, range_decodes = 0;
    const auto count_range = [](triplebit::detail::RecoveryStage stage) {
        if (stage == triplebit::detail::RecoveryStage::DiskRangeValueProbe) ++range_probes;
        if (stage == triplebit::detail::RecoveryStage::DiskRangeValueDecode) ++range_decodes;
    };
    const auto previous_hook = triplebit::detail::recovery_test_hook;
    range_probes = range_decodes = 0;
    triplebit::detail::recovery_test_hook = count_range;
    const auto multiple_disk = run(disk, multiple_centers);
    triplebit::detail::recovery_test_hook = previous_hook;
    require(multiple_disk == run(eager, multiple_centers) && range_probes > range_decodes && range_decodes > 0,
            "range guard cache reuses numeric and nonnumeric IDs without altering changing centers");

    // Force more dictionary values than the direct-map cache has slots.
    // Exact ID comparisons must turn collisions into re-decodes, not a
    // cached value from another RDF term. Repeat values across join rows.
    std::ostringstream wide;
    const auto feature = [&](const std::string& node, std::string_view v) {
        wide << "<" << node << "> <urn:feature> <urn:a> .\n"
             << "<" << node << "> <urn:feature> <urn:b> .\n"
             << "<" << node << "> <urn:score> \"" << v << "\"^^<" << xsd << "integer> .\n"
             << "<" << node << "> <urn:label> \"item\" .\n";
    };
    feature("urn:seed", "70");
    for (unsigned i = 0; i < 160; ++i) feature("urn:item:" + std::to_string(i), std::to_string(i));
    const auto wide_eager = build(wide.str());
    const auto wide_path = temp.path / "range-guard-collisions.tb";
    wide_eager.save(wide_path);
    const auto wide_disk = Store::open_disk(wide_path, 1024 * 1024);
    range_probes = range_decodes = 0;
    triplebit::detail::recovery_test_hook = count_range;
    const auto wide_result = run(wide_disk, query);
    triplebit::detail::recovery_test_hook = previous_hook;
    require(wide_result == run(wide_eager, query) && wide_result.size() == 38 &&
            range_decodes > 64 && range_probes >= range_decodes,
            "range guard cache collisions preserve exact result bags");

    const auto wide_workspace = Store::open_disk(wide_path, 8 * 1024 * 1024);
    range_probes = range_decodes = 0;
    triplebit::detail::recovery_test_hook = count_range;
    const auto large_result = run(wide_workspace, query);
    triplebit::detail::recovery_test_hook = previous_hook;
    require(large_result == wide_result && range_probes >= range_decodes && range_decodes > 0,
            "range filter result bags are independent of available query workspace");

    // A direct xsd:integer lexical path must have the same rejection/
    // fallback boundaries as the RDF evaluator. Derived datatypes keep
    // their own facets; invalid lexical forms are never used to prune.
    std::ostringstream lexical;
    const auto number = [&](std::string_view node, std::string_view value, std::string_view datatype) {
        lexical << "<urn:" << node << "> <urn:feature> <urn:a> .\n"
                << "<urn:" << node << "> <urn:feature> <urn:b> .\n"
                << "<urn:" << node << "> <urn:score> \"" << value << "\"^^<" << xsd << datatype << "> .\n"
                << "<urn:" << node << "> <urn:label> \"item\" .\n";
    };
    number("seed", "0", "integer");
    number("positive_zero", "+0", "integer");
    number("negative_zero", "-0", "integer");
    number("leading_zero", "0007", "integer");
    number("positive_leading", "+008", "integer");
    number("negative", "-9", "integer");
    number("upper_bound", "10", "integer");
    number("lower_bound", "-10", "integer");
    number("not_lexical", "+-1", "integer");
    number("whitespace", " 1", "integer");
    number("empty", "", "integer");
    number("overflow", "2147483648", "integer");
    number("below_i32", "-2147483649", "integer");
    number("derived_valid", "7", "int");
    number("derived_bad", "-1", "unsignedByte");
    number("derived_bad2", "128", "byte");
    number("derived_bad3", "-0", "positiveInteger");
    const auto lexical_eager = build(lexical.str());
    const auto lexical_path = temp.path / "range-guard-lexical.tb";
    lexical_eager.save(lexical_path);
    const auto lexical_disk = Store::open_disk(lexical_path, 1024 * 1024);
    const auto lex_expected = run(lexical_eager, query);
    require(lex_expected.size() == 12 && run(lexical_disk, query) == lex_expected &&
            run(lexical_disk, reversed) == lex_expected && run(lexical_disk, control) == lex_expected,
            "direct integer lexicals and derived facets preserve strict numeric range and errors");

    // This filter inside OPTIONAL must be evaluated with the final joined
    // row; it may not consume the left row when the range does not pass.
    const auto optional = parse("SELECT ?s ?label { VALUES ?s { <urn:below> <urn:good> } OPTIONAL { " + body +
        "FILTER(?v < (?original + 10) && ?v > (?original - 10)) } } ORDER BY ?s");
    const auto eager_optional = run(eager, optional);
    require(run(disk, optional) == eager_optional && eager_optional.size() == 3 &&
            eager_optional[0] == Rows::value_type{"<urn:below>", ""},
            "numeric range precheck preserves left-join fallback");
    std::cout << "Disk integer range precheck preserves bags, arithmetic and optional fallback\n";
}

void bounded_constant_integer_windows() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "constant-integer-window.tb";
    constexpr std::string_view xsd = "http://www.w3.org/2001/XMLSchema#";
    std::ostringstream source;
    const auto item = [&](std::string_view node, std::string_view value, std::string_view datatype,
                          std::string_view due = "1") {
        source << "<urn:" << node << "> <urn:supplier> <urn:factory> .\n"
               << "<urn:" << node << "> <urn:tag> <urn:a> .\n"
               << "<urn:" << node << "> <urn:tag> <urn:b> .\n"
               << "<urn:" << node << "> <urn:due> \"" << due << "\"^^<" << xsd << "integer> .\n";
        if (!datatype.empty()) source << "<urn:" << node << "> <urn:qty> \"" << value << "\"^^<" << xsd << datatype << "> .\n";
    };
    item("lower", "-2", "integer", "0");
    item("zero", "0", "integer", "3");
    item("negative", "-1", "integer");
    item("upper", "2", "integer");
    item("below", "-3", "integer");
    item("max", "2147483647", "integer");
    item("min", "-2147483648", "integer");
    item("plus", "+01", "integer");
    item("leading", "01", "integer");
    item("negative_zero", "-0", "integer");
    item("plus_outside", "+2", "integer");
    item("decimal", "1.25", "decimal");
    item("float", "1.5E0", "float");
    item("nan", "NaN", "double");
    item("derived", "1", "int");
    item("derived_invalid", "-1", "unsignedByte");
    item("wide", "2147483648", "integer");
    item("invalid", "oops", "integer");
    item("unbound", "", "");
    source << "<urn:plain> <urn:supplier> <urn:factory> .\n"
           << "<urn:plain> <urn:qty> \"text\" .\n"
           << "<urn:plain> <urn:tag> <urn:a> .\n"
           << "<urn:plain> <urn:tag> <urn:b> .\n";
    const auto eager = build(source.str());
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const std::string body = "?s <urn:supplier> <urn:factory> ; <urn:qty> ?v ; <urn:tag> ?tag . ";
    const auto query = [&](std::string_view filter) {
        return parse("SELECT ?s ?v { " + body + std::string(filter) + " } ORDER BY ?s ?v");
    };
    const auto profile = [&](const triplebit::Query& q, Rows& rows) {
        return disk.profile(q, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    };
    const auto eligible = query("FILTER(?v >= -2 && ?v < 2)");
    const auto separate = query("FILTER(?v >= -2) FILTER(?v < 2)");
    Rows opt, original;
    const auto a = profile(eligible, opt), b = profile(separate, original);
    require(opt == original && run(disk, eligible) == run(eager, eligible) &&
            opt.size() == 18 && b.bgp_rows - a.bgp_rows == 8,
            "constant integer window prunes only four canonical outside values, retains duplicate/typed lexical fallback");
    for (const auto& filter : {"FILTER(?v < 2 && ?v >= -2)",
                               "FILTER(?v >= -2 && (?v < 2))"}) {
        Rows rows;
        const auto p = profile(query(filter), rows);
        require(rows == opt && p.bgp_rows == a.bgp_rows, "constant integer bounds order and conjunction preserve bag");
    }
    // Unsupported bounds or conjunction leaves cannot trigger the new guard.
    for (const auto& filter : {"FILTER((?v >= -2 && ?v < 2) || false)",
                               "FILTER(!(?v < -2) && ?v < 2)",
                               "FILTER(?v >= -2.0 && ?v < 2.0)",
                               "FILTER(?v >= \"-02\"^^<http://www.w3.org/2001/XMLSchema#integer> && ?v < 2)",
                               "FILTER(?v >= -2 && ?v < 2 && ?s != <urn:never>)",
                               "FILTER(?v >= -2 && ?v >= -2 && ?v < 2)",
                               "FILTER(?v >= 2 && ?v < 2)"}) {
        auto q = query(filter);
        Rows rows;
        const auto p = profile(q, rows);
        require(run(disk, q) == run(eager, q) && p.bgp_rows == b.bgp_rows,
                "unsupported constant-window syntax or lexical bounds keep original complete-row evaluation");
    }
    const auto extreme = query("FILTER(?v >= -2147483648 && ?v < 2147483647)");
    Rows extreme_rows;
    const auto extreme_profile = profile(extreme, extreme_rows);
    require(run(disk, extreme) == run(eager, extreme) && b.bgp_rows - extreme_profile.bgp_rows == 2,
            "checked int32 inclusive minimum and exclusive maximum without overflow");
    const auto two = parse("SELECT ?s ?v ?d { ?s <urn:supplier> <urn:factory> ; <urn:qty> ?v ; <urn:due> ?d . "
                           "FILTER(?v >= -2 && ?v < 2 && ?d >= 0 && ?d < 3) } ORDER BY ?d ?s LIMIT 5");
    Rows two_rows, eager_two;
    auto actual_two = disk.profile(two, [&](const auto& row) { two_rows.emplace_back(row.begin(), row.end()); });
    eager.select(two, [&](const auto& row) { eager_two.emplace_back(row.begin(), row.end()); });
    require(two_rows == eager_two && actual_two.bgp_rows < b.bgp_rows / 2 && two_rows.size() == 5,
            "multiple complete constant windows preserve exact ordered LIMIT results");
    const auto aggregate = parse("SELECT ?tag (COUNT(?s) AS ?n) (SUM(?v) AS ?total) { " + body +
                                 "FILTER(?v >= -2 && ?v < 2) } GROUP BY ?tag ORDER BY ?tag");
    Rows aggregate_rows, eager_aggregate;
    const auto aggregate_profile = profile(aggregate, aggregate_rows);
    eager.select(aggregate, [&](const auto& row) { eager_aggregate.emplace_back(row.begin(), row.end()); });
    require(aggregate_rows == eager_aggregate && aggregate_profile.bgp_rows == a.bgp_rows &&
            aggregate_profile.algebra.aggregate_input_rows == opt.size(),
            "constant integer window preserves ordered COUNT, SUM, grouping and bag multiplicity");
    const auto optional = parse("SELECT ?s ?v { VALUES ?s { <urn:lower> <urn:upper> <urn:unbound> } OPTIONAL { " +
        body + "FILTER(?v >= -2 && ?v < 2) } } ORDER BY ?s ?v");
    require(run(disk, optional) == run(eager, optional) && run(disk, optional).size() == 4,
            "OPTIONAL retains original unbound fallback and duplicate rows");
    triplebit::Dataset named_disk(disk), named_eager(eager);
    named_disk.add_graph("<urn:scope>", disk);
    named_eager.add_graph("<urn:scope>", eager);
    const auto scoped = parse("SELECT ?s ?v { GRAPH <urn:scope> { " + body +
        "FILTER(?v >= -2 && ?v < 2) } } ORDER BY ?s ?v");
    Rows scoped_disk, scoped_eager;
    named_disk.select(scoped, [&](const auto& row) { scoped_disk.emplace_back(row.begin(), row.end()); });
    named_eager.select(scoped, [&](const auto& row) { scoped_eager.emplace_back(row.begin(), row.end()); });
    require(scoped_disk == scoped_eager && scoped_disk == opt, "named mandatory BGP preserves exact source scope");
    // A checked value used for pre-rejection must not bypass its checksum.
    const auto broken_path = temp.path / "constant-window-broken.tb";
    auto raw = read(path);
    const auto at = raw.find("2147483647");
    require(at != std::string::npos && raw.find("2147483647", at + 1) == std::string::npos,
            "unique touched canonical integer lexical bytes in snapshot");
    raw[at] ^= 1;
    write(broken_path, raw);
    const auto broken = Store::open_disk(broken_path, 1024 * 1024);
    require_error([&] { run(broken, eligible); }, "constant integer precheck still rejects touched corrupted record");
    std::stop_source stop;
    std::size_t emitted = 0;
    bool cancelled = false;
    try {
        disk.select_parallel(parse("SELECT ?s ?v { " + body + "FILTER(?v >= -2 && ?v < 2) }"),
            [&](const auto&) { ++emitted; stop.request_stop(); }, 1, stop.get_token());
    } catch (const std::runtime_error& error) {
        cancelled = std::string_view(error.what()) == "query cancelled";
    }
    require(cancelled && emitted == 1, "constant integer window retains cooperative cancellation");
}

void bounded_disk_constant_reuse() {
    using triplebit::Store;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "constant-reuse.tb";
    std::ostringstream source;
    source << "<urn:a> <urn:edge> <urn:b> .\n"
           << "<urn:b> <urn:edge> <urn:c> .\n"
           << "<urn:c> <urn:edge> <urn:d> .\n";
    for (unsigned i = 0; i < 20; ++i)
        source << "<urn:root> <urn:p" << i << "> <urn:answer> .\n";
    const auto eager = build(source.str());
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);

    static thread_local std::size_t actual = 0, reused = 0;
    const auto observer = [](RecoveryStage stage) {
        if (stage == RecoveryStage::DiskConstantLookup) ++actual;
        if (stage == RecoveryStage::DiskConstantReuse) ++reused;
    };
    const auto count = [&](const triplebit::Query& query) {
        actual = reused = 0;
        const auto previous = triplebit::detail::recovery_test_hook;
        triplebit::detail::recovery_test_hook = observer;
        auto got = run(disk, query);
        triplebit::detail::recovery_test_hook = previous;
        require(got == run(eager, query), "cached constant preparation preserves the exact bag");
        return got;
    };
    const auto chain = parse("SELECT ?d { <urn:a> <urn:edge> ?b . ?b <urn:edge> ?c . ?c <urn:edge> ?d }");
    require(count(chain) == Rows{{"<urn:d>"}} && actual == 2 && reused == 2,
            "three-hop basic pattern resolves repeated predicate once");
    const auto missing = parse("SELECT ?y { ?x <urn:missing> ?y . ?y <urn:missing> ?z }");
    require(count(missing).empty() && actual == 1 && reused == 1,
            "same missing constant is cached without inventing RDF results");
    std::ostringstream wide;
    wide << "SELECT ?answer { ";
    for (unsigned i = 0; i < 20; ++i) wide << "<urn:root> <urn:p" << i << "> ?answer . ";
    wide << "<urn:root> <urn:p0> ?answer . }";
    require(count(parse(wide.str())) == Rows{{"<urn:answer>"}} && actual == 21 && reused == 21,
            "bounded constant cache keeps early entries and resolves excess keys normally");
    const auto algebra_chain = parse("SELECT ?d { <urn:a> <urn:edge> ?b . ?b <urn:edge> ?c . ?c <urn:edge> ?d "
                                     "FILTER(?d != <urn:a>) }");
    require(count(algebra_chain) == Rows{{"<urn:d>"}} && actual == 2 && reused == 2,
            "filtered algebra subplan reuses repeated constants");

    // The same query terms must resolve against each active graph's own
    // dictionary; a neighboring graph has a different ID layout/result.
    const auto other = build("<urn:0> <urn:0> <urn:0> .\n"
                             "<urn:a> <urn:edge> <urn:x> .\n"
                             "<urn:x> <urn:edge> <urn:y> .\n"
                             "<urn:y> <urn:edge> <urn:z> .\n");
    const auto other_path = temp.path / "constant-other.tb";
    other.save(other_path);
    triplebit::Dataset dataset(build(""));
    dataset.add_graph("<urn:g1>", disk);
    dataset.add_graph("<urn:g2>", Store::open_disk(other_path, 1024 * 1024));
    const auto named = parse("SELECT ?g ?d { GRAPH ?g { <urn:a> <urn:edge> ?b . ?b <urn:edge> ?c . "
                             "?c <urn:edge> ?d FILTER(?d != <urn:a>) } }");
    actual = reused = 0;
    const auto previous = triplebit::detail::recovery_test_hook;
    triplebit::detail::recovery_test_hook = observer;
    Rows named_rows;
    dataset.select(named, [&](const auto& row) { named_rows.emplace_back(row.begin(), row.end()); });
    triplebit::detail::recovery_test_hook = previous;
    std::sort(named_rows.begin(), named_rows.end());
    require(named_rows == Rows{{"<urn:g1>", "<urn:d>"}, {"<urn:g2>", "<urn:z>"}} &&
            actual == 4 && reused == 4,
            "constant lookup memo is restricted to each named graph subplan");
    // A single-triple OPTIONAL with changing input subjects still performs
    // the row-dependent lookup; only the fixed predicate is memoized.
    const auto optional = parse("SELECT ?s ?o { VALUES ?s { <urn:a> <urn:b> <urn:root> <urn:a> } "
                                "OPTIONAL { ?s <urn:edge> ?o } }");
    require(count(optional) == Rows{{"<urn:a>", "<urn:b>"}, {"<urn:a>", "<urn:b>"},
                                    {"<urn:b>", "<urn:c>"}, {"<urn:root>", ""}} &&
            actual == 1 && reused == 3,
            "OPTIONAL constant memo preserves changing inputs, duplicates and missing-row fallback");
    const auto optional_missing = parse("SELECT ?s ?o { VALUES ?s { <urn:a> <urn:b> <urn:root> } "
                                        "OPTIONAL { ?s <urn:missing> ?o } }");
    require(count(optional_missing) == Rows{{"<urn:a>", ""}, {"<urn:b>", ""}, {"<urn:root>", ""}} &&
            actual == 1 && reused == 2,
            "OPTIONAL memo caches an absent predicate without consuming left rows");
    const auto graph_optional = parse("SELECT ?g ?s ?o { GRAPH ?g { VALUES ?s { <urn:a> <urn:a> } "
                                      "OPTIONAL { ?s <urn:edge> ?o } } }");
    actual = reused = 0;
    triplebit::detail::recovery_test_hook = observer;
    Rows optional_rows;
    dataset.select(graph_optional, [&](const auto& row) { optional_rows.emplace_back(row.begin(), row.end()); });
    triplebit::detail::recovery_test_hook = previous;
    std::sort(optional_rows.begin(), optional_rows.end());
    require(optional_rows == Rows{{"<urn:g1>", "<urn:a>", "<urn:b>"}, {"<urn:g1>", "<urn:a>", "<urn:b>"},
                                   {"<urn:g2>", "<urn:a>", "<urn:x>"}, {"<urn:g2>", "<urn:a>", "<urn:x>"}} &&
            actual == 2 && reused == 2,
            "OPTIONAL memo never mixes named graph dictionaries");
    std::cout << "Disk basic and algebra constant lookup reuse preserves positive, negative and graph-scoped results\n";
}

void disk_optional_seeded_match() {
    const TempDirectory temp;
    const auto path = temp.path / "optional-seeded.tb";
    const auto eager = build("<urn:a> <urn:p> <urn:x> .\n"
                             "<urn:a> <urn:p> <urn:y> .\n"
                             "<urn:b> <urn:p> <urn:z> .\n"
                             "<urn:a> <urn:q> <urn:a> .\n");
    eager.save(path);
    const auto disk = triplebit::Store::open_disk(path, 1024 * 1024);
    const auto check = [&](std::string_view text, const Rows& expected) {
        const auto query = parse(std::string(text));
        require(run(eager, query) == expected && run(disk, query) == expected,
                "seeded OPTIONAL retains the full left binding and exact bag");
    };
    check("SELECT ?s ?left ?o { VALUES (?s ?left) { (<urn:a> <urn:l>) (<urn:a> <urn:l>) "
          "(<urn:missing> <urn:m>) } OPTIONAL { ?s <urn:p> ?o } }",
          {{"<urn:a>", "<urn:l>", "<urn:x>"}, {"<urn:a>", "<urn:l>", "<urn:x>"},
           {"<urn:a>", "<urn:l>", "<urn:y>"}, {"<urn:a>", "<urn:l>", "<urn:y>"},
           {"<urn:missing>", "<urn:m>", ""}});
    check("SELECT ?s ?o ?x { VALUES (?s ?o) { (<urn:a> <urn:x>) (<urn:a> <urn:z>) } "
          "OPTIONAL { ?s <urn:p> ?o } OPTIONAL { ?s <urn:q> ?x } }",
          {{"<urn:a>", "<urn:x>", "<urn:a>"}, {"<urn:a>", "<urn:z>", "<urn:a>"}});
    check("SELECT ?s ?o { VALUES ?s { <urn:a> <urn:b> } OPTIONAL { ?s <urn:p> ?o "
          "FILTER(?o = <urn:x>) } }", {{"<urn:a>", "<urn:x>"}, {"<urn:b>", ""}});
    check("SELECT ?s ?o { VALUES ?s { <urn:a> <urn:b> } OPTIONAL { ?s <urn:p> ?o . "
          "?s <urn:q> ?s } }", {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:y>"}, {"<urn:b>", ""}});
    check("SELECT ?s { VALUES ?s { <urn:a> <urn:b> } OPTIONAL { ?s <urn:q> _:anonymous } }",
          {{"<urn:a>"}, {"<urn:b>"}});
    const auto query = parse("SELECT ?s ?o { VALUES ?s { <urn:a> <urn:b> <urn:missing> } "
                             "OPTIONAL { ?s <urn:p> ?o } }");
    const auto profile = disk.profile(query, [](const auto&) {});
    require(profile.algebra.optional_matches == 3 && profile.algebra.optional_fallbacks == 1,
            "seeded matched row reuse preserves profile match and fallback counts");
    require(disk.ask(parse("ASK { VALUES ?s { <urn:a> } OPTIONAL { ?s <urn:p> ?o } "
                           "FILTER(?o = <urn:x>) }")), "early ASK stop traverses a reused binding");
}

void disk_optional_subject_hint() {
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "optional-subject-hint.tb";
    const auto eager = build("<urn:a> <urn:category> <urn:g1> .\n"
                             "<urn:a> <urn:category> <urn:g2> .\n"
                             "<urn:b> <urn:category> <urn:g1> .\n"
                             "<urn:a> <urn:tag> <urn:x> .\n"
                             "<urn:a> <urn:tag> <urn:y> .\n"
                             "<urn:b> <urn:other> <urn:z> .\n"
                             "_:blank <urn:category> <urn:blank-group> .\n"
                             "_:blank <urn:tag> <urn:blank-tag> .\n");
    eager.save(path);
    const auto disk = triplebit::Store::open_disk(path, 1024 * 1024);
    static thread_local std::size_t reused = 0;
    const auto observer = [](RecoveryStage s) {
        if (s == RecoveryStage::DiskOptionalSubjectReuse) ++reused;
    };
    const auto check = [&](std::string_view text, const Rows& expected, std::size_t count) {
        const auto query = parse(std::string(text));
        reused = 0;
        const auto previous = triplebit::detail::recovery_test_hook;
        triplebit::detail::recovery_test_hook = observer;
        const auto rows = run(disk, query);
        triplebit::detail::recovery_test_hook = previous;
        require(rows == expected && rows == run(eager, query) && reused == count,
                "live subject hint stays bound to one row, variable and graph");
    };
    check("SELECT ?s ?tag { VALUES ?g { <urn:g1> <urn:g2> } ?s <urn:category> ?g "
          "OPTIONAL { ?s <urn:tag> ?tag } }",
          {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:y>"},
           {"<urn:a>", "<urn:y>"}, {"<urn:b>", ""}}, 3);
    check("SELECT ?s ?tag { VALUES ?s { <urn:a> <urn:b> } OPTIONAL { ?s <urn:tag> ?tag } }",
          {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:y>"}, {"<urn:b>", ""}}, 0);
    check("SELECT ?s ?tag { VALUES ?g { <urn:g1> } ?s <urn:category> ?g "
          "BIND(?s AS ?copy) OPTIONAL { ?copy <urn:tag> ?tag } }",
          {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:y>"}, {"<urn:b>", ""}}, 0);
    check("SELECT ?s ?tag { ?s <urn:category> <urn:g1> "
          "OPTIONAL { ?s <urn:tag> ?tag } FILTER(BOUND(?tag)) }",
          {{"<urn:a>", "<urn:x>"}, {"<urn:a>", "<urn:y>"}}, 2);
    check("SELECT ?s ?tag { VALUES ?g { <urn:g1> } ?s <urn:category> ?g "
          "OPTIONAL { ?g <urn:tag> ?tag } }", {{"<urn:a>", ""}, {"<urn:b>", ""}}, 0);
    check("SELECT ?tag { ?s <urn:category> <urn:blank-group> OPTIONAL { ?s <urn:tag> ?tag } }",
          {{"<urn:blank-tag>"}}, 0);
    const auto other_path = temp.path / "optional-other-graph.tb";
    build("<urn:0> <urn:0> <urn:0> .\n<urn:a> <urn:category> <urn:g1> .\n"
          "<urn:a> <urn:tag> <urn:other-tag> .\n").save(other_path);
    triplebit::Dataset dataset(build(""));
    dataset.add_graph("<urn:left>", disk);
    dataset.add_graph("<urn:right>", triplebit::Store::open_disk(other_path, 1024 * 1024));
    reused = 0;
    const auto previous = triplebit::detail::recovery_test_hook;
    triplebit::detail::recovery_test_hook = observer;
    Rows named_rows;
    dataset.select(parse("SELECT ?g ?s ?tag { GRAPH ?g { ?s <urn:category> <urn:g1> "
                         "OPTIONAL { ?s <urn:tag> ?tag } } }"),
                   [&](const auto& row) { named_rows.emplace_back(row.begin(), row.end()); });
    triplebit::detail::recovery_test_hook = previous;
    std::sort(named_rows.begin(), named_rows.end());
    require(named_rows == Rows{{"<urn:left>", "<urn:a>", "<urn:x>"},
                               {"<urn:left>", "<urn:a>", "<urn:y>"},
                               {"<urn:left>", "<urn:b>", ""},
                               {"<urn:right>", "<urn:a>", "<urn:other-tag>"}} && reused == 3,
            "subject hints are isolated by active graph");
    require(disk.ask(parse("ASK { ?s <urn:category> <urn:g1> OPTIONAL { ?s <urn:tag> ?tag } "
                           "FILTER(BOUND(?tag)) }")), "subject hint restored after ASK early stop");
}

void bounded_disk_predicate_filter() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "predicate-filter.tb";
    const auto eager = build(R"(
        <urn:a> <urn:group> <urn:chosen> .
        <urn:b> <urn:group> <urn:chosen> .
        <urn:c> <urn:group> <urn:chosen> .
        <urn:a> <urn:p> <urn:out> .
        <urn:b> <urn:\u0070> <urn:out> .
        <urn:a> <urn:q> <urn:noise> .
        <urn:c> <urn:q> <urn:noise> .
        <urn:p> <urn:group> <urn:chosen> .
        <urn:p> <urn:p> <urn:self> .
    )");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const auto body = "?s <urn:group> <urn:chosen> . ?s ?edge ?out . ";
    const auto query = parse(std::string("SELECT ?edge ?out { ") + body +
        R"(FILTER(sameTerm(<urn:\u0070>, ?edge)) } ORDER BY ?out)");
    // For a matched predicate, BOUND is always true. It deliberately keeps
    // the control out of the single-filter optimization.
    const auto control = parse(std::string("SELECT ?edge ?out { ") + body +
        "FILTER(sameTerm(?edge, <urn:p>) && BOUND(?edge)) } ORDER BY ?out");
    const Rows want{{"<urn:p>", "<urn:out>"}, {"<urn:p>", "<urn:out>"}, {"<urn:p>", "<urn:self>"}};
    Rows observed, unpruned;
    const auto optimized = disk.profile(query, [&](const auto& r) { observed.emplace_back(r.begin(), r.end()); });
    const auto baseline = disk.profile(control, [&](const auto& r) { unpruned.emplace_back(r.begin(), r.end()); });
    require(observed == want && unpruned == want && run(eager, query) == want &&
            optimized.algebra.filter_index_bindings == 1 && baseline.algebra.filter_index_bindings == 0 &&
            optimized.algebra.scans.rows < baseline.algebra.scans.rows,
            "exact predicate prebinding keeps the projected term and multiplicity with less scan work");
    const auto repeated = parse("SELECT ?edge ?out { ?edge <urn:group> <urn:chosen> . ?edge ?edge ?out . "
                                "FILTER(sameTerm(?edge, <urn:p>)) }");
    require(run(disk, repeated) == Rows{{"<urn:p>", "<urn:self>"}} &&
            run(disk, repeated) == run(eager, repeated), "predicate bindings constrain repeated positions");
    const auto absent = parse(std::string("SELECT ?out { ") + body + "FILTER(sameTerm(?edge, <urn:absent>)) }");
    require(run(disk, absent).empty() && run(eager, absent).empty(), "missing predicate has no rows");
    const auto optional = parse("SELECT ?s ?edge { VALUES ?s { <urn:a> <urn:c> } OPTIONAL { " +
        std::string(body) + "FILTER(sameTerm(?edge, <urn:p>)) } } ORDER BY ?s");
    const Rows left{{"<urn:a>", "<urn:p>"}, {"<urn:c>", ""}};
    require(run(disk, optional) == left && run(eager, optional) == left,
            "predicate filter leaves OPTIONAL's unbound fallback intact");
    std::cout << "Disk exact predicate prebinding preserves RDF terms, bags and OPTIONAL fallback\n";
}

void bounded_disk_object_filter() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "object-filter.tb";
    const auto eager = build(R"(
        <urn:a> <urn:group> <urn:chosen> .
        <urn:b> <urn:group> <urn:chosen> .
        <urn:c> <urn:group> <urn:chosen> .
        <urn:a> <urn:link> <urn:target> .
        <urn:b> <urn:link> <urn:target> .
        <urn:a> <urn:link> <urn:noise> .
        <urn:b> <urn:link> "urn:target" .
        <urn:c> <urn:link> <urn:noise> .
        <urn:outside> <urn:link> <urn:target> .
    )");
    eager.save(path);
    const auto disk = Store::open_disk(path, 1024 * 1024);
    const std::string body = "?s <urn:group> <urn:chosen> . ?s <urn:link> ?target . ";
    const auto query = parse("SELECT ?target { " + body + R"(FILTER(sameTerm(<urn:\u0074arget>, ?target)) })");
    const auto control = parse("SELECT ?target { " + body +
        "FILTER(sameTerm(?target, <urn:target>) && BOUND(?target)) }");
    const Rows expected{{"<urn:target>"}, {"<urn:target>"}};
    Rows filtered, unpruned;
    const auto a = disk.profile(query, [&](const auto& r) { filtered.emplace_back(r.begin(), r.end()); });
    const auto b = disk.profile(control, [&](const auto& r) { unpruned.emplace_back(r.begin(), r.end()); });
    require(filtered == expected && unpruned == expected && run(eager, query) == expected &&
            a.algebra.filter_index_bindings == 1 && b.algebra.filter_index_bindings == 0 &&
            a.algebra.scans.rows < b.algebra.scans.rows,
            "OPS prebinding preserves the exact IRI and duplicate results with fewer examined rows");
    const auto missing = parse("SELECT ?target { " + body + "FILTER(sameTerm(?target, <urn:missing>)) }");
    const auto literal = parse("SELECT ?target { " + body + R"(FILTER(sameTerm(?target, "urn:target")) })");
    const auto option = parse("SELECT ?s ?target { VALUES ?s { <urn:a> <urn:c> } OPTIONAL { " +
        body + "FILTER(sameTerm(?target, <urn:target>)) } } ORDER BY ?s");
    require(run(disk, missing).empty() && disk.profile(missing, [](const auto&) {}).algebra.filter_index_bindings == 0 &&
            run(disk, literal) == Rows{{"\"urn:target\""}} &&
            disk.profile(literal, [](const auto&) {}).algebra.filter_index_bindings == 0 &&
            run(disk, option) == Rows{{"<urn:a>", "<urn:target>"}, {"<urn:c>", ""}} &&
            run(disk, option) == run(eager, option),
            "missing dictionaries, literals and nonempty input stay on their prior paths");
    // With statistics the old cost test declines the high-frequency value:
    // three matches plus seek overhead cost the same as the six link rows.
    require(Store::analyze(path) > 0, "object filter statistics fixture");
    const auto analyzed = Store::open_disk(path, 1024 * 1024);
    require(run(analyzed, query) == expected &&
            analyzed.profile(query, [](const auto&) {}).algebra.filter_index_bindings == 0,
            "preexisting costed selection remains authoritative when statistics exist");
    std::cout << "Disk exact object prebinding preserves IRI identity, result bags and left-join fallback\n";
}

void bounded_writes() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "bounded.tb";
    constexpr std::size_t budget = 128 * 1024;
    std::ostringstream data;
    for (int i = 0; i < 7000; ++i) data << "<urn:n" << i << "> <urn:p> <urn:hub> .\n";
    build(data.str()).save(path);
    require(std::filesystem::file_size(path) > budget, "bounded writer fixture exceeds its memory budget");
    const auto original = read(path);
    const auto original_view = Store::open_disk(path, budget);
    const auto removed = parse("ASK { <urn:n0> <urn:p> <urn:hub> }");
    const auto added = parse("ASK { <urn:new> <urn:p> \"value\" }");
    auto stale = Store::begin_disk(path, budget);
    auto tx = Store::begin_disk(path, budget);
    std::istringstream insert("<urn:new> <urn:p> \"value\"^^<http://www.w3.org/2001/XMLSchema#string> .\n"
                              "<urn:new> <urn:p> \"value\" .\n<urn:n999> <urn:p> <urn:hub> .");
    std::istringstream erase("<urn:n0> <urn:p> <urn:hub> .\n<urn:missing> <urn:p> <urn:hub> .");
    require(tx.apply(insert, Store::Edit::Insert) == 1 && tx.apply(erase, Store::Edit::Delete) == 1,
            "bounded writer checks indexed membership and canonicalizes aliases");
    const auto view = tx.view();
    require(view.ask(added) && !view.ask(removed) && original_view.ask(removed) &&
            !std::filesystem::exists(path.string() + ".wal"), "bounded transaction isolates its pending view");
    const auto committed = tx.commit();
    require(committed.inserted == 1 && committed.deleted == 1 && read(path) == original,
            "bounded commit publishes WAL without rewriting the snapshot");
    std::istringstream stale_insert("<urn:stale> <urn:p> <urn:hub> .");
    stale.apply(stale_insert, Store::Edit::Insert);
    require_error([&] { stale.commit(); }, "bounded writer rejects a stale commit");

    std::istringstream to_remove("<urn:new> <urn:p> \"value\" .");
    std::istringstream to_restore("<urn:n0> <urn:p> <urn:hub> .\n<urn:circle> <urn:circle> <urn:circle> .");
    const auto updated = Store::update_snapshot(path, to_remove, to_restore, budget);
    require(updated.deleted == 1 && updated.inserted == 2 && read(path) == original &&
            !view.ask(removed) && view.ask(added), "bounded update sees the WAL and leaves pinned views unchanged");
    const auto current = Store::open_disk(path, budget);
    require(current.ask(removed) && !current.ask(added) && Store::verify(path) == current.size() &&
            current.size() == 7001, "legacy eager verification and bounded replay agree on new commits");

    std::ostringstream too_many;
    for (int i = 0; i < 300; ++i) too_many << "<urn:overflow" << i << "> <urn:p> <urn:hub> .\n";
    std::istringstream overflow(too_many.str());
    std::istringstream first_delete("<urn:n0> <urn:p> <urn:hub> .");
    auto large = Store::begin_disk(path, budget);
    require(large.apply(first_delete, Store::Edit::Delete) == 1 && large.apply(overflow, Store::Edit::Insert) == 300,
            "bounded transaction spills a large mixed delta");
    large.rollback();
    auto malformed = Store::begin_disk(path, budget);
    std::istringstream malformed_input("<urn:valid> <urn:p> <urn:hub> .\n<urn:unfinished>");
    require_error([&] { malformed.apply(malformed_input, Store::Edit::Insert); },
                  "malformed input aborts the bounded transaction");
    std::istringstream huge_token("<urn:large> <urn:p> \"" + std::string(10000, 'x') + "\" .");
    require_error([&] { Store::edit_snapshot(path, huge_token, Store::Edit::Insert, budget); },
                  "oversized tokens fail before parsing an entire term");
    const auto recovered = Store::open_disk(path, budget);
    require(recovered.size() == current.size() && recovered.ask(removed) &&
            !recovered.ask(parse("ASK { <urn:valid> <urn:p> <urn:hub> }")),
            "failed writes publish neither partial edits nor tombstones");
}

void spilled_wal_terms() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "lexical.tb";
    constexpr std::size_t budget = 512 * 1024;
    const std::string prefix = "<urn:" + std::string(1100, 'x');
    const auto line = [&](int i) { return "<urn:s> <urn:p> " + prefix + std::to_string(i) + "> .\n"; };
    std::string tail;
    for (int i = 520; i > 0; --i) tail += line(i);
    require(520 * prefix.size() > budget, "new term spellings alone exceed the workspace");
    const auto query = parse("SELECT ?o { <urn:s> <urn:p> ?o }");
    const auto expected = run(build(line(0) + tail), query);
    build("").save(path);
    auto tx = Store::begin_disk(path, budget);
    std::istringstream seed(line(0));
    require(tx.apply(seed, Store::Edit::Insert) == 1, "seed spilled term dictionary");
    auto pinned = tx.view();
    std::istringstream remaining(tail + line(0));
    require(tx.apply(remaining, Store::Edit::Insert) == 520, "reuse a spilled term on duplicate insertion");
    require(tx.commit().inserted == 521, "commit oversized new term text");
    require(run(pinned, query) == run(build(line(0)), query), "pinned dictionary survives later appends and commit");
    {
        const auto reopened = Store::open_disk(path, budget);
        require(run(reopened, query) == expected, "resolve every spilled ID after replay");
        Store::checkpoint(path, budget);
        require(run(reopened, query) == expected, "replay dictionary survives checkpoint");
    }
    require(Store::verify(path) == 521 && run(Store::open_disk(path, budget), query) == expected,
            "v5 checkpoint preserves lexical order and term IDs");
}

void fork_spilled_wal_dictionary() {
    triplebit::detail::WalDictionary original;
    for (int i = 0; i < 100; ++i) original.append(std::to_string(i));
    auto fork = original;
    const auto a = original.append("left");
    const auto b = fork.append("right");
    std::pmr::string value;
    fork.read(b, value);
    require(a == b && value == "right" && fork.find("left") == 0 && original.find("right") == 0,
            "divergent dictionaries can reuse a local ID without leaking terms");
    original.read(a, value);
    require(value == "left" && fork.find("40") == original.find("40"), "both copies retain the common prefix");
    // Pin the medium representation exactly at the 224-term boundary.
    for (int i = 101; i < 224; ++i)
        require(original.append("term-" + std::to_string(i)) == static_cast<triplebit::Id>(i + 1),
                "packed dictionary append preserves ID order");
    const auto pinned = original;
    require(pinned.size() == 224 && pinned.find("term-223") == 224 && pinned.find("right") == 0,
            "packed boundary and divergent dictionary are exact");
    auto reader = std::async(std::launch::async, [&] {
        std::pmr::string term;
        for (int trial = 0; trial < 10; ++trial)
            for (int i = 101; i < 224; ++i) {
                const auto name = "term-" + std::to_string(i);
                if (pinned.find(name) != static_cast<triplebit::Id>(i + 1)) return false;
                pinned.read(i + 1, term);
                if (std::string_view(term) != name) return false;
            }
        return true;
    });
    for (int i = 224; i < 720; ++i)
        require(original.append("term-" + std::to_string(i)) == static_cast<triplebit::Id>(i + 1),
                "file-backed dictionary retains IDs through growth");
    require(reader.get() && pinned.size() == 224 && pinned.find("term-224") == 0 &&
            fork.size() == 101 && fork.find("right") == 101 && original.find("term-719") == 720 &&
            original.less(225, 226) && !original.less(226, 225),
            "pinned packed readers, spilled IDs and lexical order stay exact");

    // Deliberately collide in the same slot of both early growth tables.
    // Prefer the last slot to exercise wraparound; the hash implementation
    // is unspecified, so use a bounded search and a pigeonhole fallback.
    // Check all old IDs, misses, and forks at each exact 75% boundary.
    triplebit::detail::WalDictionary clustered;
    std::array<std::vector<std::string>, 512> buckets;
    for (unsigned i = 0; i < 32768 && buckets.back().size() < 16; ++i) {
        auto key = "collision-" + std::to_string(i);
        auto& bucket = buckets[std::hash<std::string_view>{}(key) % buckets.size()];
        if (bucket.size() < 16) bucket.push_back(std::move(key));
    }
    auto chosen = std::find_if(buckets.rbegin(), buckets.rend(), [](const auto& bucket) { return bucket.size() == 16; });
    require(chosen != buckets.rend(), "bounded search finds colliding term hashes");
    auto spellings = std::move(*chosen);
    for (unsigned i = 16; i < 800; ++i) spellings.push_back("growing-" + std::to_string(i));
    const auto exact = [&](const auto& table, std::size_t count) {
        require(table.size() == count, "dictionary growth retains count");
        std::pmr::string text;
        for (std::size_t i = 0; i < count; ++i) {
            require(table.find(spellings[i]) == i + 1, "rehash retains exact hash lookup and ID");
            table.read(static_cast<triplebit::Id>(i + 1), text);
            require(std::string_view(text) == spellings[i], "rehash retains term bytes");
        }
        require(table.find("absent-collision-test") == 0, "rehash retains missing term semantics");
    };
    for (std::size_t i = 0; i < spellings.size(); ++i) {
        if (i == 96 || i == 192 || i == 384 || i == 768) {
            const auto before_growth = clustered;
            require(clustered.append(spellings[i]) == i + 1, "grow at exact hash capacity boundary");
            exact(before_growth, i);
            require(before_growth.find(spellings[i]) == 0, "grown table does not mutate pinned prefix");
            exact(clustered, i + 1);
        } else require(clustered.append(spellings[i]) == i + 1, "append stable clustered term ID");
    }
    exact(clustered, spellings.size());
}

void spilled_wal_term_index() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "short-terms.tb";
    constexpr std::size_t budget = 256 * 1024;
    const auto batch = [](unsigned first, unsigned end) {
        std::ostringstream rows;
        for (auto i = first; i < end; ++i)
            rows << "<s:" << i << "> <p:" << i << "> <o:" << i << "> .\n";
        return rows.str();
    };
    const auto prefix = batch(0, 80);
    const auto suffix = batch(80, 800);
    const auto all = parse("SELECT ?s ?p ?o { ?s ?p ?o }");
    const auto expected = run(build(prefix + suffix), all);
    build("").save(path);
    auto tx = Store::begin_disk(path, budget);
    std::istringstream seed(prefix), append(suffix + prefix);
    require(tx.apply(seed, Store::Edit::Insert) == 80, "seed a spilled short-term index");
    const auto pinned = tx.view();
    require(tx.apply(append, Store::Edit::Insert) == 720 && tx.commit().inserted == 800,
            "commit 2400 distinct short terms with duplicate probes after table growth");
    require(run(pinned, all) == run(build(prefix), all), "old view retains its dictionary through index growth");
    const auto replayed = Store::open_disk(path, budget);
    require(run(replayed, all) == expected, "replay resolves every short term within the same budget");
    // Exercise the bounded checkpoint independently of the writer budget.
    Store::checkpoint(path, 208 * 1024);
    require(Store::verify(path) == 800 && run(Store::open_disk(path, budget), all) == expected,
            "checkpoint preserves dictionary order and every triple after index spill");
}

void spilled_wal_changes_exact_tags() {
    using triplebit::detail::WalChanges;
    using Key = triplebit::detail::Triple;
    using triplebit::Id;
    WalChanges changes;
    std::map<Key, bool> expected;
    const auto put = [&](const Key& key, bool tag) {
        const auto at = expected.find(key);
        const auto prior = changes.set(key, tag);
        require(at == expected.end() ? !prior : prior && *prior == at->second,
                "spilled WAL mutation prior tag");
        expected[key] = tag;
    };
    const auto verify = [](const WalChanges& source, const std::map<Key,bool>& expected) {
        require(source.size() == expected.size(), "spilled WAL mutation size");
        auto scan = source.lower_bound({});
        Key key{};
        bool tag = false;
        for (const auto& [want, present] : expected) {
            require(scan.next(key, tag) && key == want && tag == present &&
                    source.find(want) == std::optional<bool>(present), "exact spilled WAL key and tag");
        }
        require(!scan.next(key, tag), "no duplicate spilled WAL tags");
        require(!source.find({99999, 99999, 99999}), "missing spilled WAL key remains absent");
    };
    for (unsigned i = 0; i < 300; ++i) {
        const auto v = (i * 137U) % 2048;
        put({v+1, v%7+1, v%31+1}, i%2 == 0);
    }
    verify(changes, expected);
    const auto medium = changes;
    const auto medium_expected = expected;
    // A pinned medium overlay must stay exact through both a tag change
    // (copy-on-write) and promotion of its mutable sibling to the disk tree.
    const auto first = *expected.begin();
    put(first.first, !first.second);
    for (unsigned i = 300; i < 2048; ++i) {
        const auto v = (i * 137U) % 2048;
        put({v+1, v%7+1, v%31+1}, i%2 == 0);
    }
    verify(medium, medium_expected);
    {
        const Key from{1000, 0, 0};
        auto cursor = medium.lower_bound(from);
        Key key{};
        bool tag = false;
        for (auto it = medium_expected.lower_bound(from); it != medium_expected.end(); ++it)
            require(cursor.next(key, tag) && key == it->first && tag == it->second, "packed WAL lower bound range");
        require(!cursor.next(key, tag), "packed WAL range ends exactly");
    }
    verify(changes, expected);
    const auto pinned = changes;
    const auto original = expected;
    // Alternate existing tags, cause further splits and scratch tree growth,
    // and verify the copy's direct scratch reads are unaffected.
    auto reader = std::async(std::launch::async, [&] { verify(pinned, original); });
    for (unsigned i = 0; i < 4096; ++i) {
        const auto v = (i * 353U) % 4096;
        put({v+1, v%7+1, v%31+1}, i%3 != 0);
    }
    reader.get();
    verify(pinned, original);
    verify(changes, expected);

    // Exactly the same prior tags, sorted scan and point probes through
    // repeated leaf/internal splits using the checkpoint-only hint.
    WalChanges ascending;
    WalChanges::AscendingInsertHint hint;
    std::map<Key,bool> ascending_expected;
    const auto append = [&](Key key, bool present) {
        const auto at = ascending_expected.find(key);
        const auto prior = ascending.set_ascending(key, present, hint);
        require(at == ascending_expected.end() ? !prior : prior && *prior == at->second,
                "ascending WAL exact previous tag");
        ascending_expected[key] = present;
    };
    bool reused = false;
    for (Id i = 1; i <= 4096; ++i) {
        const auto prior_leaf = hint.leaf;
        append({i, 1, 1}, true);
        reused |= prior_leaf != 0 && hint.leaf == prior_leaf;
        require(hint.active && hint.last == Key{i, 1, 1}, "strict ascending prefix remains eligible");
        if (i == 2000) {
            require(hint.leaf != 0, "actual spilled ascending leaf hint");
            // Unusable leaf IDs must take ordinary checked descent, not
            // access any unrelated scratch bytes or omit the new key.
            hint.leaf = std::numeric_limits<std::uint64_t>::max();
        }
    }
    require(reused, "ascending append exercises a nonfull rightmost leaf");
    verify(ascending, ascending_expected);
    // A reversed key or duplicate permanently falls back, preserving prior tag.
    append({2048, 1, 1}, true);
    require(!hint.active, "out of order duplicate disables hint");
    append({2048, 1, 1}, false);
    append({2048, 1, 1}, true);
    append({1, 1, 2}, true);
    verify(ascending, ascending_expected);

    WalChanges copied;
    WalChanges::AscendingInsertHint copied_hint;
    std::map<Key,bool> copied_expected;
    for (Id i=1;i<=1024;++i) {
        require(!copied.set_ascending({i,2,1},true,copied_hint), "ascending copy fixture");
        copied_expected[{i,2,1}]=true;
    }
    const auto older=copied;
    require(!copied.set_ascending({1025,2,1},true,copied_hint) && !copied_hint.active,
            "shared tree disables special append before copy on write");
    verify(older,copied_expected);
    copied_expected[{1025,2,1}]=true;
    verify(copied,copied_expected);
    WalChanges deletion;
    WalChanges::AscendingInsertHint deletion_hint;
    require(!deletion.set_ascending({1,1,1},true,deletion_hint), "initial ascending insert");
    require(deletion.set_ascending({1,1,1},false,deletion_hint)==std::optional<bool>(true) &&
            !deletion_hint.active, "delete disables hint and preserves prior tag");
    require(deletion.set_ascending({1,1,1},true,deletion_hint)==std::optional<bool>(false),
            "delete/reinsert after hint disable remains exact");
}

void spilled_triple_overlay() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "triple-overlay.tb";
    constexpr std::size_t budget = 128 * 1024;
    const auto line = [](int i) {
        return "<s:" + std::to_string(i % 97) + "> <p:" + std::to_string(i % 7) + "> <o:" +
               std::to_string(i) + "> .\n";
    };
    std::string base, inserts, deletes, restore, expected;
    for (int j = 0; j < 4000; ++j) {
        const int i = (997 * j) % 4000;
        const auto triple = line(i);
        if (i % 4 == 0) base += triple;
        inserts += triple;
        if (i % 5 == 0) deletes += triple;
        if (i % 10 == 0) restore += triple;
        if (i % 5 != 0 || i % 10 == 0) expected += triple;
    }
    const auto all = parse("SELECT ?s ?p ?o { ?s ?p ?o }");
    build(base).save(path);
    auto tx = Store::begin_disk(path, budget);
    std::istringstream add(inserts), erase(deletes), again(restore);
    require(tx.apply(add, Store::Edit::Insert) == 3000, "spill inserts across internal and leaf splits");
    auto pinned = tx.view();
    require(tx.apply(erase, Store::Edit::Delete) == 800 && tx.apply(again, Store::Edit::Insert) == 400,
            "update spilled base and overlay keys across multiple batches");
    const auto result = tx.commit();
    require(result.inserted == 3400 && result.deleted == 800 && run(pinned, all) == run(build(inserts), all),
            "pinned spilled overlay remains isolated through tag changes and commit");
    const auto eager = build(expected);
    const auto disk = Store::open_disk(path, budget);
    for (const auto& query : {all, parse("SELECT ?o { <s:7> <p:6> ?o }"), parse("SELECT ?s { ?s <p:2> <o:2> }")})
        require(run(disk, query) == run(eager, query), "indexed and full scans agree with the eager multiset");
    const auto roomy = temp.path / "roomy.tb";
    std::filesystem::copy_file(path, roomy);
    std::filesystem::copy(path.string() + ".wal", roomy.string() + ".wal",
                          std::filesystem::copy_options::recursive);
    Store::checkpoint(roomy, 8 * 1024 * 1024);
    Store::checkpoint(path, budget);
    require(read(path) == read(roomy), "external and in-memory checkpoint sorts produce identical v5 bytes");
    require(Store::verify(path) == eager.size() && run(Store::open_disk(path, budget), all) == run(eager, all),
            "checkpoint merges spilled insertions and tombstones into both snapshot indexes");
}

void large_wal_batch() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "long-batch.tb";
    constexpr std::size_t budget = 256 * 1024;
    const std::string object = "<urn:" + std::string(512, 'x') + ">";
    std::ostringstream base, delta;
    for (int i = 0; i < 900; ++i) {
        base << "<urn:n" << i << "> <urn:p> " << object << " .\n";
        delta << "<urn:n" << i << "> <urn:q> " << object << " .\n";
    }
    build(base.str()).save(path);
    require(delta.str().size() > budget, "serialized WAL batch exceeds the reader budget");
    std::istringstream changes(delta.str());
    require(Store::edit_snapshot(path, changes, Store::Edit::Insert, budget) == 900, "spill and commit large WAL batch");
    require(Store::open_disk(path, budget).size() == 1800, "stream a WAL batch larger than the budget");
    Store::checkpoint(path, budget);
    require(Store::verify(path) == 1800, "checkpoint streamed WAL batch");
}

void ordered_final_pair_disk_join() {
    using namespace triplebit;
    using detail::OrderedProbeStage;
    const TempDirectory temp;
    constexpr std::size_t memory = 8 * 1024 * 1024;
    constexpr unsigned seed_count = 1200, target_count = 8192;
    const auto iri = [](const char* kind, unsigned i) {
        return "<urn:" + std::string(kind) + ":" + std::to_string(i) + ">";
    };
    const auto raw = [](const Store& store, const Query& query) {
        Rows result;
        store.select(query,[&](const Store::Row& row) {result.emplace_back(row.begin(),row.end());});
        return result;
    };
    for (bool incoming : {false,true}) {
        const auto path = temp.path / (incoming ? "ordered-os.tb" : "ordered-so.tb");
        std::ostringstream data;
        unsigned target_rows = 0;
        // Insert target keys in ascending ID order; the early seed range
        // contains absent targets, and key 1 spans a compressed chunk boundary.
        for (unsigned i=0; i<target_count; ++i) {
            if (i<seed_count && i%7==0) continue;
            for (unsigned j=0; j<(i==1 ? 1300U : 1U); ++j) {
                const auto value=iri("v",i==1 ? target_count+j : i);
                const auto key=iri("k",i);
                data << (incoming ? value : key) << " <urn:target> " << (incoming ? key : value) << " .\n";
                ++target_rows;
            }
        }
        for (unsigned i=0; i<seed_count; ++i) {
            const auto key=iri("k",i);
            data << (incoming ? "<urn:hub>" : key) << " <urn:seed> "
                 << (incoming ? key : "<urn:hub>") << " .\n";
        }
        const auto eager=build(data.str());
        eager.save(path);
        const auto disk=Store::open_disk(path,memory);
        const std::string left=incoming ? "<urn:hub> <urn:seed> ?k" : "?k <urn:seed> <urn:hub>";
        const std::string right=incoming ? "?v <urn:target> ?k" : "?k <urn:target> ?v";
        const auto text="SELECT ?k ?v { "+left+" . "+right+" }";
        const auto query=parse(text);
        // Independent old access path: one seed scan followed by ordinary
        // exact single-pattern target probes, preserving their raw order.
        Rows expected;
        for (const auto& key : raw(disk,parse("SELECT ?k { "+left+" }"))) {
            const auto target=incoming ? "?v <urn:target> "+key[0] : key[0]+" <urn:target> ?v";
            for (const auto& value : raw(disk,parse("SELECT ?v { "+target+" }")))
                expected.push_back({key[0],value[0]});
        }
        require(expected.size()>seed_count && expected.size()<seed_count+1300,
                "ordered pair fixture has missing and multi-valued keys");

        static thread_local unsigned pairs, keys, reuses, seeks;
        const auto old_hook=detail::ordered_probe_test_hook;
        const auto reset=[&] {
            pairs=keys=reuses=seeks=0;
            detail::ordered_probe_test_hook=[](OrderedProbeStage stage) {
                if (stage==OrderedProbeStage::Pair) ++pairs;
                if (stage==OrderedProbeStage::Key) ++keys;
                if (stage==OrderedProbeStage::BlockReuse) ++reuses;
                if (stage==OrderedProbeStage::ChunkSeek) ++seeks;
            };
        };
        reset();
        Rows actual;
        const auto profile=disk.profile(query,[&](const Store::Row& row) {
            actual.emplace_back(row.begin(),row.end());
        });
        detail::ordered_probe_test_hook=old_hook;
        require(actual==expected && run(disk,query)==run(eager,query),
                "ordered final pair preserves both raw ordered output and independent eager bag");
        require(pairs==1 && keys==seed_count && reuses>1000 && seeks<256,
                "ordered final pair consolidates broad exact-key probes");
        require(profile.patterns.size()==2 && profile.patterns[1].probe.opens==1 &&
                profile.patterns[1].probe.disk_reads<6,
                "ordered target uses one cursor and loads only candidate chunks");
        const auto slice=raw(disk,parse(text+" LIMIT 9 OFFSET 1021"));
        require(slice==Rows(expected.begin()+1021,expected.begin()+1030),
                "ordered final pair retains LIMIT/OFFSET sequence across a high-degree key");
        require(disk.ask(parse("ASK { "+left+" . "+right+" }")),
                "ordered final pair retains early ASK");
        std::stop_source stop;
        unsigned emitted=0;
        bool cancelled=false;
        try {
            disk.select_parallel(query,[&](const Store::Row&) {++emitted; stop.request_stop();},1,stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled=std::string_view(error.what())=="query cancelled";
        }
        require(cancelled && emitted==1,"ordered final pair cancels before a second emission");

        // CRC checks address the selected target bucket, not a whole graph
        // or an unrelated payload at the far end of the same predicate.
        const auto original=read(path);
        const auto field=[&](std::size_t pos) {
            std::uint64_t v=0;
            for (unsigned i=0;i<8;++i) v|=std::uint64_t{static_cast<unsigned char>(original.at(pos+i))}<<(8*i);
            return v;
        };
        const auto footer=original.size()-124;
        const auto bucket_start=field(footer+16+2*16), bucket_count=field(footer+24+2*16);
        const auto chunk_start=field(footer+16+3*16);
        std::optional<std::uint64_t> first_chunk;
        for (std::uint64_t i=0;i<bucket_count;++i) {
            const auto at=bucket_start+i*36;
            if (field(at+8)==target_rows) first_chunk=field(at+(incoming ? 24 : 16));
        }
        require(first_chunk.has_value(),"independent fixture locates unique target bucket");
        const auto chunks=(target_rows+1023)/1024;
        require(chunks>6,"target bucket includes remote unselected chunks");
        const auto damaged=temp.path/"ordered-damaged.tb";
        const auto corrupt=[&](std::uint64_t chunk) {
            auto bytes=original;
            const auto at=chunk_start+chunk*52;
            const auto payload=field(at+16);
            bytes.at(payload)^=1;
            write(damaged,bytes);
        };
        corrupt(*first_chunk+chunks-1);
        require(raw(Store::open_disk(damaged,memory),query)==expected,
                "ordered probes do not read a far-away unrelated target payload");
        corrupt(*first_chunk);
        bool checksum=false;
        try {
            raw(Store::open_disk(damaged,memory),query);
        } catch (const std::runtime_error& error) {
            checksum=std::string_view(error.what()).find("disk chunk checksum mismatch")!=std::string_view::npos;
        }
        require(checksum,"ordered probes refuse a touched corrupted target payload");
        auto bad_descriptor=original;
        bad_descriptor.at(chunk_start+*first_chunk*52+51)^=1;
        write(damaged,bad_descriptor);
        checksum=false;
        try {
            raw(Store::open_disk(damaged,memory),query);
        } catch (const std::runtime_error& error) {
            checksum=std::string_view(error.what()).find("disk index checksum mismatch")!=std::string_view::npos;
        }
        require(checksum,"ordered probes refuse a consulted corrupted chunk descriptor");

        const auto new_value="<urn:wal-value>";
        const auto missing=iri("k",0);
        const auto changed=incoming ? std::string(new_value)+" <urn:target> "+missing+" ."
                                    : missing+" <urn:target> "+new_value+" .";
        auto writer=Store::begin_disk(path,memory);
        std::istringstream insert(changed);
        writer.apply(insert,Store::Edit::Insert);
        writer.commit();
        auto current=Store::open_disk(path,memory);
        reset();
        const auto after=run(current,query);
        detail::ordered_probe_test_hook=old_hook;
        require(pairs==0 && after==run(Store::open(path),query) && after.size()==expected.size()+1,
                "ordered final pair falls back on live WAL and sees inserted absent key");
        require(raw(disk,query)==expected,"old ordered view keeps its original witness rows");
        Store::checkpoint(path,memory);
        reset();
        const auto folded=run(Store::open_disk(path,memory),query);
        detail::ordered_probe_test_hook=old_hook;
        require(pairs==1 && folded==after,"ordered final pair reactivates after checkpoint");
    }
    std::cout << "Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback\n";
}

void indexed_disk_posting_degree() {
    using triplebit::Store;
    const TempDirectory temp;
    constexpr std::size_t budget = 128 * 1024;
    const std::string data =
        "<urn:a> <urn:p> <urn:x> .\n<urn:a> <urn:p> <urn:y> .\n<urn:a> <urn:r> <urn:x> .\n"
        "<urn:b> <urn:q> <urn:x> .\n<urn:c> <urn:q> <urn:y> .\n<urn:y> <urn:q> <urn:a> .\n";
    const auto expected = build(data);
    const auto ordinary = temp.path / "ordinary.tb";
    const auto bulk = temp.path / "bulk.tb";
    expected.save(ordinary);
    std::istringstream source(data);
    require(Store::build_snapshot(source, bulk, budget) == 6, "posting fixture bulk build");
    const auto check_clean = [&](const auto& path, const Store& eager, bool changed) {
        const auto disk = Store::open_disk(path, budget);
        const auto check = [&](const char* text, std::uint64_t count) {
            const auto query = parse(text);
            require(run(disk, query) == run(eager, query), "posting exact probe preserves eager RDF results");
            const auto stats = disk.profile(query, [](const auto&) {});
            require(stats.output_rows == count && stats.plan.patterns[0].estimated_rows == count,
                    "exact disk degree agrees with the result for one bound endpoint");
        };
        check("SELECT ?o { <urn:a> <urn:p> ?o }", changed ? 1 : 2);
        check("SELECT ?o { <urn:a> <urn:q> ?o }", changed ? 1 : 0);
        check("SELECT ?o { <urn:x> <urn:q> ?o }", 0);
        check("SELECT ?s { ?s <urn:p> <urn:x> }", changed ? 0 : 1);
        check("SELECT ?s { ?s <urn:q> <urn:x> }", 1);
        check("SELECT ?s { ?s <urn:r> <urn:y> }", 0);
        check("SELECT ?s { ?s <urn:p> <urn:a> }", 0);
        const auto unbound = parse("SELECT * { <urn:a> ?p ?o }");
        require(run(disk, unbound) == run(eager, unbound), "predicate-unbound posting interval remains intact");
    };
    check_clean(ordinary, expected, false);
    check_clean(bulk, expected, false);
    static thread_local unsigned shared_degree_hits;
    const auto joined = [&](const Store& disk, const Store& eager) {
        const auto old_hook = triplebit::detail::recovery_test_hook;
        shared_degree_hits = 0;
        triplebit::detail::recovery_test_hook = [](triplebit::detail::RecoveryStage stage) {
            if (stage == triplebit::detail::RecoveryStage::DiskScanDegreeReuse) ++shared_degree_hits;
        };
        for (const auto text : {"SELECT ?s ?o { ?s <urn:p> ?o . ?s <urn:r> <urn:x> } ORDER BY ?s ?o",
                               "SELECT ?s ?o { ?s <urn:q> ?o . <urn:a> <urn:p> ?o } ORDER BY ?s ?o",
                               "SELECT ?s ?o { ?s <urn:p> ?o . ?s <urn:q> ?v } ORDER BY ?s ?o"}) {
            const auto q = parse(text);
            require(run(disk, q) == run(eager, q), "shared degree probes retain exact RDF bags and absent pairs");
        }
        triplebit::detail::recovery_test_hook = old_hook;
        require(shared_degree_hits > 0, "a fixed-predicate join reuses checked planner degrees in its scan");
    };
    joined(Store::open_disk(bulk, budget), expected);
    std::istringstream remove("<urn:a> <urn:p> <urn:x> .");
    std::istringstream insert("<urn:a> <urn:q> <urn:y> .");
    auto edit = Store::begin_disk(bulk, budget);
    edit.apply(remove, Store::Edit::Delete);
    edit.apply(insert, Store::Edit::Insert);
    edit.commit();
    const auto changed = Store::open(bulk);
    const auto pinned = Store::open_disk(bulk, budget);
    for (const auto text : {"SELECT ?o { <urn:a> <urn:p> ?o }", "SELECT ?o { <urn:a> <urn:q> ?o }",
                            "SELECT ?s { ?s <urn:q> <urn:y> }", "SELECT ?s { ?s <urn:p> <urn:x> }"}) {
        const auto query = parse(text);
        require(run(pinned, query) == run(changed, query), "posting exact probe preserves overlay results");
    }
    joined(pinned, changed);
    Store::checkpoint(bulk, budget);
    joined(pinned, changed);
    joined(Store::open_disk(bulk, budget), changed);
    require(Store::verify(bulk) == 6, "checkpointed posting indexes fully verify");
    check_clean(bulk, changed, true);
    // Exercise many distinct bound endpoints and a numeric comparison,
    // beyond the small forward/inverse posting fixtures above.
    std::ostringstream large;
    for (unsigned i = 0; i < 4200; ++i) {
        large << "<urn:item:" << i << "> <urn:category> <urn:group:" << i % 8 << "> .\n";
        large << "<urn:item:" << i << "> <urn:value> \"" << i % 997
              << "\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n";
    }
    const auto large_eager = build(large.str());
    const auto large_path = temp.path / "prefix.tb";
    large_eager.save(large_path);
    const auto large_disk = Store::open_disk(large_path, 8 * 1024 * 1024);
    const auto q = parse("SELECT ?other ?value WHERE { <urn:item:42> <urn:category> ?cat ; <urn:value> ?middle . "
                         "?other <urn:category> ?cat ; <urn:value> ?value . "
                         "FILTER (?other != <urn:item:42> && ?value > (?middle - 100) && ?value < (?middle + 100)) }");
    const auto large_expected = run(large_eager, q);
    static thread_local unsigned upper_reads, upper_reuses;
    const auto check_prefix = [&](const Store& view) {
        const auto old_hook = triplebit::detail::recovery_test_hook;
        upper_reads = upper_reuses = 0;
        triplebit::detail::recovery_test_hook = [](triplebit::detail::RecoveryStage stage) {
            if (stage == triplebit::detail::RecoveryStage::DiskDegreeUpperRead) ++upper_reads;
            if (stage == triplebit::detail::RecoveryStage::DiskDegreeUpperReuse) ++upper_reuses;
        };
        const auto actual = run(view, q);
        triplebit::detail::recovery_test_hook = old_hook;
        // One mandatory BGP uses at most 31 checked upper nodes in each
        // posting direction. Every other upper decision can reuse the
        // checked record while taking the identical binary-search branch.
        require(upper_reads > 0 && upper_reads <= 62 && upper_reuses > 512,
                "many distinct degree keys reuse a bounded checked prefix");
        return actual;
    };
    const auto large_actual = check_prefix(large_disk);
    require(!large_expected.empty() && large_actual == large_expected, "large fixed-predicate numeric join preserves exact bags");
    // The existing minimum workspace still admits a fixed-predicate BGP;
    // no extra query workspace or heap allocation is needed for the prefix.
    const auto narrow = parse("SELECT ?s { ?s <urn:category> <urn:group:2> . ?s <urn:value> 42 }");
    require(run(Store::open_disk(large_path, 65536), narrow) == run(large_eager, narrow),
            "checked upper nodes fit the existing minimum workspace");
    // The final join pattern may be absent in the base or changed by WAL.
    // Compare untouched, pinned old view, overlay and checkpoint results.
    std::istringstream drop_value("<urn:item:42> <urn:value> \"42\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                                  "<urn:item:50> <urn:value> \"50\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    std::istringstream add_value("<urn:item:42> <urn:value> \"43\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n"
                                 "<urn:item:50> <urn:value> \"999\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n");
    auto large_edit = Store::begin_disk(large_path, 8 * 1024 * 1024);
    large_edit.apply(drop_value, Store::Edit::Delete);
    large_edit.apply(add_value, Store::Edit::Insert);
    large_edit.commit();
    const auto large_changed = Store::open(large_path);
    const auto current_disk = Store::open_disk(large_path, 8 * 1024 * 1024);
    const auto changed_expected = run(large_changed, q);
    require(changed_expected != large_expected, "numeric join edit changes the expected RDF bag");
    require(check_prefix(current_disk) == changed_expected && check_prefix(large_disk) == large_expected,
            "fixed-predicate join preserves WAL and pinned old view");
    const auto absent = parse("SELECT ?s ?v WHERE { <urn:item:42> <urn:category> ?c . "
                              "?s <urn:category> ?c . ?s <urn:value> ?v . ?s <urn:value> 999 }");
    require(run(current_disk, absent) == run(large_changed, absent), "final fixed predicate probe verifies exact absence");
    Store::checkpoint(large_path, 8 * 1024 * 1024);
    require(check_prefix(Store::open_disk(large_path, 8 * 1024 * 1024)) == changed_expected &&
            check_prefix(large_disk) == large_expected, "fixed-predicate join survives checkpoint and old pinned view");
    std::cout << "Disk exact posting degree preserves both directions, absent pairs, WAL and checkpoint indexes\n";
}

void disk_overlay_negative_proofs_preserve_results() {
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "overlay-pruning.tb";
    constexpr std::size_t workspace = 1024 * 1024;
    std::ostringstream base, added;
    for (unsigned i = 0; i < 600; ++i)
        base << "<urn:stable:" << i << "> <urn:stable> <urn:o> .\n";
    for (unsigned i = 0; i < 150; ++i)
        base << "<urn:hot:" << i << "> <urn:hot> <urn:o> .\n";
    for (unsigned i = 0; i < 130; ++i)
        added << "<urn:new:" << i << "> <urn:hot> <urn:o> .\n";
    build(base.str()).save(path);
    const auto old = Store::open_disk(path, workspace);
    const auto edit = [&](std::string rows, Store::Edit op) {
        std::istringstream data(rows);
        Store::edit_snapshot(path, data, op, workspace);
    };
    edit("<urn:hot:0> <urn:hot> <urn:o> .\n<urn:hot:1> <urn:hot> <urn:o> .\n", Store::Edit::Delete);
    edit(added.str(), Store::Edit::Insert);
    edit("<urn:hot:0> <urn:hot> <urn:o> .\n", Store::Edit::Insert);
    edit("<urn:new:0> <urn:hot> <urn:o> .\n", Store::Edit::Delete);
    const auto disk = Store::open_disk(path, workspace);
    const auto eager = Store::open(path);
    static thread_local unsigned probes, iterations, buckets;
    struct Reset {
        decltype(triplebit::detail::recovery_test_hook) previous;
        ~Reset() { triplebit::detail::recovery_test_hook = previous; }
    } reset{triplebit::detail::recovery_test_hook};
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DiskOverlayLookup) ++probes;
        if (stage == Stage::DiskOverlayIteration) ++iterations;
        if (stage == Stage::DiskOverlayBucketProbe) ++buckets;
    };
    const auto stable = parse("SELECT ?s ?o { ?s <urn:stable> ?o }");
    probes = iterations = buckets = 0;
    const auto stable_rows = run(disk, stable);
    require(stable_rows.size() == 600 && stable_rows == run(eager, stable) &&
            probes == 0 && iterations == 0 && buckets == 1,
            "unmodified predicate skips both exact overlay probes and appended overlay scan");
    const auto hot = parse("SELECT ?s ?o { ?s <urn:hot> ?o }");
    probes = iterations = buckets = 0;
    const auto hot_rows = run(disk, hot);
    require(hot_rows.size() == 278 && hot_rows == run(eager, hot) && probes > 0 && iterations > 0 && buckets == 1,
            "touched predicate retains exact overlay lookup including zero-net tags");
    require(run(old, hot).size() == 150, "pinned old generation does not observe changed summary");
    for (const auto text : {"SELECT ?o { <urn:hot:0> <urn:hot> ?o }",
                            "SELECT ?o { <urn:new:0> <urn:hot> ?o }",
                            "SELECT ?s { ?s <urn:hot> <urn:o> }",
                            "SELECT * { ?s ?p ?o }"}) {
        const auto q = parse(text);
        require(run(disk, q) == run(eager, q), "bound/unbound scans preserve exact final RDF bags");
    }
    std::ostringstream collisions;
    for (unsigned i = 0; i < 150; ++i)
        collisions << "<urn:c:" << i << "> <urn:collision:" << i << "> <urn:o> .\n";
    edit(collisions.str(), Store::Edit::Insert);
    const auto collision_disk = Store::open_disk(path, workspace);
    const auto collision_eager = Store::open(path);
    require(run(collision_disk, stable) == run(collision_eager, stable) &&
            run(collision_disk, hot) == run(collision_eager, hot) &&
            run(collision_disk, parse("SELECT * { ?s ?p ?o }")) ==
                run(collision_eager, parse("SELECT * { ?s ?p ?o }")),
            "collisions conservatively retain exact results in all scan directions");
    std::cout << "Disk overlay negative proofs skip untouched lookups and preserve collisions and cancelled tags\n";
}

void disk_write_term_cache_preserves_exact_edits() {
    using triplebit::Store;
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    constexpr std::size_t workspace = 1024 * 1024;
    const auto path = temp.path / "write-cache.tb";
    build("<urn:original> <urn:p> <urn:o> .").save(path);
    static thread_local unsigned hits, misses, midpoints, enabled;
    struct Reset {
        decltype(triplebit::detail::recovery_test_hook) previous;
        ~Reset() { triplebit::detail::recovery_test_hook = previous; }
    } reset{triplebit::detail::recovery_test_hook};
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DiskWriteTermCacheHit) ++hits;
        if (stage == Stage::DiskWriteTermCacheMiss) ++misses;
        if (stage == Stage::DiskLexicalProbeReuse) ++midpoints;
        if (stage == Stage::DiskWriteLexicalCacheEnabled) ++enabled;
    };
    hits = misses = midpoints = enabled = 0;
    std::istringstream small("<urn:small> <urn:p> <urn:o> .");
    require(Store::edit_snapshot(path, small, Store::Edit::Insert, workspace) == 1 &&
            hits == 0 && misses == 0 && midpoints == 0 && enabled == 0, "small write does not warm batch dictionary cache");
    Store::checkpoint(path, workspace);
    const std::string long_term = "<urn:" + std::string(120, 'x') + ">";
    std::ostringstream batch;
    for (unsigned i = 0; i < 200; ++i)
        batch << "<urn:new:" << i << "> <urn:p> <urn:o> .\n";
    batch << "<urn:new:199> <urn:p> <urn:o> .\n"
          << long_term << " <urn:p> <urn:o> .\n"
          << long_term << " <urn:p> <urn:o> .\n"
          << "_:b <urn:p> \"word\"@EN .\n_:b <urn:p> \"word\"@en .\n"
          << "<urn:self> <urn:self> <urn:self> .\n";
    const auto rows = batch.str();
    hits = misses = midpoints = enabled = 0;
    std::istringstream large(rows);
    require(Store::edit_snapshot(path, large, Store::Edit::Insert, workspace) == 203 &&
            hits > 300 && misses > 100 && midpoints > 100 && enabled == 1,
            "batch reuses positive IDs and verified lexical midpoints without caching absent terms");
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto view = Store::open_disk(path, workspace);
    require(view.size() == 205 && run(view, all) == run(Store::open(path), all),
            "cache handles canonical aliases, long terms, repeated terms and duplicate rows");
    std::istringstream remove(rows);
    enabled = 0;
    require(Store::edit_snapshot(path, remove, Store::Edit::Delete, workspace) == 203 && enabled == 0,
            "writer opened with live WAL retains original lexical lookup and exact deletion");
    require(Store::verify(path) == 2 && view.size() == 205, "delete preserves pinned prior view, fails no durable checks");
    // A new batch must validate the immutable lexical record anew. The
    // previous batch's midpoint cache must never survive across views.
    const auto snapshot = read(path);
    auto damaged = snapshot;
    const auto footer = snapshot.size() - 124;
    const auto field = [&](std::size_t at) {
        std::uint64_t result = 0;
        for (unsigned byte = 0; byte < 8; ++byte)
            result |= std::uint64_t{static_cast<unsigned char>(snapshot.at(at + byte))} << (8 * byte);
        return result;
    };
    const auto lexical = field(footer + 32);
    const auto length = field(footer + 40);
    require(length > 1, "write cache fixture has lexical index");
    damaged.at(lexical + (length / 2) * 12 + 11) ^= 1;
    write(path, damaged);
    require_error([&] {
        std::istringstream invalid("<urn:after-cache> <urn:p> <urn:o> .");
        Store::edit_snapshot(path, invalid, Store::Edit::Insert, workspace);
    }, "fresh writer rejects a changed lexical checksum");
    write(path, snapshot);
    require(Store::verify(path) == 2, "failed lookup cannot publish RDF changes");
    const auto dataset = temp.path / "write-cache-dataset";
    DatasetStore::create(dataset, triplebit::Dataset(Store{}));
    {
        auto tx = DatasetStore::begin_graph_edits(dataset, workspace);
        std::istringstream input(rows);
        hits = misses = midpoints = enabled = 0;
        require(tx.apply("", input, Store::Edit::Insert) == 203 && hits > 300 && misses > 100 && enabled == 1,
                "managed disk writes reuse batch-local encoded dictionary terms");
        tx.commit();
    }
    const auto disk = DatasetStore::open_graph(dataset, "", workspace);
    require(disk.size() == 203 && run(disk, all) == run(DatasetStore::open_graph(dataset, ""), all),
            "managed blank identity and complete RDF agree with eager reopen");
    require(DatasetStore::verify(dataset) == 1, "managed cached write verifies after reopen");
    const auto proof = temp.path / "wal-only-proof.tb";
    build("<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:a> .").save(proof);
    std::istringstream new_terms("<urn:new> <urn:p> <urn:a> .\n<urn:a> <urn:new> <urn:b> .\n<urn:b> <urn:p> <urn:new> .\n<urn:b> <urn:p> <urn:new> .");
    require(Store::edit_snapshot(proof, new_terms, Store::Edit::Insert, workspace) == 3,
            "WAL-only predicate and object insert once each");
    const auto prior = Store::open_disk(proof, workspace);
    std::istringstream missing("<urn:new> <urn:p> <urn:b> .\n<urn:a> <urn:p> <urn:new> .\n<urn:b> <urn:new> <urn:a> .");
    require(Store::edit_snapshot(proof, missing, Store::Edit::Delete, workspace) == 0,
            "WAL-only subject/object/predicate misses are exact no-op deletes across committed WAL");
    std::istringstream change("<urn:new> <urn:p> <urn:a> .\n<urn:a> <urn:new> <urn:b> .");
    require(Store::edit_snapshot(proof, change, Store::Edit::Delete, workspace) == 2,
            "overlay presence still determines real deletions");
    Store::checkpoint(proof, workspace);
    const auto checkpointed = Store::open_disk(proof, workspace);
    require(prior.size() == 5 && checkpointed.size() == 3 && Store::verify(proof) == 3 &&
            run(checkpointed, all) == run(Store::open(proof), all), "WAL-only proof preserves pinned view and checkpointed RDF");
    std::cout << "Disk write batch term cache preserves positive IDs, misses, canonical terms and managed blanks\n";
}

void bounded_builds() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "bulk.tb";
    constexpr std::size_t budget = 128 * 1024;
    std::ostringstream data;
    for (int i = 0; i < 18000; ++i) {
        data << "<urn:s:" << (i % 9000) << "> <urn:p:" << (i % 3) << "> <urn:hub> .\n";
    }
    data << "<urn:hub> <urn:p:3> \"hello\"@EN .\n"
         << "<urn:hub> <urn:p:3> \"hello\"@en .\n"
         << "<urn:hub> <urn:p:3> \"\\u0061\" .\n"
         << "<urn:hub> <urn:p:3> \"a\"^^<http://www.w3.org/2001/XMLSchema#string> .\n";
    require(data.str().size() > budget, "bulk build input exceeds its workspace");
    const auto expected = build(data.str());
    std::istringstream input(data.str());
    require(Store::build_snapshot(input, path, budget) == expected.size() && expected.size() == 9002 &&
            Store::verify(path) == expected.size(), "bounded build deduplicates input and writes valid v5 indexes");
    const auto disk = Store::open_disk(path, 65536);
    const auto reopened = Store::open(path);
    for (const auto query : {
            "SELECT * { ?s ?p ?o }", "SELECT * { ?s ?p <urn:hub> }",
            "SELECT * { <urn:hub> ?p ?o }", "SELECT * { ?s <urn:p:2> <urn:hub> }",
            "SELECT * { ?s ?p \"a\" }"}) {
        const auto parsed = parse(query);
        const auto rows = run(expected, parsed);
        require(run(disk, parsed) == rows && run(reopened, parsed) == rows,
                "bounded snapshot agrees with the eager builder in both directions");
    }
    std::istringstream wal("<urn:extra> <urn:p:3> <urn:hub> .");
    require(Store::edit_snapshot(path, wal, Store::Edit::Insert) == 1, "bounded snapshot accepts WAL edits");
    const auto pinned = Store::open_disk(path, 1024 * 1024);
    const auto original = read(path);
    std::istringstream malformed("<urn:s> <urn:p> <urn:o> .\n<urn:truncated>");
    require_error([&] { Store::build_snapshot(malformed, path, budget); }, "failed bulk build aborts publication");
    std::istringstream oversized("<urn:s> <urn:p> \"" + std::string(budget, 'x') + "\" .");
    require_error([&] { Store::build_snapshot(oversized, path, budget); }, "bulk build bounds individual input terms");
    require(read(path) == original && Store::verify(path) == expected.size() + 1,
            "failed builds leave the prior snapshot and WAL intact");
    std::istringstream empty("# deliberately empty\n");
    require(Store::build_snapshot(empty, path, budget) == 0 && Store::verify(path) == 0 &&
            Store::open_disk(path, 65536).size() == 0 && pinned.size() == expected.size() + 1 &&
            disk.size() == expected.size(), "empty bulk rebuild replaces the old generation and keeps pinned readers");
    for (const auto& file : std::filesystem::directory_iterator(temp.path)) {
        require(!file.path().filename().string().starts_with(".triplebit-"), "bulk build cleans temporary snapshots");
    }
}

void disk_distinct_aggregates() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto path = temp.path / "aggregate.tb";
    std::ostringstream data;
    for (int i = 0; i < 10000; ++i) {
        data << "<urn:s:" << i << "> <urn:number> \"" << (i % 5000)
             << "\"^^<http://www.w3.org/2001/XMLSchema#integer> .\n";
    }
    const auto eager = build(data.str());
    eager.save(path);
    const auto disk = Store::open_disk(path, 65536);
    const auto numeric = parse(
        "SELECT (COUNT(DISTINCT ?v) AS ?n) (SUM(DISTINCT ?v) AS ?total) (AVG(DISTINCT ?v) AS ?mean) "
        "(MIN(DISTINCT ?v) AS ?min) (MAX(DISTINCT ?v) AS ?max) "
        "{ ?s <urn:number> ?v } HAVING (SUM(DISTINCT ?v) = 12497500)");
    Rows actual;
    const auto profile = disk.profile(numeric, [&](const auto& row) { actual.emplace_back(row.begin(), row.end()); });
    require(actual.size() == 1 && actual == run(eager, numeric) &&
            actual[0][2] == "\"2499.5\"^^<http://www.w3.org/2001/XMLSchema#decimal>" &&
            profile.algebra.aggregate_distinct_spill_runs > 2 && profile.algebra.aggregate_replay_spill_runs > 2 &&
            profile.algebra.peak_workspace_bytes <= 32768, "distinct numeric aggregates spill in both phases");
    const auto grouped = parse("SELECT ?len (SUM(DISTINCT ?v) AS ?total) { ?s <urn:number> ?v } "
                               "GROUP BY (STRLEN(STR(?v)) AS ?len) ORDER BY ?len");
    require(run(disk, grouped) == run(eager, grouped), "distinct aggregate replay resets between groups");
    const auto order = parse(
        "SELECT (SUM(DISTINCT ?v) AS ?sum) (AVG(DISTINCT ?v) AS ?avg) "
        "(GROUP_CONCAT(DISTINCT ?label; SEPARATOR=\",\") AS ?labels) (SAMPLE(DISTINCT ?label) AS ?first) "
        "{ VALUES (?v ?label) { (1e30 \"z\") (-1e30 \"a\") (1e0 \"m\") (1e30 \"z\") (UNDEF UNDEF) } }");
    const auto ordered = run(disk, order);
    require(ordered == run(eager, order) && ordered.size() == 1 && ordered[0][0].empty() && ordered[0][1].empty() &&
            ordered[0][2] == "\"z,a,m\"" && ordered[0][3] == "\"z\"",
            "distinct SUM/AVG errors preserve companion first occurrence and unbound policies");
    const auto invalid = parse("SELECT (SUM(DISTINCT ?v) AS ?sum) (COUNT(DISTINCT ?v) AS ?n) "
                               "{ VALUES ?v { 1 \"bad\" 2 \"bad\" } }");
    require(run(disk, invalid) == run(eager, invalid), "invalid distinct aggregate does not affect other aggregates");
    const auto integer=[](std::uint64_t n){return "\"" + std::to_string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";};
    const auto poisoned=parse("SELECT ?g (SUM(DISTINCT ?x) AS ?sum) (COUNT(DISTINCT ?x) AS ?n) (COUNT(*) AS ?all) "
        "{ ?s <urn:number> ?v BIND(IF(?v<500,<urn:bad>,<urn:good>) AS ?g) BIND(IF(?v=0,1/0,?v) AS ?x) } GROUP BY ?g ORDER BY ?g");
    Rows poisoned_rows;
    // Both the original and repaired engines refuse this combined BIND/group
    // shape at 64 KiB; 128 KiB still forces all three external spill phases.
    const auto grouped_disk=Store::open_disk(path,131072);
    const auto poisoned_profile=grouped_disk.profile(poisoned,[&](const auto& row){poisoned_rows.emplace_back(row.begin(),row.end());});
    require(poisoned_rows==run(eager,poisoned) &&
        poisoned_rows==Rows{{"<urn:bad>","",integer(499),integer(1000)},
                           {"<urn:good>",integer(12372750),integer(4500),integer(9000)}} &&
        poisoned_profile.algebra.group_spill_runs>0 && poisoned_profile.algebra.aggregate_distinct_spill_runs>0 &&
        poisoned_profile.algebra.aggregate_replay_spill_runs>0,
        "disk grouped distinct spill preserves SUM input poison without affecting valid group or COUNT");
    const auto late=parse("SELECT (SUM(DISTINCT ?v) AS ?sum) (COUNT(DISTINCT ?v) AS ?n) "
                          "{ { ?s <urn:number> ?v } UNION { VALUES ?v { UNDEF } } }");
    Rows late_rows;
    const auto late_profile=disk.profile(late,[&](const auto& row){late_rows.emplace_back(row.begin(),row.end());});
    require(late_rows==run(eager,late) && late_rows==Rows{{"",integer(5000)}} &&
        late_profile.algebra.aggregate_distinct_spill_runs>0 && late_profile.algebra.aggregate_replay_spill_runs>0,
        "late unbound SUM(DISTINCT) invalidates already queued distinct replay records");
    const auto avg_poisoned=parse("SELECT ?g (AVG(DISTINCT ?x) AS ?avg) (COUNT(DISTINCT ?x) AS ?n) (COUNT(*) AS ?all) "
        "{ ?s <urn:number> ?v BIND(IF(?v<500,<urn:bad>,<urn:good>) AS ?g) BIND(IF(?v=0,1/0,?v) AS ?x) } GROUP BY ?g ORDER BY ?g");
    Rows avg_poisoned_rows;
    const auto avg_profile=grouped_disk.profile(avg_poisoned,[&](const auto& row){avg_poisoned_rows.emplace_back(row.begin(),row.end());});
    require(avg_poisoned_rows==run(eager,avg_poisoned) &&
        avg_poisoned_rows==Rows{{"<urn:bad>","",integer(499),integer(1000)},
                               {"<urn:good>","\"2749.5\"^^<http://www.w3.org/2001/XMLSchema#decimal>",integer(4500),integer(9000)}} &&
        avg_profile.algebra.group_spill_runs>0 && avg_profile.algebra.aggregate_distinct_spill_runs>0 &&
        avg_profile.algebra.aggregate_replay_spill_runs>0,
        "disk grouped distinct spill preserves AVG input poison without affecting valid group or COUNT");
    const auto avg_late=parse("SELECT (AVG(DISTINCT ?v) AS ?avg) (COUNT(DISTINCT ?v) AS ?n) "
                              "{ { ?s <urn:number> ?v } UNION { VALUES ?v { UNDEF } } }");
    Rows avg_late_rows;
    const auto avg_late_profile=disk.profile(avg_late,[&](const auto& row){avg_late_rows.emplace_back(row.begin(),row.end());});
    require(avg_late_rows==run(eager,avg_late) && avg_late_rows==Rows{{"",integer(5000)}} &&
        avg_late_profile.algebra.aggregate_distinct_spill_runs>0 && avg_late_profile.algebra.aggregate_replay_spill_runs>0,
        "late unbound AVG(DISTINCT) invalidates already queued distinct replay records");
}

struct CheckpointPause {
    std::promise<void> staged;
    std::shared_future<void> resume;
    std::promise<void> guarded;
    std::shared_future<void> resume_guarded;
};

thread_local CheckpointPause* checkpoint_pause = nullptr;

void pause_staged_checkpoint(triplebit::detail::RecoveryStage stage) {
    using Stage = triplebit::detail::RecoveryStage;
    if (stage == Stage::CheckpointStaged) {
        checkpoint_pause->staged.set_value();
        checkpoint_pause->resume.wait();
    } else if (stage == Stage::CheckpointGuarded) {
        checkpoint_pause->guarded.set_value();
        checkpoint_pause->resume_guarded.wait();
    }
}

void checkpoints_allow_reads_and_preserve_concurrent_writes() {
    using triplebit::Store;
    using namespace std::chrono_literals;
    for (const std::size_t budget : {0U, 1024U * 1024U}) {
        const TempDirectory temp;
        const auto path = temp.path / "snapshot.tb";
        build("<urn:base> <urn:p> <urn:v> .").save(path);
        const auto insert = [&](const char* triple) {
            std::istringstream input(triple);
            Store::edit_snapshot(path, input, Store::Edit::Insert);
        };
        insert("<urn:committed> <urn:p> <urn:v> .");
        const auto base = read(path);
        const auto before = Store::open_disk(path, 1024 * 1024);
        const auto new_query = parse("ASK { <urn:later> <urn:p> <urn:v> }");
        std::promise<void> resume, resume_guarded;
        CheckpointPause pause{{}, resume.get_future().share(), {}, resume_guarded.get_future().share()};
        auto staged = pause.staged.get_future();
        auto guarded = pause.guarded.get_future();
        auto checkpoint = std::async(std::launch::async, [&] {
            checkpoint_pause = &pause;
            triplebit::detail::recovery_test_hook = pause_staged_checkpoint;
            return Store::checkpoint_with_timing(path, budget);
        });
        if (staged.wait_for(5s) != std::future_status::ready) {
            resume.set_value();
            resume_guarded.set_value();
            checkpoint.get();
            require(false, "checkpoint never staged a verified generation");
        }
        auto other = std::async(std::launch::async, [&] {
            const bool base_unchanged = read(path) == base;
            const auto during = Store::open_disk(path, 1024 * 1024);
            insert("<urn:later> <urn:p> <urn:v> .");
            return base_unchanged && during.size() == 2 && !during.ask(new_query);
        });
        const bool concurrent = other.wait_for(5s) == std::future_status::ready;
        resume.set_value();
        const bool retried = guarded.wait_for(5s) == std::future_status::ready;
        auto reader = std::async(std::launch::async, [&] {
            return read(path) == base && Store::open_disk(path, 1024 * 1024).ask(new_query);
        });
        const bool retry_reader = reader.wait_for(5s) == std::future_status::ready;
        resume_guarded.set_value();
        const auto timing = checkpoint.get();
        require(other.get() && concurrent, "reads and writes proceed before first checkpoint publication attempt");
        require(reader.get() && retried && retry_reader, "fresh disk readers proceed during the guarded rebuild");
        require(timing.wrote_snapshot && timing.optimistic_retries == 1 && timing.exclusive_retries == 0 &&
                timing.wal_segments == 2,
                "a stale staged image rebuilds under a shared lock from the new committed WAL");
        require(Store::verify(path) == 3 && Store::open_disk(path, 65536).ask(new_query),
                "reopen preserves the concurrently committed write");
        require(before.size() == 2 && !before.ask(new_query), "pinned reader retains the old generation");
        for (const auto& entry : std::filesystem::directory_iterator(temp.path)) {
            require(!entry.path().filename().string().starts_with(".triplebit-"),
                    "stale staged snapshot does not leak a staging file");
        }
        const auto noop = Store::checkpoint_with_timing(path, budget);
        require(!noop.wrote_snapshot && noop.wal_segments == 0, "successful retry reclaimed incorporated WAL");
    }
}

void standalone_checkpoint_pins_before_prepare() {
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    using namespace std::chrono_literals;
    for (const std::size_t budget : {0U, 1024U * 1024U}) {
        const TempDirectory temp;
        const auto path = temp.path / "active.tb";
        build("<urn:seed> <urn:p> <urn:before> .").save(path);
        std::istringstream inserted("<urn:wal> <urn:p> <urn:captured> .");
        require(Store::edit_snapshot(path, inserted, Store::Edit::Insert, 1024 * 1024) == 1,
                "first checkpoint has a durable WAL segment");
        const auto before = read(path);
        const auto pinned_reader = Store::open_disk(path, 1024 * 1024);
        std::promise<void> entered, leave;
        auto ready = entered.get_future();
        auto release = leave.get_future();
        auto first = std::async(std::launch::async, [&] {
            static thread_local std::promise<void>* entered_pin;
            static thread_local std::future<void>* release_pin;
            entered_pin = &entered;
            release_pin = &release;
            triplebit::detail::recovery_test_hook = [](Stage stage) {
                if (stage == Stage::CheckpointInputPinned) {
                    entered_pin->set_value();
                    release_pin->wait();
                }
            };
            return Store::checkpoint_with_timing(path, budget, Store::CheckpointPreparation::PinnedInputs);
        });
        if (ready.wait_for(5s) != std::future_status::ready) {
            leave.set_value();
            first.get();
            require(false, "standalone checkpoint did not pin its inputs");
        }
        const auto later = parse("ASK { <urn:writer> <urn:p> <urn:later> }");
        auto other = std::async(std::launch::async, [&] {
            std::istringstream concurrent("<urn:writer> <urn:p> <urn:later> .");
            const auto write = Store::edit_snapshot(path, concurrent, Store::Edit::Insert, 1024 * 1024);
            Store::checkpoint(path, budget);
            return write == 1 && read(path) != before && std::filesystem::is_empty(path.string() + ".wal");
        });
        const bool finished_while_pinned = other.wait_for(5s) == std::future_status::ready;
        leave.set_value();
        const auto timing = first.get();
        require(other.get() && finished_while_pinned,
                "writer and second checkpoint progress before the first starts replay");
        require(!timing.wrote_snapshot && timing.optimistic_retries == 1 && timing.exclusive_retries == 0 &&
                Store::verify(path) == 3 && Store::open_disk(path, 65536).ask(later) && !pinned_reader.ask(later),
                "old descriptors outlive unlinks, and revalidation refuses to publish stale work");
    }
}

void standalone_disk_edit_revalidates_before_consuming_input() {
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    using namespace std::chrono_literals;
    constexpr std::size_t budget = 1024 * 1024;
    for (const bool compact : {false, true}) {
        const TempDirectory temp;
        const auto path = temp.path / "active.tb";
        build("<urn:base> <urn:p> <urn:v> .").save(path);
        const auto insert = [&](const char* row) {
            std::istringstream input(row);
            return Store::edit_snapshot(path, input, Store::Edit::Insert, budget);
        };
        require(insert("<urn:seed> <urn:p> <urn:v> .") == 1, "seed standalone WAL for edit replay");
        const auto before = Store::open_disk(path, budget);
        std::promise<void> pinned, resume;
        auto ready = pinned.get_future(), release = resume.get_future();
        auto delayed_delete = std::async(std::launch::async, [&] {
            static thread_local std::promise<void>* entered;
            static thread_local std::future<void>* finish;
            entered = &pinned;
            finish = &release;
            triplebit::detail::recovery_test_hook = [](Stage stage) {
                if (stage == Stage::EditInputPinned) {
                    entered->set_value();
                    finish->wait();
                }
            };
            // This deletion is a no-op in the old graph, but must delete the
            // concurrently inserted row after revalidation, without rereading
            // an input stream which may not support seeking.
            struct Nonseekable : std::streambuf {
                Nonseekable() { setg(row, row, row + sizeof(row) - 1); }
                char row[sizeof("<urn:later> <urn:p> <urn:v> .")] = "<urn:later> <urn:p> <urn:v> .";
            } input;
            std::istream target(&input);
            return Store::edit_snapshot(path, target, Store::Edit::Delete, budget);
        });
        if (ready.wait_for(5s) != std::future_status::ready) {
            resume.set_value();
            delayed_delete.get();
            require(false, "edit did not pin the committed WAL");
        }
        auto other = std::async(std::launch::async, [&] {
            const auto changed = insert("<urn:later> <urn:p> <urn:v> .");
            if (compact) Store::checkpoint(path);
            return changed == 1 && Store::open_disk(path, budget).size() == 3;
        });
        const bool concurrent = other.wait_for(5s) == std::future_status::ready;
        resume.set_value();
        require(other.get() && concurrent, "reader and writer finish before pinned replay starts");
        require(delayed_delete.get() == 1, "stale edit uses fresh contents with the original input");
        const auto later = parse("ASK { <urn:later> <urn:p> <urn:v> }");
        require(before.size() == 2 && Store::verify(path) == 2 && !Store::open_disk(path, budget).ask(later),
                "concurrent publish, checkpoint and read recover exact edit visibility");
        std::istringstream malformed("<urn:no> <urn:p> <urn:v> . <urn:truncated>");
        bool rejected = false;
        try { Store::edit_snapshot(path, malformed, Store::Edit::Insert, budget); }
        catch (const std::runtime_error&) { rejected = true; }
        require(rejected && Store::verify(path) == 2, "malformed stream does not publish a partial edit");
        const auto recovered = parse("ASK { <urn:recovered> <urn:p> <urn:v> }");
        crash_at(Stage::WalSegmentSynced, [&] { insert("<urn:orphan> <urn:p> <urn:v> ."); });
        require(Store::verify(path) == 2, "prepared edit is invisible without a durable WAL head");
        crash_at(Stage::WalHeadSynced, [&] { insert("<urn:recovered> <urn:p> <urn:v> ."); });
        const auto current = Store::open_disk(path, budget);
        require(Store::verify(path) == 3 && current.ask(recovered) &&
                !current.ask(parse("ASK { <urn:orphan> <urn:p> <urn:v> }")),
                "published prepared edit recovers, without reviving an interrupted write");
    }
}

void standalone_checkpoint_handoff_recovers() {
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto marker_only = build("<urn:marker> <urn:p> <urn:value> .");
    const auto after = build("<urn:a> <urn:p> <urn:new> .\n<urn:marker> <urn:p> <urn:value> .");
    for (const auto target : {Stage::CheckpointHandoffSynced, Stage::CheckpointRebasedWalSynced,
                              Stage::SnapshotBeforeReplace, Stage::CheckpointPublished}) {
        const TempDirectory temp;
        const auto path = temp.path / "snapshot.tb";
        const auto wal = std::filesystem::path(path.string() + ".wal");
        const auto handoff = wal / ".triplebit-checkpoint-handoff";
        build("<urn:a> <urn:p> <urn:old> .").save(path);
        const auto initial_base = read(path);
        std::istringstream marker("<urn:marker> <urn:p> <urn:value> .");
        require(Store::edit_snapshot(path, marker, Store::Edit::Insert) == 1, "seed committed WAL before handoff");
        static const std::filesystem::path* database;
        static Stage boundary;
        database = &path;
        boundary = target;
        auto pid = ::fork();
        require(pid >= 0, "fork standalone handoff fault probe");
        if (pid == 0) {
            triplebit::detail::recovery_test_hook = [](Stage phase) {
                if (phase == Stage::CheckpointStaged) {
                    std::istringstream old("<urn:a> <urn:p> <urn:old> .");
                    std::istringstream now("<urn:a> <urn:p> <urn:new> .");
                    auto result = Store::update_snapshot(*database, old, now, 1024 * 1024);
                    if (result.deleted != 1 || result.inserted != 1) ::_exit(8);
                }
                if (phase == boundary) ::kill(::getpid(), SIGKILL);
            };
            try {
                Store::checkpoint_with_timing(path, 1024 * 1024, Store::CheckpointPreparation::PinnedInputs);
            } catch (...) {
                ::_exit(9);
            }
            ::_exit(10);
        }
        int status = 0;
        require(::waitpid(pid, &status, 0) == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
                "standalone handoff reached the requested durability boundary");
        require((read(path) != initial_base) == (target == Stage::CheckpointPublished) &&
                run(Store::open_disk(path, 1024 * 1024), all) == run(after, all),
                "either active lineage recovers the acknowledged lexical edits exactly");
        const auto intact = read(handoff);
        auto damaged = intact;
        damaged.back() ^= 1;
        write(handoff, damaged);
        const auto active = read(path);
        require_error([&] { Store::checkpoint(path, 1024 * 1024); }, "checkpoint rejects damaged handoff metadata");
        require(read(path) == active && read(handoff) == damaged &&
                run(Store::open_disk(path, 1024 * 1024), all) == run(after, all),
                "malformed handoff cannot change the checkpoint and is irrelevant to readers");
        write(handoff, intact);
        std::istringstream discard("<urn:a> <urn:p> <urn:new> .");
        require(Store::edit_snapshot(path, discard, Store::Edit::Delete, 1024 * 1024) == 1,
                "delete the row acknowledged by the interrupted tail");
        Store::checkpoint(path, 1024 * 1024);
        require(!std::filesystem::exists(handoff) && std::filesystem::is_empty(wal) &&
                run(Store::open_disk(path, 65536), all) == run(marker_only, all),
                "recovery retires inactive lineages and does not resurrect the later deletion");
    }
}

void managed_eager_decode_honors_cancellation() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "managed-eager";
    DatasetStore::create(path, triplebit::Dataset(triplebit::Store{}));
    {
        auto tx = DatasetStore::begin(path);
        std::istringstream rq("CREATE GRAPH <urn:hot>; INSERT DATA { GRAPH <urn:hot> { <urn:s> <urn:p> <urn:o> } }");
        tx.apply_sparql(rq);
        tx.commit();
    }
    DatasetStore::checkpoint(path);
    const auto before = read(path / "HEAD");
    const auto ask = parse("ASK { <urn:s> <urn:p> <urn:o> }");
    static std::stop_source* current;
    static bool hit;
    struct Reset {
        ~Reset() { triplebit::detail::recovery_test_hook = nullptr; }
    } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::EagerSnapshotDictionary) {
            hit = true;
            current->request_stop();
        }
    };
    for (const bool scoped : {false, true}) {
        std::stop_source stop;
        current = &stop;
        hit = false;
        try {
            if (scoped) DatasetStore::open_graph(path, "<urn:hot>", 0, std::nullopt, stop.get_token());
            else DatasetStore::open_eager(path, std::nullopt, stop.get_token());
            require(false, "eager read must reject cancellation during decoding");
        } catch (const std::runtime_error& error) {
            require(hit && std::string_view(error.what()) == "query cancelled",
                    "managed eager decoder observed cancellation inside a graph");
        }
        current = nullptr;
    }
    require(read(path / "HEAD") == before && DatasetStore::open_graph(path, "<urn:hot>").ask(ask),
            "cancellation leaves the catalog and later eager reads unchanged");
}

void managed_named_scope_version_and_cancel() {
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "managed-named-scope";
    triplebit::Dataset source(build("<urn:d> <urn:p> <urn:o> ."));
    source.add_graph("<urn:target>", build("<urn:s> <urn:p> <urn:o> ."));
    source.add_graph("<urn:other>", build("<urn:q> <urn:p> <urn:o> ."));
    DatasetStore::create(path, source);
    constexpr std::size_t workspace = 1024 * 1024;
    const auto target = parse("ASK { GRAPH <urn:target> { <urn:s> <urn:p> <urn:o> } }");
    const auto other = parse("ASK { GRAPH <urn:other> { <urn:q> <urn:p> <urn:o> } }");
    const auto ordinary = parse("ASK { <urn:d> <urn:p> <urn:o> }");
    auto [old, version] = DatasetStore::open_versioned_disk_named_scope(path, "<urn:target>", workspace);
    require(old.ask(target) && !old.ask(other) && !old.ask(ordinary), "named scope preserves only the selected view");
    require(!DatasetStore::open_versioned_disk_named_scope(path, "<urn:absent>", workspace, version).first.ask(target),
            "missing query target gives empty named scope");
    const auto joined = parse("ASK { <urn:d> <urn:p> ?o . GRAPH <urn:target> { <urn:s> <urn:p> ?o } "
                              "GRAPH <urn:other> { <urn:q> <urn:p> ?o } }");
    auto [multi, multi_version] = DatasetStore::open_versioned_disk_query_scope(
        path, {"<urn:target>", "<urn:other>", "<urn:target>"}, true, workspace, version);
    require(multi_version == version && multi.ask(joined), "one pin preserves all JOIN inputs and repeated names");
    require(!DatasetStore::open_versioned_disk_query_scope(
        path, {"<urn:target>", "<urn:other>"}, false, workspace, version).first.ask(joined),
        "default is omitted unless requested");
    require_error<std::invalid_argument>([&] {
        DatasetStore::open_versioned_disk_query_scope(path, std::vector<std::string_view>(17, "<urn:target>"),
                                                       false, workspace);
    }, "query scope enforces the bounded list");

    std::stop_source stop;
    stop.request_stop();
    require_error([&] {
        DatasetStore::open_versioned_disk_named_scope(path, "<urn:target>", workspace, version, stop.get_token());
    }, "cancelled named scope does not open a view");
    require_error([&] {
        DatasetStore::open_versioned_disk_query_scope(
            path, {"<urn:target>", "<urn:other>"}, true, workspace, version, stop.get_token());
    }, "cancelled multi-graph scope does not open a view");
    auto tx = DatasetStore::begin(path);
    std::istringstream update("DROP GRAPH <urn:target>");
    tx.apply_sparql(update);
    tx.commit();
    require_error<triplebit::StaleDatasetVersion>([&] {
        DatasetStore::open_versioned_disk_named_scope(path, "<urn:target>", workspace, version);
    }, "stale named scope checks version before missing graph lookup");
    require(!DatasetStore::open_versioned_disk_named_scope(path, "<urn:target>", workspace).first.ask(target) && old.ask(target),
            "named scope sees committed drop while old view remains stable");
    require_error<triplebit::StaleDatasetVersion>([&] {
        DatasetStore::open_versioned_disk_query_scope(path, {"<urn:target>", "<urn:other>"},
                                                        true, workspace, version);
    }, "stale multi-graph scope rejects before missing graph lookup");
    require(!DatasetStore::open_versioned_disk_query_scope(
        path, {"<urn:target>", "<urn:other>"}, true, workspace).first.ask(joined) && multi.ask(joined),
        "multi-graph scope sees drop while old joined view remains stable");
    std::cout << "Named scope preserves version, cancellation, missing graphs and pinned view\n";
}

void managed_named_cache_append() {
    using namespace triplebit;
    using Stage = detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "managed-named-cache";
    constexpr std::size_t workspace = 1024 * 1024;
    Dataset data(build("<urn:d> <urn:p> <urn:o> ."));
    data.add_graph("<urn:a>", build("<urn:a> <urn:p> <urn:one> ."));
    data.add_graph("<urn:b>", build("<urn:b> <urn:p> <urn:two> ."));
    DatasetStore::create(path, data);
    const auto update = [&](std::string statement) {
        auto tx = DatasetStore::begin(path);
        std::istringstream in(std::move(statement));
        tx.apply_sparql(in);
        tx.commit();
    };
    update("INSERT DATA { GRAPH <urn:a> { <urn:s> <urn:p> <urn:old> } GRAPH <urn:b> { <urn:s> <urn:p> <urn:other> } }");
    static thread_local unsigned extensions, payload_refills;
    extensions = payload_refills = 0;
    struct Reset { ~Reset() { detail::recovery_test_hook = nullptr; } } reset;
    detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::ManagedDefaultReplaySuffix) ++extensions;
        if (stage == Stage::WalReplayPayloadRefill) ++payload_refills;
    };
    DatasetStore::DefaultReadCache cache;
    const auto a = parse("ASK { GRAPH <urn:a> { <urn:s> <urn:p> <urn:old> } }");
    const auto b = parse("ASK { GRAPH <urn:b> { <urn:s> <urn:p> <urn:other> } }");
    const auto fresh = parse("ASK { GRAPH <urn:a> { <urn:s> <urn:p> <urn:new> } }");
    const auto missing = parse("ASK { GRAPH <urn:a> { ?s ?p ?o } }");
    std::stop_source active;
    {
        auto [old, version] = DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache, {}, active.get_token());
        require(old.ask(a), "initial cached named scope");
        require(payload_refills > 0, "cold named cache performed WAL replay");
        update("INSERT DATA { GRAPH <urn:b> { <urn:changed> <urn:p> <urn:o> } }");
        payload_refills = 0;
        auto [unchanged, current] = DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache, {}, active.get_token());
        require(current != version && unchanged.ask(a) && old.ask(a) && payload_refills == 0 && extensions == 0,
                "unrelated commit reuses unchanged named graph bytes without replay and returns fresh catalog token");
        require_error<StaleDatasetVersion>([&] {
            DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache, version, active.get_token());
        }, "unrelated commit still rejects old expected catalog version");
    }
    require(DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first.ask(a),
            "named cache reopens after stale rejection");
    update("INSERT DATA { GRAPH <urn:a> { <urn:s> <urn:p> <urn:new> } }");
    require(DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first.ask(fresh)
            && extensions == 1, "named cache checked suffix replay");
    {
        auto [old, version] = DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache);
        update("DELETE DATA { GRAPH <urn:a> { <urn:s> <urn:p> <urn:new> } }");
        require(!DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first.ask(fresh)
                && old.ask(fresh) && extensions == 1, "retained named cache is immutable");
        require_error<StaleDatasetVersion>([&] {
            DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache, version);
        }, "named cache rejects stale version");
    }
    auto selected = DatasetStore::open_cached_named_disk_scope(path, "<urn:b>", workspace, cache).first;
    require(selected.ask(b) && !selected.ask(a), "switching named cache graph isolates scope");
    require(!DatasetStore::open_cached_named_disk_scope(path, "<urn:missing>", workspace, cache).first.ask(b),
            "missing named graph is empty");
    require(DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first.ask(a),
            "named cache exact reacquisition");
    std::stop_source stop;
    stop.request_stop();
    require_error([&] {
        DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache, {}, stop.get_token());
    }, "named cache cancellation cannot return an old result");
    update("DROP GRAPH <urn:a>");
    require(!DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first.ask(missing),
            "drop clears cached graph");
    update("INSERT DATA { GRAPH <urn:a> { <urn:s> <urn:p> <urn:new> } }");
    auto recreated = DatasetStore::open_cached_named_disk_scope(path, "<urn:a>", workspace, cache).first;
    require(recreated.ask(fresh) && !recreated.ask(a), "recreated name has distinct data identity");
    std::cout << "Named cache suffix, switching, retained view, cancellation, stale and drop/recreate verified\n";
}

void managed_default_cache_cancellation() {
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto path = temp.path / "managed-default-cache";
    DatasetStore::create(path, triplebit::Dataset(build("<urn:seed> <urn:p> <urn:o> .")));
    auto tx = DatasetStore::begin(path);
    std::istringstream insert("INSERT DATA { <urn:cached> <urn:p> <urn:o> }");
    tx.apply_sparql(insert);
    tx.commit();
    DatasetStore::DefaultReadCache cache;
    constexpr std::size_t workspace = 1024 * 1024;
    const auto ask = parse("ASK { <urn:cached> <urn:p> <urn:o> }");
    const auto [first, version] = DatasetStore::open_cached_default_disk(path, workspace, cache);
    require(first.ask(ask), "managed replay cache initial view");
    require(DatasetStore::open_cached_default_disk(path, workspace, cache, version).first.ask(ask),
            "managed replay cache exact current version");
    std::stop_source cancelled;
    cancelled.request_stop();
    require_error([&] {
        DatasetStore::open_cached_default_disk(path, workspace, cache, version, cancelled.get_token());
    }, "cancelled managed cache acquisition rejects instead of reusing a view");
    require(DatasetStore::open_cached_default_disk(path, workspace, cache, version).first.ask(ask),
            "managed replay cache recovers from cancellation");
    auto change = DatasetStore::begin(path);
    std::istringstream delete_statement("DELETE DATA { <urn:cached> <urn:p> <urn:o> }");
    change.apply_sparql(delete_statement);
    change.commit();
    require_error<triplebit::StaleDatasetVersion>([&] {
        DatasetStore::open_cached_default_disk(path, workspace, cache, version);
    }, "fixed cache rejects advancing catalog");
    require(!DatasetStore::open_cached_default_disk(path, workspace, cache).first.ask(ask) && first.ask(ask),
            "fresh catalog sees update and previously acquired view remains immutable");
    std::cout << "Managed cached default view honours cancellation and fixed-version freshness\n";
}

void managed_default_cache_append() {
    using namespace triplebit;
    using Stage = detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "managed-default-append";
    constexpr std::size_t workspace = 1024 * 1024;
    DatasetStore::create(path, Dataset(build("_:local <urn:p> <urn:seed> .")));
    const auto edit = [&](std::string data, Store::Edit action = Store::Edit::Insert) {
        auto tx = DatasetStore::begin_graph_edits(path, workspace);
        std::istringstream input(std::move(data));
        require(tx.apply("", input, action) > 0, "managed append fixture edit");
        tx.commit();
    };
    static thread_local unsigned extensions, refills, payloads;
    static thread_local std::stop_source* cancellation;
    extensions = refills = payloads = 0;
    cancellation = nullptr;
    struct Reset { ~Reset() { detail::recovery_test_hook = nullptr; } } reset;
    detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::ManagedDefaultReplaySuffix) ++extensions;
        if (stage == Stage::WalReplayPayloadRefill) {
            ++payloads;
            if (cancellation && ++refills == 2) cancellation->request_stop();
        }
    };
    DatasetStore::DefaultReadCache cache;
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto matches = [&] {
        auto actual = run(DatasetStore::open_cached_default_disk(path, workspace, cache).first, all);
        auto expected = run(DatasetStore::open_graph(path, "", workspace), all);
        std::sort(actual.begin(), actual.end());
        std::sort(expected.begin(), expected.end());
        return actual == expected;
    };
    edit("_:local <urn:q> <urn:first> .");
    require(matches() && extensions == 0, "cold managed cache reads physical blank labels");
    {
        std::stop_source active;
        auto [old, version] = DatasetStore::open_cached_default_disk(path, workspace, cache, {}, active.get_token());
        auto tx = DatasetStore::begin(path);
        std::istringstream unrelated("INSERT DATA { GRAPH <urn:other> { <urn:s> <urn:p> <urn:o> } }");
        tx.apply_sparql(unrelated);
        tx.commit();
        payloads = 0;
        auto [unchanged, current] = DatasetStore::open_cached_default_disk(path, workspace, cache, {}, active.get_token());
        require(current != version && run(unchanged, all) == run(old, all) && payloads == 0 && extensions == 0,
                "unrelated named publication reuses exact default graph without replay and returns fresh token");
        require_error<StaleDatasetVersion>([&] {
            DatasetStore::open_cached_default_disk(path, workspace, cache, version, active.get_token());
        }, "unrelated publication still rejects stale expected default catalog version");
    }
    require(matches() && extensions == 0, "default cache reopens after stale rejection");
    edit("_:local <urn:q> <urn:second> .");
    edit("_:local <urn:q> <urn:first> .", Store::Edit::Delete);
    require(matches() && extensions == 1, "strict multi-segment suffix with local blank labels");
    {
        const auto prior = DatasetStore::open_cached_default_disk(path, workspace, cache).first;
        const auto new_fact = parse("ASK { ?s <urn:q> <urn:third> }");
        edit("_:local <urn:q> <urn:third> .");
        require(matches() && extensions == 1 && !prior.ask(new_fact),
                "retained Store prevents mutating the cached graph");
    }
    edit("_:local <urn:q> <urn:third> .", Store::Edit::Delete);
    require(matches() && extensions == 2, "sole-owned cache resumes suffix reuse");
    // Damage the new suffix after a valid old view, then repair it.
    std::set<std::filesystem::path> before;
    for (const auto& f : std::filesystem::directory_iterator(path))
        if (f.path().extension() == ".txn") before.insert(f.path());
    edit("<urn:new> <urn:p> <urn:o> .");
    std::filesystem::path suffix;
    for (const auto& f : std::filesystem::directory_iterator(path))
        if (f.path().extension() == ".txn" && !before.contains(f.path())) suffix = f.path();
    require(!suffix.empty(), "new suffix component");
    auto original = read(suffix), damaged = original;
    damaged.back() ^= 1;
    write(suffix, damaged);
    require_error([&] { (void)DatasetStore::open_cached_default_disk(path, workspace, cache); },
                  "corrupt new suffix fails instead of returning an old or partial view");
    require(extensions == 3, "corrupt suffix reached checked replay");
    write(suffix, original);
    require(matches() && extensions == 3, "failed extension discarded the mutable overlay");
    // Two payload refills guarantee cancellation after replay actually began.
    std::string batch;
    for (int i = 0; i < 600; ++i)
        batch += "<urn:batch:" + std::to_string(i) + "> <urn:p> <urn:o> .\n";
    edit(batch);
    std::stop_source source;
    cancellation = &source;
    try {
        (void)DatasetStore::open_cached_default_disk(path, workspace, cache, {}, source.get_token());
        require(false, "cancelled suffix must not return results");
    } catch (const std::runtime_error& error) {
        require(refills == 2 && std::string_view(error.what()) == "query cancelled",
                "cancelled inside suffix payload");
    }
    cancellation = nullptr;
    require(extensions == 4 && matches() && extensions == 4,
            "cancelled suffix discarded partial overlay and fully reopens");
    const auto prior_version = DatasetStore::open_cached_default_disk(path, workspace, cache).second;
    edit("<urn:last> <urn:p> <urn:o> .");
    require_error<StaleDatasetVersion>([&] {
        (void)DatasetStore::open_cached_default_disk(path, workspace, cache, prior_version);
    }, "stale fixed catalog cannot use a new prefix");
    require(matches() && extensions == 4, "fixed stale rejection clears cache");
    DatasetStore::checkpoint(path);
    DatasetStore::vacuum(path);
    edit("<urn:after> <urn:p> <urn:o> .");
    require(matches() && extensions == 4, "checkpoint/GC replaces prefix");
    std::cout << "Managed default replay suffix preserves blanks, old views, cancellation, CRC and fixed version\n";
}

void managed_read_cancels_inside_one_wal_batch() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "managed-large-wal";
    DatasetStore::create(path, triplebit::Dataset(triplebit::Store{}));
    {
        auto tx = DatasetStore::begin(path);
        std::istringstream create("CREATE GRAPH <urn:hot>");
        tx.apply_sparql(create);
        tx.commit();
    }
    {
        auto tx = DatasetStore::begin(path);
        std::ostringstream update;
        update << "INSERT DATA { GRAPH <urn:hot> { ";
        for (unsigned i = 0; i < 1500; ++i)
            update << "<urn:s:" << i << "> <urn:p> <urn:o> . ";
        update << "} }";
        std::istringstream insert(update.str());
        tx.apply_sparql(insert);
        tx.commit();
    }
    const auto before = read(path / "HEAD");
    const auto ask = parse("ASK { <urn:s:1499> <urn:p> <urn:o> }");
    static std::stop_source* cancellation;
    static unsigned refills;
    struct Reset {
        ~Reset() { triplebit::detail::recovery_test_hook = nullptr; }
    } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::WalReplayPayloadRefill && ++refills == 2) cancellation->request_stop();
    };
    for (const std::size_t workspace : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        std::stop_source stop;
        cancellation = &stop;
        refills = 0;
        try {
            DatasetStore::open_graph(path, "<urn:hot>", workspace, std::nullopt, stop.get_token());
            require(false, "cancelled WAL batch must not return a partially opened graph");
        } catch (const std::runtime_error& error) {
            require(refills == 2 && std::string_view(error.what()) == "query cancelled",
                    "WAL replay checks cancellation before a subsequent payload buffer");
        }
        cancellation = nullptr;
        for (const bool scoped : {false, true}) {
            std::stop_source count_stop;
            cancellation = &count_stop;
            refills = 0;
            try {
                if (scoped) (void)DatasetStore::info_graph(path, "<urn:hot>", {}, workspace, count_stop.get_token());
                else (void)DatasetStore::info_versioned(path, {}, workspace, count_stop.get_token());
                require(false, "cancelled count must not return a partial receipt");
            } catch (const std::runtime_error& error) {
                require(refills == 2 && std::string_view(error.what()) == "query cancelled",
                        "count replay cancels inside WAL payload under either scope");
            }
            cancellation = nullptr;
        }
    }
    const auto version = DatasetStore::committed_version(path);
    for (const std::size_t workspace : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        const auto scoped = DatasetStore::info_graph(path, "<urn:hot>", version, workspace, {});
        const auto whole = DatasetStore::info_versioned(path, version, workspace, {});
        require(scoped.version == version && scoped.graph.triples == 1500 && scoped.graph.wal_segments == 1 &&
                whole.version == version && whole.graphs.size() == 2 && whole.graphs[1].triples == 1500,
                "count retry gives exact committed version and triples");
    }
    std::stop_source stopped;
    stopped.request_stop();
    require_error([&] { (void)DatasetStore::info_graph(path, "<urn:hot>", version, 0, stopped.get_token()); },
                  "already cancelled scoped count is refused");
    require_error([&] { (void)DatasetStore::info_versioned(path, version, 0, stopped.get_token()); },
                  "already cancelled whole count is refused");
    require(read(path / "HEAD") == before && DatasetStore::open_graph(path, "<urn:hot>").ask(ask),
            "cancelled WAL replay leaves durable changes and subsequent reads intact");
}

void dataset_metadata_health_cancellation() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "health";
    DatasetStore::create(path, triplebit::Dataset(triplebit::Store{}));
    for (unsigned i = 0; i < 3; ++i) {
        auto tx = DatasetStore::begin(path);
        std::istringstream insert("INSERT DATA { <urn:s:" + std::to_string(i) + "> <urn:p> <urn:o> }");
        tx.apply_sparql(insert);
        tx.commit();
    }
    const auto before = read(path / "HEAD");
    const auto version = DatasetStore::committed_version(path);
    static std::stop_source* cancellation;
    static unsigned headers;
    struct Reset {
        ~Reset() { triplebit::detail::recovery_test_hook = nullptr; }
    } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DatasetHealthWalHeader && ++headers == 2 && cancellation)
            cancellation->request_stop();
    };
    for (bool scoped : {false, true}) {
        std::stop_source stop;
        cancellation = &stop;
        headers = 0;
        try {
            if (scoped) (void)DatasetStore::health_graph(path, "", version, stop.get_token());
            else (void)DatasetStore::health_versioned(path, version, stop.get_token());
            require(false, "cancelled metadata health must not return ready");
        } catch (const std::runtime_error& error) {
            require(headers == 2 && std::string_view(error.what()) == "query cancelled",
                    "health checks cancellation after a WAL header");
        }
        headers = 0;
        require_error([&] {
            if (scoped) (void)DatasetStore::health_graph(path, "", version, stop.get_token());
            else (void)DatasetStore::health_versioned(path, version, stop.get_token());
        }, "pre-cancelled health");
        require(headers == 0, "pre-cancelled health opens no WAL header");
        cancellation = nullptr;
    }
    headers = 0;
    const auto whole = DatasetStore::health_versioned(path, version, {});
    require(whole.version == version && whole.counts.wal_segments == 3 && headers == 3,
            "health retry reports exact catalog and all WAL headers");
    headers = 0;
    const auto graph = DatasetStore::health_graph(path, "", version, {});
    require(graph.version == version && graph.wal_segments == 3 && headers == 3 &&
            read(path / "HEAD") == before, "scoped health retry leaves catalog unchanged");
}

void dataset_wal_inventory_cancellation() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "inventory";
    DatasetStore::create(path, triplebit::Dataset(triplebit::Store{}));
    for (unsigned i = 0; i < 3; ++i) {
        auto tx = DatasetStore::begin(path);
        std::istringstream insert("INSERT DATA { <urn:s:" + std::to_string(i) + "> <urn:p> <urn:o> }");
        tx.apply_sparql(insert);
        tx.commit();
    }
    const auto version = DatasetStore::committed_version(path);
    const auto before = read(path / "HEAD");
    const auto exact = DatasetStore::list_graph_wal_size_page(path, 0, 1, version);
    static std::stop_source* cancellation;
    static unsigned stats;
    struct Reset {
        ~Reset() { triplebit::detail::recovery_test_hook = nullptr; }
    } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DatasetGraphListWalStat && ++stats == 2 && cancellation)
            cancellation->request_stop();
    };
    std::stop_source stop;
    stats = 0;
    cancellation = &stop;
    try {
        (void)DatasetStore::list_graph_wal_size_page(path, 0, 1, version, stop.get_token());
        require(false, "cancelled inventory cannot report partial byte counts");
    } catch (const std::runtime_error& error) {
        require(stats == 2 && std::string_view(error.what()) == "query cancelled",
                "inventory checks cancellation between active segment stats");
    }
    cancellation = nullptr;
    stats = 0;
    require_error([&] { (void)DatasetStore::list_graphs(path, stop.get_token()); }, "pre-cancelled list");
    require_error([&] { (void)DatasetStore::list_graph_page(path, 0, 1, version, stop.get_token()); },
                  "pre-cancelled page");
    require_error([&] { (void)DatasetStore::list_graph_wal_page(path, 0, 1, version, stop.get_token()); },
                  "pre-cancelled WAL counts");
    require_error([&] { (void)DatasetStore::list_graph_wal_size_page(path, 0, 1, version, stop.get_token()); },
                  "pre-cancelled WAL byte counts");
    require(stats == 0, "pre-cancelled inventory reads no active WAL stats");
    require_error<triplebit::StaleDatasetVersion>([&] {
        (void)DatasetStore::list_graph_wal_size_page(path, 0, 1, "stale", {});
    }, "stale inventory version is refused before stat");
    require(stats == 0, "stale inventory stats nothing");
    const auto retry = DatasetStore::list_graph_wal_size_page(path, 0, 1, version, {});
    require(stats == 3 && retry.catalog.page.version == exact.catalog.page.version &&
            retry.catalog.page.names == exact.catalog.page.names &&
            retry.catalog.page.next_offset == exact.catalog.page.next_offset &&
            retry.catalog.wal_segments == exact.catalog.wal_segments &&
            retry.wal_logical_bytes == exact.wal_logical_bytes && read(path / "HEAD") == before,
            "inventory retry reproduces exact counts and bytes without publication");
}

void dataset_shacl_read_cancellation() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "shacl-cancel";
    DatasetStore::create(path, triplebit::Dataset(triplebit::Store{}));
    {
        auto tx = DatasetStore::begin(path);
        std::istringstream update(
            "PREFIX sh: <http://www.w3.org/ns/shacl#> "
            "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> "
            "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
            "INSERT DATA { <urn:a> <urn:p> <urn:o> . "
            "<urn:a> <urn:time> \"2026-12-24T00:00:00Z\"^^xsd:dateTime . "
            "<urn:b> <urn:time> \"2026-12-24T00:00:00Z\"^^xsd:dateTime . "
            "<urn:c> <urn:time> \"2026-12-24T00:00:00Z\"^^xsd:dateTime . "
            "<urn:a> <urn:measure> \"invalid\"^^xsd:float . "
            "<urn:b> <urn:measure> \"invalid\"^^xsd:float . "
            "<urn:c> <urn:measure> \"invalid\"^^xsd:float . "
            "<urn:a> <urn:stamp> \"2026-12-25T00:00:00\"^^xsd:dateTimeStamp . "
            "<urn:b> <urn:stamp> \"2026-12-25T00:00:00\"^^xsd:dateTimeStamp . "
            "<urn:c> <urn:stamp> \"2026-12-25T00:00:00\"^^xsd:dateTimeStamp . "
            "<urn:a> <urn:choice> \"bad\" . <urn:b> <urn:choice> \"bad\" . <urn:c> <urn:choice> \"bad\" . "
            "<urn:a> <urn:address> <urn:addr> . <urn:b> <urn:address> <urn:addr> . <urn:c> <urn:address> <urn:addr> . "
            "<urn:addr> <urn:zip> <urn:wrong> . "
            "GRAPH <urn:rules> { <urn:rule> sh:targetNode <urn:a>, <urn:b>, <urn:c> ; "
            "sh:path <urn:required> ; sh:minCount 1 . "
            "<urn:calendar> sh:targetNode <urn:a>, <urn:b>, <urn:c> ; "
            "sh:path <urn:time> ; sh:minInclusive \"2026-12-25T00:00:00Z\"^^xsd:dateTime . "
            "<urn:floating> sh:targetNode <urn:a>, <urn:b>, <urn:c> ; "
            "sh:path <urn:measure> ; sh:datatype xsd:float . "
            "<urn:aa-stamp> sh:targetNode <urn:a>, <urn:b>, <urn:c> ; "
            "sh:path <urn:stamp> ; sh:datatype xsd:dateTimeStamp . "
            "<urn:aa-or> sh:targetNode <urn:a>, <urn:b>, <urn:c> ; "
            "sh:path <urn:choice> ; sh:or <urn:list1>; sh:and <urn:list1>; sh:xone <urn:list1>; sh:not <urn:stringLeaf>; sh:qualifiedValueShape <urn:stringLeaf>; sh:qualifiedMinCount 2; sh:qualifiedMaxCount 0; sh:qualifiedValueShapesDisjoint true . "
            "<urn:sibling> sh:path <urn:choice>; sh:qualifiedValueShape <urn:boolLeaf>; sh:qualifiedMinCount 0 . "
            "<urn:parent> sh:property <urn:aa-or>, <urn:sibling> . "
            "<urn:aa-node> sh:targetNode <urn:a>, <urn:b>, <urn:c>; sh:path <urn:address>; sh:node <urn:nested> . "
            "<urn:nested> sh:property <urn:nestedProp> . <urn:nestedProp> sh:path <urn:zip>; sh:datatype xsd:string . "
            "<urn:list1> rdf:first <urn:iriLeaf>; rdf:rest <urn:list2> . "
            "<urn:list2> rdf:first <urn:boolLeaf>; rdf:rest rdf:nil . "
            "<urn:iriLeaf> sh:nodeKind sh:IRI . <urn:boolLeaf> sh:datatype xsd:boolean . <urn:stringLeaf> sh:datatype xsd:string . } }");
        tx.apply_sparql(update);
        tx.commit();
    }
    const auto version = DatasetStore::committed_version(path);
    const auto before = read(path / "HEAD");
    const auto exact = DatasetStore::validate_graph(path, "", "<urn:rules>", 0, version);
    require(exact.violations.size() == 33, "fixture has three each ordinary and qualified cardinality, calendar, floating, timestamp and logical violations");
    for (auto logical : {triplebit::ShaclResult::Kind::Or, triplebit::ShaclResult::Kind::And, triplebit::ShaclResult::Kind::Xone}) {
        require(std::count_if(exact.violations.begin(), exact.violations.end(), [&](const auto& v) {
                    return v.kind == logical && v.source_shape == "<urn:aa-or>" &&
                           v.value == "\"bad\"" && v.expected == "<urn:list1>";
                }) == 3, "exact logical finding identities before cancellation");
    }
    require(std::count_if(exact.violations.begin(), exact.violations.end(), [](const auto& v) {
                return v.kind == triplebit::ShaclResult::Kind::Not && v.source_shape == "<urn:aa-or>" &&
                       v.value == "\"bad\"" && v.expected == "<urn:stringLeaf>";
            }) == 3, "exact NOT finding identities before cancellation");
    for (auto kind : {triplebit::ShaclResult::Kind::QualifiedMinCount, triplebit::ShaclResult::Kind::QualifiedMaxCount}) {
        const std::uint64_t bound = kind == triplebit::ShaclResult::Kind::QualifiedMinCount ? 2 : 0;
        require(std::count_if(exact.violations.begin(), exact.violations.end(), [&](const auto& v) {
                    return v.kind == kind && v.source_shape == "<urn:aa-or>" && v.value.empty() &&
                           v.expected == "<urn:stringLeaf>" && v.count == 1 && v.bound == bound;
                }) == 3, "exact qualified disjoint cardinality before cancellation");
    }
    require(std::count_if(exact.violations.begin(), exact.violations.end(), [](const auto& v) {
                return v.kind == triplebit::ShaclResult::Kind::Node && v.source_shape == "<urn:aa-node>" &&
                       v.value == "<urn:addr>" && v.expected == "<urn:nested>";
            }) == 3, "exact outer nested node finding before cancellation");
    static std::stop_source* cancellation;
    static Stage trigger;
    static unsigned seen;
    struct Reset { ~Reset() { triplebit::detail::recovery_test_hook = nullptr; } } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == trigger && ++seen == 2 && cancellation) cancellation->request_stop();
    };
    for (const auto workspace : {std::size_t{0}, std::size_t{1024 * 1024}}) {
        for (const auto phase : {Stage::ShaclShapeRow, Stage::ShaclFocusCheck, Stage::ShaclNodeChildValue}) {
            std::stop_source stop;
            trigger = phase;
            seen = 0;
            cancellation = &stop;
            try {
                (void)DatasetStore::validate_graph(path, "", "<urn:rules>", workspace, version, stop.get_token());
                require(false, "cancelled SHACL cannot report partial findings");
            } catch (const std::runtime_error& error) {
                require(seen == 2 && std::string_view(error.what()) == "query cancelled",
                        "SHACL cancellation checks shape rows, focus checks and nested values");
            }
            seen = 0;
            require_error([&] {
                (void)DatasetStore::validate_graph(path, "", "<urn:rules>", workspace, version, stop.get_token());
            }, "pre-cancelled SHACL is rejected");
            require(seen == 0, "pre-cancelled SHACL opens no shape rows");
            cancellation = nullptr;
        }
        const auto retry = DatasetStore::validate_graph(path, "", "<urn:rules>", workspace, version, {});
        require(retry.version == version && retry.violations.size() == exact.violations.size() &&
                read(path / "HEAD") == before, "cancelled SHACL leaves exact pinned graph unchanged");
        for (std::size_t i = 0; i < retry.violations.size(); ++i) {
            const auto& actual = retry.violations[i];
            const auto& wanted = exact.violations[i];
            require(actual.focus_node == wanted.focus_node && actual.source_shape == wanted.source_shape &&
                    actual.kind == wanted.kind && actual.count == wanted.count && actual.bound == wanted.bound,
                    "retry has identical violations");
        }
    }
}

void cancelled_dataset_copy_never_publishes_partial_destination() {
    using triplebit::DatasetStore;
    using Phase = DatasetStore::DatasetCopyProgress::Phase;
    const TempDirectory temp;
    const auto source = temp.path / "source";
    const auto archive = temp.path / "archive";
    DatasetStore::create(source, triplebit::Dataset(triplebit::Store{}));
    {
        auto tx = DatasetStore::begin(source);
        std::istringstream insert("INSERT DATA { <urn:s> <urn:p> <urn:o> }");
        tx.apply_sparql(insert);
        tx.commit();
    }
    // Stop after the first actual merged checkpoint chunk has been written
    // to private staging, not merely before reading or publishing input.
    const auto source_head = read(source / "HEAD");
    static std::stop_source* merging;
    static bool merged_chunk;
    std::stop_source merge_stop;
    merging = &merge_stop;
    merged_chunk = false;
    {
        struct Reset { ~Reset() { triplebit::detail::recovery_test_hook = nullptr; } } reset;
        triplebit::detail::recovery_test_hook = [](triplebit::detail::RecoveryStage stage) {
            if (stage == triplebit::detail::RecoveryStage::DatasetCopyWalCheckpoint) {
                merged_chunk = true;
                merging->request_stop();
            }
        };
        bool cancelled = false;
        try {
            (void)DatasetStore::backup_with_archive_id(source, archive, {}, {}, merge_stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && merged_chunk && merge_stop.stop_requested() &&
                !std::filesystem::exists(archive) && read(source / "HEAD") == source_head &&
                DatasetStore::health(source).wal_segments == 1 &&
                DatasetStore::open(source).ask(parse("ASK { <urn:s> <urn:p> <urn:o> }")),
                "cancellation during bounded WAL copy leaves exact live generation and no archive");
        require(std::distance(std::filesystem::directory_iterator(temp.path),
                              std::filesystem::directory_iterator{}) == 1,
                "cancelled checkpoint staging was cleaned up");
    }
    merging = nullptr;
    std::stop_source backing;
    bool complete = false;
    require_error([&] {
        DatasetStore::backup_with_archive_id(source, archive, {}, [&](const auto& event) {
            if (event.phase == Phase::Publishing) backing.request_stop();
            if (event.phase == Phase::Complete) complete = true;
        }, backing.get_token());
    }, "cancel just before backup publishes");
    require(backing.stop_requested() && !complete && !std::filesystem::exists(archive),
            "cancelled backup leaves no published or completed archive");
    require(std::distance(std::filesystem::directory_iterator(temp.path),
                          std::filesystem::directory_iterator{}) == 1, "private backup stage was cleaned up");
    const auto kept = DatasetStore::backup_with_archive_id(source, archive);
    const auto target = temp.path / "restored";
    std::stop_source restoring;
    require_error([&] {
        DatasetStore::restore_with_receipt_usage(archive, target, 0, {}, kept.archive_id, [&](const auto& event) {
            if (event.phase == Phase::GraphCopied) restoring.request_stop();
            if (event.phase == Phase::Complete) complete = true;
        }, restoring.get_token());
    }, "cancel a staged restore");
    require(restoring.stop_requested() && !complete && !std::filesystem::exists(target),
            "cancelled restore leaves no published dataset");
    require(std::distance(std::filesystem::directory_iterator(temp.path),
                          std::filesystem::directory_iterator{}) == 2, "private restore stage was cleaned up");
    std::stop_source late;
    const auto published = DatasetStore::restore_with_receipt_usage(archive, target, 0, {}, kept.archive_id,
        [&](const auto& event) { if (event.phase == Phase::Complete) late.request_stop(); }, late.get_token());
    require(late.stop_requested() && DatasetStore::verify_versioned(target, published.receipt.restored_version).graphs == 1,
            "cancellation after durable publication does not override success");
}

void archived_query_open_cancels_during_index_check() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto source = temp.path / "source";
    const auto archive = temp.path / "archive";
    DatasetStore::create(source, triplebit::Dataset(triplebit::Store{}));
    {
        auto tx = DatasetStore::begin(source);
        std::ostringstream update;
        update << "INSERT DATA { ";
        for (unsigned i = 0; i < 700; ++i)
            update << "<urn:archived:" << i << "> <urn:p> <urn:o> . ";
        update << "}";
        std::istringstream insert(update.str());
        tx.apply_sparql(insert);
        tx.commit();
    }
    DatasetStore::backup(source, archive);
    const auto receipt = DatasetStore::verify_backup_archive(archive);
    static std::stop_source* cancellation;
    static unsigned batches;
    std::stop_source stop;
    cancellation = &stop;
    batches = 0;
    struct Reset { ~Reset() { triplebit::detail::recovery_test_hook = nullptr; } } reset;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::SnapshotIndexVerifyBatch && ++batches == 2) cancellation->request_stop();
    };
    try {
        DatasetStore::open_backup_graph(archive, "", receipt.archive_id, stop.get_token());
        require(false, "cancelled backup opening must not return a graph");
    } catch (const std::runtime_error& error) {
        require(batches == 2 && std::string_view(error.what()) == "query cancelled",
                "archive index verification checks cancellation between validation batches");
    }
    require(DatasetStore::verify_backup_archive(archive, receipt.archive_id).graphs == 1 &&
                DatasetStore::open_backup_graph(archive, "", receipt.archive_id).ask(
                    parse("ASK { <urn:archived:699> <urn:p> <urn:o> }")),
            "cancelled verification leaves the archive unchanged and queryable");
    // The non-materializing archive count and whole-archive paths must also
    // stop during a real index proof. They must not return a partial receipt.
    for (const bool scoped : {false, true}) {
        std::stop_source verify_stop;
        cancellation = &verify_stop;
        batches = 0;
        bool cancelled = false;
        try {
            if (scoped) (void)DatasetStore::verify_backup_graph_with_count(
                archive, "", receipt.archive_id, verify_stop.get_token());
            else (void)DatasetStore::verify_backup_receipt_usage(
                archive, receipt.archive_id, verify_stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && batches == 2, "archive static verification cancels without partial success");
    }
    const auto checked = DatasetStore::verify_backup_graph_with_count(archive, "", receipt.archive_id);
    require(checked.archive_id == receipt.archive_id && checked.triples == 700 &&
                DatasetStore::verify_backup_archive(archive, receipt.archive_id).graphs == 1,
            "archive static count preserves the exact receipt and graph after cancellation");
}

void static_verification_prefix_and_oversized_term() {
    using triplebit::DatasetStore;
    const TempDirectory temp;
    const auto root = temp.path / "prefix-verify";
    const std::string prefix = "https://example.test/" + std::string(6000, 'p') + "/";
    const auto store = build("<" + prefix + "a> <urn:p> <" + prefix + "b> .\n<" +
                             prefix + "c> <urn:p> \"" + std::string(12500, 'x') + "\" .\n");
    DatasetStore::create(root, triplebit::Dataset(store));
    std::filesystem::path base;
    for (const auto& entry : std::filesystem::directory_iterator(root))
        if (entry.path().extension() == ".tb") base = entry.path();
    require(!base.empty(), "compressed prefix fixture has a snapshot");
    const auto raw = read(base);
    const auto field = [&](std::size_t offset, std::size_t bytes) {
        std::uint64_t value = 0;
        for (std::size_t i = 0; i < bytes; ++i)
            value |= std::uint64_t{static_cast<unsigned char>(raw.at(offset + i))} << (8 * i);
        return value;
    };
    require(raw.starts_with("TRIPLEBIT\x05") && field(46, 4) > 0,
            "v5 fixture actually stores shared prefix records");
    const auto version = DatasetStore::verify_versioned(root).version;
    require(DatasetStore::verify_graph(root, "", version) == version,
            "static verifier handles shared prefixes and terms spanning many pages");
    const auto terms = field(raw.size() - 124 + 16, 8);
    const auto nterms = field(raw.size() - 124 + 24, 8);
    std::size_t prefixed = 0;
    for (std::size_t i = 0; i < nterms; ++i) {
        if (field(terms + i * 44 + 8, 8) > 4096) {
            prefixed = terms + i * 44;
            break;
        }
    }
    require(prefixed != 0, "term descriptor contains large shared prefix");
    auto damage = raw;
    damage.at(prefixed + 8) ^= 1;
    triplebit::detail::Checksum crc;
    crc.update(damage.data() + prefixed, 40);
    for (std::size_t i = 0; i < 4; ++i)
        damage[prefixed + 40 + i] = static_cast<char>(crc.value() >> (8 * i));
    write(base, damage);
    require_error([&] { (void)DatasetStore::verify_graph(root, "", version); },
                  "resigned wrong prefix extent fails verification");
    write(base, raw);
    require(DatasetStore::verify_versioned(root, version).version == version && read(base) == raw,
            "prefix failure and retry preserve the checked generation");

    // Long lexical values beyond this optimization's fixed lexical workspace
    // retain the eager verifier rather than changing existing input support.
    const auto big = temp.path / "oversized-verify";
    const auto long_store = build("<urn:s> <urn:p> \"" + std::string(1024*1024 + 100, 'x') + "\" .\n");
    DatasetStore::create(big, triplebit::Dataset(long_store));
    const auto big_version = DatasetStore::verify_versioned(big).version;
    require(DatasetStore::verify_graph(big, "", big_version) == big_version,
            "oversized lexical value uses the exact compatibility path");
    std::cout << "Static verification preserves long shared prefixes and oversized lexical compatibility\n";
}

void live_verification_cancels_during_index_check() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "verify-live";
    std::ostringstream data;
    for (unsigned i = 0; i < 700; ++i)
        data << "<urn:verify:" << i << "> <urn:p> <urn:o> .\n";
    const auto store = build(data.str());
    triplebit::Dataset dataset(store);
    dataset.add_graph("<urn:verify:named>", store);
    DatasetStore::create(root, dataset);
    const auto version = DatasetStore::verify_versioned(root).version;
    static thread_local std::stop_source* cancellation;
    static thread_local unsigned batches;
    for (const bool scoped : {false, true}) {
        std::stop_source stop;
        cancellation = &stop;
        batches = 0;
        struct Reset {
            decltype(triplebit::detail::recovery_test_hook) previous;
            ~Reset() { triplebit::detail::recovery_test_hook = previous; }
        } reset{triplebit::detail::recovery_test_hook};
        triplebit::detail::recovery_test_hook = [](Stage stage) {
            if (stage == Stage::SnapshotIndexVerifyBatch && ++batches == 2) cancellation->request_stop();
        };
        bool cancelled = false;
        try {
            if (scoped) (void)DatasetStore::verify_graph(root, "<urn:verify:named>", version, stop.get_token());
            else (void)DatasetStore::verify_versioned(root, version, stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && batches == 2, "live verification cancels during index checking without a receipt");
    }
    require(DatasetStore::verify_versioned(root, version).graphs == 2 &&
            DatasetStore::verify_graph(root, "<urn:verify:named>", version) == version,
            "cancellation preserves both live graphs and releases the catalog pin");
    std::stop_source stopped;
    stopped.request_stop();
    require_error([&] { (void)DatasetStore::verify_versioned(root, version, stopped.get_token()); },
                  "already cancelled whole verification is refused");
    require_error([&] { (void)DatasetStore::verify_graph(root, "", version, stopped.get_token()); },
                  "already cancelled scoped verification is refused");
    // Real managed WAL containing several refill blocks, with a version pin
    // on the checked snapshot. Cancel the active replay rather than the index.
    const auto walroot = temp.path / "verify-live-wal";
    DatasetStore::create(walroot, triplebit::Dataset(store));
    {
        auto tx = DatasetStore::begin(walroot);
        std::ostringstream edits;
        edits << "DELETE DATA { <urn:verify:0> <urn:p> <urn:o> }; INSERT DATA { ";
        for (unsigned i = 0; i < 800; ++i)
            edits << "<urn:wal:" << i << "> <urn:q> <urn:new> .\n";
        edits << "}";
        std::istringstream update(edits.str());
        tx.apply_sparql(update);
        tx.commit();
    }
    const auto walversion = DatasetStore::committed_version(walroot);
    for (const bool scoped : {false, true}) {
        std::stop_source stop;
        cancellation = &stop;
        batches = 0;
        struct Reset {
            decltype(triplebit::detail::recovery_test_hook) previous;
            ~Reset() { triplebit::detail::recovery_test_hook = previous; }
        } reset{triplebit::detail::recovery_test_hook};
        triplebit::detail::recovery_test_hook = [](Stage stage) {
            if (stage == Stage::WalReplayPayloadRefill && ++batches == 2) cancellation->request_stop();
        };
        bool cancelled = false;
        try {
            if (scoped) (void)DatasetStore::verify_graph_with_count(walroot, "", walversion, stop.get_token());
            else (void)DatasetStore::verify_versioned(walroot, walversion, stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && batches == 2, "live WAL verification cancels mid-payload without a success receipt");
    }
    const auto walreceipt = DatasetStore::verify_graph_with_count(walroot, "", walversion);
    require(walreceipt.version == walversion && walreceipt.triples == 1499 &&
            DatasetStore::verify_versioned(walroot, walversion).graphs == 1,
            "cancelled WAL proof releases the pin and preserves the exact checked count");
    std::cout << "Live verification cancels at an index batch boundary and reopens unchanged\n";
}

// Managed writers do not replace an immutable component in place. This
// controlled external replacement of an owned fixture checks that integrity
// verification never binds a completed proof to another same-count file.
void live_verification_preserves_checked_base_descriptor() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    namespace fs = std::filesystem;
    const TempDirectory temp;
    const auto root = temp.path / "verify-original";
    const auto other = temp.path / "verify-alternate";
    const std::string old_row = "<urn:verify-pin:s> <urn:verify-pin:p> <urn:verify-pin:old> .\n";
    const std::string other_row = "<urn:verify-pin:s> <urn:verify-pin:p> <urn:verify-pin:other> .\n";
    DatasetStore::create(root, triplebit::Dataset(build(old_row)));
    DatasetStore::create(other, triplebit::Dataset(build(other_row)));
    const auto original_version = DatasetStore::committed_version(root);
    const auto alternate_version = DatasetStore::committed_version(other);
    require(DatasetStore::verify_graph_with_count(root, "", original_version).triples == 1 &&
            DatasetStore::verify_graph_with_count(other, "", alternate_version).triples == 1,
            "independent same-count base fixtures");
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream request("DELETE DATA { " + old_row + " }");
        tx.apply_sparql(request);
        require(tx.commit().deleted == 1, "actual committed WAL deletion");
    }
    const auto version = DatasetStore::committed_version(root);
    require(version != original_version &&
            DatasetStore::verify_graph_with_count(root, "", version).triples == 0,
            "intact pinned live proof returns zero");
    const auto base_path = [](const auto& directory) {
        fs::path result;
        for (const auto& item : fs::directory_iterator(directory)) {
            if (item.path().extension() != ".tb") continue;
            require(result.empty(), "exactly one fixture base");
            result = item.path();
        }
        require(!result.empty(), "fixture base is present");
        return result;
    };
    const auto base = base_path(root);
    const auto other_base = base_path(other);
    const auto old_bytes = read(base);
    const auto other_bytes = read(other_base);
    require(old_bytes.size() > 34 && other_bytes.size() > 34 &&
            old_bytes.substr(0, 9) == "TRIPLEBIT" && other_bytes.substr(0, 9) == "TRIPLEBIT" &&
            old_bytes.substr(10, 24) != other_bytes.substr(10, 24),
            "alternate same-count snapshot has different identity");
    const auto files = [](const auto& directory) {
        std::map<std::string, std::string> result;
        for (const auto& item : fs::directory_iterator(directory)) {
            require(item.is_regular_file(), "fixture inventory is regular files only");
            result.emplace(item.path().filename().string(), read(item.path()));
        }
        return result;
    };
    const auto before = files(root), other_before = files(other);
    struct Replacement {
        fs::path base, staged, original, retained;
        Stage target;
        bool fired = false, held = false, installed = false;
        void swap() {
            fired = true;
            fs::rename(base, original);
            held = true;
            try {
                fs::rename(staged, base);
                installed = true;
            } catch (...) {
                fs::rename(original, base);
                held = false;
                throw;
            }
        }
        void restore() {
            if (installed) {
                fs::rename(base, retained);
                installed = false;
            }
            if (held) {
                fs::rename(original, base);
                held = false;
            }
        }
        ~Replacement() {
            try { restore(); } catch (...) { /* TempDirectory is owned. */ }
        }
    };
    static thread_local Replacement* replacement;
    unsigned ordinal = 0;
    // Replace during the static proof (before replay) and during the actual
    // WAL refill (after precheck). Exercise both native receipt entry points.
    for (const auto stage : {Stage::SnapshotIndexVerifyBatch, Stage::WalReplayPayloadRefill}) {
        for (const bool whole : {false, true}) {
            const auto suffix = std::to_string(++ordinal);
            Replacement change{base, temp.path / ("staged-" + suffix),
                temp.path / ("original-" + suffix), temp.path / ("retained-" + suffix), stage};
            fs::copy_file(other_base, change.staged);
            bool rejected = false;
            std::stop_source stop;
            {
                struct Reset {
                    decltype(triplebit::detail::recovery_test_hook) previous;
                    ~Reset() { triplebit::detail::recovery_test_hook = previous; replacement = nullptr; }
                } reset{triplebit::detail::recovery_test_hook};
                replacement = &change;
                triplebit::detail::recovery_test_hook = [](Stage point) {
                    if (point == replacement->target && !replacement->fired) replacement->swap();
                };
                try {
                    if (whole) (void)DatasetStore::verify_versioned(root, version, stop.get_token());
                    else (void)DatasetStore::verify_graph_with_count(root, "", version, stop.get_token());
                } catch (const std::runtime_error& error) {
                    rejected = std::string_view(error.what()) ==
                        "invalid TripleBit snapshot: verified live WAL base component changed";
                }
            }
            const bool installed = change.installed;
            change.restore();
            require(change.fired && installed && rejected && read(change.retained) == other_bytes,
                    "changed active WAL base refuses exact pinned verification, not partial success");
            require(files(root) == before && files(other) == other_before &&
                    DatasetStore::verify_graph_with_count(root, "", version).triples == 0 &&
                    DatasetStore::verify_versioned(root, version).graphs == 1 &&
                    DatasetStore::verify_graph_with_count(other, "", alternate_version).triples == 1 &&
                    !DatasetStore::open(root).ask(parse("ASK { <urn:verify-pin:s> <urn:verify-pin:p> <urn:verify-pin:old> }")) &&
                    DatasetStore::open(other).ask(parse("ASK { <urn:verify-pin:s> <urn:verify-pin:p> <urn:verify-pin:other> }")),
                    "restored exact fixtures verify and pin is released");
        }
    }
    std::cout << "Live verification refuses external replacement before and during WAL replay\n";
}

void graph_analysis_yields_to_concurrent_publication(bool disk = false) {
    using triplebit::DatasetStore;
    using triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "analyze-live";
    DatasetStore::create(root, triplebit::Dataset(build("<urn:s> <urn:p> <urn:o> .")));
    const auto initial = DatasetStore::analyze_graph(root, "");
    require(initial.predicates == 1, "initial statistics have one predicate");
    std::filesystem::path sidecar;
    for (const auto& file : std::filesystem::directory_iterator(root))
        if (file.path().extension() == ".stats") sidecar = file.path();
    require(!sidecar.empty(), "scoped analysis publishes the statistics sidecar");
    const auto before = read(sidecar);
    static const std::filesystem::path* active;
    static unsigned started;
    active = &root;
    started = 0;
    const auto previous = triplebit::detail::recovery_test_hook;
    triplebit::detail::recovery_test_hook = [](RecoveryStage stage) {
        if (stage != RecoveryStage::DatasetStatisticsStaged) return;
        ++started;
        auto tx = DatasetStore::begin(*active);
        std::istringstream update("INSERT DATA { <urn:new> <urn:q> <urn:o> }");
        tx.apply_sparql(update);
        tx.commit();
    };
    bool stale = false;
    try {
        (void)DatasetStore::analyze_graph_yielding(root, "", initial.version, disk ? 65536 : 0, {});
    } catch (const triplebit::StaleDatasetVersion&) {
        stale = true;
    }
    triplebit::detail::recovery_test_hook = previous;
    const auto current = DatasetStore::committed_version(root);
    require(stale && started == 1 && current != initial.version && read(sidecar) == before,
            "writer commits during statistics staging and stale analysis cannot replace old sidecar");
    for (const auto& file : std::filesystem::directory_iterator(root))
        require(!file.path().filename().string().starts_with(".triplebit-"), "stale statistics stage is removed");
    const auto retry = DatasetStore::analyze_graph_yielding(root, "", current);
    require(retry && retry->version == current && retry->predicates == 2 && read(sidecar) != before,
            "reanalysis publishes exact current statistics");
    require(DatasetStore::verify_versioned(root, current).graphs == 1 &&
            DatasetStore::open(root).ask(parse("ASK { <urn:new> <urn:q> <urn:o> }")),
            "statistics staging preserves committed RDF and catalog");
    std::cout << "Scoped statistics analysis yields to writers and rejects stale staged files\n";
}

void scoped_statistics_analysis_cancels_without_publication() {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "cancel-analysis";
    std::ostringstream input;
    for (unsigned i = 0; i < 1500; ++i)
        input << "<urn:stats:" << i << "> <urn:p> <urn:o> .\n";
    DatasetStore::create(root, triplebit::Dataset(build(input.str())));
    const auto initial = DatasetStore::analyze_graph(root, "");
    require(initial.predicates == 1, "initial statistics fixture");
    std::filesystem::path sidecar;
    for (const auto& file : std::filesystem::directory_iterator(root))
        if (file.path().extension() == ".stats") sidecar = file.path();
    require(!sidecar.empty(), "prior statistics exist");
    const auto original = read(sidecar);
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream update("INSERT DATA { <urn:new> <urn:q> <urn:o> }");
        tx.apply_sparql(update);
        tx.commit();
    }
    const auto version = DatasetStore::committed_version(root);
    static thread_local std::stop_source* cancellation;
    static thread_local Stage trigger;
    static thread_local unsigned seen;
    for (const bool yielding : {false, true}) {
        for (const auto point : {Stage::DatasetStatisticsCollectBlock, Stage::DatasetStatisticsBeforePublish}) {
            std::stop_source stop;
            cancellation = &stop;
            trigger = point;
            seen = 0;
            struct Reset {
                decltype(triplebit::detail::recovery_test_hook) previous;
                ~Reset() { triplebit::detail::recovery_test_hook = previous; }
            } reset{triplebit::detail::recovery_test_hook};
            triplebit::detail::recovery_test_hook = [](Stage phase) {
                if (phase == trigger && ++seen == (trigger == Stage::DatasetStatisticsCollectBlock ? 2u : 1u))
                    cancellation->request_stop();
            };
            bool cancelled = false;
            try {
                if (yielding) (void)DatasetStore::analyze_graph_yielding(root, "", version, stop.get_token());
                else (void)DatasetStore::analyze_graph(root, "", version, stop.get_token());
            } catch (const std::runtime_error& error) {
                cancelled = std::string_view(error.what()) == "query cancelled";
            }
            require(cancelled && seen == (point == Stage::DatasetStatisticsCollectBlock ? 2u : 1u) &&
                        read(sidecar) == original && DatasetStore::committed_version(root) == version,
                    "analysis cancellation preserves the old statistics and committed catalog");
            for (const auto& file : std::filesystem::directory_iterator(root))
                require(!file.path().filename().string().starts_with(".triplebit-"), "cancelled statistics stage removed");
        }
    }
    std::stop_source stopped;
    stopped.request_stop();
    require_error([&] { (void)DatasetStore::analyze_graph(root, "", version, stopped.get_token()); },
                  "pre-cancelled analysis does not start");
    require_error([&] { (void)DatasetStore::analyze_graph_yielding(root, "", version, stopped.get_token()); },
                  "pre-cancelled yielding analysis does not start");
    const auto refreshed = DatasetStore::analyze_graph_yielding(root, "", version);
    require(refreshed && refreshed->predicates == 2 && refreshed->version == version && read(sidecar) != original &&
            DatasetStore::verify_versioned(root, version).graphs == 1, "retry refreshes current statistics");
    std::cout << "Scoped statistics cancel during collection and before publication, without sidecar changes\n";
}

void disk_statistics_analysis_cancellation(unsigned mode = 0) {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto root = temp.path / "disk-statistics";
    std::ostringstream input;
    for (unsigned i = 0; i < 2200; ++i)
        input << "<urn:disk:" << i << "> <urn:p> <urn:mode:" << i % 2 << "> .\n";
    for (unsigned i = 0; i < 256; ++i)
        input << "_:b <urn:pred:" << i << "> <urn:o> .\n";
    DatasetStore::create(root, triplebit::Dataset(build(input.str())));
    if (mode) {
        auto tx = DatasetStore::begin(root);
        std::istringstream update(mode == 2 ? "DELETE WHERE { ?s ?p ?o }" :
            "DELETE DATA { <urn:disk:17> <urn:p> <urn:mode:1> }; "
            "INSERT DATA { <urn:new> <urn:new-p> <urn:o> }");
        tx.apply_sparql(update);
        tx.commit();
    }
    const auto workspace = mode ? 1024u * 1024 : 65536u;
    const auto eager = DatasetStore::analyze_graph(root, "");
    require(eager.predicates == (mode == 2 ? 0 : mode == 1 ? 258 : 257), "disk statistics fixture");
    std::filesystem::path sidecar;
    for (const auto& file : std::filesystem::directory_iterator(root))
        if (file.path().extension() == ".stats") sidecar = file.path();
    require(!sidecar.empty(), "eager sidecar exists");
    const auto before = read(sidecar);
    const auto disk = DatasetStore::analyze_graph_yielding(root, "", eager.version, workspace, {});
    require(disk && disk->predicates == eager.predicates && read(sidecar) == before,
            "disk statistics bytes equal eager in bounded workspace");
    require_error<std::invalid_argument>(
        [&] { (void)DatasetStore::analyze_graph_yielding(root, "", eager.version, 65535, {}); },
        "disk statistics reject too-small workspace");
    require(read(sidecar) == before && DatasetStore::committed_version(root) == eager.version,
            "invalid disk statistics workspace changes neither sidecar nor catalog");
    if (mode) {
        require_error([&] { (void)DatasetStore::analyze_graph_yielding(root, "", eager.version, 65536, {}); },
                      "live WAL refuses inadequate graph workspace");
        require(read(sidecar) == before && DatasetStore::committed_version(root) == eager.version,
                "live WAL workspace rejection preserves sidecar and catalog");
    }
    static thread_local std::stop_source* cancellation;
    static thread_local Stage trigger;
    static thread_local unsigned seen, stop_after;
    for (const auto point : {Stage::DatasetStatisticsCollectBlock, Stage::DatasetStatisticsBeforePublish}) {
        std::stop_source stop;
        cancellation = &stop;
        trigger = point;
        seen = 0;
        stop_after = point == Stage::DatasetStatisticsCollectBlock ? (mode ? 4u : 2u) : 1u;
        struct Reset {
            decltype(triplebit::detail::recovery_test_hook) previous;
            ~Reset() { triplebit::detail::recovery_test_hook = previous; }
        } reset{triplebit::detail::recovery_test_hook};
        triplebit::detail::recovery_test_hook = [](Stage phase) {
            if (phase == trigger && ++seen == stop_after)
                cancellation->request_stop();
        };
        bool cancelled = false;
        try {
            (void)DatasetStore::analyze_graph_yielding(root, "", eager.version, workspace, stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled = std::string_view(error.what()) == "query cancelled";
        }
        require(cancelled && seen == stop_after &&
                read(sidecar) == before && DatasetStore::committed_version(root) == eager.version,
                "disk statistics cancellation preserves exact sidecar and catalog");
        for (const auto& file : std::filesystem::directory_iterator(root))
            require(!file.path().filename().string().starts_with(".triplebit-"), "disk statistics stage removed");
    }
    const auto retry = DatasetStore::analyze_graph_yielding(root, "", eager.version, workspace, {});
    require(retry && read(sidecar) == before && DatasetStore::verify_versioned(root, eager.version).graphs == 1,
            "disk statistics retry is exact and verifies");
    std::cout << "Disk statistics stream exact bytes and cancel safely with WAL mode " << mode << "\n";
}

void disk_statistics_final_tags_avoid_base_probes(bool nested = false) {
    using triplebit::DatasetStore;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto parent = nested ? temp.path / std::string(120, 'x') : temp.path;
    if (nested) std::filesystem::create_directory(parent);
    const auto root = parent / "disk-statistics-tags";
    std::ostringstream initial, additions;
    for (unsigned i = 0; i < 40; ++i) {
        initial << "<urn:old:" << i << "> <urn:p> <urn:o> .\n";
        additions << "<urn:new:" << i << "> <urn:q> <urn:o> .\n";
    }
    DatasetStore::create(root, triplebit::Dataset(build(initial.str())));
    const auto edit = [&](std::string text) {
        auto tx = DatasetStore::begin(root);
        std::istringstream update(text);
        tx.apply_sparql(update);
        tx.commit();
    };
    edit("DELETE DATA { " + initial.str() + " }; INSERT DATA { " + additions.str() + " }");
    edit("DELETE DATA { " + additions.str() + " }; INSERT DATA { " + initial.str() + " }");
    const auto eager = DatasetStore::analyze_graph(root, "");
    require(eager.predicates == 1, "all 80 WAL tags cancel against the base");
    std::filesystem::path sidecar;
    for (const auto& file : std::filesystem::directory_iterator(root))
        if (file.path().extension() == ".stats") sidecar = file.path();
    require(!sidecar.empty(), "eager sidecar exists");
    const auto prior = read(sidecar);
    static thread_local unsigned probes;
    struct Reset {
        decltype(triplebit::detail::recovery_test_hook) previous;
        ~Reset() { triplebit::detail::recovery_test_hook = previous; }
    } reset{triplebit::detail::recovery_test_hook};
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DatasetStatisticsOverlayProbe) ++probes;
    };
    probes = 0;
    const auto direct = DatasetStore::analyze_graph_yielding(root, "", eager.version, 1024 * 1024, {});
    require(direct && probes == 0 && direct->predicates == 1 && read(sidecar) == prior,
            "ample workspace merges all final tags without base probes");
    // Find a workspace that admits replay but not both raw tag maps. Net-zero
    // tags must still succeed through the former probe path.
    bool fallback = false;
    for (std::size_t budget = 65536; budget <= 131072; budget += 1024) {
        probes = 0;
        try {
            const auto result = DatasetStore::analyze_graph_yielding(root, "", eager.version, budget, {});
            require(result && result->predicates == direct->predicates && read(sidecar) == prior,
                    "tight workspace must preserve exact sidecar bytes");
            if (probes != 0) {
                require(probes == 80, "fallback probes exactly the latest WAL tags");
                fallback = true;
                break;
            }
        } catch (const std::runtime_error& error) {
            require(std::string_view(error.what()) ==
                        "committed WAL exceeds disk query budget; increase the budget or checkpoint",
                    "only a replay workspace refusal is expected in fallback search");
            require(read(sidecar) == prior, "workspace refusal leaves statistics untouched");
        }
    }
    require(fallback && DatasetStore::committed_version(root) == eager.version,
            "net-zero tags retain a successful tighter workspace fallback");
    std::cout << "WAL statistics folds final tags without base probes, with a tight-workspace fallback\n";
}

void wal_read_lexer_budget_has_read_diagnostic() {
    using triplebit::DatasetStore;
    using triplebit::Store;
    const TempDirectory temp;
    const auto standalone = temp.path / "long.tb";
    const auto root = temp.path / "managed";
    const auto triple = "<urn:long:" + std::string(5000, 'x') + "> <urn:p> <urn:o> .";
    build("").save(standalone);
    std::istringstream append(triple);
    require(Store::edit_snapshot(standalone, append, Store::Edit::Insert) == 1, "long WAL term stored");
    DatasetStore::create(root, triplebit::Dataset(Store{}));
    {
        auto tx = DatasetStore::begin(root);
        std::istringstream update("INSERT DATA { " + triple + " }");
        tx.apply_sparql(update);
        tx.commit();
    }
    const auto version = DatasetStore::committed_version(root);
    const auto before = read(root / "HEAD");
    const auto eager = DatasetStore::analyze_graph(root, "");
    std::filesystem::path sidecar;
    for (const auto& file : std::filesystem::directory_iterator(root))
        if (file.path().extension() == ".stats") sidecar = file.path();
    const auto exact = read(sidecar);
    for (bool managed : {false, true}) {
        try {
            if (managed) (void)DatasetStore::analyze_graph_yielding(root, "", version, 73728, {});
            else (void)Store::open_disk(standalone, 73728);
            require(false, "oversized committed term should exhaust replay lexer allowance");
        } catch (const std::runtime_error& error) {
            require(std::string_view(error.what()) ==
                    "committed WAL exceeds disk query budget; increase the budget or checkpoint",
                    "lexer budget on committed WAL is a read workspace refusal");
        }
    }
    auto scoped = DatasetStore::analyze_graph_yielding(root, "", version, 1024 * 1024, {});
    require(scoped && scoped->predicates == eager.predicates && read(sidecar) == exact &&
            read(root / "HEAD") == before && Store::open_disk(standalone, 1024 * 1024).size() == 1,
            "read workspace refusal leaves both committed inputs and exact statistics usable");
}

void standalone_checkpoint_rebase_is_bounded() {
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto path = temp.path / "bounded.tb";
    const auto wal = std::filesystem::path(path.string() + ".wal");
    build("<urn:base> <urn:p> <urn:value> .").save(path);
    std::istringstream marker("<urn:prefix> <urn:p> <urn:value> .");
    require(Store::edit_snapshot(path, marker, Store::Edit::Insert) == 1, "seed standalone checkpoint prefix");
    static const std::filesystem::path* active;
    active = &path;
    triplebit::detail::recovery_test_hook = [](Stage phase) {
        if (phase != Stage::CheckpointStaged) return;
        for (unsigned i = 0; i < 257; ++i) {
            std::istringstream row("<urn:append> <urn:p> <urn:value> .");
            require(Store::edit_snapshot(*active, row, i % 2 == 0 ? Store::Edit::Insert : Store::Edit::Delete,
                                         1024 * 1024) == 1, "acknowledge each edit in an oversized tail");
        }
    };
    const auto result = Store::checkpoint_with_timing(path, 1024 * 1024, Store::CheckpointPreparation::PinnedInputs);
    triplebit::detail::recovery_test_hook = nullptr;
    require(result.wrote_snapshot && result.optimistic_retries == 1 && result.exclusive_retries == 0 &&
            result.wal_segments == 258 && std::filesystem::is_empty(wal) &&
            Store::open_disk(path, 65536).ask(parse("ASK { <urn:append> <urn:p> <urn:value> }")),
            "too many suffix segments keep the guarded fallback without leaving a handoff");
}

void standalone_disk_reader_replays_only_verified_suffix() {
    using triplebit::DiskReader;
    using triplebit::Store;
    using Stage = triplebit::detail::RecoveryStage;
    const TempDirectory temp;
    const auto db = temp.path / "active.tb";
    const auto wal = std::filesystem::path(db.string() + ".wal");
    constexpr std::size_t budget = 1024 * 1024;
    build("<urn:seed> <urn:p> <urn:v> .").save(db);
    const auto edit = [&](const char* row, Store::Edit action = Store::Edit::Insert) {
        std::istringstream input(row);
        require(Store::edit_snapshot(db, input, action, budget) == 1, "acknowledged disk-reader fixture edit");
    };
    static thread_local unsigned suffix_replays;
    suffix_replays = 0;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage == Stage::DiskReaderReplaySuffix) ++suffix_replays;
    };
    edit("<urn:a> <urn:p> <urn:v> .");
    DiskReader reader(db, budget);
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto matches = [&] { return run(reader.view(), all) == run(Store::open_disk(db, budget), all); };
    require(matches() && suffix_replays == 0, "initial views use full replay");

    edit("<urn:b> <urn:p> <urn:v> .");
    edit("<urn:a> <urn:p> <urn:v> .", Store::Edit::Delete);
    require(matches() && suffix_replays == 1, "sole-owned reader extends two appended WAL segments");
    {
        const auto pinned = reader.view();
        const auto next = parse("ASK { <urn:c> <urn:p> <urn:v> }");
        edit("<urn:c> <urn:p> <urn:v> .");
        require(matches() && suffix_replays == 1 && !pinned.ask(next) && reader.view().ask(next),
                "retained old reader forces full replay, preserving snapshot isolation");
    }
    const auto lookup_segment = [&](std::string_view sequence) {
        for (const auto& entry : std::filesystem::directory_iterator(wal)) {
            if (entry.path().filename().string().ends_with(sequence)) return entry.path();
        }
        throw std::runtime_error("missing WAL test fixture");
    };
    edit("<urn:d> <urn:p> <urn:v> .");
    const auto prefix = lookup_segment(".1.txn");
    const auto good_prefix = read(prefix);
    const auto prior_mtime = std::filesystem::last_write_time(prefix);
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
    auto bad = good_prefix;
    bad.back() ^= 1;
    write(prefix, bad);
    std::filesystem::last_write_time(prefix, prior_mtime);
    require_error([&] { (void)reader.view(); }, "changed prefix is validated even with its old mtime");
    require(suffix_replays == 1, "changed WAL prefix never reused");
    write(prefix, good_prefix);
    require(matches(), "repair reopens exact graph");

    edit("<urn:e> <urn:p> <urn:v> .");
    const auto suffix = lookup_segment(".6.txn");
    const auto good_suffix = read(suffix);
    bad = good_suffix;
    bad.back() ^= 1;
    write(suffix, bad);
    require_error([&] { (void)reader.view(); }, "corrupt suffix rejected before any partial view can return");
    require(suffix_replays == 2, "attempted only the corrupt suffix before full validation");
    write(suffix, good_suffix);
    require(matches() && suffix_replays == 2, "failed extension discards its partially replayed overlay");

    Store::analyze(db);
    require(matches(), "new version-scoped statistics reopen cleanly");
    edit("<urn:f> <urn:p> <urn:v> .");
    require(matches() && suffix_replays == 2, "statistics sidecar bypasses prefix reuse");
    Store::checkpoint(db);
    edit("<urn:g> <urn:p> <urn:v> .");
    require(matches() && suffix_replays == 2, "checkpoint generation replacement forces full replay");
    const auto long_chain = temp.path / "long.tb";
    build("<urn:seed> <urn:p> <urn:v> .").save(long_chain);
    DiskReader limited(long_chain, budget);
    for (unsigned i = 1; i <= 65; ++i) {
        std::istringstream input("<urn:item:" + std::to_string(i) + "> <urn:p> <urn:v> .");
        require(Store::edit_snapshot(long_chain, input, Store::Edit::Insert, budget) == 1, "extend WAL fixture");
        if (i == 64) require(limited.view().size() == 65, "cache populated at metadata cap");
    }
    require(limited.view().size() == 66 && suffix_replays == 2,
            "above metadata cap uses the ordinary verified full replay");
    triplebit::detail::recovery_test_hook = nullptr;
}

void checked_dataset_commit_is_atomic() {
    using namespace triplebit;
    using Stage = detail::RecoveryStage;
    const TempDirectory temp;
    const auto db = temp.path / "managed";
    Dataset initial(build("<urn:alice> <urn:email> <urn:current> ."));
    initial.add_graph("<urn:archive>", build("<urn:alice> <urn:email> <urn:archived> ."));
    initial.add_graph("<urn:shapes>", build(
        "<urn:rule> <http://www.w3.org/ns/shacl#targetNode> <urn:alice> .\n"
        "<urn:rule> <http://www.w3.org/ns/shacl#path> <urn:email> .\n"
        "<urn:rule> <http://www.w3.org/ns/shacl#minCount> \"1\"^^<http://www.w3.org/2001/XMLSchema#integer> ."));
    DatasetStore::create(db, initial);
    const auto started = read(db / "HEAD");
    const auto active = parse("ASK { <urn:alice> <urn:email> <urn:current> }");
    const auto unrelated = parse("ASK { GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }");
    const auto assert_closed = [](DatasetStore::Transaction& tx) {
        bool closed = false;
        try { (void)tx.commit(); }
        catch (const std::logic_error& e) { closed = std::string_view(e.what()) == "dataset transaction is closed"; }
        require(closed, "checked commit failure must consume the transaction");
    };
    {
        auto tx = DatasetStore::begin(db);
        std::istringstream commands(
            "DELETE DATA { <urn:alice> <urn:email> <urn:current> }; "
            "INSERT DATA { GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }");
        tx.apply_sparql(commands);
        bool failed = false;
        try { tx.commit_validated("", "<urn:shapes>"); }
        catch (const ShaclViolation& e) {
            const auto& failures = e.violations();
            failed = failures.size() == 1 && failures.front().count == 0 &&
                failures.front().focus_node == "<urn:alice>";
        }
        require(failed, "an archived value cannot satisfy the selected graph; violation is structured");
        assert_closed(tx);
    }
    require(read(db / "HEAD") == started && DatasetStore::open(db).ask(active) &&
            !DatasetStore::open(db).ask(unrelated) && DatasetStore::verify(db) == 3,
            "constraint failure publishes neither the invalid deletion nor another graph's staged write");

    auto concurrent = DatasetStore::begin(db);
    std::istringstream accepted("INSERT DATA { GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }");
    concurrent.apply_sparql(accepted);
    static const std::filesystem::path* root;
    root = &db;
    triplebit::detail::recovery_test_hook = [](Stage stage) {
        if (stage != Stage::DatasetValidated) return;
        auto replace_shape = DatasetStore::begin(*root);
        std::istringstream stronger(
            "PREFIX sh: <http://www.w3.org/ns/shacl#> "
            "DELETE DATA { GRAPH <urn:shapes> { <urn:rule> sh:minCount 1 } }; "
            "INSERT DATA { GRAPH <urn:shapes> { <urn:rule> sh:minCount 2 } }");
        replace_shape.apply_sparql(stronger);
        replace_shape.commit();
    };
    bool stale = false;
    try { concurrent.commit_validated("", "<urn:shapes>"); }
    catch (const std::runtime_error& error) {
        stale = std::string_view(error.what()).find("head changed after begin") != std::string_view::npos;
    }
    triplebit::detail::recovery_test_hook = nullptr;
    auto now = DatasetStore::open(db);
    require(stale && now.ask(active) && !now.ask(unrelated) &&
            validate_shacl_cardinality(now, "", "<urn:shapes>").size() == 1,
            "publication rechecks catalog after validation and rejects an intervening shapes change");
    assert_closed(concurrent);

    auto valid = DatasetStore::begin(db);
    std::istringstream repair(
        "INSERT DATA { <urn:alice> <urn:email> <urn:second> . "
        "GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }");
    valid.apply_sparql(repair);
    const auto committed = valid.commit_validated("", "<urn:shapes>");
    const auto reopened = DatasetStore::open(db);
    require(committed.inserted == 2 && reopened.ask(unrelated) &&
            validate_shacl_cardinality(reopened, "", "<urn:shapes>").empty(),
            "a valid final view commits all writes together and reopens cleanly");
}

void guarded_recorded_dataset_commit_is_atomic() {
    using namespace triplebit;
    using Stage = detail::RecoveryStage;
    const TempDirectory temp;
    const auto db = temp.path / "managed";
    Dataset initial(build("<urn:alice> <urn:email> <urn:current> ."));
    initial.add_graph("<urn:archive>", build("<urn:alice> <urn:email> <urn:archived> ."));
    initial.add_graph("<urn:shapes>", build(
        "<urn:rule> <http://www.w3.org/ns/shacl#targetNode> <urn:alice> .\n"
        "<urn:rule> <http://www.w3.org/ns/shacl#path> <urn:email> .\n"
        "<urn:rule> <http://www.w3.org/ns/shacl#minCount> \"1\"^^<http://www.w3.org/2001/XMLSchema#integer> ."));
    DatasetStore::create(db, initial);
    DatasetStore::enable_fenced_receipts(db, DatasetStore::committed_version(db));
    const auto version = DatasetStore::committed_version(db);
    const auto head = read(db / "HEAD");
    const std::string bad_id(32, 'a'), good_id(32, 'b'), stale_id(32, 'c'), race_id(32, 'd');
    const std::string bad = "DELETE DATA { <urn:alice> <urn:email> <urn:current> }; "
        "INSERT DATA { GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }";
    const std::string good = "INSERT DATA { <urn:alice> <urn:email> <urn:second> }";
    const auto active = parse("ASK { <urn:alice> <urn:email> <urn:current> }");
    const auto second = parse("ASK { <urn:alice> <urn:email> <urn:second> }");
    const auto staged = parse("ASK { GRAPH <urn:archive> { <urn:never> <urn:status> <urn:staged> } }");
    auto submit = [&](std::string_view request, std::string_view id, std::string_view token,
                      std::string_view data = "", std::string_view shapes = "<urn:shapes>") {
        return DatasetStore::update_recorded_validated_at(db, request, id, token, data, shapes);
    };
    bool rejected = false;
    try { submit(bad, bad_id, version); }
    catch (const ShaclViolation& error) {
        rejected = error.violations().size() == 1 && error.violations()[0].focus_node == "<urn:alice>";
    }
    require(rejected && read(db / "HEAD") == head && !DatasetStore::recorded_write(db, bad_id) &&
            DatasetStore::open(db).ask(active) && !DatasetStore::open(db).ask(staged),
            "guarded recorded rejection publishes neither receipt nor any staged changes");
    require_error<std::invalid_argument>([&] {
        submit("INSERT DATA { GRAPH <urn:shapes> { <urn:r> <urn:p> <urn:o> } }", bad_id, version);
    }, "guarded writes cannot mutate their shapes graph");
    require_error<std::invalid_argument>([&] { submit(good, bad_id, ""); }, "mandatory version");
    require_error<std::invalid_argument>([&] { submit(std::string(1024 * 1024 + 1, 'x'), bad_id, version); }, "input cap");
    crash_at(Stage::DatasetBeforePublish, [&] { submit(good, good_id, version); });
    require(read(db / "HEAD") == head && !DatasetStore::recorded_write(db, good_id) &&
            !DatasetStore::open(db).ask(second), "lost pre-publication attempt has no committed effects");
    crash_at(Stage::DatasetPublished, [&] { submit(good, good_id, version); });
    const auto receipt = DatasetStore::recorded_write(db, good_id);
    const auto current = DatasetStore::committed_version(db);
    require(receipt && receipt->previous_version == version && receipt->committed_version == current &&
            receipt->changes.inserted == 1 && receipt->changes.deleted == 0 &&
            DatasetStore::open(db).ask(second), "lost post-publication response recovers exact guarded receipt and RDF");
    const auto after = read(db / "HEAD");
    require(submit(good, good_id, version).digest == receipt->digest && read(db / "HEAD") == after,
            "identical original guarded request replays without restaging");
    require_error<std::invalid_argument>([&] { submit(good, good_id, current); }, "receipt binds original version");
    require_error<std::invalid_argument>([&] { submit(good, good_id, version, "<urn:archive>"); }, "receipt binds data scope");
    require_error<std::invalid_argument>([&] { submit(good, good_id, version, "", "<urn:archive>"); }, "receipt binds shapes scope");
    require_error<std::invalid_argument>([&] { submit(bad, good_id, version); }, "receipt binds complete update");
    require_error<StaleDatasetVersion>([&] { submit(good, stale_id, version); }, "fresh ID at stale version must fail");
    require(!DatasetStore::recorded_write(db, stale_id) && read(db / "HEAD") == after, "no stale receipt");

    // Inject a noncooperating local writer precisely after validation. An
    // unrelated graph change must still invalidate the entire reviewed catalog.
    static const std::filesystem::path* root;
    root = &db;
    detail::recovery_test_hook = [](Stage stage) {
        if (stage != Stage::DatasetValidated) return;
        auto tx = DatasetStore::begin(*root);
        std::istringstream update("INSERT DATA { GRAPH <urn:archive> { <urn:review> <urn:p> <urn:o> } }");
        tx.apply_sparql(update);
        tx.commit();
    };
    bool raced = false;
    try { submit("INSERT DATA { <urn:alice> <urn:email> <urn:third> }", race_id, current); }
    catch (const StaleDatasetVersion&) { raced = true; }
    detail::recovery_test_hook = nullptr;
    require(raced && !DatasetStore::recorded_write(db, race_id) &&
            !DatasetStore::open(db).ask(parse("ASK { <urn:alice> <urn:email> <urn:third> }")) &&
            DatasetStore::open(db).ask(parse("ASK { GRAPH <urn:archive> { <urn:review> <urn:p> <urn:o> } }")),
            "publication rechecks exact reviewed version after validation");

    // Refusing space before work cannot record a new receipt; replaying an
    // already committed request is independent of capacity and current rules.
    const auto reviewed = DatasetStore::committed_version(db);
    const auto reviewed_head = read(db / "HEAD");
    const std::string noop_id(32, 'e'), ordinary_id(32, 'f'), ordinary_digest(64, '1');
    require_error<RecordedStorageReserve>([&] {
        DatasetStore::update_recorded_validated_at(db, good, noop_id, reviewed, "", "<urn:shapes>", {},
                                                  std::numeric_limits<std::uint64_t>::max());
    }, "guarded recorded capacity refusal before application");
    require(!DatasetStore::recorded_write(db, noop_id) && read(db / "HEAD") == reviewed_head,
            "storage refusal has no receipt or catalog change");
    const auto noop = submit(good, noop_id, reviewed);
    require(noop.previous_version == reviewed && noop.committed_version != reviewed &&
            noop.changes.inserted == 0 && noop.changes.deleted == 0,
            "a conforming no-op still records the exact result");
    std::istringstream ordinary("INSERT DATA { GRAPH <urn:shapes> { <urn:rule> <http://www.w3.org/ns/shacl#minCount> 3 } }; "
                               "DELETE DATA { GRAPH <urn:shapes> { <urn:rule> <http://www.w3.org/ns/shacl#minCount> 1 } }");
    const auto rule_change = DatasetStore::update_recorded_at(db, ordinary, ordinary_id, ordinary_digest,
                                                              noop.committed_version);
    require(rule_change.changes.inserted == 1 && rule_change.changes.deleted == 1,
            "ordinary operations retain their own receipt semantics");
    const auto changed_head = read(db / "HEAD");
    const auto replayed = DatasetStore::update_recorded_validated_at(db, good, good_id, version, "", "<urn:shapes>", {},
                                                                    std::numeric_limits<std::uint64_t>::max());
    require(replayed.committed_version == current && read(db / "HEAD") == changed_head,
            "replay uses the stored original guard result instead of changed rules or capacity");
    require_error<std::invalid_argument>([&] { submit(good, ordinary_id, noop.committed_version); },
                                        "a different ordinary receipt cannot authorize the guarded request");
    require(!validate_shacl(DatasetStore::open(db), "", "<urn:shapes>").empty(),
            "the current rules actually reject the old result");
    require(read(db / "HEAD") == changed_head, "receipt digest mismatch does not publish");

    DatasetStore::checkpoint(db);
    DatasetStore::vacuum(db);
    const auto backup = temp.path / "backup", restored = temp.path / "restored";
    DatasetStore::backup(db, backup);
    DatasetStore::restore(backup, restored);
    const auto restored_receipt = DatasetStore::update_recorded_validated_at(
        restored, good, good_id, version, "", "<urn:shapes>");
    require(restored_receipt.digest == receipt->digest && restored_receipt.committed_version == current &&
            DatasetStore::open(restored).ask(second) && DatasetStore::verify(restored) == 3,
            "guarded receipt survives checkpoint, vacuum and separate-target restore");
    std::cout << "Guarded recorded SHACL writes reject atomically, fence races and recover receipts\n";
}

void recorded_ground_append_is_atomic() {
    using namespace triplebit;
    using Stage = detail::RecoveryStage;
    const TempDirectory temp;
    const auto db = temp.path / "managed";
    Dataset initial(build("<urn:d> <urn:p> <urn:d> ."));
    initial.add_graph("<urn:bound>", build("<urn:old> <urn:p> <urn:o> ."));
    initial.add_graph("<urn:other>", build("<urn:other> <urn:p> <urn:o> ."));
    DatasetStore::create(db, initial);
    DatasetStore::enable_fenced_receipts(db, DatasetStore::committed_version(db));
    const auto version = DatasetStore::committed_version(db);
    const auto before = read(db / "HEAD");
    const std::string id(32, 'a'), bad(32, 'b'), stale(32, 'c'), race(32, 'd'), noop(32, 'e');
    const std::string batch = "<urn:new> <urn:p> <urn:o> .\n<urn:new> <urn:p> <urn:o> .\n";
    const auto added = parse("ASK { GRAPH <urn:bound> { <urn:new> <urn:p> <urn:o> } }");
    const auto unrelated = parse("ASK { GRAPH <urn:other> { <urn:new> <urn:p> <urn:o> } }");
    const auto submit = [&](std::string_view rdf, std::string_view key, std::string_view expected,
                            std::string_view graph = "<urn:bound>", std::uint64_t reserve = 0) {
        return DatasetStore::append_ground_recorded_at(db, rdf, graph, key, expected,
                                                        1024 * 1024, {}, reserve);
    };
    for (const auto* rdf : {"_:a <urn:p> <urn:o> .", "<urn:s> <urn:p> _:b .",
                            "INSERT DATA { <urn:x> <urn:p> <urn:o> }",
                            "<urn:x> <urn:p> <urn:o> <urn:other> .", ""}) {
        require_error<RecordedGroundAppendInvalid>([&] { submit(rdf, bad, version); },
                                              "invalid ground append rejected before publication");
    }
    for (const auto* graph : {"", "<relative>", "<urn:missing>"})
        require_error<std::invalid_argument>([&] { submit(batch, bad, version, graph); },
                                              "append must target a registered absolute named graph");
    require_error<std::invalid_argument>([&] { submit(batch, bad, ""); }, "fence mandatory");
    require_error<std::invalid_argument>([&] { submit(std::string(65537, 'x'), bad, version); },
                                        "raw request cap");
    require_error<RecordedStorageReserve>([&] {
        submit(batch, bad, version, "<urn:bound>", std::numeric_limits<std::uint64_t>::max());
    }, "fresh append observes free-space reserve");
    require(read(db / "HEAD") == before && !DatasetStore::recorded_write(db, bad),
            "invalid request/reserve never changes head or records a receipt");
    const auto backup_before = temp.path / "before-backup";
    DatasetStore::backup(db, backup_before);
    crash_at(Stage::DatasetBeforePublish, [&] { submit(batch, id, version); });
    require(read(db / "HEAD") == before && !DatasetStore::recorded_write(db, id) &&
            !DatasetStore::open(db).ask(added), "pre-publication loss leaves graph and receipt untouched");
    crash_at(Stage::DatasetPublished, [&] { submit(batch, id, version); });
    const auto saved = DatasetStore::recorded_write(db, id);
    require(saved && saved->previous_version == version &&
            saved->committed_version == DatasetStore::committed_version(db) &&
            saved->changes.inserted == 1 && saved->changes.deleted == 0 &&
            DatasetStore::open(db).ask(added) && !DatasetStore::open(db).ask(unrelated),
            "post-publication recovery gives exact count and one bound-graph update");
    const auto after = read(db / "HEAD");
    require(submit(batch, id, version, "<urn:bound>", std::numeric_limits<std::uint64_t>::max()).digest == saved->digest &&
            read(db / "HEAD") == after, "same exact request replays even at old version/low free space");
    require_error<RecordedWriteIdConflict>([&] { submit(batch, id, saved->committed_version); },
                                        "receipt binds exact original version");
    require_error<RecordedWriteIdConflict>([&] { submit(batch, id, version, "<urn:other>"); },
                                        "receipt binds exact graph");
    require_error<RecordedWriteIdConflict>([&] { submit(batch + " ", id, version); },
                                        "receipt binds exact raw body even when RDF is equal");
    require_error<StaleDatasetVersion>([&] { submit(batch, stale, version); },
                                        "fresh ID at a stale version refused");
    require(!DatasetStore::recorded_write(db, stale) && read(db / "HEAD") == after,
            "stale/different input does not modify graph or receipt");
    std::istringstream ordinary("INSERT DATA { <urn:ordinary> <urn:p> <urn:o> }");
    require_error<std::invalid_argument>([&] {
        DatasetStore::update_recorded_at(db, ordinary, id, std::string(64, '1'), version);
    }, "ordinary digest cannot replay a bound append");

    // Force a competing uncoordinated writer after WAL staging, not only
    // before admission: even a disjoint graph change invalidates the fence.
    static const std::filesystem::path* root;
    root = &db;
    detail::recovery_test_hook = [](Stage stage) {
        if (stage != Stage::DatasetGraphEditsStaged) return;
        auto tx = DatasetStore::begin(*root);
        std::istringstream update("INSERT DATA { GRAPH <urn:other> { <urn:race> <urn:p> <urn:o> } }");
        tx.apply_sparql(update);
        tx.commit();
    };
    bool raced = false;
    try { submit("<urn:rejected> <urn:p> <urn:o> .", race, saved->committed_version); }
    catch (const StaleDatasetVersion&) { raced = true; }
    detail::recovery_test_hook = nullptr;
    require(raced && !DatasetStore::recorded_write(db, race) &&
            !DatasetStore::open(db).ask(parse("ASK { GRAPH <urn:bound> { <urn:rejected> <urn:p> <urn:o> } }")) &&
            DatasetStore::open(db).ask(parse("ASK { GRAPH <urn:other> { <urn:race> <urn:p> <urn:o> } }")),
            "disjoint concurrent commit rejects the original append fence");
    const auto reviewed = DatasetStore::committed_version(db);
    const auto zero = submit(batch, noop, reviewed);
    require(zero.changes.inserted == 0 && zero.changes.deleted == 0 &&
            zero.previous_version == reviewed && zero.committed_version != reviewed,
            "duplicate ground batch still records an exact zero-change receipt");
    DatasetStore::checkpoint(db);
    DatasetStore::vacuum(db);
    const auto backup = temp.path / "after-backup", restored = temp.path / "restored";
    DatasetStore::backup(db, backup);
    DatasetStore::restore(backup, restored);
    const auto restored_receipt = DatasetStore::append_ground_recorded_at(restored, batch, "<urn:bound>", id, version);
    require(restored_receipt.digest == saved->digest && restored_receipt.committed_version == saved->committed_version &&
            DatasetStore::open(restored).ask(added) && !DatasetStore::open(restored).ask(unrelated) &&
            DatasetStore::verify(restored) == 3, "append receipt and exact scope survive checkpoint/vacuum/restore");
    const auto older = temp.path / "older";
    DatasetStore::restore(backup_before, older);
    require_error<StaleDatasetVersion>([&] {
        DatasetStore::append_ground_recorded_at(older, batch, "<urn:bound>", id, version);
    }, "old backup cannot admit missing receipt at original catalog version");
    require(!DatasetStore::recorded_write(older, id) && !DatasetStore::open(older).ask(added),
            "restore with missing receipt remains unchanged");
    std::cout << "Recorded bounded ground append fences scope and recovers exact durable receipt\n";
}

void shacl_language_constraints_validate_and_rollback() {
    using namespace triplebit;
    using Kind = ShaclResult::Kind;
    const TempDirectory temp;
    const auto db = temp.path / "managed";
    Dataset initial(build(R"nt(
        <urn:labelled> <urn:label> "First"@EN .
        <urn:labelled> <urn:label> "First"@en .
        <urn:labelled> <urn:label> "First"@en-GB .
    )nt"));
    initial.add_graph("<urn:rules>", build(R"nt(
        <urn:rule> <http://www.w3.org/ns/shacl#targetNode> <urn:labelled> .
        <urn:rule> <http://www.w3.org/ns/shacl#path> <urn:label> .
        <urn:rule> <http://www.w3.org/ns/shacl#languageIn> <urn:ranges> .
        <urn:rule> <http://www.w3.org/ns/shacl#uniqueLang> "1"^^<http://www.w3.org/2001/XMLSchema#boolean> .
        <urn:ranges> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> "EN" .
        <urn:ranges> <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
    )nt"));
    DatasetStore::create(db, initial);
    const auto original = read(db / "HEAD");
    require(validate_shacl(DatasetStore::open(db), "", "<urn:rules>").empty(),
            "language ranges accept subtags while uniqueness checks full tags and RDF-deduplicated values");
    auto tx = DatasetStore::begin(db);
    std::istringstream edits(R"(
        INSERT DATA {
            <urn:labelled> <urn:label> "Second"@en, "Third"@EN, "Plain", "Foreign"@enochian .
            GRAPH <urn:unrelated> { <urn:never> <urn:status> <urn:staged> }
        }
    )");
    tx.apply_sparql(edits);
    bool expected = false;
    try { tx.commit_validated("", "<urn:rules>"); }
    catch (const ShaclViolation& error) {
        const auto& issues = error.violations();
        expected = issues.size() == 3 && issues[0].kind == Kind::LanguageIn &&
            issues[0].value == "\"Foreign\"@enochian" && issues[0].expected == "<urn:ranges>" &&
            issues[1].kind == Kind::LanguageIn && issues[1].value == "\"Plain\"" &&
            issues[2].kind == Kind::UniqueLang && issues[2].expected == "en" &&
            issues[2].count == 3 && issues[2].value.empty();
    }
    require(expected && read(db / "HEAD") == original && DatasetStore::verify(db) == 2 &&
            !DatasetStore::open(db).ask(parse("ASK { GRAPH <urn:unrelated> { ?s ?p ?o } }")),
            "language violations report original terms or one full tag and do not publish any staged writes");
    std::cout << "SHACL language constraints report duplicate tags and roll back the managed batch\n";
}

void shacl_pattern_limits_and_rollback() {
    using namespace triplebit;
    detail::BoundedRegex matcher("^(ab)c$", "");
    std::size_t remaining = 1;
    bool stopped = false;
    try { (void)matcher.matches("abc", remaining); }
    catch (const std::length_error&) { stopped = true; }
    require(stopped && remaining == 0, "bounded regex raises an error instead of returning a false match");
    remaining = 100;
    require(matcher.matches("abc", remaining) && !matcher.matches("abd", remaining) && remaining < 100,
            "the compiled matcher can resume under another budget after exhaustion");

    const TempDirectory temp;
    const auto db = temp.path / "managed";
    Dataset initial(build(R"nt(<urn:product> <urn:sku> "AB-0001"@en .)nt"));
    initial.add_graph("<urn:rules>", build(R"nt(
        <urn:rule> <http://www.w3.org/ns/shacl#targetNode> <urn:product> .
        <urn:rule> <http://www.w3.org/ns/shacl#path> <urn:sku> .
        <urn:rule> <http://www.w3.org/ns/shacl#pattern> "^[A-Z]{2}-[0-9]{4}$" .
        <urn:rule> <http://www.w3.org/ns/shacl#flags> "i" .
    )nt"));
    DatasetStore::create(db, initial);
    const auto original = read(db / "HEAD");
    require(validate_shacl(DatasetStore::open(db), "", "<urn:rules>").empty(),
            "pattern sees the literal lexical text, not its RDF syntax or language suffix");
    auto tx = DatasetStore::begin(db);
    std::istringstream edits(R"(
        INSERT DATA {
            <urn:product> <urn:sku> "ab-0042", "wrong"@en .
            GRAPH <urn:unrelated> { <urn:x> <urn:status> <urn:staged> }
        }
    )");
    tx.apply_sparql(edits);
    bool expected = false;
    try { tx.commit_validated("", "<urn:rules>"); }
    catch (const ShaclViolation& e) {
        const auto& errors = e.violations();
        expected = errors.size() == 1 && errors.front().kind == ShaclResult::Kind::Pattern &&
            errors.front().value == "\"wrong\"@en" && errors.front().expected == "\"^[A-Z]{2}-[0-9]{4}$\"";
    }
    require(expected && read(db / "HEAD") == original && DatasetStore::verify(db) == 2,
            "pattern mismatch rolls back the RDF update and the unrelated staged graph");
    std::cout << "SHACL compiled pattern checks enforce regex budgets and roll back the managed batch\n";
}

void shacl_closed_shapes_and_edge_limits() {
    using namespace triplebit;
    const TempDirectory temp;
    const auto db = temp.path / "managed";
    constexpr std::string_view closed = "http://www.w3.org/ns/shacl#";
    std::string rules;
    // Fifty independently targeted rules share one declared path. Their
    // 4,000 permitted edges reach the exact shared limit without any reports.
    for (std::size_t i = 0; i < 50; ++i) {
        const auto name = "<urn:shape:" + std::to_string(i) + "> ";
        rules += name + "<" + std::string(closed) + "closed> \"true\"^^<http://www.w3.org/2001/XMLSchema#boolean> .\n";
        rules += name + "<" + std::string(closed) + "targetNode> <urn:item> .\n";
        rules += name + "<" + std::string(closed) + "property> <urn:field> .\n";
    }
    rules += "<urn:field> <http://www.w3.org/ns/shacl#path> <urn:allowed> .\n";
    std::string statements;
    for (std::size_t i = 0; i < 4000; ++i)
        statements += "<urn:item> <urn:allowed> <urn:value:" + std::to_string(i) + "> .\n";
    Dataset ds(build(statements));
    ds.add_graph("<urn:rules>", build(rules));
    DatasetStore::create(db, ds);
    require(validate_shacl(DatasetStore::open(db), "", "<urn:rules>").empty(),
            "closed shape permits all declared edges at the exact edge limit");
    const auto before = read(db / "HEAD");
    auto tx = DatasetStore::begin(db);
    std::istringstream edits(R"(
        INSERT DATA {
            <urn:item> <urn:allowed> <urn:overflow> .
            GRAPH <urn:staged> { <urn:a> <urn:b> <urn:c> }
        }
    )");
    tx.apply_sparql(edits);
    bool exhausted = false;
    try { tx.commit_validated("", "<urn:rules>"); }
    catch (const std::length_error& e) {
        exhausted = std::string_view(e.what()).find("closed shape checks exceed") != std::string_view::npos;
    }
    require(exhausted && read(db / "HEAD") == before &&
            !DatasetStore::open(db).ask(parse("ASK { <urn:item> <urn:allowed> <urn:overflow> }")) &&
            !DatasetStore::open(db).ask(parse("ASK { GRAPH <urn:staged> { ?s ?p ?o } }")),
            "permitted edges consume the budget and an over-budget guard publishes nothing");
    std::cout << "SHACL closed shapes count permitted edges and abort guarded batches over the limit\n";
}

void shacl_literal_targets_keep_cardinality_compatibility() {
    using namespace triplebit;
    Dataset data(Store{});
    data.add_graph("<urn:explicit>", build(R"nt(
        <urn:rule> <http://www.w3.org/ns/shacl#targetNode> "not-in-data" .
        <urn:rule> <http://www.w3.org/ns/shacl#path> <urn:edge> .
        <urn:rule> <http://www.w3.org/ns/shacl#minCount> "1"^^<http://www.w3.org/2001/XMLSchema#integer> .
    )nt"));
    const auto errors = validate_shacl(data, "", "<urn:explicit>");
    require(errors.size() == 1 && errors.front().focus_node == "\"not-in-data\"" &&
            errors.front().kind == ShaclResult::Kind::MinCount && errors.front().count == 0,
            "general validation checks a literal even if it is absent from the data graph");
    require_error<std::invalid_argument>([&] {
        (void)validate_shacl_cardinality(data, "", "<urn:explicit>");
    }, "original cardinality API still rejects literal targets");
}

void shacl_numeric_ranges_and_rollback() {
    using namespace triplebit;
    const TempDirectory temp;
    const auto directory = temp.path / "managed";
    Dataset initial(build(R"nt(
        <urn:order> <urn:amount> "9007199254740993.25"^^<http://www.w3.org/2001/XMLSchema#decimal> .
    )nt"));
    initial.add_graph("<urn:rules>", build(R"nt(
        <urn:amountRule> <http://www.w3.org/ns/shacl#targetNode> <urn:order> .
        <urn:amountRule> <http://www.w3.org/ns/shacl#path> <urn:amount> .
        <urn:amountRule> <http://www.w3.org/ns/shacl#minInclusive> "9007199254740993.25"^^<http://www.w3.org/2001/XMLSchema#decimal> .
        <urn:amountRule> <http://www.w3.org/ns/shacl#maxExclusive> "9007199254740993.30"^^<http://www.w3.org/2001/XMLSchema#decimal> .
    )nt"));
    DatasetStore::create(directory, initial);
    auto copy = DatasetStore::open(directory);
    require(validate_shacl(copy, "", "<urn:rules>").empty(), "inclusive decimal accepts equal boundary");
    require_error<std::invalid_argument>([&] {
        (void)validate_shacl_cardinality(copy, "", "<urn:rules>");
    }, "original cardinality API still rejects numeric range constraints");
    const auto before = read(directory / "HEAD");
    auto tx = DatasetStore::begin(directory);
    std::istringstream updates(R"(
        INSERT DATA {
            <urn:order> <urn:amount> 9007199254740993.24999999999999999 .
            GRAPH <urn:staged> { <urn:a> <urn:b> <urn:c> }
        }
    )");
    tx.apply_sparql(updates);
    bool exact = false;
    try { tx.commit_validated("", "<urn:rules>"); }
    catch (const ShaclViolation& e) {
        const auto& errors = e.violations();
        exact = errors.size() == 1 && errors.front().kind == ShaclResult::Kind::MinInclusive &&
            errors.front().path == "<urn:amount>" &&
            errors.front().value.starts_with("\"9007199254740993.24999999999999999\"") &&
            errors.front().expected.starts_with("\"9007199254740993.25\"");
    }
    require(exact && read(directory / "HEAD") == before &&
            !DatasetStore::open(directory).ask(parse("ASK { GRAPH <urn:staged> { ?s ?p ?o } }")),
            "decimal precision past binary64 triggers guarded rollback of the entire batch");
    std::cout << "SHACL numeric bounds retain decimal precision and roll back the entire guarded batch\n";
}

void shacl_property_pairs_and_rollback() {
    using namespace triplebit;
    const TempDirectory temp;
    const auto directory = temp.path / "managed";
    Dataset initial(build(R"nt(
        <urn:item> <urn:primary> <urn:approved> .
        <urn:item> <urn:confirmed> <urn:approved> .
        <urn:item> <urn:blocked> <urn:previous> .
    )nt"));
    initial.add_graph("<urn:rules>", build(R"nt(
        <urn:pair> <http://www.w3.org/ns/shacl#targetNode> <urn:item> .
        <urn:pair> <http://www.w3.org/ns/shacl#path> <urn:primary> .
        <urn:pair> <http://www.w3.org/ns/shacl#equals> <urn:confirmed> .
        <urn:pair> <http://www.w3.org/ns/shacl#disjoint> <urn:blocked> .
    )nt"));
    DatasetStore::create(directory, initial);
    auto view = DatasetStore::open(directory);
    require(validate_shacl(view, "", "<urn:rules>").empty(), "equal and disjoint property sets conform");
    require_error<std::invalid_argument>([&] {
        (void)validate_shacl_cardinality(view, "", "<urn:rules>");
    }, "cardinality-only API still rejects property pair constraints");
    const auto before = read(directory / "HEAD");
    auto tx = DatasetStore::begin(directory);
    std::istringstream bad(R"(
        INSERT DATA {
            <urn:item> <urn:primary> <urn:previous> .
            GRAPH <urn:staged> { <urn:a> <urn:b> <urn:c> }
        }
    )");
    tx.apply_sparql(bad);
    bool exact = false;
    try { tx.commit_validated("", "<urn:rules>"); }
    catch (const ShaclViolation& e) {
        const auto& errors = e.violations();
        exact = errors.size() == 2 && errors[0].kind == ShaclResult::Kind::Equals &&
            errors[1].kind == ShaclResult::Kind::Disjoint && errors[0].expected == "<urn:confirmed>" &&
            errors[1].expected == "<urn:blocked>" && errors[0].value == "<urn:previous>" &&
            errors[1].value == errors[0].value && errors[0].path == "<urn:primary>";
    }
    require(exact && read(directory / "HEAD") == before &&
            !DatasetStore::open(directory).ask(parse("ASK { GRAPH <urn:staged> { ?s ?p ?o } }")),
            "property pair violations roll back all staged graphs");
    auto fixed = DatasetStore::begin(directory);
    std::istringstream good("INSERT DATA { <urn:item> <urn:primary> <urn:new>; <urn:confirmed> <urn:new> }");
    fixed.apply_sparql(good);
    fixed.commit_validated("", "<urn:rules>");
    require(read(directory / "HEAD") != before &&
            DatasetStore::open(directory).ask(parse("ASK { <urn:item> <urn:primary> <urn:new> }")),
            "atomic equality check sees both staged sides and accepts the valid commit");
    std::cout << "SHACL property pair checks compare staged values and roll back the entire guarded batch\n";
}

void neighbor_reads_pin_the_committed_dataset() {
    using namespace triplebit;
    const TempDirectory temp;
    const auto path = temp.path / "dataset";
    Dataset initial(build("<urn:center> <urn:p> <urn:previous> ."));
    initial.add_graph("<urn:one>", build("<urn:center> <urn:p> <urn:previous> ."));
    DatasetStore::create(path, initial);
    const auto old = DatasetStore::open(path);
    NeighborOptions options;
    options.graph.reset();
    auto writer = DatasetStore::begin(path);
    std::istringstream change(
        "CLEAR DEFAULT; CLEAR GRAPH <urn:one>; "
        "INSERT DATA { <urn:center> <urn:p> <urn:current> . "
        "GRAPH <urn:one> { <urn:center> <urn:p> <urn:current> } }");
    writer.apply_sparql(change);
    writer.commit();
    const auto earlier = old.neighbors("<urn:center>", options);
    const auto current = DatasetStore::open(path).neighbors("<urn:center>", options);
    require(earlier.edges.size() == 2 && earlier.edges[0].graph.empty() &&
            earlier.edges[1].graph == "<urn:one>" &&
            earlier.edges[0].neighbor == "<urn:previous>" && earlier.edges[1].neighbor == "<urn:previous>",
            "neighbor scan preserves one captured default/named generation");
    require(current.edges.size() == 2 && current.edges[0].neighbor == "<urn:current>" &&
            current.edges[1].neighbor == "<urn:current>",
            "new neighbor reads see the atomic multi-graph commit");
    ShortestPathOptions path_options;
    path_options.traversal = options;
    const auto old_path = old.shortest_path("<urn:center>", "<urn:previous>", path_options);
    const auto new_path = DatasetStore::open(path).shortest_path("<urn:center>", "<urn:previous>", path_options);
    require(old_path.status == ShortestPathResult::Status::Found && old_path.edges.size() == 1,
            "shortest path uses the pinned old generation");
    require(new_path.status == ShortestPathResult::Status::Unreachable,
            "new shortest path does not traverse superseded edges");
}

void indexed_single_graph_paths_match_lexical_traversal() {
    using namespace triplebit;
    using Status = ShortestPathResult::Status;
    const TempDirectory temp;
    // Reference the ordinary public neighbor API rather than the new ID
    // traversal. Keep ordered witnesses, full-prefix accounting, lexical
    // visited identities and the old BFS bound/status rules in this oracle.
    const auto reference_path = [](const Dataset& dataset, std::string source, std::string target,
                                   const ShortestPathOptions& options) {
        ShortestPathResult result;
        auto scan = options.traversal;
        if (source == target) {
            scan.direction = EdgeDirection::Both;
            scan.predicate.clear();
            scan.predicates.clear();
            scan.max_edges = 1;
            const auto witness = dataset.neighbors(source, scan);
            result.examined_edges = witness.edges.size();
            result.status = witness.edges.empty() ? Status::Unreachable : Status::Found;
            return result;
        }
        struct Previous { std::string from; NeighborEdge edge; };
        std::map<std::string, Previous> seen;
        seen.try_emplace(source);
        std::deque<std::pair<std::string,std::size_t>> pending{{source,0}};
        bool depth_clipped = false;
        while (!pending.empty()) {
            auto [current,depth] = std::move(pending.front());
            pending.pop_front();
            if (depth == options.max_hops) { depth_clipped = true; continue; }
            scan.max_edges = options.traversal.max_edges - result.examined_edges;
            if (!scan.max_edges) { result.status = Status::EdgeLimit; return result; }
            auto edges = dataset.neighbors(current, scan);
            result.examined_edges += edges.edges.size();
            for (auto& edge : edges.edges) {
                const auto next = edge.neighbor;
                // Every resource in this fixture is a canonical IRI or a
                // visible dataset-local blank; literals are never expanded.
                if ((!next.starts_with('<') && !next.starts_with("_:")) || seen.contains(next)) continue;
                seen.emplace(next,Previous{current,std::move(edge)});
                if (next == target) {
                    for (auto at = target; at != source;) {
                        const auto& step = seen.at(at);
                        result.edges.push_back(step.edge);
                        at = step.from;
                    }
                    std::reverse(result.edges.begin(),result.edges.end());
                    result.status = Status::Found;
                    return result;
                }
                pending.emplace_back(next,depth+1);
            }
            if (edges.truncated) { result.status = Status::EdgeLimit; return result; }
        }
        result.status = depth_clipped ? Status::HopLimit : Status::Unreachable;
        return result;
    };
    const auto equal = [](const ShortestPathResult& actual, const ShortestPathResult& expected) {
        require(actual.status == expected.status && actual.examined_edges == expected.examined_edges &&
                actual.edges.size() == expected.edges.size(), "indexed path preserves lexical BFS bounds and result size");
        for (std::size_t i=0; i<actual.edges.size(); ++i) {
            const auto& a=actual.edges[i]; const auto& b=expected.edges[i];
            require(a.graph==b.graph && a.subject==b.subject && a.predicate==b.predicate &&
                    a.object==b.object && a.neighbor==b.neighbor && a.direction==b.direction,
                    "indexed path preserves ordered lexical RDF witnesses");
        }
    };

    std::ostringstream data;
    data << "<urn:start> <urn:p> <urn:left> .\n<urn:start> <urn:p> <urn:right> .\n"
            "<urn:start> <urn:p> <urn:start> .\n<urn:start> <urn:q> \"label\"@en .\n"
            "<urn:left> <urn:p> <urn:goal> .\n<urn:right> <urn:p> <urn:goal> .\n"
            "<urn:goal> <urn:p> <urn:start> .\n<urn:incoming> <urn:p> <urn:start> .\n"
            "<urn:goal> <urn:q> <urn:tail> .\n<urn:start> <urn:q> <urn:tail> .\n"
            "<urn:blank-start> <urn:p> _:middle .\n_:middle <urn:p> <urn:blank-goal> .\n"
            "<urn:walstart> <urn:p> <urn:walold> .\n<urn:walold> <urn:p> <urn:walgoal> .\n"
            "<urn:hub> <urn:p> <urn:goal> .\n";
    for (unsigned i=0;i<137;++i) data << "<urn:hub> <urn:p> <urn:n:" << i << "> .\n";
    const auto snapshot=temp.path/"path.tb";
    const auto eager=build(data.str());
    eager.save(snapshot);
    Dataset memory(eager);
    memory.add_graph("<urn:named>", eager);
    Dataset disk(Store::open_disk(snapshot,1024*1024));
    disk.add_graph("<urn:named>", Store::open_disk(snapshot,1024*1024));

    const std::array<std::pair<std::string,std::string>,8> pairs{{
        {"<urn:start>","<urn:goal>"}, {"<urn:goal>","<urn:incoming>"},
        {"<urn:hub>","<urn:missing>"}, {"<urn:missing>","<urn:goal>"},
        {"<urn:start>","<urn:start>"}, {"<urn:missing>","<urn:missing>"},
        {"<urn:blank-start>","<urn:blank-goal>"}, {"<urn:hub>","<urn:goal>"}}};
    for (const auto* view : {&memory,&disk}) {
        for (const auto& scope : {std::optional<std::string>{""},
                std::optional<std::string>{"<urn:named>"}, std::optional<std::string>{}}) {
            for (auto direction : {EdgeDirection::Out,EdgeDirection::In,EdgeDirection::Both}) {
                for (unsigned variant=0; variant<4; ++variant) {
                    ShortestPathOptions opts;
                    opts.traversal.graph=scope;
                    opts.traversal.direction=direction;
                    if (variant==1) opts.traversal.predicate="<urn:p>";
                    if (variant==2) opts.traversal.predicates={"<urn:q>","<urn:p>"};
                    if (variant==3) opts.traversal.predicate="<urn:absent-predicate>";
                    for (unsigned i=0;i<pairs.size();++i) {
                        opts.max_hops=1+(i+variant)%3;
                        opts.traversal.max_edges=std::array<std::size_t,4>{1,4,16,1000}[(i+variant)%4];
                        const auto& [from,to]=pairs[i];
                        equal(view->shortest_path(from,to,opts),reference_path(*view,from,to,opts));
                    }
                }
            }
        }
    }

    // A high-fanout vertex returns only one path but counts the complete
    // eligible adjacency prefix. Every scanned term must be checked or
    // reused from its earlier successful check in this same pinned graph.
    ShortestPathOptions high;
    high.traversal.predicate="<urn:p>";
    static thread_local std::size_t checks,reuses,witnesses;
    checks=reuses=witnesses=0;
    const auto old_hook=detail::path_test_hook;
    detail::path_test_hook=[](detail::PathStage stage) {
        if (stage==detail::PathStage::TermRead) ++checks;
        if (stage==detail::PathStage::TermReuse) ++reuses;
        if (stage==detail::PathStage::WitnessRead) ++witnesses;
    };
    const auto high_path=disk.shortest_path("<urn:hub>","<urn:goal>",high);
    detail::path_test_hook=old_hook;
    equal(high_path, reference_path(disk,"<urn:hub>","<urn:goal>",high));
    require(high_path.status==Status::Found && high_path.examined_edges==138 && high_path.edges.size()==1 &&
            checks+reuses==3*high_path.examined_edges && reuses>250 && witnesses==3,
            "high-fanout path checks all terms but materializes only its witness");

    const auto managed=temp.path/"managed-paths";
    DatasetStore::create(managed,memory);
    const auto pinned=DatasetStore::open_disk(managed,1024*1024);
    const auto old=pinned.shortest_path("<urn:walstart>","<urn:walgoal>",high);
    auto writer=DatasetStore::begin(managed);
    std::istringstream replace("DELETE DATA { <urn:walstart> <urn:p> <urn:walold> }; "
        "INSERT DATA { <urn:walstart> <urn:p> <urn:walnew> . <urn:walnew> <urn:p> <urn:walgoal> }");
    writer.apply_sparql(replace);
    writer.commit();
    const auto current=DatasetStore::open_disk(managed,1024*1024);
    const auto after=current.shortest_path("<urn:walstart>","<urn:walgoal>",high);
    require(old.status==Status::Found && after.status==Status::Found &&
            old.edges.at(0).neighbor=="<urn:walold>" && after.edges.at(0).neighbor=="<urn:walnew>",
            "single-graph path resolves current WAL IDs and keeps the old catalog pin");
    equal(old,reference_path(pinned,"<urn:walstart>","<urn:walgoal>",high));
    equal(after,reference_path(current,"<urn:walstart>","<urn:walgoal>",high));
    DatasetStore::checkpoint(managed);
    equal(DatasetStore::open_disk(managed,1024*1024).shortest_path("<urn:walstart>","<urn:walgoal>",high),after);
    equal(pinned.shortest_path("<urn:walstart>","<urn:walgoal>",high),old);

    // An examined edge *after* the direct goal still needs dictionary CRC
    // validation, even though its literal will not be returned in the path.
    const auto corrupt=temp.path/"path-corrupt.tb";
    build("<urn:s> <urn:p> <urn:g> .\n<urn:s> <urn:p> \"AFTER_GOAL_PAYLOAD_123\" .").save(corrupt);
    const auto intact=Dataset(Store::open_disk(corrupt,1024*1024));
    const auto adjacency=intact.neighbors("<urn:s>",high.traversal);
    require(adjacency.edges.size()==2 && adjacency.edges[0].neighbor=="<urn:g>" &&
            adjacency.edges[1].neighbor=="\"AFTER_GOAL_PAYLOAD_123\"", "corruption fixture orders goal before discarded literal");
    auto damaged=read(corrupt);
    const auto at=damaged.find("AFTER_GOAL_PAYLOAD_123");
    require(at!=damaged.npos && damaged.find("AFTER_GOAL_PAYLOAD_123",at+1)==damaged.npos,
            "corruption fixture has one dictionary payload");
    damaged[at]^=1;
    write(corrupt,damaged);
    const auto broken=Dataset(Store::open_disk(corrupt,1024*1024));
    auto one=high; one.traversal.max_edges=1;
    const auto before_damage=broken.shortest_path("<urn:s>","<urn:g>",one);
    require(before_damage.status==Status::Found && before_damage.examined_edges==1,
            "path cap does not check lexical payload outside the examined prefix");
    require_error([&] { broken.shortest_path("<urn:s>","<urn:g>",high); },
                  "path refuses a corrupted examined non-witness payload after discovery of the goal");
    std::cout << "Indexed single-graph paths preserve exact BFS witnesses, bounds, CRC and pinned WAL\n";
}

void checkpoint_spill_order_proofs() {
    using triplebit::Dataset;
    using triplebit::DatasetStore;
    using triplebit::Store;
    using NumericTriple = triplebit::detail::Triple;
    using triplebit::detail::CheckpointOrderProof;
    using triplebit::detail::CheckpointDiagnostic;
    using triplebit::detail::CheckpointDiagnosticScope;
    // Independent exact lexicographic comparison for all four tracked lanes.
    constexpr std::array<NumericTriple, 4> orders{{{1,0,2}, {1,2,0}, {0,1,2}, {2,1,0}}};
    const auto compare = [](const auto& a, const auto& b, const auto& order) {
        for (const auto index : order) {
            if (a[index] != b[index]) return a[index] < b[index];
        }
        return false;
    };
    std::mt19937 random(9132);
    for (const auto& order : orders) {
        for (unsigned test = 0; test < 200; ++test) {
            std::vector<NumericTriple> rows;
            for (unsigned n = 0; n < 17; ++n) {
                rows.push_back({static_cast<triplebit::Id>(random() % 13),
                    static_cast<triplebit::Id>(random() % 13), static_cast<triplebit::Id>(random() % 13)});
            }
            std::sort(rows.begin(), rows.end(), [&](const auto& a, const auto& b) { return compare(a, b, order); });
            rows.erase(std::unique(rows.begin(), rows.end()), rows.end());
            if (test % 3 == 1) rows.insert(rows.begin() + 1, rows.front());  // Equality.
            if (test % 3 == 2) std::swap(rows[0], rows[1]);                 // Inversion.
            CheckpointOrderProof proof;
            require(!proof.proves(order), "empty stream does not prove order");
            for (const auto& row : rows) proof.observe(row);
            for (const auto& wanted : orders) {
                const auto strictly_ordered = std::adjacent_find(rows.begin(), rows.end(),
                    [&](const auto& a, const auto& b) { return !compare(a, b, wanted); }) == rows.end();
                require(proof.proves(wanted) == strictly_ordered, "strict spool order matches independent comparator");
            }
            require(!proof.proves({0,2,1}) && !proof.proves({2,0,1}), "untracked permutations cannot be proved");
        }
    }

    constexpr std::size_t budget = 1024 * 1024;
    constexpr unsigned side = 200;
    const auto all = parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    for (const bool mixed : {false, true}) {
        const TempDirectory temp;
        const auto root = temp.path / "dataset";
        const std::string keep = "<urn:keep> <urn:p0> <urn:kepto> .\n";
        const std::string removed = "<urn:removed> <urn:p1> <urn:removedo> .\n";
        DatasetStore::create(root, Dataset(build(mixed ? keep + removed : "")));
        const auto base_pin = DatasetStore::open_graph(root, "", budget);
        Rows expected;
        if (mixed) expected.push_back({"<urn:keep>", "<urn:p0>", "<urn:kepto>"});
        std::ostringstream insertion;
        for (unsigned i = 0; i < side; ++i) {
            for (unsigned j = 0; j < side; ++j) {
                const auto s = mixed ? side - 1 - i : i;
                const auto o = mixed ? side - 1 - j : j;
                const auto subject = "<urn:s" + std::to_string(s) + ">";
                const auto predicate = mixed && (s + o) % 2 ? "<urn:p1>" : "<urn:p0>";
                const auto object = "<urn:o" + std::to_string(o) + ">";
                expected.push_back({subject, predicate, object});
                insertion << subject << ' ' << predicate << ' ' << object << " .\n";
                if (mixed && i == 0 && j == 0)
                    insertion << subject << ' ' << predicate << ' ' << object << " .\n";
            }
        }
        if (mixed) insertion << keep;
        std::sort(expected.begin(), expected.end());
        const std::string request_id(32, 'a'), digest(64, 'b');
        auto tx = DatasetStore::begin(root);
        if (mixed) {
            std::istringstream deletion(keep + removed);
            tx.apply("", deletion, Store::Edit::Delete);
        }
        std::istringstream input(insertion.str());
        tx.apply("", input, Store::Edit::Insert);
        const auto receipt = tx.commit_recorded(request_id, digest);
        require(receipt.changes.inserted == 40000 + std::size_t(mixed) && receipt.changes.deleted == (mixed ? 2 : 0),
                "fixture recorded exact operation counts including delete/reinsert");
        const auto pin = DatasetStore::open_graph(root, "", budget);
        require(run(pin, all) == expected, "pre-checkpoint pinned exact RDF");
        const auto source_version = DatasetStore::committed_version(root);
        const auto files = [&] {
            std::map<std::string, std::string> result;
            for (const auto& entry : std::filesystem::recursive_directory_iterator(root)) {
                if (entry.is_regular_file()) result.emplace(entry.path().lexically_relative(root).string(), read(entry.path()));
            }
            return result;
        };
        if (!mixed) {
            // Cancellation must occur after real spilled sorts, at the first
            // output chunk. No staged/replacement catalog files may survive.
            const auto before = files();
            static std::stop_source* stopping;
            std::stop_source stop;
            stopping = &stop;
            CheckpointDiagnostic cancelled_trace;
            {
                struct Reset { ~Reset() { triplebit::detail::recovery_test_hook = nullptr; } } reset;
                triplebit::detail::recovery_test_hook = [](auto stage) {
                    if (stage == triplebit::detail::RecoveryStage::DatasetCopyWalCheckpoint) stopping->request_stop();
                };
                CheckpointDiagnosticScope scoped(&cancelled_trace);
                require_error([&] {
                    (void)DatasetStore::checkpoint_interruptible(root, budget, DatasetStore::CheckpointPolicy::EnsureProgress,
                                                                 source_version, {}, {}, {}, stop.get_token());
                }, "cancelled actual spilled checkpoint throws");
            }
            stopping = nullptr;
            require(stop.stop_requested() && cancelled_trace.spill_graphs == 1 &&
                    cancelled_trace.spill_sorts_performed == 1 && cancelled_trace.spill_sorts_skipped == 1 &&
                    files() == before && run(pin, all) == expected,
                    "cancelled sort-proof checkpoint retains exact files and old pin");
        }
        CheckpointDiagnostic trace;
        {
            CheckpointDiagnosticScope scoped(&trace);
            require(DatasetStore::checkpoint(root, budget) == 1, "force one actual spilled checkpoint");
        }
        std::cout << "Checkpoint spill proof mixed=" << mixed << " graph=" << trace.spill_graphs
                  << " examined=" << trace.examined_changes << " effective=" << trace.effective_changes
                  << " performed=" << trace.spill_sorts_performed << " skipped=" << trace.spill_sorts_skipped
                  << " reverse=" << trace.spill_reverse_reused << '\n';
        require(trace.spill_graphs == 1 && trace.effective_changes == 40000 + std::size_t(mixed),
                "actual file-backed change spools used");
        require(trace.spill_sorts_performed == (mixed ? 4 : 1) &&
                trace.spill_sorts_skipped == (mixed ? 0 : 3) && trace.spill_reverse_reused == (mixed ? 0 : 1),
                "strict single predicate skips, mixed falls back to four real sorts");
        const auto disk = DatasetStore::open_graph(root, "", budget);
        const auto eager = DatasetStore::open_graph(root, "");
        require(run(disk, all) == expected && run(eager, all) == expected && run(pin, all) == expected &&
                base_pin.size() == (mixed ? 2 : 0) && DatasetStore::verify(root) == 1 &&
                DatasetStore::verify_graph_with_count(root, "", DatasetStore::committed_version(root)).triples == expected.size(),
                "exact full RDF, both indexes and pinned old generation survive checkpoint");
        for (const auto& statement : {"SELECT ?o { <urn:s17> <urn:p0> ?o }", "SELECT ?s { ?s <urn:p0> <urn:o17> }",
                                       "SELECT ?p { <urn:s17> ?p <urn:o17> }"}) {
            const auto query = parse(statement);
            require(run(pin, query) == run(disk, query) && run(disk, query) == run(eager, query),
                    "endpoint posting lookups agree before and after checkpoint");
        }
        const auto check_receipt = [&](const auto& directory) {
            const auto got = DatasetStore::recorded_write(directory, request_id);
            require(got && got->digest == receipt.digest && got->previous_version == receipt.previous_version &&
                    got->committed_version == receipt.committed_version && got->changes.inserted == receipt.changes.inserted &&
                    got->changes.deleted == receipt.changes.deleted, "exact recorded receipt retained");
        };
        check_receipt(root);
        const auto archive = temp.path / "archive", restored = temp.path / "restored";
        DatasetStore::backup(root, archive);
        DatasetStore::restore(archive, restored);
        require(DatasetStore::verify(restored) == 1 &&
                DatasetStore::verify_graph_with_count(restored, "", DatasetStore::committed_version(restored)).triples == expected.size() &&
                run(DatasetStore::open_graph(restored, "", budget), all) == expected,
                "separate-target restore verifies full exact RDF and indexes");
        check_receipt(restored);
    }
}

void bounded_checkpoints() {
    using triplebit::Store;
    const TempDirectory temp;
    const auto db = temp.path / "checkpoint.tb";
    const auto wal = db.string() + ".wal";
    constexpr std::size_t budget = 128 * 1024;
    std::ostringstream data;
    for (int i = 0; i < 3073; ++i) {
        data << "<https://example.org/data/" << i << "> <urn:p> <urn:hub> .\n";
    }
    data << "<urn:alone> <urn:drop> <urn:hub> .\n";
    build(data.str()).save(db);
    require(std::filesystem::file_size(db) > budget, "checkpoint input is larger than its memory budget");
    const auto original = read(db);
    const auto base_reader = Store::open_disk(db, budget);
    std::istringstream deletions(
        "<https://example.org/data/0> <urn:p> <urn:hub> .\n"
        "<https://example.org/data/3072> <urn:p> <urn:hub> .\n"
        "<urn:alone> <urn:drop> <urn:hub> .\n");
    std::istringstream insertions(
        "<urn:large> <urn:new> <urn:small> .\n"
        "<urn:small> <urn:p> <urn:large> .\n");
    const auto update = Store::update_snapshot(db, deletions, insertions, budget);
    require(update.deleted == 3 && update.inserted == 2, "checkpoint fixture has changes to both indexes");
    std::istringstream insert_then_delete("<urn:transient> <urn:new> <urn:small> .");
    std::istringstream scrub("<urn:transient> <urn:new> <urn:small> .");
    Store::edit_snapshot(db, insert_then_delete, Store::Edit::Insert, budget);
    Store::edit_snapshot(db, scrub, Store::Edit::Delete, budget);
    auto stale = Store::begin_disk(db, budget);
    std::istringstream change("<urn:small> <urn:new> <urn:large> .");
    stale.apply(change, Store::Edit::Insert);
    const auto before = Store::open_disk(db, budget);
    const auto all = parse("SELECT * { ?s ?p ?o }");
    const auto expected = run(Store::open(db), all);

    require_error([&] { Store::checkpoint(db, 65536); }, "insufficient budget leaves the WAL and base intact");
    require(read(db) == original && run(Store::open_disk(db, budget), all) == expected,
            "failed bounded checkpoint has no visible side effects");
    auto damaged = original;
    const auto footer = original.size() - 124;
    const auto field = [&](std::size_t offset) {
        std::uint64_t value = 0;
        for (unsigned i = 0; i < 8; ++i) {
            value |= std::uint64_t{static_cast<unsigned char>(original.at(offset + i))} << (8 * i);
        }
        return value;
    };
    const auto base_end = field(footer);
    damaged.at(base_end - 1) ^= 1;
    write(db, damaged);
    require_error([&] { Store::checkpoint(db, budget); }, "bounded checkpoint rejects a damaged base");
    require(read(db) == damaged && !std::filesystem::is_empty(wal), "corruption does not publish a replacement");
    // Damage non-first records in each sequentially scanned index. The
    // sequential payload CRC still passes; each record must be checked.
    for (const auto& [table, stride] : std::array<std::pair<std::size_t, std::size_t>, 4>{
             {{0, 44}, {1, 12}, {4, 28}, {5, 28}}}) {
        const auto start = field(footer + 16 + table * 16);
        const auto count = field(footer + 24 + table * 16);
        require(count > 1, "checkpoint corruption fixture has more than one index record");
        damaged = original;
        damaged.at(start + (count > 514 ? 513 : 1) * stride + stride - 1) ^= 1;
        write(db, damaged);
        require_error([&] { Store::checkpoint(db, budget); }, "checkpoint verifies every index record checksum");
        require(read(db) == damaged && !std::filesystem::is_empty(wal),
                "bad index record does not publish a replacement");
    }
    write(db, original);
    std::vector<std::pair<std::filesystem::path, std::string>> old_wal;
    for (const auto& entry : std::filesystem::directory_iterator(wal)) {
        old_wal.emplace_back(entry.path(), read(entry.path()));
    }

    Store::checkpoint(db, budget);
    require(std::filesystem::is_empty(wal) && read(db) != original && Store::verify(db) == expected.size(),
            "bounded checkpoint publishes a verified v5 snapshot and removes the old WAL");
    require(run(Store::open_disk(db, 65536), all) == expected && run(before, all) == expected &&
            base_reader.size() == 3074, "compacted results and pinned readers preserve their versions");
    require_error([&] { stale.commit(); }, "bounded checkpoint invalidates stale writers");
    // Restore old files to model a crash after replacing the snapshot and before WAL cleanup.
    for (const auto& [file, contents] : old_wal) write(file, contents);
    require(Store::open_disk(db, 65536).size() == expected.size() && Store::verify(db) == expected.size(),
            "replaced generations ignore WAL files left behind by interrupted cleanup");
    const auto compacted = read(db);
    damaged = compacted;
    damaged.at(54) ^= 1;
    write(db, damaged);
    require_error([&] { Store::checkpoint(db, budget); }, "WAL cleanup retry verifies the replacement snapshot");
    require(std::filesystem::exists(old_wal.front().first), "a damaged replacement leaves retired WAL intact");
    write(db, compacted);
    Store::checkpoint(db, budget);
    require(read(db) == compacted && std::filesystem::is_empty(wal),
            "checkpoint with only retired WAL cleans up without rewriting the file");

    const auto empty = temp.path / "empty.tb";
    build("").save(empty);
    std::istringstream only("<urn:x> <urn:y> <urn:z> .");
    Store::edit_snapshot(empty, only, Store::Edit::Insert, budget);
    Store::checkpoint(empty, budget);
    require(Store::verify(empty) == 1, "bounded checkpoint starts from an empty dictionary");
    std::istringstream last("<urn:x> <urn:y> <urn:z> .");
    Store::edit_snapshot(empty, last, Store::Edit::Delete, budget);
    Store::checkpoint(empty, budget);
    require(Store::verify(empty) == 0, "bounded checkpoint can remove the last predicate");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 3 && std::string_view(argv[1]) == "--w3c-columns") {
            std::ifstream input(argv[2]);
            if (!input) throw std::runtime_error("cannot open query fixture");
            for (const auto& column : triplebit::parse_query(input).projection) std::cout << column << '\n';
            return 0;
        }
        if (argc == 3 && std::string_view(argv[1]) == "--w3c-syntax") {
            const std::filesystem::path path(argv[2]);
            std::ifstream request(path);
            if (!request) throw std::runtime_error("cannot open syntax fixture");
            if (path.extension() == ".ru") {
                triplebit::detail::parse_updates(request, triplebit::detail::UpdateTargets::Dataset);
            } else {
                triplebit::parse_query(request);
            }
            return 0;
        }
        if (argc > 1 && std::string_view(argv[1]) == "--w3c-update") {
            w3c_update(argc, argv);
            return 0;
        }
        if (argc == 2 && std::string_view(argv[1]) == "--checkpoint-spill-order") {
            checkpoint_spill_order_proofs();
            return 0;
        }
        if (argc != 1) throw std::invalid_argument("expected --w3c-update <request> <before> <after> [graph before after] ...");
        storage_crc_compatibility();
        semantics();
        diagnostics();
        predicate_matrix();
        high_degree_star();
        parallel_scan();
        parallel_id_counts();
        eager_metadata_counts();
        vector_retrieval();
        resident_reader_snapshot();
        text_retrieval();
        hybrid_retrieval();
        selective_hybrid_retrieval();
        parallel_joins();
        differential();
        sparql_algebra();
        having_and_trailing_values();
        select_expressions();
        group_expressions();
        union_and_offset();
        minus_and_values();
        bind_and_membership();
        exists_filters();
        bind_exists_expressions();
        select_exists_expressions();
        order_exists_expressions();
        having_exists_expressions();
        grouped_select_exists_expressions();
        multiple_group_key_exists_expressions();
        grouped_order_exists_expressions();
        conditional_aggregate_exists_expressions();
        conditional_distinct_aggregate_exists_expressions();
        conditional_arithmetic_aggregate_exists_expressions();
        group_key_exists_expressions();
        construct_queries();
        describe_queries();
        numeric_expressions();
        blank_property_lists();
        select_subqueries();
        conditional_and_string_functions();
        paths_and_named_graphs();
        dataset_clauses();
        base_iris();
        property_path_expressions();
        sparql_updates();
        transactional_sparql();
        bounded_sparql_updates();
        update_datasets();
        named_write_target();
        clear_named_graph();
        managed_dataset_load();
        managed_dataset_transactions();
        managed_named_graph_store_status();
        managed_parallel_graph_edits();
        managed_version_guarded_graph_edits();
        managed_version_guarded_sparql_update();
        managed_graph_edit_commit_receipt();
        managed_durable_write_receipt();
        managed_version_fenced_receipt_quota();
        eager_managed_wal_folds_canonical_batches();
        managed_recorded_small_and_spilled_payloads();
        bounded_recorded_wal_staging();
        managed_paged_receipt_roundtrip();
        managed_dataset_sparql_updates();
        managed_protocol_update_scope();
        managed_update_sources();
        managed_multi_target_templates();
        managed_named_where();
        managed_create_graph();
        managed_drop_graph();
        managed_implicit_graphs();
        managed_graph_transfers();
        managed_shared_blanks();
        managed_variable_write_graphs();
        managed_dataset_checkpoint();
        managed_checkpoint_rejects_a_stale_version_at_publication();
        managed_checkpoint_allows_concurrent_commits();
        managed_checkpoint_rebound_tail_recovers();
        managed_replay_cache_colliding_terms();
        indexed_managed_writer_lru_matches_reference();
        managed_disk_replay_reuses_exact_term_ids();
        managed_wal_only_compaction();
        managed_dataset_vacuum();
        sequential_disk_export_pins_catalog();
        sequential_disk_export_cancel_after_staging();
        managed_dataset_backup_restore();
        snapshot_versions();
        canonical_identity_and_backup();
        snapshot();
        persisted_predicate_statistics();
        managed_predicate_statistics();
        column_scan_batches();
        numeric_aggregate_batches();
        lexical_aggregate_batches();
        disk_queries();
        streaming_runtime_profile();
        bounded_disk_range_guards();
        bounded_constant_integer_windows();
        bounded_disk_constant_reuse();
        disk_optional_seeded_match();
        disk_optional_subject_hint();
        bounded_disk_predicate_filter();
        bounded_disk_object_filter();
        indexed_disk_posting_degree();
        ordered_final_pair_disk_join();
        disk_overlay_negative_proofs_preserve_results();
        disk_write_term_cache_preserves_exact_edits();
        bounded_builds();
        disk_distinct_aggregates();
        fitted_chunks();
        restart_anchor_range_seeks();
        edits();
        orphan_wal_cleanup();
        transactions_and_recovery();
        bounded_writes();
        large_wal_batch();
        spilled_wal_terms();
        fork_spilled_wal_dictionary();
        spilled_wal_term_index();
        spilled_wal_changes_exact_tags();
        spilled_triple_overlay();
        checkpoint_spill_order_proofs();
        bounded_checkpoints();
        neighbor_reads_pin_the_committed_dataset();
        indexed_single_graph_paths_match_lexical_traversal();
        checkpoints_allow_reads_and_preserve_concurrent_writes();
        standalone_checkpoint_pins_before_prepare();
        standalone_disk_edit_revalidates_before_consuming_input();
        standalone_disk_reader_replays_only_verified_suffix();
        checked_dataset_commit_is_atomic();
        guarded_recorded_dataset_commit_is_atomic();
        recorded_ground_append_is_atomic();
        shacl_language_constraints_validate_and_rollback();
        shacl_pattern_limits_and_rollback();
        shacl_closed_shapes_and_edge_limits();
        shacl_literal_targets_keep_cardinality_compatibility();
        shacl_numeric_ranges_and_rollback();
        shacl_property_pairs_and_rollback();
        standalone_checkpoint_handoff_recovers();
        standalone_checkpoint_rebase_is_bounded();
        managed_eager_decode_honors_cancellation();
        managed_named_scope_version_and_cancel();
        managed_named_cache_append();
        managed_default_cache_cancellation();
        managed_default_cache_append();
        managed_read_cancels_inside_one_wal_batch();
        dataset_metadata_health_cancellation();
        dataset_wal_inventory_cancellation();
        dataset_shacl_read_cancellation();
        archived_query_open_cancels_during_index_check();
        live_verification_cancels_during_index_check();
        live_verification_preserves_checked_base_descriptor();
        static_verification_prefix_and_oversized_term();
        graph_analysis_yields_to_concurrent_publication();
        graph_analysis_yields_to_concurrent_publication(true);
        scoped_statistics_analysis_cancels_without_publication();
        disk_statistics_analysis_cancellation();
        disk_statistics_analysis_cancellation(1);
        disk_statistics_analysis_cancellation(2);
        disk_statistics_final_tags_avoid_base_probes();
        disk_statistics_final_tags_avoid_base_probes(true);
        wal_read_lexer_budget_has_read_diagnostic();
        cancelled_dataset_copy_never_publishes_partial_destination();
        std::cout << "TripleBit engine tests passed\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
