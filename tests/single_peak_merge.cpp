#include <triplebit.hpp>
#include <algorithm>
#include <filesystem>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy = triplebit::QueryPlan::Strategy;
using Rows = std::vector<std::vector<std::string>>;
using Degrees = std::map<unsigned, unsigned>;
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE
    true;
#else
    false;
#endif
const std::string p = "<urn:spm:p>", q = "<urn:spm:q>";
void need(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
Query parse(const std::string& text) { std::istringstream in(text); return triplebit::parse_query(in); }
std::string iri(char kind, unsigned i, unsigned j = 0) {
    return "<urn:spm:" + std::string(1, kind) + ":" + std::to_string(i) + ":" + std::to_string(j) + ">";
}
std::string triple(const std::string& s, const std::string& pred, const std::string& o) {
    return s + " " + pred + " " + o + " .\n";
}
Rows bag(Rows rows) { std::sort(rows.begin(), rows.end()); return rows; }
std::string pattern(bool object, const char* free, const std::string& pred) {
    return object ? std::string(free) + " " + pred + " ?h . " : "?h " + pred + " " + free + " . ";
}
struct Fixture {
    std::string data, body;
    Rows expected;
    Fixture(const Degrees& left, const Degrees& right, bool lo, bool ro) {
        body = "{ " + pattern(lo, "?l", p) + pattern(ro, "?r", q) + "}";
        for (const auto& [key, n] : left) {
            for (unsigned i = 0; i < n; ++i) {
                const auto hub = iri('h', key), leaf = iri('l', key, i);
                data += lo ? triple(leaf, p, hub) : triple(hub, p, leaf);
                if (auto at = right.find(key); at != right.end())
                    for (unsigned j = 0; j < at->second; ++j) expected.push_back({leaf, iri('r', key, j)});
            }
        }
        for (const auto& [key, n] : right)
            for (unsigned j = 0; j < n; ++j) {
                const auto hub = iri('h', key), leaf = iri('r', key, j);
                data += ro ? triple(leaf, q, hub) : triple(hub, q, leaf);
            }
        expected = bag(std::move(expected));
    }
    std::string sql() const { return "SELECT ?l ?r WHERE " + body; }
};
Degrees singles(unsigned start, unsigned n) {
    Degrees out;
    for (unsigned i = 0; i < n; ++i) out[start + i] = 1;
    return out;
}
Degrees peak(unsigned start, unsigned n, unsigned heavy) {
    auto out = singles(start + 1, n - heavy);
    out[start] = heavy;
    return out;
}
std::uint64_t digest(const Rows& sorted) {
    std::uint64_t h = 14695981039346656037ULL;
    const auto add = [&](unsigned char c) { h ^= c; h *= 1099511628211ULL; };
    for (const auto& row : sorted) {
        for (const auto& cell : row) {
            for (unsigned char c : cell) add(c);
            add(0);
        }
        add(255);
    }
    return h;
}
void exact(const std::string& label, const Store& graph, const Fixture& fixture, Strategy route, unsigned workers = 1) {
    const auto query = parse(fixture.sql());
    const auto plan = graph.explain(query, workers);
    need(plan.strategy == route, "explain natural route");
    Rows rows;
    auto emit = [&](const Store::Row& r) { rows.emplace_back(r.begin(), r.end()); };
    const auto profile = graph.profile(query, emit, workers);
    need(profile.plan.strategy == route && profile.actual_strategy == route, "profile natural route");
    const auto sorted = bag(std::move(rows));
    need(sorted == fixture.expected && profile.output_rows == fixture.expected.size(), "exact profile bag");
    if (route == Strategy::MergeJoin)
        need(profile.merge_peak_buffer_rows <= 4096, "existing bounded merge group payload");
    rows.clear();
    graph.select_parallel(query, emit, workers);
    need(bag(std::move(rows)) == fixture.expected, "exact ordinary bag");
    rows.clear();
    const auto runtime = graph.profile_runtime(query, emit, workers);
    need(runtime.actual_strategy == route && bag(std::move(rows)) == fixture.expected, "exact runtime bag");
    rows.clear();
    const auto oracle = graph.profile_join(query, Store::JoinAlgorithm::Indexed, emit);
    const auto oracle_sorted = bag(std::move(rows));
    need(oracle.actual_strategy == Strategy::IndexedJoin && oracle_sorted == fixture.expected, "forced indexed oracle");
    std::cout << "SPM_CASE " << label << " plan=" << unsigned(plan.strategy)
              << " actual=" << unsigned(profile.actual_strategy)
              << " rows=" << sorted.size() << " hash=" << digest(sorted)
              << " oracle=" << unsigned(oracle.actual_strategy) << " oracle_rows=" << oracle_sorted.size()
              << " oracle_hash=" << digest(oracle_sorted)
              << " analyzed=" << bool(plan.estimated_join)
              << " streamed_groups=" << profile.merge_streamed_groups
              << " streamed_rows=" << profile.merge_streamed_rows
              << " peak_buffer=" << profile.merge_peak_buffer_rows << '\n';
}
struct Scratch {
    std::filesystem::path dir = std::filesystem::temp_directory_path() / ("triplebit-spm-" + std::to_string(getpid()));
    Scratch() { need(std::filesystem::create_directory(dir), "fresh scratch"); }
    ~Scratch() { std::error_code ec; std::filesystem::remove_all(dir, ec); }
    Store open(const Fixture& f, const char* name) {
        std::istringstream in(f.data);
        auto file = dir / name;
        Store::build(in).save(file);
        need(Store::analyze(file) == 2, "analyzed two predicates");
        return Store::open(file);
    }
};
void scoped_controls(const Store& graph, const Fixture& f) {
    const auto sql = f.sql();
    for (const auto& suffix : {" LIMIT 10", " OFFSET 2", " LIMIT 0"}) {
        auto query = parse(sql + suffix);
        const auto plan = graph.explain(query);
        need(plan.strategy == (query.limit == 0 ? Strategy::Empty : Strategy::IndexedJoin), "window old route");
        Rows got;
        const auto profile = graph.profile(query, [&](const Store::Row& r) { got.emplace_back(r.begin(), r.end()); });
        need(profile.actual_strategy == plan.strategy, "window profile old route");
        const auto expected_count = query.limit ? std::min<std::uint64_t>(*query.limit, f.expected.size()) : f.expected.size() - 2;
        need(got.size() == expected_count, "window count");
        for (const auto& row : got)
            need(std::binary_search(f.expected.begin(), f.expected.end(), row), "window membership");
    }
    auto distinct = parse("SELECT DISTINCT ?l ?r WHERE " + f.body);
    need(graph.explain(distinct).strategy == Strategy::IndexedJoin, "distinct old route");
    auto ask = parse("ASK WHERE " + f.body);
    need(graph.explain(ask).strategy == Strategy::IndexedJoin && graph.ask(ask), "ask old route");
    auto ordered = parse(sql + " ORDER BY ?l ?r");
    need(graph.explain(ordered).strategy == Strategy::Algebra, "ordered barrier");
    Rows got;
    graph.select(ordered, [&](const Store::Row& r) { got.emplace_back(r.begin(), r.end()); });
    // RDF IRI sort keys are their lexical contents, not the serialized
    // brackets: e.g. urn:...:1 precedes urn:...:10, although the raw
    // N-Triples strings compare in the opposite order at the closing '>'.
    auto order_expected = f.expected;
    const auto iri_lexical = [](const std::string& term) {
        need(term.size() >= 2 && term.front() == '<' && term.back() == '>', "IRI-only order fixture");
        return std::string_view(term).substr(1, term.size() - 2);
    };
    std::sort(order_expected.begin(), order_expected.end(), [&](const auto& a, const auto& b) {
        need(a.size() == 2 && b.size() == 2, "two order keys");
        for (std::size_t i = 0; i < 2; ++i) {
            const auto comparison = iri_lexical(a[i]).compare(iri_lexical(b[i]));
            if (comparison != 0) return comparison < 0;
        }
        return false;
    });
    need(got.size() == f.expected.size() && bag(got) == f.expected, "ordered exact count and bag");
    need(got == order_expected, "ordered exact IRI lexical rows");
    std::cout << "SPM_ORDER rows=" << got.size() << " bag_hash=" << digest(bag(got))
              << " sequence_hash=" << digest(got) << '\n';
    // The smaller seed is strictly under 4096: worker >1 cannot take parallel
    // join here. This exercises the SPM worker gate, not machine pool size.
    exact("worker2", graph, f, Strategy::IndexedJoin, 2);
    // Nested SELECT stays behind the algebra boundary. It must yield exactly
    // the same bag, never accidentally promote its private basic root.
    auto nested = parse("SELECT ?l ?r WHERE { { " + sql + " } }");
    need(graph.explain(nested).strategy == Strategy::Algebra, "nested root remains algebra");
    got.clear();
    graph.select(nested, [&](const Store::Row& r) { got.emplace_back(r.begin(), r.end()); });
    need(bag(std::move(got)) == f.expected, "nested exact bag");
    auto absent = parse("SELECT ?l ?r WHERE { ?h <urn:spm:missing> ?l . ?h " + q + " ?r . }");
    need(graph.explain(absent).strategy == Strategy::Empty, "missing constant skipped");
    // Same fixed predicate, two leaves, exactly one shared slot: still old hot veto.
    auto same = parse("SELECT ?l ?r WHERE { " + pattern(false, "?l", q) + pattern(false, "?r", q) + "}");
    need(graph.explain(same).strategy == Strategy::IndexedJoin, "same predicate old route");
    std::stop_source stop;
    unsigned emitted = 0;
    bool cancelled = false;
    try { graph.select_parallel(parse(sql), [&](const Store::Row& r) {
        ++emitted;
        need(std::binary_search(f.expected.begin(), f.expected.end(), std::vector<std::string>(r.begin(), r.end())), "cancel prefix member");
        stop.request_stop();
    }, 1, stop.get_token()); }
    catch (const std::runtime_error& e) { cancelled = std::string(e.what()) == "query cancelled"; }
    need(cancelled && emitted == 1, "cancel without replay");
    emitted = 0;
    bool threw = false;
    try { graph.select(parse(sql), [&](const Store::Row&) { ++emitted; throw std::logic_error("consumer sentinel"); }); }
    catch (const std::logic_error& e) { threw = std::string(e.what()) == "consumer sentinel"; }
    need(threw && emitted == 1, "callback exception without replay");
}
void run() {
    Scratch scratch;
    constexpr auto admitted = enabled ? Strategy::MergeJoin : Strategy::IndexedJoin;
    for (bool lo : {false, true}) for (bool ro : {false, true}) {
        const Fixture f(singles(0, 3072), peak(0, 3072, 2049), lo, ro);
        const auto orientation = std::string("orient") + char('0' + lo) + char('0' + ro);
        auto st = scratch.open(f, orientation.c_str());
        exact(orientation, st, f, admitted);
        // Same data, reverse seed orientation and first pattern order are covered
        // by the independent fixture where the hot side is smaller.
        const Fixture reverse(peak(0, 3072, 2049), singles(0, 3073), lo, ro);
        const auto reversed = std::string("reverse") + char('0' + lo) + char('0' + ro);
        auto rev = scratch.open(reverse, reversed.c_str());
        exact(reversed, rev, reverse, admitted);
        if (!lo && !ro) {
            scoped_controls(st, f);
            auto disk = Store::open_disk(scratch.dir / "orient00", 16 * 1024 * 1024);
            exact("disk", disk, f, Strategy::IndexedJoin);
            // Immutable old Store retains valid statistics; update invalidates
            // the stats file for the new committed generation.
            std::istringstream remove(""), add(triple(iri('h', 9000), q, iri('r', 9000)));
            auto result = Store::update_snapshot(scratch.dir / "orient00", remove, add);
            need(result.inserted == 1 && result.deleted == 0, "stale statistics mutation receipt");
            auto newest = Store::open(scratch.dir / "orient00");
            need(!newest.explain(parse(f.sql())).estimated_join, "new generation rejects stale stats");
            exact("old-pin", st, f, admitted);
            exact("stale", newest, f, Strategy::MergeJoin);
            // Missing analysis retains row-ratio route.
            std::istringstream raw(f.data);
            exact("no-stats", Store::build(raw), f, Strategy::MergeJoin);
        }
    }
    const Fixture disjoint(singles(10000, 3072), peak(0, 3072, 2049), false, true);
    exact("disjoint", scratch.open(disjoint, "disjoint"), disjoint, admitted);
    const Fixture tiny(singles(0, 8), peak(0, 3072, 2049), false, false);
    exact("tiny", scratch.open(tiny, "tiny"), tiny, Strategy::IndexedJoin);
    const Fixture balanced(singles(0, 3072), singles(0, 3072), true, true);
    exact("balanced", scratch.open(balanced, "balanced"), balanced, Strategy::MergeJoin);
    const Fixture both(peak(10000, 3072, 2049), peak(0, 3072, 2049), false, false);
    exact("both", scratch.open(both, "both"), both, Strategy::IndexedJoin);
    // Exact 2048 counterpart at a disjoint hub, 2049 hot hub: admitted
    // without materializing a multi-million-row cross product.
    const Fixture boundary(peak(10000, 3072, 2048), peak(0, 3072, 2049), true, false);
    exact("cap-boundary", scratch.open(boundary, "cap-boundary"), boundary, admitted);
    const Fixture no_hot(singles(0, 3072), peak(0, 3072, 2048), true, true);
    exact("cap-equal", scratch.open(no_hot, "cap-equal"), no_hot, Strategy::MergeJoin);
    std::cout << "SPM_SCOPE window distinct ask order nested absent predicate worker callback cancel PASS\n";
    std::cout << "SPM_NATIVE_CORRECTNESS_ONLY PASS feature=" << enabled << '\n';
}
} // namespace
int main() {
    try { run(); return 0; }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
