#if defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK
#include "mandatory_count_dispatch.hpp"
#include "profile_clock.hpp"
#include "parallel/parallel_scan.hpp"
#include "query_functions.hpp"
#include "common/external_sort.hpp"
#include "rdf/rdf_value.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <limits>
#include <set>
#include <stdexcept>

namespace triplebit::detail {
namespace {
using Op = Query::Expression::Op;
using Memory = std::pmr::memory_resource;

// These private plan-description functions are exact c488 copies. Keep the
// full shape, including direct API Step group/branches and expression patterns,
// rather than assuming parser-only metadata for an admitted direct Query.
void describe(const Query::Group& group, QueryPlan& plan);

void describe_filter(const Query::Expression& filter, QueryPlan& plan) {
    if (filter.pattern) {
        plan.operators.emplace_back(filter.op == Op::NotExists ? "not-exists" : "exists");
        describe(*filter.pattern, plan);
    }
    for (const auto& child : filter.args) describe_filter(child, plan);
}

void describe(const Query::Group& group, QueryPlan& plan) {
    for (std::size_t i = 0; i < group.steps.size(); ++i) {
        const auto& step = group.steps[i];
        if (step.kind == Query::Step::Kind::Optional) plan.operators.emplace_back("left-join");
        else if (step.kind == Query::Step::Kind::Graph) plan.operators.emplace_back("named-graph");
        else if (step.kind == Query::Step::Kind::Union) plan.operators.emplace_back("union");
        else if (step.kind == Query::Step::Kind::Minus) plan.operators.emplace_back("minus");
        else if (step.kind == Query::Step::Kind::Subquery) {
            plan.operators.emplace_back("subquery");
            if (step.subquery->group) describe(*step.subquery->group, plan);
            for (const auto& item : step.subquery->group_expressions) describe_filter(item.expression, plan);
            for (const auto& aggregate : step.subquery->aggregates) describe_filter(aggregate.expression, plan);
            for (const auto& item : step.subquery->having) describe_filter(item, plan);
            for (const auto& item : step.subquery->select_expressions) describe_filter(item.expression, plan);
            for (const auto& item : step.subquery->order) describe_filter(item.expression, plan);
        }
        else if (step.kind == Query::Step::Kind::Values) plan.operators.emplace_back("values");
        else if (step.kind == Query::Step::Kind::Bind) {
            plan.operators.emplace_back("bind");
            describe_filter(step.assignment, plan);
        }
        else if (step.has_path()) plan.operators.emplace_back("property-path");
        else if (step.kind == Query::Step::Kind::Triple) {
            const auto first = i;
            while (i + 1 < group.steps.size() && group.steps[i + 1].kind == Query::Step::Kind::Triple &&
                   !group.steps[i + 1].has_path()) ++i;
            plan.operators.emplace_back(i == first ? "indexed-scan" : "basic-graph-pattern");
        }
        if (step.group) describe(*step.group, plan);
        for (const auto& branch : step.branches) describe(*branch, plan);
    }
    if (!group.filters.empty()) plan.operators.emplace_back("filter");
    for (const auto& filter : group.filters) describe_filter(filter, plan);
}

Text integer(std::uint64_t value, Memory* memory) {
    char bytes[32];
    const auto end = std::to_chars(bytes, bytes + sizeof(bytes), value).ptr;
    return literal(std::string_view(bytes, end), "integer", memory);
}

// The admitted scalar COUNT uses the exact original integer formatter and
// retains the original constructor member order/lifetimes, including
// unescape(separator) for direct Query API values. No DISTINCT use or
// per-solution lexical materialization is introduced. This local projection
// of Accumulator is deliberately confined to proven non-star, non-distinct COUNT.
class CountOnlyAccumulator {
public:
    CountOnlyAccumulator(const Query::Aggregate& spec, Memory* memory)
        : spec_(&spec), memory_(memory), distinct_(memory), exact_("0", memory),
          concatenated_(memory), separator_(unescape(spec.separator, memory)) {}
    void add_count(std::uint64_t n) { count_ += n; }
    Value finish() {
        if (failed_) return {};
        if (spec_->kind != Kind::Count) throw std::logic_error("mandatory count scalar invariant");
        return integer(count_, memory_);
    }
private:
    using Kind = Query::Aggregate::Kind;
    const Query::Aggregate* spec_;
    Memory* memory_;
    std::pmr::set<Text> distinct_;
    Text exact_;
    Text concatenated_;
    Text separator_;
    Value best_;
    std::uint64_t count_ = 0;
    long double total_ = 0;
    RdfKind promoted_ = RdfKind::Integer;
    bool failed_ = false;
};

bool plan_mandatory_count_sink(const Graph& graph, const Query& query) {
    if (query.aggregates.size() != 1) return false;
    const auto& aggregate = query.aggregates.front();
    const auto& argument = aggregate.expression;
    if (aggregate.kind != Query::Aggregate::Kind::Count || aggregate.star ||
        aggregate.distinct || aggregate.alias.empty() ||
        argument.op != Op::Term || !argument.term.variable || argument.term.text.empty() ||
        argument.term.text.starts_with('@') || !argument.args.empty() || argument.pattern) return false;
    if (graph.on_disk() || graph.has_dataset_blanks() ||
        query.form != Query::Form::Select || query.has_dataset_clause() ||
        query.distinct || query.limit || query.offset || !query.order.empty() ||
        !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values ||
        query.projection.size() != 1 ||
        (query.group ? query.group->steps.size() != 2 || !query.group->filters.empty() ||
                       query.group->has_anonymous : query.patterns.size() != 2)) return false;
    const bool direct = !aggregate.hidden && query.select_expressions.empty() &&
        !query.projection.front().starts_with('@') && query.projection.front() == aggregate.alias;
    const auto parsed = [&] {
        if (!aggregate.hidden || aggregate.alias != "@aggregate:0" ||
            query.select_expressions.size() != 1 ||
            query.projection.front().empty() || query.projection.front().starts_with('@')) return false;
        const auto& selected = query.select_expressions.front();
        const auto& expression = selected.expression;
        return selected.alias == query.projection.front() &&
            expression.op == Op::Term && expression.term.variable &&
            expression.term.text == aggregate.alias && expression.args.empty() &&
            !expression.pattern;
    }();
    if (!direct && !parsed) return false;

    // Observe the original patterns directly. For a flat Query, synthetic
    // Step defaults are Triple/no path; allocate the Group only after admission.
    if (query.group) {
        for (const auto& step : query.group->steps)
            if (step.kind != Query::Step::Kind::Triple || step.has_path()) return false;
    }
    const auto& first = query.group ? query.group->steps[0].pattern : query.patterns[0];
    const auto& second = query.group ? query.group->steps[1].pattern : query.patterns[1];
    const std::array patterns{&first, &second};
    if (first.predicate.text == second.predicate.text) return false;
    std::array<std::array<std::string_view, 2>, 2> endpoints{};
    bool necessarily_bound = false;
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const auto& [s, p, o] = *patterns[i];
        if (p.variable || p.text.size() < 2 || p.text.front() != '<' || p.text.back() != '>' ||
            p.text.find('\\') != std::string::npos || p.text.find('"') != std::string::npos ||
            !s.variable || !o.variable || s.text.empty() || o.text.empty() ||
            s.text.starts_with('@') || o.text.starts_with('@') || s.text == o.text) return false;
        endpoints[i] = {s.text, o.text};
        necessarily_bound |= argument.term.text == s.text || argument.term.text == o.text;
    }
    if (!necessarily_bound) return false;
    unsigned common = 0;
    for (auto a : endpoints[0])
        for (auto b : endpoints[1])
            if (a == b) ++common;
    if (common != 1) return false;

    // Exact resident input counts are used only to bound possible output.
    // No estimate is a result. Rejection does not begin a join.
    std::array<Id, 2> predicates{};
    std::array<std::uint64_t, 2> rows{};
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        predicates[i] = graph.lookup(patterns[i]->predicate.text);
        if (!predicates[i]) return false;
        rows[i] = graph.eager_count(0, predicates[i], 0);
        if (rows[i] < 128) return false;
    }
    if (predicates[0] == predicates[1]) return false;
    const auto smaller = std::min(rows[0], rows[1]);
    const auto larger = std::max(rows[0], rows[1]);
    return smaller >= 128 && larger / smaller < 16 &&
           larger <= std::numeric_limits<std::uint64_t>::max() / smaller;
}

std::uint64_t run_mandatory_count_sink(const Graph& graph, const Query::Group& root,
                                       QueryProfile::Scan* stats, std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    Query plan;
    plan.patterns.reserve(root.steps.size());
    for (const auto& step : root.steps) plan.patterns.push_back(step.pattern);
    // Default SELECT, no DISTINCT or LIMIT. Empty projection does not
    // collapse the bag and avoids all dictionary lookups at output.
    std::uint64_t count = 0;
    execute_basic(graph, plan, [&](const Store::Row& matched) {
        if (!matched.empty()) throw std::logic_error("mandatory count sink projection");
        if (count == std::numeric_limits<std::uint64_t>::max())
            throw std::overflow_error("mandatory count sink overflow");
        ++count;
        return false;
    }, stop, stats);
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    return count;
}

bool try_isolated_mandatory_count_sink(const Graph& graph, const Query& query,
        const std::function<void(const Store::Row&)>& emit, QueryPlan* plan,
        QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
        std::size_t workspace, std::size_t workers, bool operator_details) {
    // Top-level Graph ABI has no correlation; named.empty() makes scope empty.
    if (workers != 1 || operator_details || !named.empty() || graph.on_disk() || graph.has_dataset_blanks() ||
        (workspace && workspace != std::numeric_limits<std::size_t>::max()) ||
        graph.size() < 256) return false;
    // Measure selection only if admitted; a decline never mutates profile or plan.
    const auto selection_start = profile ? std::chrono::steady_clock::now()
                                         : std::chrono::steady_clock::time_point{};
    if (!plan_mandatory_count_sink(graph, query)) return false;
    // A parsed group already exists: preserve explicit earlier-path priority.
    // A flat admitted two-pattern, non-star COUNT is disjoint from both
    // existing fast paths (count_scan requires one step, star_count a star).
    if (query.group && plan_count_scan(graph, *query.group, query, workers)) return false;
    // plan_factorized_star_count requires aggregate.star; admission above
    // proved !star, so that earlier private route is necessarily absent.
    // Only now create the same public query function context. A decline
    // never constructs an extra context; ordinary execute_algebra owns it.
    QueryFunctions functions(graph, named);
    Query::Group basic;
    if (!query.group) {
        basic.steps.reserve(query.patterns.size());
        for (const auto& pattern : query.patterns) {
            Query::Step step;
            step.pattern = pattern;
            basic.steps.push_back(std::move(step));
        }
    }
    const auto& root = query.group ? *query.group : basic;
    if (profile) {
        const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now() - selection_start).count();
        profile->timing.phase_ns[static_cast<std::size_t>(Phase::Planning)] += elapsed;
        profile->timing.elapsed_ns += elapsed;
    }
    ProfileClock clock(profile);
    auto planning = clock.measure(Phase::Planning);
    if (plan) {
        plan->strategy = QueryPlan::Strategy::Algebra;
        plan->workers = 1;
        plan->operators.emplace_back("mandatory-count-sink");
        describe(root, *plan);
        plan->operators.emplace_back("aggregate");
        if (!query.select_expressions.empty()) {
            plan->operators.emplace_back("select-expression");
            for (const auto& item : query.select_expressions) describe_filter(item.expression, *plan);
        }
        if (!profile) return true;
        profile->actual_strategy = plan->strategy;
        profile->workers = 1;
    }
    planning.finish();
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    auto* stats = profile ? &profile->algebra : nullptr;
    Budget memory(std::numeric_limits<std::size_t>::max(),
                  stats ? &stats->peak_workspace_bytes : nullptr);
    auto work = clock.measure(Phase::Aggregate);
    const auto count = run_mandatory_count_sink(graph, root, stats ? &stats->scans : nullptr, stop);
    if (stats) {
        ++profile->bgp_subplans;
        profile->bgp_rows += count;
        stats->aggregate_input_rows += count;
        stats->aggregate_groups = 1;
    }
    // Admission proves either the direct COUNT alias or precisely a plain
    // hidden-aggregate alias projection. Both produce the same one RDF integer.
    // Retain the original Accumulator lexical formatter; no hand-built term.
    CountOnlyAccumulator accumulator(query.aggregates.front(), &memory);
    accumulator.add_count(count);
    auto value = accumulator.finish();
    if (!value) throw std::logic_error("mandatory count scalar invariant");
    work.finish();
    {
        auto project = clock.measure(Phase::Project);
        check();
        Store::Row projected(1);
        projected[0] = *value;
        if (profile) {
            ++profile->solutions;
            ++profile->output_rows;
        }
        auto writing = clock.measure(Phase::Output);
        emit(projected);
    }
    return true;
}

}  // namespace

void execute_algebra_dispatch(const Graph& graph, const Query& query,
        const std::function<void(const Store::Row&)>& emit, QueryPlan* plan,
        QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
        std::size_t workspace, std::size_t workers, bool operator_details) {
    // Exact prior V3 cheap shape. No Group, QueryFunctions, Budget or
    // heap construction on a decline; only bounded stack admission work.
    // The ordinary algebra TU owns
    // its original context and generic execution unchanged.
    if (query.form == Query::Form::Select && query.aggregates.size() == 1 &&
        query.aggregates.front().kind == Query::Aggregate::Kind::Count &&
        !query.aggregates.front().star && !query.aggregates.front().distinct &&
        (query.group ? query.group->steps.size() == 2 && query.group->filters.empty() &&
                       !query.group->has_anonymous : query.patterns.size() == 2) &&
        try_isolated_mandatory_count_sink(graph, query, emit, plan, profile, stop,
                                         named, workspace, workers, operator_details)) return;
    execute_algebra(graph, query, emit, plan, profile, stop, named, workspace, workers, operator_details);
}

}  // namespace triplebit::detail
#endif
