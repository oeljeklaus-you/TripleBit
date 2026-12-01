#pragma once

#include "rdf/rdf_value.hpp"

#include <triplebit.hpp>
#include <algorithm>

namespace triplebit::detail {

inline std::optional<std::array<std::string_view, 3>> instantiate_triple(
    const Query::Pattern& pattern, const std::vector<std::string>& columns, const Store::Row& row) {
    const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
    std::array<std::string_view, 3> values{};
    for (std::size_t i = 0; i < terms.size(); ++i) {
        const auto& term = *terms[i];
        if (term.variable) {
            const auto at = std::find(columns.begin(), columns.end(), term.text);
            if (at != columns.end()) values[i] = row[at - columns.begin()];
        } else {
            values[i] = term.text;
        }
        const auto kind = rdf_value(values[i]).kind;
        if (kind == RdfKind::Invalid || (i == 0 && kind != RdfKind::Iri && kind != RdfKind::Blank) ||
            (i == 1 && kind != RdfKind::Iri)) return std::nullopt;
    }
    return values;
}

}  // namespace triplebit::detail
