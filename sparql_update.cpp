#include "rdf_value.hpp"
#include "syntax.hpp"

#include <algorithm>
#include <array>
#include <limits>
#include <random>
#include <sstream>
#include <stdexcept>

namespace triplebit {
namespace {

void instantiate(const std::vector<Query::Pattern>& patterns, const std::vector<std::string>& columns,
                 const Store::Row& row, std::string_view blank_scope, std::ostream& output) {
    for (const auto& pattern : patterns) {
        const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
        std::array<std::string_view, 3> values{};
        bool valid = true;
        for (std::size_t i = 0; i < terms.size(); ++i) {
            const auto& term = *terms[i];
            if (term.variable) {
                const auto at = std::find(columns.begin(), columns.end(), term.text);
                if (at != columns.end()) values[i] = row[at - columns.begin()];
            } else {
                values[i] = term.text;
            }
            using detail::RdfKind;
            const auto kind = detail::rdf_value(values[i]).kind;
            if (kind == RdfKind::Invalid || (i == 0 && kind != RdfKind::Iri && kind != RdfKind::Blank) ||
                (i == 1 && kind != RdfKind::Iri)) {
                // Instantiating an unbound or invalid template triple skips it.
                valid = false;
                break;
            }
        }
        if (!valid) continue;
        for (std::size_t i = 0; i < values.size(); ++i) {
            if (i != 0) output << ' ';
            if (!terms[i]->variable && values[i].starts_with("_:")) {
                output << "_:" << blank_scope << values[i].substr(2);
            } else {
                output << values[i];
            }
        }
        output << " .\n";
    }
    if (!output) throw std::runtime_error("cannot stage SPARQL Update triples");
}

std::string new_blank_scope() {
    std::random_device random;
    std::ostringstream text;
    text << "update" << std::hex;
    for (int i = 0; i < 4; ++i) text << random() << '_';
    return text.str();
}

}  // namespace

Store::UpdateResult Store::sparql_update(const std::filesystem::path& path, std::istream& request) {
    const auto operations = detail::parse_updates(request);
    auto transaction = begin(path);
    std::optional<std::string> prefix;
    std::uint64_t sequence = 0;
    for (const auto& operation : operations) {
        std::ostringstream removals, insertions;
        const bool blanks = std::any_of(operation.insert.begin(), operation.insert.end(), [](const auto& pattern) {
            return pattern.subject.text.starts_with("_:") || pattern.object.text.starts_with("_:");
        });
        if (blanks && !prefix) prefix = new_blank_scope();
        const std::vector<std::string> empty;
        const auto& columns = operation.where ? operation.where->projection : empty;
        const auto stage = [&](const Row& row) {
            std::string scope;
            if (blanks) {
                if (sequence == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("blank node scope exhausted");
                scope = *prefix + std::to_string(++sequence) + '_';
            }
            instantiate(operation.remove, columns, row, {}, removals);
            instantiate(operation.insert, columns, row, scope, insertions);
        };
        if (operation.where) transaction.view().select(*operation.where, stage);
        else stage({});
        if (removals.tellp() > 0) {
            std::istringstream triples(std::move(removals).str());
            transaction.apply(triples, Edit::Delete);
        }
        if (insertions.tellp() > 0) {
            std::istringstream triples(std::move(insertions).str());
            transaction.apply(triples, Edit::Insert);
        }
    }
    return transaction.commit();
}

}  // namespace triplebit
