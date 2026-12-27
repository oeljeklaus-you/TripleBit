#pragma once

#include <triplebit.hpp>
#include <algorithm>
#include "names.hpp"

namespace triplebit::detail {

// A bounded pre-group witness profile. Keep qualifying COUNT/SUM
// (optionally DISTINCT) with direct IF(EXISTS/NOT EXISTS, branch, branch).
// Local witness variables are permitted here: unlike a post-group SELECT
// expression, this condition sees the complete original solution row.
inline bool aggregate_expression_has_pattern(const Query::Expression& expr) {
    return expr.pattern || std::any_of(expr.args.begin(), expr.args.end(),
        aggregate_expression_has_pattern);
}

inline bool aggregate_exists_witness_group(const Query::Group& body, std::size_t depth = 0) {
    if (depth >= 128 || body.has_anonymous || !body.filters.empty()) return false;
    return std::all_of(body.steps.begin(), body.steps.end(), [&](const auto& step) {
        if (step.has_path() || step.path_repeat || step.values || step.subquery ||
            !step.branches.empty() || !step.target.empty()) return false;
        if (step.kind == Query::Step::Kind::Triple) return !step.group;
        if (step.kind == Query::Step::Kind::Graph && step.group)
            return aggregate_exists_witness_group(*step.group, depth + 1);
        return false;
    });
}

// Each branch has at most eight binary operator levels and sixteen binary
// nodes. Use the existing RDF arithmetic/IF evaluator; no synthetic Binding
// variables, no arbitrary functions, no second graph expression. A malformed
// manual AST must fail before an evaluator can access missing arguments.
inline bool conditional_arithmetic_branch(const Query::Expression& branch,
                                          std::size_t depth, std::size_t& operators) {
    using Op = Query::Expression::Op;
    if (branch.pattern || depth > 8) return false;
    if (branch.op == Op::Term)
        return branch.args.empty() && !branch.term.text.empty() &&
            (!branch.term.variable || valid_name(branch.term.text, NameKind::Variable));
    if (branch.op != Op::Add && branch.op != Op::Subtract &&
        branch.op != Op::Multiply && branch.op != Op::Divide) return false;
    if (depth == 8 || operators == 16 || branch.term.variable ||
        !branch.term.text.empty() || branch.args.size() != 2) return false;
    ++operators;
    return conditional_arithmetic_branch(branch.args[0], depth + 1, operators) &&
        conditional_arithmetic_branch(branch.args[1], depth + 1, operators);
}

inline bool conditional_exists_aggregate(const Query::Aggregate& spec) {
    using Kind = Query::Aggregate::Kind;
    using Op = Query::Expression::Op;
    const auto& expr = spec.expression;
    if (spec.star || (spec.kind != Kind::Count && spec.kind != Kind::Sum) ||
        expr.pattern || expr.op != Op::If || expr.args.size() != 3 ||
        expr.term.variable || !expr.term.text.empty()) return false;
    const auto& condition = expr.args[0];
    if ((condition.op != Op::Exists && condition.op != Op::NotExists) ||
        !condition.pattern || !condition.args.empty() || condition.term.variable || !condition.term.text.empty() ||
        !aggregate_exists_witness_group(*condition.pattern)) return false;
    for (std::size_t i = 1; i < expr.args.size(); ++i) {
        std::size_t operators = 0;
        if (!conditional_arithmetic_branch(expr.args[i], 0, operators)) return false;
    }
    return true;
}

// Use only after the complete query's aggregate shapes have been validated.
inline bool has_conditional_aggregate_witness(const Query::Aggregate& spec) {
    return spec.expression.op == Query::Expression::Op::If &&
        spec.expression.args.size() == 3 && spec.expression.args[0].pattern;
}

} // namespace triplebit::detail
