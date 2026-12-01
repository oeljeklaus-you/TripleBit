#include "triplebit.hpp"

#include <algorithm>
#include <array>
#include <csignal>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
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

template<class Function>
void require_error(Function action, const char* message) {
    try {
        action();
    } catch (const std::runtime_error&) {
        return;
    }
    throw std::runtime_error(message);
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
    const auto ask = store.profile(parse("ASK { ?s <urn:p> ?o }"), {}, 8);
    require(ask.workers == 1 && ask.output_rows == 1 && ask.patterns[0].probe.rows == 1,
            "ASK profile stops after the first match");

    std::ostringstream data;
    for (int i = 0; i < 8193; ++i) data << "<urn:s" << i << "> <urn:p> <urn:o> .\n";
    const auto large = build(data.str());
    const auto full = large.profile(parse("SELECT * { ?s <urn:p> ?o }"), [](const auto&) {}, 8);
    const auto workers = std::clamp(std::thread::hardware_concurrency(), 1U, 3U);
    require(full.workers == workers && full.output_rows == 8193, "scan respects the pool capacity");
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
    require_error([] { parse("SELECT ?missing { ?s ?p ?o }"); }, "unbound projection rejected");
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
    const auto store = build(data.str());
    const auto query = parse("SELECT ?a { ?a <p> ?x . ?x <q> ?a }");
    require(run(store, query).size() == 2200, "oversized star groups preserve shared non-hub bindings");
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
    require(ordered(store, optional) == Rows{{"<urn:b>", ""}, {"<urn:c>", ""}, {"<urn:a>", "\"Hello\"@EN-gb"}},
            "OPTIONAL preserves unbound rows and sorts a hidden numeric key");
    require(ordered(store,
        "SELECT ?s { ?s ex:score ?n OPTIONAL { ?s ex:label ?l } FILTER(!BOUND(?l) || ?n < 3) } "
        "ORDER BY DESC(?n) LIMIT 1") == Rows{{"<urn:c>"}}, "filter errors and ORDER precede LIMIT");
    require(store.ask(query("ASK { ex:c ex:score ?x FILTER(?x = 3 && !sameTerm(?x, 3)) }")),
            "numeric value equality differs from term identity");
    require(store.ask(query("ASK { ex:a ex:time ?t FILTER(?t = \"2026-12-01T01:30:00Z\"^^xsd:dateTime) }")),
            "datetime comparison normalizes timezone");
    require(store.ask(query("ASK { ex:a ex:label ?l FILTER(lang(?l) = \"EN-gb\" && STR(?l) = \"Hello\") }")),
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
    require_error([&] { query("SELECT ?s { ?s ex:score ?v } ORDER BY ?v OFFSET 1"); },
                  "unsupported solution modifier is rejected");
    const TempDirectory temp;
    const auto path = temp.path / "algebra.tb";
    store.save(path);
    const auto disk = triplebit::Store::open_disk(path, 1024 * 1024);
    require(ordered(disk, optional) == ordered(store, optional), "disk algebra matches eager algebra");
    const auto profile = disk.profile(query(optional), [](const auto&) {}, 8);
    require(profile.plan.strategy == triplebit::QueryPlan::Strategy::Algebra && profile.output_rows == 3 &&
            profile.workers == 1 && !profile.plan.operators.empty(), "algebra diagnostics are populated");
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
    require(store.ask(parse("ASK { <urn:absent> <urn:p>* <urn:absent> }")), "zero-length bound path");
    triplebit::Dataset dataset(store);
    dataset.add_graph("<urn:g1>", build("<urn:a> <urn:p> _:x .\n<urn:b> <urn:p> <urn:d> .\n"));
    dataset.add_graph("<urn:g2>", build("<urn:a> <urn:p> _:x .\n<urn:c> <urn:p> <urn:d> .\n"));
    require(dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:b> <urn:p> <urn:d> } }")), "named graph constant");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g2> { <urn:b> <urn:p> <urn:d> } }")), "graphs remain isolated");
    require(!dataset.ask(parse("ASK { GRAPH <urn:g1> { <urn:a> <urn:p> ?x } "
                               "GRAPH <urn:g2> { <urn:a> <urn:p> ?x } }")), "blank nodes have graph-local scope");
    Rows rows;
    dataset.select(parse("SELECT ?g { GRAPH ?g { ?s <urn:p> <urn:d> } } ORDER BY ?g"),
                   [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    require(rows == Rows{{"<urn:g1>"}, {"<urn:g2>"}}, "GRAPH variable enumerates named graphs");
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
    require(read(path).starts_with("TRIPLEBIT\x04"), "v1 snapshot upgrades on save");
    require(run(triplebit::Store::open(path), incoming) == expected, "v4 inbound lookup");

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
    require(read(path).starts_with("TRIPLEBIT\x04"), "checkpoint upgrades legacy formats");

    // Valid CRC and ordering, but OS encodes a different subject for the second edge.
    write(path, hex_bytes(
        "5452495042495402040000000100000007000000000000003c75726e3a61"
        "3e07000000000000003c75726e3a703e07000000000000003c75726e3a62"
        "3e07000000000000003c75726e3a633e0200000002000000000000000400"
        "0000018404810400000083038300b51a68ae"));
    require_error([&] { triplebit::Store::open(path); }, "inconsistent dual directions rejected");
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

    // Kill a worker at either side of publication, then reopen in the parent.
    for (const bool commit : {false, true}) {
        const auto pid = ::fork();
        if (pid < 0) throw std::runtime_error("fork failed");
        if (pid == 0) {
            try {
                auto child = Store::begin(path);
                std::istringstream input("<urn:c> <urn:r> <urn:d> .");
                child.apply(input, Store::Edit::Insert);
                if (commit) child.commit();
                else write(wal / ".triplebit-crash", "incomplete unpublished transaction");
                ::kill(::getpid(), SIGKILL);
            } catch (...) {
                ::_exit(2);
            }
            ::_exit(3);
        }
        int status = 0;
        require(::waitpid(pid, &status, 0) == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
                "worker reached the crash point");
        require(Store::open(path).size() == (commit ? 2U : 1U), "reader recovers only published transactions");
    }

    std::vector<std::pair<std::filesystem::path, std::string>> committed;
    for (const auto& entry : std::filesystem::directory_iterator(wal)) {
        if (entry.path().extension() == ".txn") committed.emplace_back(entry.path(), read(entry.path()));
    }
    require(committed.size() == 2, "one segment per committed transaction");
    auto corrupted = committed.front().second;
    corrupted.back() ^= 1;
    write(committed.front().first, corrupted);
    require_error([&] { Store::open(path); }, "corrupt published transaction fails recovery");
    write(committed.front().first, committed.front().second);
    Store::checkpoint(path);
    require(read(path) != before && Store::open_disk(path, 65536).size() == 2, "checkpoint materializes the WAL");
    for (const auto& [segment, bytes] : committed) write(segment, bytes);
    require(Store::open(path).size() == 2, "stale WAL is ignored after a crash before checkpoint cleanup");
    std::istringstream after_checkpoint("<urn:d> <urn:r> <urn:e> .");
    require(Store::edit_snapshot(path, after_checkpoint, Store::Edit::Insert) == 1 &&
            Store::open_disk(path, 1024 * 1024).size() == 3, "new WAL generation continues after recovery");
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
    require(good.starts_with("TRIPLEBIT\x04"), "new snapshot signature");
    require(good == read(copy), "snapshot round trip is deterministic");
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
         << "<urn:hub> <urn:r> <http://example.org/node/17> .\n";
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
    const auto point = parse("SELECT ?o { <http://example.org/node/17> <urn:p> ?o }");
    const auto profile = disk.profile(point, [](const auto&) {}, 8);
    require(profile.workers == 1 && profile.output_rows == 1 &&
            profile.plan.patterns[0].so_chunks == 1 && profile.patterns[0].probe.disk_reads == 1,
            "a point lookup reads one candidate chunk on the calling thread");
    const auto reused = disk.profile(parse(
        "SELECT ?y { ?s <urn:p> ?x . ?s <urn:p> ?y } LIMIT 20"), [](const auto&) {});
    require(reused.output_rows == 20 && reused.patterns[1].probe.disk_hits != 0,
            "an indexed join reuses a chunk across repeated probes");
    require_error([&] {
        disk.select(parse("SELECT DISTINCT ?s { ?s <urn:p> ?o }"), [](const auto&) {});
    }, "oversized DISTINCT is rejected under the configured budget");
    require(disk.ask(parse("ASK { ?s <urn:p> <urn:hub> }")), "disk ASK stops on existence");
    const auto minimum_budget = Store::open_disk(path, 65536);
    require(run(minimum_budget, parse("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?o }")) ==
            Rows{{"\"9000\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},
            "disk COUNT streams under the minimum memory budget");
    require_error([&] {
        minimum_budget.select(parse("SELECT ?s { ?s <urn:p> ?o } ORDER BY ?s"), [](const auto&) {});
    }, "disk sorting reports budget exhaustion");
    disk.save(copy);
    require(read(path) == read(copy), "a disk store can copy its pinned snapshot");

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

}  // namespace

int main() {
    try {
        semantics();
        diagnostics();
        predicate_matrix();
        high_degree_star();
        parallel_scan();
        parallel_joins();
        differential();
        sparql_algebra();
        paths_and_named_graphs();
        sparql_updates();
        snapshot_versions();
        snapshot();
        disk_queries();
        fitted_chunks();
        edits();
        transactions_and_recovery();
        std::cout << "TripleBit engine tests passed\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
