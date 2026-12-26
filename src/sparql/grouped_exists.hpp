#pragma once

#include <triplebit.hpp>
#include <algorithm>
#include <string_view>
#include <vector>

namespace triplebit::detail {

// Grouped EXISTS witnesses in the conservative projection/order profiles
// may use only constants, group keys and already extended SELECT aliases.
// Keep graph algebra restricted to plain triple patterns and GRAPH blocks.
class GroupedExistsScope {
public:
    explicit GroupedExistsScope(const Query& query) {
        for (const auto& var : query.group_by) visible_.push_back(var);
        for (const auto& group : query.group_expressions)
            if (!group.alias.empty()) visible_.push_back(group.alias);
    }

    bool trailing_keys(const Query& query) const {
        // VALUES can constrain/fill existing group keys, not introduce
        // new non-group correlation inputs in this profile.
        return !query.trailing_values || std::all_of(
            query.trailing_values->columns.begin(), query.trailing_values->columns.end(),
            [&](const auto& var) { return listed(var); });
    }

    void extend(std::string_view alias) { visible_.push_back(alias); }

    bool expression(const Query::Expression& value, const Query* scalar_scope = nullptr) const {
        if (value.pattern && !witness(*value.pattern)) return false;
        // Check variables in the scalar part of a graph-bearing ORDER key.
        // Hidden aggregate results are available after aggregation, but may
        // not appear as variables in its RDF witness pattern.
        if (scalar_scope && value.op == Query::Expression::Op::Term &&
            value.term.variable && !listed(value.term.text) &&
            !std::any_of(scalar_scope->aggregates.begin(), scalar_scope->aggregates.end(),
                [&](const auto& aggregate) { return aggregate.alias == value.term.text; }))
            return false;
        return std::all_of(value.args.begin(), value.args.end(),
            [&](const auto& arg) { return expression(arg, scalar_scope); });
    }

    static bool has_pattern(const Query::Expression& value) {
        return value.pattern || std::any_of(value.args.begin(), value.args.end(), has_pattern);
    }

private:
    bool listed(std::string_view var) const {
        return std::find(visible_.begin(), visible_.end(), var) != visible_.end();
    }

    bool term(const Query::Term& t) const { return !t.variable || listed(t.text); }

    bool witness(const Query::Group& body) const {
        if (body.has_anonymous || !body.filters.empty()) return false;
        for (const auto& step : body.steps) {
            if (step.kind == Query::Step::Kind::Triple) {
                if (step.has_path() || !term(step.pattern.subject) ||
                    !term(step.pattern.predicate) || !term(step.pattern.object)) return false;
            } else if (step.kind == Query::Step::Kind::Graph) {
                if (!term(step.graph) || !step.group || !witness(*step.group)) return false;
            } else return false;
        }
        return true;
    }

    std::vector<std::string_view> visible_;
};

inline bool grouped_projection_exists_scope(const Query& query) {
    GroupedExistsScope scope(query);
    if (!scope.trailing_keys(query)) return false;
    for (const auto& item : query.select_expressions) {
        if (!scope.expression(item.expression)) return false;
        scope.extend(item.alias);
    }
    return true;
}

inline bool grouped_order_exists_scope(const Query& query) {
    GroupedExistsScope scope(query);
    if (!scope.trailing_keys(query)) return false;
    // ORDER runs after every SELECT extension. All SELECT aliases (rather
    // than only preceding ones) are available in the sort solution.
    for (const auto& item : query.select_expressions) scope.extend(item.alias);
    return std::all_of(query.order.begin(), query.order.end(), [&](const auto& item) {
        return !GroupedExistsScope::has_pattern(item.expression) ||
            scope.expression(item.expression, &query);
    });
}

} // namespace triplebit::detail
