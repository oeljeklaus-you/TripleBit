#include <triplebit.hpp>
#include "query/rank_test.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdlib.h>  // POSIX mkdtemp declaration
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <unistd.h>  // mkdtemp on macOS, as in the native contention/recovery tests

namespace {
using namespace triplebit;
using Status = PersonalizedRankResult::Status;

void require(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}
template<class Action> void reject(Action action, const char* reason) {
    try { action(); } catch (const std::exception&) { return; }
    throw std::runtime_error(reason);
}
Store build(std::string_view nt) {
    std::istringstream source{std::string(nt)};
    return Store::build(source);
}
struct Temporary {
    std::filesystem::path path;
    Temporary() {
        auto name = (std::filesystem::temp_directory_path() / "triplebit-rank-XXXXXX").string();
        if (!::mkdtemp(name.data())) throw std::runtime_error("create rank test directory");
        path = name;
    }
    ~Temporary() { std::error_code ignored; std::filesystem::remove_all(path, ignored); }
};

thread_local std::stop_source* cancel_rank = nullptr;
thread_local triplebit::detail::RankStage cancel_stage = triplebit::detail::RankStage::Scan;
thread_local unsigned observed_stage = 0;
void cancel_rank_hook(triplebit::detail::RankStage stage) {
    if (stage == cancel_stage && ++observed_stage == 2) cancel_rank->request_stop();
}
struct RankCancellationProbe {
    std::stop_source source;
    RankCancellationProbe(triplebit::detail::RankStage stage) {
        cancel_rank = &source;
        cancel_stage = stage;
        observed_stage = 0;
        triplebit::detail::rank_test_hook = cancel_rank_hook;
    }
    ~RankCancellationProbe() {
        triplebit::detail::rank_test_hook = nullptr;
        cancel_rank = nullptr;
    }
};

const std::string fixture =
    "<urn:A> <urn:p> <urn:B> .\n"
    "<urn:A> <urn:p> <urn:B> .\n" // exact duplicate is one RDF edge
    "<urn:A> <urn:q> <urn:B> .\n" // different predicate is another edge
    "<urn:A> <urn:p> <urn:C> .\n"
    "<urn:A> <urn:p> <urn:A> .\n"
    "<urn:A> <urn:p> \"leaf\" .\n"
    "<urn:A> <urn:p> _:blank .\n"
    "<urn:B> <urn:p> <urn:D> .\n"
    "<urn:B> <urn:q> <urn:C> .\n"
    "<urn:C> <urn:p> <urn:B> .\n"
    "<urn:D> <urn:p> <urn:A> .\n" // hop-2 boundary: never expanded
    "<urn:E> <urn:p> <urn:B> .\n" // incoming only; not followed
    "<urn:A> <urn:unselected> <urn:X> .\n"
    "<urn:Y> <urn:p> <urn:incoming> .\n"
    "<urn:Y> <urn:predicate-only> <urn:Z> .\n";

PersonalizedRankOptions options() {
    PersonalizedRankOptions opts;
    opts.predicates = {"<urn:q>", "<urn:p>"};
    opts.max_hops = 2;
    opts.iterations = 17;
    return opts;
}
void same(const PersonalizedRankResult& a, const PersonalizedRankResult& b) {
    require(a.status == b.status && a.seed == b.seed && a.graph == b.graph &&
            a.predicates == b.predicates && a.max_hops == b.max_hops &&
            a.examined_edges == b.examined_edges && a.transition_edges == b.transition_edges &&
            a.discovered_nodes == b.discovered_nodes && a.expanded_nodes == b.expanded_nodes &&
            a.iterations == b.iterations && a.total_mass == b.total_mass && a.ranks.size() == b.ranks.size(),
            "rank result counters or mass mismatch across views");
    for (std::size_t i = 0; i < a.ranks.size(); ++i)
        require(a.ranks[i].iri == b.ranks[i].iri && a.ranks[i].hop == b.ranks[i].hop &&
                a.ranks[i].score == b.ranks[i].score, "rank results differ across dictionary/storage order");
}
void no_partial(const PersonalizedRankResult& result, Status status) {
    require(result.status == status && result.ranks.empty() && result.iterations == 0 && result.total_mass == 0,
            "incomplete rank must not return scores or iterations");
}
std::array<double, 4> dense_oracle(std::size_t iterations) {
    // Independent row-stochastic dense matrix, hand-derived from fixture.
    // Seed A. D is outside the expanded region and redirects to A.
    const std::array<std::array<double, 4>, 4> transition{{
        {{0.25, 0.5, 0.25, 0.0}},
        {{0.0, 0.0, 0.5, 0.5}},
        {{0.0, 1.0, 0.0, 0.0}},
        {{1.0, 0.0, 0.0, 0.0}}
    }};
    std::array<double, 4> score{1, 0, 0, 0};
    for (std::size_t i = 0; i < iterations; ++i) {
        std::array<double, 4> next{};
        for (std::size_t j = 0; j < 4; ++j) {
            for (std::size_t k = 0; k < 4; ++k) next[j] += score[k] * transition[k][j];
            next[j] = 0.85 * next[j] + (j == 0 ? 0.15 : 0.0);
        }
        score = next;
    }
    return score;
}
void oracle(const PersonalizedRankResult& result, std::size_t iterations) {
    require(result.status == Status::Complete && result.examined_edges == 9 && result.transition_edges == 7 &&
            result.discovered_nodes == 4 && result.expanded_nodes == 3 && result.iterations == iterations &&
            result.ranks.size() == 4 && std::abs(result.total_mass - 1.0) < 1e-12,
            "closed bounded fixture counts or mass");
    const auto expected = dense_oracle(iterations);
    const std::array<std::string, 4> labels{"<urn:A>", "<urn:B>", "<urn:C>", "<urn:D>"};
    const std::array<std::size_t, 4> hops{0, 1, 1, 2};
    for (const auto& node : result.ranks) {
        const auto i = std::find(labels.begin(), labels.end(), node.iri) - labels.begin();
        require(i < 4 && node.hop == hops[i] && std::abs(node.score - expected[i]) < 1e-12,
                "rank disagrees with independent dense matrix");
    }
    require(std::is_sorted(result.ranks.begin(), result.ranks.end(), [](const auto& a, const auto& b) {
        return a.score > b.score || (a.score == b.score && a.iri < b.iri);
    }), "rank rows not sorted");
}
} // namespace

int main() try {
    Temporary tmp;
    const auto path = tmp.path / "data";
    Dataset initial(build(fixture));
    initial.add_graph("<urn:named>", build("<urn:A> <urn:p> <urn:N> ."));
    DatasetStore::create(path, initial);
    const auto eager = DatasetStore::open(path);
    const auto [disk, version] = DatasetStore::open_versioned_disk(path, 1024 * 1024);
    auto opts = options();
    opts.max_edges = 9; // exact cap with no more eligible scanned rows
    auto a = eager.personalized_rank("<urn:A>", opts);
    auto b = disk.personalized_rank("<urn:A>", opts);
    same(a, b);
    oracle(a, opts.iterations);
    opts.iterations = 1;
    oracle(eager.personalized_rank("<urn:A>", opts), 1);
    const auto one = eager.personalized_rank("<urn:A>", opts);
    require(one.ranks.front().iri == "<urn:B>" && std::abs(one.ranks.front().score - 0.425) < 1e-12,
            "one iteration includes duplicate predicate arcs and self-loop");
    auto top = opts; top.top_k = 1;
    const auto window = disk.personalized_rank("<urn:A>", top);
    require(window.ranks.size() == 1 && window.ranks.front().iri == one.ranks.front().iri &&
            window.total_mass == one.total_mass, "top-k mass describes complete graph");
    auto boundary = opts; boundary.max_hops = 1;
    const auto local = disk.personalized_rank("<urn:A>", boundary);
    require(local.examined_edges == 6 && local.transition_edges == 4 && local.discovered_nodes == 3 &&
            local.expanded_nodes == 1 && std::abs(local.total_mass - 1.0) < 1e-12,
            "boundary vertices are dangling, not further expanded");
    auto edge_cap = opts; edge_cap.max_edges = 8;
    const auto clipped = disk.personalized_rank("<urn:A>", edge_cap);
    no_partial(clipped, Status::EdgeLimit);
    require(clipped.examined_edges == 8, "lookahead does not exceed reported edge budget");
    no_partial(eager.personalized_rank("<urn:A>", edge_cap), Status::EdgeLimit);
    auto node_cap = opts; node_cap.max_nodes = 3;
    no_partial(disk.personalized_rank("<urn:A>", node_cap), Status::NodeLimit);
    no_partial(eager.personalized_rank("<urn:A>", node_cap), Status::NodeLimit);
    for (const auto& seed : {"<urn:absent>", "<urn:predicate-only>"}) {
        no_partial(disk.personalized_rank(seed, opts), Status::UnknownSeed);
        no_partial(eager.personalized_rank(seed, opts), Status::UnknownSeed);
    }
    const auto dangling = disk.personalized_rank("<urn:incoming>", opts);
    require(dangling.status == Status::Complete && dangling.examined_edges == 0 &&
            dangling.ranks.size() == 1 && dangling.ranks.front().score == 1.0,
            "existing incoming-only seed with no outgoing transition ranks itself");
    auto none = opts; none.predicates = {"<urn:absent-predicate>"};
    same(disk.personalized_rank("<urn:A>", none), eager.personalized_rank("<urn:A>", none));
    require(disk.personalized_rank("<urn:A>", none).ranks.size() == 1,
            "missing allowed predicate never widens to wildcard");
    auto named = opts; named.graph = "<urn:named>";
    const auto n = disk.personalized_rank("<urn:A>", named);
    same(n, eager.personalized_rank("<urn:A>", named));
    require(n.ranks.size() == 2 && n.examined_edges == 1 && n.graph == named.graph &&
            std::any_of(n.ranks.begin(), n.ranks.end(), [](const auto& item) { return item.iri == "<urn:N>"; }),
            "rank is confined to exactly one named graph");
    auto missing = opts; missing.graph = "<urn:missing>";
    reject([&] { disk.personalized_rank("<urn:A>", missing); }, "unknown graph must fail");
    auto invalid = opts; invalid.predicates.clear();
    reject([&] { disk.personalized_rank("<urn:A>", invalid); }, "explicit predicate filter required");
    invalid.predicates = {"<urn:p>", "<urn:p>"};
    reject([&] { disk.personalized_rank("<urn:A>", invalid); }, "duplicate predicates must fail");
    invalid = opts; invalid.max_nodes = 4097;
    reject([&] { disk.personalized_rank("<urn:A>", invalid); }, "node cap must be checked");
    invalid = opts; invalid.iterations = 0;
    reject([&] { disk.personalized_rank("<urn:A>", invalid); }, "zero iterations must fail");
    reject([&] { disk.personalized_rank("_:blank", opts); }, "blank seed must fail");
    std::stop_source stopped; stopped.request_stop();
    reject([&] { disk.personalized_rank("<urn:A>", opts, stopped.get_token()); }, "cancelled operation must fail");
    reject([&] { eager.personalized_rank("<urn:A>", opts, stopped.get_token()); }, "cancelled eager operation must fail");

    for (const auto stage : {triplebit::detail::RankStage::Scan, triplebit::detail::RankStage::Iteration}) {
        RankCancellationProbe probe(stage);
        reject([&] { disk.personalized_rank("<urn:A>", options(), probe.source.get_token()); },
               "mid-operation scan/iteration cancellation failed");
        require(observed_stage == 2 && probe.source.stop_requested(), "rank did not reach cancellation boundary");
    }

    // Tie by IRI contents, not angle-bracket token ordering.
    const Dataset tied(build("<urn:s> <urn:p> <urn:x1> .\n<urn:s> <urn:p> <urn:x10> ."));
    const auto tie = tied.personalized_rank("<urn:s>", opts);
    require(tie.ranks.size() == 3 && tie.ranks[0].iri == "<urn:x1>" &&
            tie.ranks[1].iri == "<urn:x10>" && tie.ranks[0].score == tie.ranks[1].score,
            "equal rank ties use canonical IRI contents");

    // A committed WAL update changes the new view, never the old pinned
    // eager/disk generations. Exact equality survives compaction/checkpoint.
    auto tx = DatasetStore::begin(path);
    std::istringstream deletion("<urn:A> <urn:q> <urn:B> .");
    tx.apply("", deletion, Store::Edit::Delete);
    std::istringstream insertion("<urn:B> <urn:p> <urn:new> .");
    tx.apply("", insertion, Store::Edit::Insert);
    tx.commit();
    opts = options(); opts.max_edges = 10;
    const auto current = DatasetStore::open(path).personalized_rank("<urn:A>", opts);
    const auto [new_disk, new_version] = DatasetStore::open_versioned_disk(path, 1024 * 1024);
    same(current, new_disk.personalized_rank("<urn:A>", opts));
    require(version != new_version && current.discovered_nodes == 5 &&
            std::any_of(current.ranks.begin(), current.ranks.end(), [](const auto& item) { return item.iri == "<urn:new>"; }),
            "new WAL view must include changed rank graph");
    same(eager.personalized_rank("<urn:A>", opts), a);
    same(disk.personalized_rank("<urn:A>", opts), a);
    DatasetStore::checkpoint(path);
    same(current, DatasetStore::open(path).personalized_rank("<urn:A>", opts));
    same(current, DatasetStore::open_versioned_disk(path, 1024 * 1024).first.personalized_rank("<urn:A>", opts));

    // Both eager and disk reject oversize ignored literal terms (no hidden
    // allocation or unchecked lexical payload); the exact allowed cap works.
    for (const std::size_t size : {std::size_t{4096}, std::size_t{4097}}) {
        const auto term_path = tmp.path / ("term-" + std::to_string(size));
        Dataset terms(build("<urn:A> <urn:p> \"" + std::string(size - 2, 't') + "\" ."));
        DatasetStore::create(term_path, terms);
        const auto e = DatasetStore::open(term_path).personalized_rank("<urn:A>", opts);
        const auto d = DatasetStore::open_versioned_disk(term_path, 1024 * 1024).first.personalized_rank("<urn:A>", opts);
        if (size == 4096) {
            require(e.status == Status::Complete && e.ranks.size() == 1 && e.examined_edges == 1 && !e.transition_edges,
                    "exact lexical byte cap must permit ignored literal");
            same(e, d);
        } else {
            no_partial(e, Status::TermLimit);
            no_partial(d, Status::TermLimit);
        }
    }
    std::ostringstream huge;
    for (unsigned i = 0; i < 300; ++i)
        huge << "<urn:A> <urn:p> <urn:" << std::string(4080, 'x') << i << "> .\n";
    const Dataset labels(build(huge.str()));
    auto label_opts = options();
    label_opts.max_hops = 1;
    no_partial(labels.personalized_rank("<urn:A>", label_opts), Status::LabelLimit);
    const auto label_path = tmp.path / "labels";
    DatasetStore::create(label_path, labels);
    no_partial(DatasetStore::open_versioned_disk(label_path, 4 * 1024 * 1024).first.personalized_rank("<urn:A>", label_opts),
               Status::LabelLimit);

    std::cout << "Bounded personalized rank: dense oracle, exact eager/disk pin+WAL replay, scopes, caps, cancellation verified\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
