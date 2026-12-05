#include <triplebit.hpp>
#include "rdf_value.hpp"

#include <charconv>
#include <map>
#include <set>
#include <stdexcept>

namespace triplebit {
namespace {

constexpr std::string_view sh = "<http://www.w3.org/ns/shacl#";
constexpr std::string_view rdf_type = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
constexpr std::string_view rdfs_label = "<http://www.w3.org/2000/01/rdf-schema#label>";
constexpr std::string_view rdfs_comment = "<http://www.w3.org/2000/01/rdf-schema#comment>";
constexpr std::string_view xsd_integer = "http://www.w3.org/2001/XMLSchema#integer";
constexpr std::size_t shape_budget = 4096;
constexpr std::size_t term_budget = 1024;
constexpr std::size_t checks_budget = 4096;

enum class ShapeKind { Unknown, Node, Property };
struct Shape {
    ShapeKind kind = ShapeKind::Unknown;
    std::string path;
    std::set<std::string> targets, children;
    std::optional<std::uint64_t> minimum, maximum;
};

bool iri(std::string_view term) {
    return detail::rdf_value(term).kind == detail::RdfKind::Iri;
}

bool shape_id(std::string_view term) {
    const auto kind = detail::rdf_value(term).kind;
    return kind == detail::RdfKind::Iri || kind == detail::RdfKind::Blank;
}

[[noreturn]] void shape_error(std::string_view reason) {
    throw std::invalid_argument("unsupported or invalid SHACL shapes: " + std::string(reason));
}

std::uint64_t count_term(std::string_view term) {
    const auto rdf = detail::rdf_value(term);
    if (rdf.kind != detail::RdfKind::Integer || rdf.datatype != xsd_integer)
        shape_error("cardinality requires an xsd:integer literal");
    auto value = rdf.lexical;
    if (value.starts_with('-') && value.size() > 1 &&
        value.substr(1).find_first_not_of('0') == std::string_view::npos) return 0;
    if (value.starts_with('+')) value.remove_prefix(1);
    std::uint64_t count = 0;
    const auto end = std::from_chars(value.data(), value.data() + value.size(), count);
    if (value.empty() || end.ec != std::errc{} || end.ptr != value.data() + value.size())
        shape_error("cardinality must be a non-negative 64-bit integer");
    return count;
}

std::map<std::string, Shape> compile_shapes(const Store& source) {
    Query query;
    query.projection = {"s", "p", "o"};
    query.patterns.push_back({{true, "s"}, {true, "p"}, {true, "o"}});
    std::map<std::string, Shape> result;
    std::size_t rows = 0;
    source.select(query, [&](const Store::Row& row) {
        if (++rows > shape_budget || row[0].size() > term_budget ||
            row[1].size() > term_budget || row[2].size() > term_budget)
            throw std::length_error("SHACL shape graph exceeds the supported budget");
        const auto subject = row[0], p = row[1], object = row[2];
        if (p == rdfs_label || p == rdfs_comment) return;
        if (!shape_id(subject)) shape_error("shape must be an IRI or blank node");
        auto& shape = result[std::string(subject)];
        if (p == rdf_type) {
            const auto kind = object == "<http://www.w3.org/ns/shacl#NodeShape>" ? ShapeKind::Node :
                object == "<http://www.w3.org/ns/shacl#PropertyShape>" ? ShapeKind::Property : ShapeKind::Unknown;
            if (kind == ShapeKind::Unknown || (shape.kind != ShapeKind::Unknown && shape.kind != kind))
                shape_error("only NodeShape and PropertyShape types are supported");
            shape.kind = kind;
            return;
        }
        if (!p.starts_with(sh)) shape_error(p);
        const auto key = p.substr(sh.size());
        if (key == "targetNode>") {
            if (!iri(object)) shape_error("sh:targetNode must be an IRI in the supported subset");
            shape.targets.emplace(object);
        } else if (key == "property>") {
            if (!shape_id(object)) shape_error("sh:property must refer to a property shape");
            shape.children.emplace(object);
        } else if (key == "path>") {
            if (!iri(object) || !shape.path.empty()) shape_error("only a single IRI sh:path is supported");
            shape.path = object;
        } else if (key == "minCount>" || key == "maxCount>") {
            auto& bound = key == "minCount>" ? shape.minimum : shape.maximum;
            if (bound) shape_error("cardinality bounds must be single values");
            bound = count_term(object);
        } else {
            shape_error(p);
        }
    });
    for (const auto& [id, shape] : result) {
        if (shape.path.empty()) {
            if (shape.kind == ShapeKind::Property || shape.minimum || shape.maximum)
                shape_error("a property shape requires sh:path");
            for (const auto& child : shape.children) {
                const auto property = result.find(child);
                if (property == result.end() || property->second.path.empty())
                    shape_error("sh:property refers to a missing or non-property shape");
            }
        } else if (shape.kind == ShapeKind::Node || !shape.children.empty()) {
            shape_error("node shapes cannot have sh:path; nested property shapes are not supported");
        }
    }
    return result;
}

}  // namespace

ShaclViolation::ShaclViolation(std::vector<CardinalityViolation> violations)
    : std::runtime_error("dataset transaction rejected by SHACL cardinality validation"),
      violations_(std::move(violations)) {}

std::vector<CardinalityViolation> validate_shacl_cardinality(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph) {
    if (shapes_graph.empty() || data_graph == shapes_graph)
        throw std::invalid_argument("SHACL requires a separate named shapes graph");
    std::optional<Store> data, shapes;
    dataset.visit_graphs([&](std::string_view name, const Store& graph) {
        if (name == data_graph) data = graph;
        if (name == shapes_graph) shapes = graph;
    });
    if (!data || !shapes) throw std::invalid_argument("SHACL data or shapes graph does not exist");
    const auto schema = compile_shapes(*shapes);
    // A property constraint has one result per shape and focus node, even
    // when the same focus reaches that property shape through two targets.
    std::set<std::pair<std::string, std::string>> work;
    const auto enqueue = [&](const auto& property, const auto& node) {
        work.emplace(property, node);
        if (work.size() > checks_budget)
            throw std::length_error("SHACL property checks exceed the supported budget");
    };
    for (const auto& [id, shape] : schema) {
        for (const auto& node : shape.targets) {
            if (!shape.path.empty()) enqueue(id, node);
            else for (const auto& child : shape.children) enqueue(child, node);
        }
    }

    std::vector<CardinalityViolation> violations;
    for (const auto& [id, node] : work) {
        const auto& shape = schema.at(id);
        if (!shape.minimum && !shape.maximum) continue;
        Query query;
        query.projection = {"value"};
        query.patterns.push_back({{false, node}, {false, shape.path}, {true, "value"}});
        std::uint64_t count = 0;
        data->select(query, [&](const Store::Row&) { ++count; });
        if (shape.minimum && count < *shape.minimum)
            violations.push_back({id, node, shape.path, count, *shape.minimum, CardinalityViolation::Kind::MinCount});
        if (shape.maximum && count > *shape.maximum)
            violations.push_back({id, node, shape.path, count, *shape.maximum, CardinalityViolation::Kind::MaxCount});
    }
    return violations;
}

}  // namespace triplebit
