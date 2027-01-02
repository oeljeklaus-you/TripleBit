// Exact deterministic regression for the narrow eager factorized COUNT(*)
// path. No latency assertions; both admitted and rejected shapes use the
// ordinary public query/profile APIs and exact typed scalar expectations.
#include <triplebit.hpp>

#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <optional>
#include <random>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <system_error>
#include <vector>

namespace {
using triplebit::Dataset;
using triplebit::DatasetStore;
using triplebit::Query;
using triplebit::Store;
using Rows = std::vector<std::vector<std::string>>;
constexpr std::size_t memory = 1024 * 1024;
const std::string P = "<urn:p>", Q = "<urn:q>";
const std::string plain = "SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }";

void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}
struct Temp {
    std::filesystem::path dir;
    Temp() {
        const auto parent = std::filesystem::temp_directory_path();
        std::random_device random;
        for (unsigned attempt = 0; attempt < 16; ++attempt) {
            std::string name = "triplebit-star-count";
            for (unsigned i = 0; i < 4; ++i) name += "-" + std::to_string(random());
            auto candidate = parent / name;
            if (::mkdir(candidate.c_str(), 0700) == 0) {
                dir.swap(candidate);
                return;
            }
            const int error = errno;
            if (error != EEXIST)
                throw std::system_error(error, std::generic_category(), "mkdir scratch");
        }
        throw std::runtime_error("cannot create unique scratch directory");
    }
    Temp(const Temp&) = delete;
    Temp& operator=(const Temp&) = delete;
    ~Temp() { std::error_code error; std::filesystem::remove_all(dir, error); }
};
Query parse(const std::string& text) {
    std::istringstream input(text);
    return triplebit::parse_query(input);
}
Store build(const std::string& data) {
    std::istringstream input(data);
    return Store::build(input);
}
Rows integer(std::uint64_t n) {
    return {{"\"" + std::to_string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>"}};
}
bool marker(const triplebit::QueryPlan& plan) {
    return std::find(plan.operators.begin(), plan.operators.end(), "factorized-star-count") != plan.operators.end();
}
std::string triple(std::string s, std::string p, std::string o) { return s + " " + p + " " + o + " .\n"; }
std::string leaf(unsigned n) { return "<urn:leaf:" + std::to_string(n) + ">"; }

template<class Graph>
triplebit::QueryProfile check(const Graph& graph, const Query& query, std::uint64_t n, bool admitted,
                              std::optional<std::uint64_t> physical = {}, bool at_most = false) {
    Rows result;
    const auto profile = graph.profile(query, [&](const Store::Row& row) { result.emplace_back(row.begin(), row.end()); });
    const auto plan = graph.explain(query);
    require(result == integer(n) && profile.output_rows == 1, "exact typed COUNT result");
    require(marker(plan) == admitted && marker(profile.plan) == admitted, "factorized admission marker");
    require(profile.algebra.aggregate_input_rows == n && profile.algebra.aggregate_groups == 1,
            "exact logical global COUNT cardinality");
    if (admitted) {
        require(physical && profile.algebra.scans.opens == 2 &&
                (at_most ? profile.algebra.scans.rows <= *physical : profile.algebra.scans.rows == *physical) &&
                profile.algebra.scans.disk_reads == 0 && profile.algebra.scans.disk_hits == 0,
                "factorized input scans only");
        require(profile.bgp_rows == 0 && profile.algebra.count_batches == 0,
                "no logical BGP row or count-batch enumeration");
    }
    return profile;
}
#if defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK
constexpr bool bound_count_enabled = true;
#else
constexpr bool bound_count_enabled = false;
#endif
bool bound_marker(const triplebit::QueryPlan& plan) {
    return std::find(plan.operators.begin(), plan.operators.end(), "mandatory-count-sink") != plan.operators.end();
}
template<class Graph>
triplebit::QueryProfile check_bound(const Graph& graph, const Query& query, std::uint64_t n, bool eligible,
                                    std::optional<std::uint64_t> physical = {}, bool at_most = false) {
    const auto profile = check(graph, query, n, false);
    const auto admitted = bound_count_enabled && eligible;
    require(bound_marker(graph.explain(query)) == admitted && bound_marker(profile.plan) == admitted,
            "bound COUNT admission marker");
    if (admitted) {
        require(physical && profile.algebra.scans.opens == 2 &&
                (at_most ? profile.algebra.scans.rows <= *physical : profile.algebra.scans.rows == *physical) &&
                profile.algebra.scans.disk_reads == 0 && profile.algebra.scans.disk_hits == 0,
                "bound COUNT factorized input scans only");
        require(profile.bgp_subplans == 0 && profile.bgp_rows == 0 && profile.algebra.count_batches == 0,
                "bound COUNT without BGP row or generic count-batch enumeration");
    }
    return profile;
}
void test() {
    const Temp temp;
    std::string source;
    for (unsigned i = 0; i < 128; ++i) {
        source += triple("<urn:hub>", P, leaf(i));
        source += triple("<urn:hub>", Q, leaf(i));
    }
    source += triple("<urn:hub>", P, leaf(0)); // duplicate RDF input
    auto graph = build(source);
    require(graph.size() == 256, "fixture RDF set cardinality");
    const auto query = parse(plain);
    require(query.group && query.projection == std::vector<std::string>{"n"} &&
            query.aggregates.size() == 1 && query.aggregates.front().hidden &&
            query.select_expressions.size() == 1, "actual parser lowered COUNT shape");
    check(graph, query, 16384, true, 256);
    check(graph, parse("SELECT (COUNT(*) AS ?renamed) { ?h <urn:p> ?a . ?h <urn:q> ?b }"), 16384, true, 256);
    Rows selected;
    graph.select(query, [&](const Store::Row& row) { selected.emplace_back(row.begin(), row.end()); });
    require(selected == integer(16384), "ordinary select exact count");

    Query direct; // public C++ direct Query form, independent of parser lowering
    direct.projection = {"n"};
    direct.patterns = {{{true,"h"},{false,P},{true,"a"}},{{true,"h"},{false,Q},{true,"b"}}};
    Query::Aggregate aggregate{}; aggregate.kind = Query::Aggregate::Kind::Count;
    aggregate.star = true; aggregate.alias = "n"; direct.aggregates.push_back(aggregate);
    check(graph, direct, 16384, true, 256);

    const auto filtered = check(graph, parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b FILTER(?a=?b) }"),
                                128, false);
    require(filtered.algebra.scans.rows == 256 && filtered.bgp_rows == 16384 && filtered.algebra.count_batches == 2,
            "filter fallback still evaluates its logical solutions");
    const auto expression = check(graph, parse("SELECT (COUNT(*)+0 AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }"), 16384, false);
    require(expression.bgp_rows == 16384 && expression.algebra.count_batches == 256, "expression fallback logical work");
    check(graph, parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?a }"), 128, false);
    const auto bound = parse("SELECT (COUNT(?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }");
    check_bound(graph, bound, 16384, true, 256);
    check_bound(graph, parse("SELECT (COUNT(?b) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }"), 16384, true, 256);
    check_bound(graph, parse("SELECT (COUNT(?h) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }"), 16384, true, 256);
    selected.clear();
    graph.select(bound, [&](const Store::Row& row) { selected.emplace_back(row.begin(), row.end()); });
    require(selected == integer(16384), "ordinary select exact bound COUNT");
    auto direct_bound = direct;
    direct_bound.aggregates.front().star = false;
    direct_bound.aggregates.front().expression.term = {true, "a"};
    check_bound(graph, direct_bound, 16384, true, 256);
    check_bound(graph, parse("SELECT (COUNT(?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b FILTER(?a=?b) }"), 128, false);
    const auto distinct_bound = parse("SELECT (COUNT(DISTINCT ?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }");
    Rows distinct_rows;
    const auto distinct_profile = graph.profile(distinct_bound, [&](const Store::Row& row) {
        distinct_rows.emplace_back(row.begin(), row.end());
    });
    const auto distinct_plan = graph.explain(distinct_bound);
    require(distinct_rows == integer(128) && distinct_profile.output_rows == 1 &&
            distinct_profile.algebra.aggregate_input_rows == 16384 &&
            distinct_profile.algebra.aggregate_groups == 1 &&
            !marker(distinct_plan) && !marker(distinct_profile.plan) &&
            !bound_marker(distinct_plan) && !bound_marker(distinct_profile.plan),
            "distinct bound COUNT keeps whole logical input and exact distinct scalar");
    check_bound(graph, parse("SELECT (COUNT(?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?a }"), 128, false);
    check_bound(graph, parse("SELECT (COUNT(?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b } LIMIT 1"), 16384, false);
    Rows worker_rows;
    const auto worker_profile = graph.profile(bound, [&](const Store::Row& row) {
        worker_rows.emplace_back(row.begin(), row.end());
    }, 2);
    require(worker_rows == integer(16384) && !bound_marker(worker_profile.plan),
            "multiworker bound COUNT stays generic");
    check_bound(build(triple("<urn:h>", P, leaf(0)) + triple("<urn:h>", Q, leaf(1))), bound, 1, false);
    Rows detail_rows;
    const Dataset local_dataset(graph);
    const auto detailed = local_dataset.profile(bound, [&](const Store::Row& row) {
        detail_rows.emplace_back(row.begin(), row.end());
    }, 1, {}, true);
    require(detail_rows == integer(16384) && !bound_marker(detailed.plan),
            "operator-detail profiling stays generic");
    std::string unbalanced;
    for (unsigned i = 0; i < 128; ++i) unbalanced += triple("<urn:hub:a>", P, leaf(i));
    for (unsigned i = 0; i < 2048; ++i) unbalanced += triple("<urn:hub:b>", Q, leaf(i));
    check_bound(build(unbalanced), bound, 0, false); // exact exclusion at ratio 16
    check(graph, parse("SELECT (COUNT(DISTINCT *) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }"), 16384, false);
    check(graph, parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b } LIMIT 1"), 16384, false);

    // Mixed SO/OS, three distinct hubs and a nonuniform degree product.
    std::string mixed;
    const unsigned degrees[][2] = {{64,65},{64,64},{3,2}};
    for (unsigned i = 0; i < 3; ++i) {
        const auto hub = "<urn:hub:" + std::to_string(i) + ">";
        for (unsigned j = 0; j < degrees[i][0]; ++j) mixed += triple(hub, P, leaf(j));
        for (unsigned j = 0; j < degrees[i][1]; ++j) mixed += triple(leaf(j), Q, hub);
    }
    const auto oriented = build(mixed);
    const auto mixed_count = 64U*65U + 64U*64U + 3U*2U;
    check(oriented, parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?b <urn:q> ?h }"), mixed_count, true, 262);
    check(oriented, parse("SELECT (COUNT(*) AS ?n) { ?b <urn:q> ?h . ?h <urn:p> ?a }"), mixed_count, true, 262);
    check_bound(oriented, parse("SELECT (COUNT(?a) AS ?n) { ?h <urn:p> ?a . ?b <urn:q> ?h }"), mixed_count, true, 262);
    check_bound(oriented, parse("SELECT (COUNT(?h) AS ?n) { ?b <urn:q> ?h . ?h <urn:p> ?a }"), mixed_count, true, 262);
    std::string both_reverse, lexical;
    for (unsigned i = 0; i < 128; ++i) {
        both_reverse += triple(leaf(i), P, "<urn:h>") + triple(leaf(i), Q, "<urn:h>");
        lexical += triple("<urn:h>", P, i == 0 ? "\"hello\"@en" : leaf(i));
        lexical += triple("<urn:h>", Q, leaf(i));
    }
    check_bound(build(both_reverse), parse("SELECT (COUNT(?a) AS ?n) { ?a <urn:p> ?h . ?b <urn:q> ?h }"), 16384, true, 256);
    check_bound(build(lexical), bound, 16384, true, 256);
    std::string disjoint;
    for (unsigned i = 0; i < 128; ++i) {
        disjoint += triple("<urn:hub:a>", P, leaf(i));
        disjoint += triple("<urn:hub:b>", Q, leaf(i));
    }
    check(build(disjoint), query, 0, true, 256, true);
    check_bound(build(disjoint), bound, 0, true, 256, true);
    // Actual managed graph views always expose a dataset blank namespace;
    // even ground input is intentionally ineligible.
    const auto managed = temp.dir / "managed";
    DatasetStore::create(managed, Dataset(graph));
    check(DatasetStore::open_graph(managed, ""), query, 16384, false);
    Dataset named(graph);
    named.add_graph("<urn:g>", graph);
    check(named, parse("SELECT (COUNT(*) AS ?n) { GRAPH <urn:g> { ?h <urn:p> ?a . ?h <urn:q> ?b } }"), 16384, false);
    check_bound(DatasetStore::open_graph(managed, ""), bound, 16384, false);
    check_bound(named, parse("SELECT (COUNT(?a) AS ?n) { GRAPH <urn:g> { ?h <urn:p> ?a . ?h <urn:q> ?b } }"), 16384, false);

    // Standalone eager live-WAL replay remains safe after rebuilding SO/OS;
    // a disk overlay and post-checkpoint disk graph still must fall back.
    const auto snapshot = temp.dir / "eager.tb";
    graph.save(snapshot);
    std::istringstream inserts(
        triple("<urn:hub>",P,leaf(128))+triple("<urn:hub>",P,leaf(129))+
        triple("<urn:hub>",Q,leaf(128))+triple("<urn:hub>",Q,leaf(129))+triple("<urn:hub>",Q,leaf(130)));
    std::istringstream deletes(triple("<urn:hub>",P,leaf(0))+triple("<urn:hub>",Q,leaf(0))+
                               triple("<urn:hub>",Q,leaf(1)));
    Store::edit_snapshot(snapshot, inserts, Store::Edit::Insert);
    Store::edit_snapshot(snapshot, deletes, Store::Edit::Delete);
    check(Store::open(snapshot), query, 16641, true, 258);
    check(Store::open_disk(snapshot, memory), query, 16641, false);
    check_bound(Store::open(snapshot), bound, 16641, true, 258);
    check_bound(Store::open_disk(snapshot, memory), bound, 16641, false);
    Store::checkpoint(snapshot, memory);
    check(Store::open(snapshot), query, 16641, true, 258);
    check(Store::open_disk(snapshot, memory), query, 16641, false);
    check_bound(Store::open(snapshot), bound, 16641, true, 258);
    check_bound(Store::open_disk(snapshot, memory), bound, 16641, false);
    std::stop_source stop; stop.request_stop();
    bool cancelled = false; unsigned emitted = 0;
    try { graph.profile(query, [&](const Store::Row&) { ++emitted; }, 1, stop.get_token()); }
    catch (const std::runtime_error& error) { cancelled = std::string_view(error.what()) == "query cancelled"; }
    require(cancelled && emitted == 0, "cancelled COUNT emits no result");
    cancelled = false;
    try { graph.profile(bound, [&](const Store::Row&) { ++emitted; }, 1, stop.get_token()); }
    catch (const std::runtime_error& error) { cancelled = std::string_view(error.what()) == "query cancelled"; }
    require(cancelled && emitted == 0, "cancelled bound COUNT emits no result");
    check_bound(graph, bound, 16384, true, 256);
    check(graph, query, 16384, true, 256);
}
} // namespace

int main() try {
    test();
    std::cout << "Eager factorized star COUNT regression passed\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
