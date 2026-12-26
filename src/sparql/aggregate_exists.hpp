#pragma once

#include <triplebit.hpp>
#include <algorithm>

namespace triplebit::detail {

// A narrow first pre-group witness profile. Keep qualifying aggregate
// arguments non-DISTINCT COUNT/SUM with IF(EXISTS/NOT EXISTS, term, term).
// Local witness variables are permitted here: unlike a post-group SELECT
// expression, this condition sees the complete original solution row.
inline bool aggregate_expression_has_pattern(const Query::Expression& expr) {
    return expr.pattern || std::any_of(expr.args.begin(), expr.args.end(),
        aggregate_expression_has_pattern);
}

inline bool aggregate_exists_witness_group(const Query::Group& body) {
    if (body.has_anonymous || !body.filters.empty()) return false;
    return std::all_of(body.steps.begin(), body.steps.end(), [](const auto& step) {
        if (step.kind == Query::Step::Kind::Triple) return !step.has_path();
        if (step.kind == Query::Step::Kind::Graph && step.group)
            return aggregate_exists_witness_group(*step.group);
        return false;
    });
}

inline bool conditional_exists_aggregate(const Query::Aggregate& spec) {
    using Kind = Query::Aggregate::Kind;
    using Op = Query::Expression::Op;
    const auto& expr = spec.expression;
    if (spec.star || spec.distinct || (spec.kind != Kind::Count && spec.kind != Kind::Sum) ||
        expr.pattern || expr.op != Op::If || expr.args.size() != 3) return false;
    const auto& condition = expr.args[0];
    if ((condition.op != Op::Exists && condition.op != Op::NotExists) ||
        !condition.pattern || !condition.args.empty() ||
        !aggregate_exists_witness_group(*condition.pattern)) return false;
    for (std::size_t i = 1; i < expr.args.size(); ++i) {
        const auto& branch = expr.args[i];
        if (branch.op != Op::Term || branch.pattern || !branch.args.empty()) return false;
    }
    return true;
}

// Use only after the complete query's aggregate shapes have been validated.
inline bool has_conditional_aggregate_witness(const Query::Aggregate& spec) {
    return spec.expression.op == Query::Expression::Op::If &&
        spec.expression.args.size() == 3 && spec.expression.args[0].pattern;
}

} // namespace triplebit::detail
