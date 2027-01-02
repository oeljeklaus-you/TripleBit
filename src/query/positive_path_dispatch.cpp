// Strict resident terminal seed-plus-path root only. Generic algebra and
// its private Evaluator, walk, scan, path and follow stay in their old TU.
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE) && TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE == 1
#include "positive_path_dispatch.hpp"
#include "query_functions.hpp"
#include "common/external_sort.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <memory_resource>
#include <optional>
#include <set>
#include <string_view>
#include <vector>

namespace triplebit::detail {
namespace {
using Path = Query::Step::PathExpression;
using Op = Query::Expression::Op;

struct RootPlan {
    std::string_view seed_predicate, path_predicate;
    std::array<std::uint8_t, 16> projection{};
    std::size_t width = 0;
    std::size_t seed_endpoint = 0;
    bool backwards = false;
};
static_assert(sizeof(RootPlan) <= 128);

// Strict syntax only, no dictionary lookup, allocation or query context on
// decline. The original parser's positive path uses path_expression, with
// default-empty legacy path/assignment/graph/other Step payload.
bool plain_iri(std::string_view text) noexcept {
    return text.size() >= 3 && text.size() <= 4096 && text.front() == '<' &&
           text.back() == '>' && text.find('\\') == std::string_view::npos &&
           text.find('"') == std::string_view::npos;
}
bool variable(const Query::Term& term) noexcept {
    return term.variable && !term.text.empty() && term.text.size() <= 128 &&
           !term.text.starts_with('@');
}
bool clean_step(const Query::Step& step) noexcept {
    return step.kind == Query::Step::Kind::Triple && !step.group && !step.subquery &&
           !step.values && step.branches.empty() && !step.graph.variable && step.graph.text.empty() &&
           step.target.empty() && step.assignment.op == Op::Term && !step.assignment.term.variable &&
           step.assignment.term.text.empty() && step.assignment.args.empty() && !step.assignment.pattern &&
           step.path.empty() && !step.path_repeat;
}
std::optional<RootPlan> root_plan(const Query& query) noexcept {
    if (query.form != Query::Form::Select || !query.group || !query.patterns.empty() ||
        query.projection.empty() || query.projection.size() > 16 ||
        query.distinct || query.limit || query.offset || query.has_dataset_clause() ||
        !query.order.empty() || !query.aggregates.empty() || !query.group_by.empty() ||
        !query.group_expressions.empty() || !query.having.empty() || query.trailing_values ||
        !query.select_expressions.empty() || !query.construct_template.empty() ||
        !query.describe_iris.empty()) return {};
    const auto& root = *query.group;
    if (root.has_anonymous || !root.filters.empty() || root.steps.size() != 2) return {};
    const auto& seed = root.steps[0];
    const auto& step = root.steps[1];
    if (!clean_step(seed) || !clean_step(step) || seed.has_path() || !step.path_expression ||
        seed.pattern.predicate.variable || !plain_iri(seed.pattern.predicate.text) ||
        !variable(seed.pattern.subject) || !variable(seed.pattern.object) ||
        seed.pattern.subject.text == seed.pattern.object.text ||
        step.pattern.predicate.variable || !step.pattern.predicate.text.empty() ||
        !variable(step.pattern.subject) || !variable(step.pattern.object) ||
        step.pattern.subject.text == step.pattern.object.text) return {};
    const auto& path = *step.path_expression;
    if (path.kind != Path::Kind::Plus || !path.predicate.empty() || !path.excluded.empty() ||
        path.children.size() != 1) return {};
    const auto& child = path.children.front();
    if (child.kind != Path::Kind::Predicate || !plain_iri(child.predicate) ||
        !child.children.empty() || !child.excluded.empty()) return {};
    const std::array<std::string_view, 2> seed_names{seed.pattern.subject.text, seed.pattern.object.text};
    const auto seed_slot = [&](std::string_view name) -> unsigned {
        if (name == seed_names[0]) return 0;
        if (name == seed_names[1]) return 1;
        return 2;
    };
    const auto a = seed_slot(step.pattern.subject.text);
    const auto b = seed_slot(step.pattern.object.text);
    if ((a == 2) == (b == 2)) return {};
    RootPlan plan;
    plan.seed_predicate = seed.pattern.predicate.text;
    plan.path_predicate = child.predicate;
    plan.backwards = a == 2;
    plan.seed_endpoint = (plan.backwards ? b : a) == 0 ? 0 : 2;
    const std::string_view target = plan.backwards ? step.pattern.subject.text : step.pattern.object.text;
    plan.width = query.projection.size();
    for (std::size_t i = 0; i < plan.width; ++i) {
        const auto slot = seed_slot(query.projection[i]);
        if (slot == 2 && query.projection[i] != target) return {};
        plan.projection[i] = static_cast<std::uint8_t>(slot);
    }
    return plan;
}

struct RootMemo {
    enum class State : std::uint8_t { Empty, SeenOnce, SeenTwice, Ready, Declined };
    State state = State::Empty;
    Id start = 0;
    bool backwards = false;
    std::array<Id, 32> targets{};
    std::size_t count = 0;
    void reset() noexcept { state = State::Empty; count = 0; }
};
static_assert(sizeof(RootMemo) <= 256);

// Exact c488 follow(Plus(Predicate)) specialization: same reached set, LIFO
// pending stack and cursor order; emit on first insertion before expanding
// the next vertex. Positive cycle can emit start once, without re-expanding it.
template<class Emit>
void traverse_plus(const Graph& graph, Id predicate, bool backwards, Id start,
                   std::pmr::memory_resource* memory, Emit& emit) {
    std::pmr::set<Id> reached(memory);
    std::pmr::vector<Id> pending(memory);
    pending.push_back(start);
    while (!pending.empty()) {
        const auto current = pending.back();
        pending.pop_back();
        Graph::Cursor cursor;
        cursor.reset(graph, backwards ? Triple{0, predicate, current} :
                                        Triple{current, predicate, 0}, false);
        Triple triple{};
        while (cursor.next(triple)) {
            const auto next = triple[backwards ? 0 : 2];
            if (!reached.insert(next).second) continue;
            if (next != start) pending.push_back(next);
            emit(next);
        }
    }
}

// One immutable graph, one exact predicate/orientation per root, local memo.
// First two equal starts run old traversal; third captures only the complete
// raw target sequence. Overflow/zero remains ordinary traversal. No cap on
// traversal itself. A thrown callback unwinds the whole root before Ready.
template<class Emit>
void repeated_plus(const Graph& graph, Id predicate, bool backwards, Id start,
                   std::pmr::memory_resource* memory, RootMemo& memo, Emit& emit) {
    using State = RootMemo::State;
    if (!predicate || !start) {
        memo.reset();
        return;
    }
    try {
        const bool same = memo.state != State::Empty && memo.start == start &&
                          memo.backwards == backwards;
        if (!same || memo.state == State::SeenOnce) {
            memo.start = start;
            memo.backwards = backwards;
            memo.state = same ? State::SeenTwice : State::SeenOnce;
            memo.count = 0;
            traverse_plus(graph, predicate, backwards, start, memory, emit);
            return;
        }
        if (memo.state == State::Ready) {
            for (std::size_t i = 0; i < memo.count; ++i) emit(memo.targets[i]);
            return;
        }
        if (memo.state == State::Declined) {
            traverse_plus(graph, predicate, backwards, start, memory, emit);
            return;
        }
        bool overflow = false;
        memo.count = 0;
        auto capture = [&](Id target) {
            if (!overflow) {
                if (memo.count == memo.targets.size()) overflow = true;
                else memo.targets[memo.count++] = target;
            }
            emit(target);
        };
        traverse_plus(graph, predicate, backwards, start, memory, capture);
        if (overflow || !memo.count) {
            memo.count = 0;
            memo.state = State::Declined;
        } else memo.state = State::Ready;
    } catch (...) {
        memo.reset();
        throw;
    }
}

void run_root(const Graph& graph, const RootPlan& plan,
              const std::function<void(const Store::Row&)>& emit) {
    // Public generic algebra normally creates this same shared inline TLS
    // context before planning. Nested public callbacks restore this context.
    QueryFunctions functions(graph, {});
    Budget memory(std::numeric_limits<std::size_t>::max(), nullptr);
    const auto seed_predicate = graph.lookup(plan.seed_predicate);
    if (!seed_predicate) return;
    Store::Row projected(plan.width);
    RootMemo memo;
    Graph::Cursor seed;
    seed.reset(graph, Triple{0, seed_predicate, 0}, false);
    Triple triple{};
    while (seed.next(triple)) {
        const std::array<std::string_view, 2> seed_names{graph.term(triple[0]), graph.term(triple[2])};
        const auto seed_id = triple[plan.seed_endpoint];
        const auto bound_name = graph.term(seed_id);
        // Original path() resolves the bound lexical value through lookup.
        // Keep lookup and exact first-variable binding equality, even if an
        // unexpected lexical alias resolves to a different dictionary ID.
        const auto predicate = graph.lookup(plan.path_predicate);
        const auto start = graph.lookup(bound_name);
        if (!predicate || !start) {
            memo.reset();
            continue;
        }
        const auto start_name = graph.term(start);
        std::optional<bool> start_in_graph;
        const auto graph_node = [&] {
            if (start == seed_id) return true; // exact existing seed triple witness
            if (!start_in_graph) {
                Graph::Cursor cursor;
                Triple found{};
                cursor.reset(graph, Triple{start, 0, 0}, false);
                start_in_graph = cursor.next(found);
                if (!*start_in_graph) {
                    cursor.reset(graph, Triple{0, 0, start}, false);
                    start_in_graph = cursor.next(found);
                }
            }
            return *start_in_graph;
        };
        auto emit_target = [&](Id target) {
            if (target == start && !graph_node()) return;
            // Same old bind(first,start_name) lexical compatibility. The
            // other path variable is proved distinct and not yet bound.
            if (bound_name != start_name) return;
            const auto target_name = target == start ? start_name : graph.term(target);
            for (std::size_t i = 0; i < plan.width; ++i) {
                const auto slot = plan.projection[i];
                projected[i] = slot == 2 ? target_name : seed_names[slot];
            }
            emit(projected);
        };
        repeated_plus(graph, predicate, plan.backwards, start, &memory, memo, emit_target);
    }
}
}  // namespace

void execute_algebra_positive_dispatch(const Graph& graph, const Query& query,
        const std::function<void(const Store::Row&)>& emit, QueryPlan* plan,
        QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
        std::size_t workspace, std::size_t workers, bool operator_details) {
    // Same ABI and unchanged original fallback. No QueryFunctions/Budget
    // or heap setup on any decline. Stop-possible and profile paths remain
    // completely original; the admitted public SELECT has no cancellation
    // source and no internal early-return modifiers.
    if (!plan && !profile && !operator_details && !workspace && workers == 1 && named.empty() &&
        !stop.stop_possible() && query.form == Query::Form::Select && query.group &&
        query.group->steps.size() == 2 && query.group->filters.empty() &&
        !graph.on_disk() && !graph.has_statistics() && !graph.has_dataset_blanks()) {
        if (const auto candidate = root_plan(query)) {
            run_root(graph, *candidate, emit);
            return;
        }
    }
    execute_algebra(graph, query, emit, plan, profile, stop, named, workspace, workers, operator_details);
}

}  // namespace triplebit::detail
#endif
