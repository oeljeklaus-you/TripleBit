// Separate root-select translation unit. The generic algebra TU is untouched.
#include "algebra.hpp"
#include "query_functions.hpp"
#include "common/external_sort.hpp"
#include "rdf/rdf_value.hpp"
#include <array>
#include <bit>
#include <cstdint>
#include <limits>
#include <map>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace triplebit::detail {
#if defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS) && TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS == 1
namespace {
using Op = Query::Expression::Op;
using Binding = std::pmr::map<std::string_view, Text>;
using Memory = std::pmr::memory_resource;

struct TlbcColumns {
    std::array<std::string_view, 24> names{};
    unsigned count = 0;
    std::uint32_t live = 0;

    unsigned index(std::string_view name) const noexcept {
        for (unsigned i = 0; i < count; ++i)
            if (names[i] == name) return i;
        return count;
    }
    bool insert(std::string_view name) noexcept {
        if (name.empty() || name.size() > 128 || name.starts_with('@')) return false;
        if (index(name) != count) return true;
        if (count == names.size()) return false;
        names[count++] = name;
        return true;
    }
    bool mark(std::string_view name) noexcept {
        const auto i = index(name);
        if (i == count) return false;
        live |= std::uint32_t{1} << i;
        return true;
    }
    unsigned kept() const noexcept { return std::popcount(live); }
};

bool tlbc_filter_mask(const Query::Expression& expr, TlbcColumns& columns,
                      unsigned& remaining) noexcept {
    if (!remaining || expr.pattern) return false;
    --remaining;
    if (expr.op == Op::Term) {
        if (!expr.args.empty() || expr.term.text.empty()) return false;
        return !expr.term.variable || columns.mark(expr.term.text);
    }
    if (expr.term.variable || !expr.term.text.empty()) return false;
    switch (expr.op) {
        case Op::Equal: case Op::NotEqual: case Op::Less: case Op::LessEqual:
        case Op::Greater: case Op::GreaterEqual: case Op::SameTerm:
            if (expr.args.size() != 2 || expr.args[0].op != Op::Term ||
                expr.args[1].op != Op::Term) return false;
            break;
        case Op::Not:
            if (expr.args.size() != 1) return false;
            break;
        case Op::And: case Op::Or:
            if (expr.args.size() != 2) return false;
            break;
        default:
            return false;
    }
    for (const auto& child : expr.args)
        if (!tlbc_filter_mask(child, columns, remaining)) return false;
    return true;
}

// Closed subset of the existing RDF expression path. The mask excludes
// all context/graph-dependent operations and validates arities.
std::optional<std::string_view> tlbc_bound(const Binding& row, std::string_view name) {
    const auto it = row.find(name);
    return it == row.end() ? std::nullopt : std::optional<std::string_view>{it->second};
}
Value tlbc_boolean(std::optional<bool> value, Memory* memory) {
    if (!value) return {};
    return literal(*value ? "true" : "false", "boolean", memory);
}
Value tlbc_expression(const Query::Expression& expr, const Binding& row, Memory* memory) {
    if (expr.op == Op::Term) {
        const auto value = expr.term.variable ? tlbc_bound(row, expr.term.text) :
                                               std::optional<std::string_view>{expr.term.text};
        return value ? Value{Text(*value, memory)} : std::nullopt;
    }
    const auto a = tlbc_expression(expr.args.at(0), row, memory);
    const auto effective = [](const Value& value) { return value ? ebv(*value) : std::nullopt; };
    if (expr.op == Op::Not) {
        const auto result = effective(a);
        return result ? tlbc_boolean(!*result, memory) : std::nullopt;
    }
    if (expr.op == Op::And || expr.op == Op::Or) {
        const auto left = effective(a);
        const bool disjunction = expr.op == Op::Or;
        if (left == disjunction) return tlbc_boolean(disjunction, memory);
        const auto right = effective(tlbc_expression(expr.args.at(1), row, memory));
        if (right == disjunction) return tlbc_boolean(disjunction, memory);
        return left && right ? tlbc_boolean(!disjunction, memory) : std::nullopt;
    }
    if (!a) return {};
    // Preserve source evaluator's left RDF parsing before evaluating RHS.
    const auto rdf = rdf_value(*a);
    (void)rdf;
    const auto b = tlbc_expression(expr.args.at(1), row, memory);
    if (!b) return {};
    if (expr.op == Op::SameTerm) return tlbc_boolean(same_term(*a, *b, memory), memory);
    const auto order = compare_values(*a, *b, expr.op == Op::Equal || expr.op == Op::NotEqual, memory);
    if (!order) return {};
    switch (expr.op) {
        case Op::Equal: return tlbc_boolean(*order == 0, memory);
        case Op::NotEqual: return tlbc_boolean(*order != 0, memory);
        case Op::Less: return tlbc_boolean(*order < 0, memory);
        case Op::LessEqual: return tlbc_boolean(*order <= 0, memory);
        case Op::Greater: return tlbc_boolean(*order > 0 && *order != 2, memory);
        case Op::GreaterEqual: return tlbc_boolean(*order >= 0 && *order != 2, memory);
        default: throw std::logic_error("unknown terminal filter operator");
    }
}
}  // namespace

bool try_tlbc_root_select(const Graph& graph, const Query& query,
                          const std::function<void(const Store::Row&)>& emit, std::stop_token stop) {
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    // Only public Store serial SELECT reaches here after worker/form checks
    // and an immutable graph pin. Preserve original cancellation precedence.
    check();
    if (graph.on_disk() || graph.has_statistics() ||
        query.form != Query::Form::Select || !query.group || !query.patterns.empty() ||
        query.projection.empty() || query.projection.size() > 16 || query.distinct ||
        query.limit || query.offset || query.has_dataset_clause() || !query.order.empty() ||
        !query.aggregates.empty() || !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values || !query.select_expressions.empty() ||
        !query.construct_template.empty() || !query.describe_iris.empty()) return false;
    const auto& root = *query.group;
    if (root.has_anonymous || root.steps.size() < 2 || root.steps.size() > 8 ||
        root.filters.empty() || root.filters.size() > 4) return false;
    TlbcColumns columns;
    for (const auto& step : root.steps) {
        if (step.kind != Query::Step::Kind::Triple || step.has_path() || step.path_repeat ||
            step.group || step.subquery || step.values || !step.branches.empty() ||
            step.graph.variable || !step.graph.text.empty() || !step.target.empty() ||
            step.assignment.op != Op::Term || step.assignment.term.variable ||
            !step.assignment.term.text.empty() || !step.assignment.args.empty() ||
            step.assignment.pattern) return false;
        for (const auto* term : {&step.pattern.subject, &step.pattern.predicate, &step.pattern.object}) {
            if (term->text.empty() || (term->variable && !columns.insert(term->text))) return false;
        }
    }
    for (const auto& name : query.projection)
        if (!columns.mark(name)) return false;
    if (columns.kept() == 0 || columns.count - columns.kept() < 2) return false;
    for (const auto& filter : root.filters) {
        unsigned remaining = 16;
        if (!tlbc_filter_mask(filter, columns, remaining)) return false;
    }
    const auto keep = columns.kept();
    if (!keep || keep > 16 || columns.count - keep < 2) return false;

    // Generic execute_algebra installs this same shared inline TLS definition.
    // Nested public callbacks therefore restore the prior query context.
    QueryFunctions functions(graph, {});
    check();
    Budget memory(std::numeric_limits<std::size_t>::max(), nullptr);
    Query physical;
    physical.patterns.reserve(root.steps.size());
    for (const auto& step : root.steps) physical.patterns.push_back(step.pattern);
    std::array<std::string_view, 24> live_names{};
    unsigned live_count = 0;
    for (unsigned i = 0; i < columns.count; ++i) {
        if (!(columns.live & (std::uint32_t{1} << i))) continue;
        live_names[live_count++] = columns.names[i];
        physical.projection.emplace_back(columns.names[i]);
    }
    Store::Row projected(query.projection.size());
    execute_basic(graph, physical, [&](const Store::Row& matched) {
        Binding next(&memory);
        for (std::size_t i = 0; i < matched.size(); ++i) {
            Text value(matched[i], &memory);
            next.try_emplace(live_names[i], std::move(value));
        }
        check();
        for (const auto& filter : root.filters) {
            check();
            const auto value = tlbc_expression(filter, next, &memory);
            if (!value || !ebv(*value).value_or(false)) return false;
        }
        for (std::size_t i = 0; i < projected.size(); ++i)
            projected[i] = tlbc_bound(next, query.projection[i]).value_or(std::string_view{});
        check();
        emit(projected);
        return false;
    }, stop, nullptr);
    return true;
}
#else
bool try_tlbc_root_select(const Graph&, const Query&,
                          const std::function<void(const Store::Row&)>&, std::stop_token) {
    return false;
}
#endif
}  // namespace triplebit::detail
