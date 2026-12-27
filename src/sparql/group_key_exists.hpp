#pragma once

#include <triplebit.hpp>
#include <algorithm>
#include <string_view>
#include "iri_reference.hpp"
#include "names.hpp"

namespace triplebit::detail {

// A GROUP BY graph-bearing profile is a direct aliased EXISTS
// or NOT EXISTS, evaluated against each pre-group solution. Unlike
// grouped SELECT/ORDER, witness-local variables are deliberately allowed.
inline bool group_key_has_witness(const Query::Expression& expr) {
    using Op = Query::Expression::Op;
    return expr.pattern || expr.op == Op::Exists || expr.op == Op::NotExists ||
        std::any_of(expr.args.begin(), expr.args.end(), group_key_has_witness);
}

inline bool group_key_fixed_graph(const Query::Term& term) {
    const auto text = std::string_view(term.text);
    if (term.variable || text.size() < 3 || text.front() != '<' || text.back() != '>')
        return false;
    const auto iri = text.substr(1, text.size() - 2);
    return !iri_scheme(iri).empty() && iri.find_first_of("<>\"{}|^`\\") == iri.npos &&
        std::none_of(iri.begin(), iri.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; });
}

inline bool group_key_witness_body(const Query::Group& body, std::size_t depth = 0) {
    if (depth >= 128 || body.has_anonymous || body.steps.empty() || !body.filters.empty())
        return false;
    const auto visible_term = [](const Query::Term& term) {
        return !term.variable ? !term.text.empty() : valid_name(term.text, NameKind::Variable);
    };
    return std::all_of(body.steps.begin(), body.steps.end(), [&](const auto& step) {
        if (step.has_path() || step.path_repeat || step.values || step.subquery ||
            !step.branches.empty() || !step.target.empty()) return false;
        if (step.kind == Query::Step::Kind::Triple)
            return !step.group && visible_term(step.pattern.subject) &&
                visible_term(step.pattern.predicate) && visible_term(step.pattern.object);
        if (step.kind == Query::Step::Kind::Graph)
            return step.group && group_key_fixed_graph(step.graph) &&
                group_key_witness_body(*step.group, depth + 1);
        return false;
    });
}

inline bool direct_group_key_witness(const Query::GroupExpression& item) {
    using Op = Query::Expression::Op;
    const auto& expr = item.expression;
    return valid_name(item.alias, NameKind::Variable) &&
        (expr.op == Op::Exists || expr.op == Op::NotExists) &&
        expr.pattern && expr.args.empty() && !expr.term.variable && expr.term.text.empty() &&
        group_key_witness_body(*expr.pattern);
}

// Mirror the parser's in-scope WHERE variables for a manually built AST.
// FILTER and MINUS-right local variables do not extend the outer row;
// a subquery exports only its projection. A VALUES column is in scope
// even if every row has UNDEF.
inline bool group_key_alias_in_scope(const Query::Group& body, std::string_view alias, std::size_t depth = 0) {
    // Hand-built trees need a bound as well; conservatively reject a scope
    // too deep to prove freshness, even if it cannot be parsed.
    if (depth >= 128) return true;
    using Kind = Query::Step::Kind;
    const auto matches = [&](const Query::Term& term) {
        return term.variable && term.text == alias;
    };
    const auto listed = [&](const auto& columns) {
        return std::find(columns.begin(), columns.end(), alias) != columns.end();
    };
    for (const auto& step : body.steps) {
        switch (step.kind) {
        case Kind::Triple:
            if (matches(step.pattern.subject) || matches(step.pattern.predicate) || matches(step.pattern.object))
                return true;
            break;
        case Kind::Graph:
            if (matches(step.graph)) return true;
            [[fallthrough]];
        case Kind::Group:
        case Kind::Optional:
            if (step.group && group_key_alias_in_scope(*step.group, alias, depth + 1)) return true;
            break;
        case Kind::Union:
            if (std::any_of(step.branches.begin(), step.branches.end(), [&](const auto& branch) {
                return branch && group_key_alias_in_scope(*branch, alias, depth + 1);
            })) return true;
            break;
        case Kind::Values:
            if (step.values && listed(step.values->columns)) return true;
            break;
        case Kind::Bind:
            if (step.target == alias) return true;
            break;
        case Kind::Subquery:
            if (step.subquery && listed(step.subquery->projection)) return true;
            break;
        case Kind::Minus:
            break;
        }
    }
    return false;
}

inline bool group_key_exists_scope(const Query& query, const Query::Group& root) {
    // At most four independent direct graph-bearing keys, optionally
    // ordinary variable keys. A sibling alias is not an input variable:
    // all witnesses evaluate on the original solution independently.
    // Graphless GROUP BY and its scalar expressions remain unchanged.
    constexpr std::size_t max_witness_keys = 4;
    const auto& items = query.group_expressions;
    if (query.form != Query::Form::Select || !query.group ||
        items.empty() || items.size() > max_witness_keys) return false;
    // Validate every shape before accessing a sibling's pattern (manual AST
    // callers can omit it). The bounded cross-check does not allocate.
    if (!std::all_of(items.begin(), items.end(), direct_group_key_witness)) return false;
    for (const auto& item : items) {
        if (std::count_if(items.begin(), items.end(), [&](const auto& other) {
                return other.alias == item.alias;
            }) != 1 || group_key_alias_in_scope(root, item.alias)) return false;
        if (std::find(query.group_by.begin(), query.group_by.end(), item.alias) != query.group_by.end() ||
            std::any_of(query.aggregates.begin(), query.aggregates.end(),
                [&](const auto& other) { return other.alias == item.alias; }) ||
            std::any_of(query.select_expressions.begin(), query.select_expressions.end(),
                [&](const auto& other) { return other.alias == item.alias; })) return false;
        for (const auto& witness : items)
            if (group_key_alias_in_scope(*witness.expression.pattern, item.alias)) return false;
    }
    return true;
}

} // namespace triplebit::detail
