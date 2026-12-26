#pragma once

#include <triplebit.hpp>
#include <algorithm>
#include <string_view>
#include <vector>

namespace triplebit::detail {

// Conservative first grouped-projection profile: a witness may use RDF
// constants, visible grouping keys, and previously extended SELECT aliases.
// Do not imply general grouped EXISTS support by accepting local/member
// variables or graph algebra beyond plain triples and GRAPH blocks.
inline bool grouped_projection_exists_scope(const Query& query) {
    std::vector<std::string_view> visible;
    for (const auto& var : query.group_by) visible.push_back(var);
    for (const auto& group : query.group_expressions)
        if (!group.alias.empty()) visible.push_back(group.alias);
    const auto listed = [&](std::string_view var) {
        return std::find(visible.begin(), visible.end(), var) != visible.end();
    };
    // Trailing VALUES may constrain/fill existing group keys. A new
    // non-group key in this profile is deliberately not a correlation input.
    if (query.trailing_values)
        for (const auto& var : query.trailing_values->columns)
            if (!listed(var)) return false;
    const auto term = [&](const Query::Term& t) { return !t.variable || listed(t.text); };
    const auto group = [&](auto&& self, const Query::Group& body) -> bool {
        if (body.has_anonymous || !body.filters.empty()) return false;
        for (const auto& step : body.steps) {
            if (step.kind == Query::Step::Kind::Triple) {
                if (step.has_path() || !term(step.pattern.subject) ||
                    !term(step.pattern.predicate) || !term(step.pattern.object)) return false;
            } else if (step.kind == Query::Step::Kind::Graph) {
                if (!term(step.graph) || !step.group || !self(self, *step.group)) return false;
            } else return false;
        }
        return true;
    };
    const auto expression = [&](auto&& self, const Query::Expression& value) -> bool {
        if (value.pattern && !group(group, *value.pattern)) return false;
        for (const auto& arg : value.args)
            if (!self(self, arg)) return false;
        return true;
    };
    for (const auto& item : query.select_expressions) {
        if (!expression(expression, item.expression)) return false;
        visible.push_back(item.alias);
    }
    return true;
}

} // namespace triplebit::detail
