#include <triplebit.hpp>
#include "rdf_value.hpp"
#include "storage/recovery_test.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <map>
#include <set>
#include <stdexcept>
#include <tuple>

namespace triplebit {
namespace {

constexpr std::string_view sh = "<http://www.w3.org/ns/shacl#";
constexpr std::string_view rdf_type = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
constexpr std::string_view rdf_first = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#first>";
constexpr std::string_view rdf_rest = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#rest>";
constexpr std::string_view rdf_nil = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#nil>";
constexpr std::string_view rdfs_class = "<http://www.w3.org/2000/01/rdf-schema#Class>";
constexpr std::string_view rdfs_subclass = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>";
constexpr std::string_view rdf_lang_string = "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString";
constexpr std::string_view xsd_string = "http://www.w3.org/2001/XMLSchema#string";
constexpr std::string_view rdfs_label = "<http://www.w3.org/2000/01/rdf-schema#label>";
constexpr std::string_view rdfs_comment = "<http://www.w3.org/2000/01/rdf-schema#comment>";
constexpr std::string_view xsd_integer = "http://www.w3.org/2001/XMLSchema#integer";
constexpr std::size_t shape_budget = 4096;
constexpr std::size_t list_steps_budget = 16384;
constexpr std::size_t flat_path_predicate_limit = 4;
constexpr std::size_t logical_branch_limit = 4;
constexpr std::size_t qualified_sibling_limit = 8;
constexpr std::size_t node_property_limit = 4;
constexpr std::size_t term_budget = 1024;
constexpr std::size_t checks_budget = 4096;
constexpr std::size_t property_nesting_limit = 4;
constexpr std::size_t closure_budget = 4096;
constexpr std::size_t type_budget = 200000;
constexpr std::size_t relationship_budget = 200000;
constexpr std::size_t length_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t language_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t pattern_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t pattern_rule_budget = 256;
constexpr std::size_t pattern_match_budget = 2'000'000;
constexpr std::size_t inverse_edges_budget = 200000;
constexpr std::size_t inverse_value_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t forward_path_edges_budget = 200000;
constexpr std::size_t forward_path_value_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t closed_edges_budget = 200'000;
constexpr std::size_t closed_predicate_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t numeric_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t pair_bytes_budget = 16 * 1024 * 1024;
constexpr std::size_t report_budget = 4 * 1024 * 1024;

enum class ShapeKind { Unknown, Node, Property };
enum class ForwardPath { None, Sequence, Alternative, OneOrMore, ZeroOrOne, ZeroOrMore };
enum NodeKindMask : unsigned { BlankNode = 1, Iri = 2, Literal = 4 };

unsigned node_kind_mask(std::string_view term) {
    // Match full RDF terms; a lookalike label from another namespace is not a rule.
    if (term == "<http://www.w3.org/ns/shacl#BlankNode>") return BlankNode;
    if (term == "<http://www.w3.org/ns/shacl#IRI>") return Iri;
    if (term == "<http://www.w3.org/ns/shacl#Literal>") return Literal;
    if (term == "<http://www.w3.org/ns/shacl#BlankNodeOrIRI>") return BlankNode | Iri;
    if (term == "<http://www.w3.org/ns/shacl#BlankNodeOrLiteral>") return BlankNode | Literal;
    if (term == "<http://www.w3.org/ns/shacl#IRIOrLiteral>") return Iri | Literal;
    return 0;
}

unsigned value_node_kind(std::string_view term) {
    using detail::RdfKind;
    switch (detail::rdf_value(term).kind) {
        case RdfKind::Blank: return BlankNode;
        case RdfKind::Iri: return Iri;
        case RdfKind::Invalid: return 0;
        // Unknown or ill-typed datatype values are still RDF literals.
        default: return Literal;
    }
}

using TermSet = std::set<std::string, std::less<>>;

struct NumericConstraint {
    std::string_view predicate;
    ShaclResult::Kind kind;
    bool lower, inclusive;
};

constexpr NumericConstraint numeric_constraints[] = {
    {"minInclusive>", ShaclResult::Kind::MinInclusive, true, true},
    {"maxInclusive>", ShaclResult::Kind::MaxInclusive, false, true},
    {"minExclusive>", ShaclResult::Kind::MinExclusive, true, false},
    {"maxExclusive>", ShaclResult::Kind::MaxExclusive, false, false},
};

const NumericConstraint* numeric_constraint(std::string_view predicate) {
    for (const auto& constraint : numeric_constraints)
        if (constraint.predicate == predicate) return &constraint;
    return nullptr;
}

struct NumericBound {
    const NumericConstraint* constraint;  // Points to the static constraint table.
    std::string term;
};

struct PathStep {
    std::string predicate;
    bool inverse;
};

struct Shape {
    ShapeKind kind = ShapeKind::Unknown;
    std::string path, inverse_predicate, datatype, node_kind, in_list, language_list, or_list, and_list, xone_list, not_shape, qualified_shape, node_shape;
    ForwardPath forward_path = ForwardPath::None;
    std::vector<std::string> forward_predicates;
    std::vector<PathStep> flat_steps;
    std::string pattern, pattern_flags, ignored_properties, severity;
    std::optional<bool> unique_language, closed, deactivated, qualified_disjoint;
    bool form_metadata = false, form_order = false, form_default = false, implicit_class = false;
    unsigned allowed_node_kinds = 0;
    std::set<std::string> targets, target_classes, target_subjects_of, target_objects_of, children, classes;
    TermSet required_values, equal_paths, disjoint_paths, strict_order_paths, inclusive_order_paths, messages;
    std::vector<NumericBound> numeric_bounds;
    // References to immutable qualified_shape strings in CompiledShapes::rules.
    // Ordered map nodes are stable across moves of the move-only compiled schema.
    // Borrowing avoids copying up to eight long shape IDs per property rule.
    std::vector<const std::string*> qualified_siblings;
    std::optional<std::uint64_t> minimum, maximum, min_length, max_length, qualified_min, qualified_max;

    bool orders_values() const { return !strict_order_paths.empty() || !inclusive_order_paths.empty(); }

    // Non-reporting conformance may only use this explicit common
    // conjunction; recursion or a constraint not handled by its evaluator
    // cannot be hidden in a nested rule, even when deactivated.
    bool simple_conformance_rules() const {
        return targets.empty() && target_classes.empty() && target_subjects_of.empty() &&
               target_objects_of.empty() && !implicit_class && !form_metadata &&
               or_list.empty() && and_list.empty() && xone_list.empty() && not_shape.empty() &&
               node_shape.empty() && qualified_shape.empty() && !qualified_min && !qualified_max && !qualified_disjoint &&
               in_list.empty() && language_list.empty() && required_values.empty() &&
               !min_length && !max_length && !unique_language && !closed &&
               ignored_properties.empty() && pattern.empty() && pattern_flags.empty() &&
               numeric_bounds.empty() && equal_paths.empty() && disjoint_paths.empty() &&
               !orders_values() && severity.empty() && messages.empty();
    }

    bool simple_term_rules() const {
        return !datatype.empty() || allowed_node_kinds || !classes.empty();
    }

    bool logical_leaf() const {
        return kind != ShapeKind::Property && path.empty() && children.empty() &&
               !minimum && !maximum && simple_conformance_rules() && simple_term_rules();
    }

    bool node_conformance_shape() const {
        return kind != ShapeKind::Property && path.empty() && !minimum && !maximum &&
               simple_conformance_rules() && children.size() <= node_property_limit &&
               (simple_term_rules() || !children.empty());
    }

    bool node_conformance_property() const {
        return kind != ShapeKind::Node && !path.empty() && children.empty() &&
               forward_path == ForwardPath::None && simple_conformance_rules() &&
               (minimum || maximum || simple_term_rules());
    }

    bool constrains_values() const {
        return !datatype.empty() || !classes.empty() || allowed_node_kinds || !in_list.empty() ||
               !required_values.empty() || min_length || max_length ||
               !language_list.empty() || !or_list.empty() || !and_list.empty() || !xone_list.empty() || !not_shape.empty() ||
               !qualified_shape.empty() || qualified_min || qualified_max || qualified_disjoint || !node_shape.empty() ||
               unique_language.value_or(false) || !pattern.empty() ||
               closed.value_or(false) || !numeric_bounds.empty() || !equal_paths.empty() ||
               !disjoint_paths.empty() || orders_values();
    }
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

std::uint64_t bound_term(std::string_view term, std::string_view rule) {
    const auto rdf = detail::rdf_value(term);
    if (rdf.kind != detail::RdfKind::Integer || rdf.datatype != xsd_integer)
        shape_error(std::string(rule) + " requires an xsd:integer literal");
    auto value = rdf.lexical;
    if (value.starts_with('-') && value.size() > 1 &&
        value.substr(1).find_first_not_of('0') == std::string_view::npos) return 0;
    if (value.starts_with('+')) value.remove_prefix(1);
    std::uint64_t count = 0;
    const auto end = std::from_chars(value.data(), value.data() + value.size(), count);
    if (value.empty() || end.ec != std::errc{} || end.ptr != value.data() + value.size())
        shape_error(std::string(rule) + " must be a non-negative 64-bit integer");
    return count;
}

// STR(value) excludes RDF syntax and literal suffixes. Keep the decoded
// storage in the caller so the returned view never refers to a temporary.
std::optional<std::string_view> string_representation(std::string_view term, detail::Text& decoded) {
    using detail::RdfKind;
    const auto value = detail::rdf_value(term);
    if (value.kind == RdfKind::Blank) return std::nullopt;
    if (value.kind == RdfKind::Invalid)
        throw std::invalid_argument("invalid RDF term in SHACL string check");
    if (value.lexical.find('\\') == std::string_view::npos) return value.lexical;
    decoded = detail::unescape(value.lexical, decoded.get_allocator().resource());
    return std::string_view(decoded);
}

std::optional<std::uint64_t> string_length(std::string_view term) {
    detail::Text decoded;
    const auto representation = string_representation(term, decoded);
    if (!representation) return std::nullopt;
    auto lexical = *representation;
    std::uint64_t length = 0;
    while (!lexical.empty()) {
        unsigned cp;
        if (!detail::next_scalar(lexical, cp))
            throw std::invalid_argument("invalid UTF-8 in SHACL string length check");
        ++length;
    }
    return length;
}

char ascii_lower(char c) {
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

std::string lower_language(std::string_view text) {
    std::string lower(text);
    std::transform(lower.begin(), lower.end(), lower.begin(), ascii_lower);
    return lower;
}

std::string language_range(std::string_view term) {
    const auto value = detail::rdf_value(term);
    if (value.kind != detail::RdfKind::String)
        shape_error("sh:languageIn list members must be xsd:string literals");
    const auto range = lower_language(detail::unescape(value.lexical, std::pmr::get_default_resource()));
    if (range == "*") return range;
    // RFC 4647 basic ranges: first subtag is alphabetic; later subtags
    // may contain digits. This is filtering syntax, not a BCP 47 registry lookup.
    bool first = true;
    std::size_t length = 0;
    for (const char c : range) {
        if (c == '-' && length) {
            first = false;
            length = 0;
        } else if (((c >= 'a' && c <= 'z') || (!first && c >= '0' && c <= '9')) && length < 8) {
            ++length;
        } else {
            shape_error("sh:languageIn requires a basic language range");
        }
    }
    if (!length) shape_error("sh:languageIn requires a basic language range");
    return range;
}

bool boolean_parameter(std::string_view term, std::string_view rule) {
    const auto value = detail::rdf_value(term);
    if (value.datatype != "http://www.w3.org/2001/XMLSchema#boolean")
        shape_error(std::string(rule) + " requires an xsd:boolean literal");
    const auto lexical = detail::unescape(value.lexical, std::pmr::get_default_resource());
    const auto first = lexical.find_first_not_of(" \t\r\n");
    const auto last = lexical.find_last_not_of(" \t\r\n");
    const auto flag = first == std::string::npos ? std::string_view{} :
        std::string_view(lexical).substr(first, last - first + 1);
    if (flag == "true" || flag == "1") return true;
    if (flag == "false" || flag == "0") return false;
    shape_error(std::string(rule) + " requires an xsd:boolean literal");
}

detail::Text pattern_parameter(std::string_view term, std::string_view rule) {
    const auto value = detail::rdf_value(term);
    if (value.kind != detail::RdfKind::String)
        shape_error(std::string(rule) + " requires an xsd:string literal");
    return detail::unescape(value.lexical, std::pmr::get_default_resource());
}

bool stamp_datatype(std::string_view term) {
    return term == "<http://www.w3.org/2001/XMLSchema#dateTimeStamp>";
}

bool calendar_datatype(std::string_view term) {
    return term == "<http://www.w3.org/2001/XMLSchema#dateTime>" ||
           term == "<http://www.w3.org/2001/XMLSchema#date>" || stamp_datatype(term);
}

bool floating_datatype(std::string_view term) {
    return term == "<http://www.w3.org/2001/XMLSchema#float>" ||
           term == "<http://www.w3.org/2001/XMLSchema#double>";
}

// Keep exact RDF IRI identity before interpreting a typed literal's
// decoded spelling. Store terms are existing validated RDF tokens.
std::optional<detail::Text> decoded_typed_lexical(std::string_view term, std::string_view expected) {
    if (term.size() < expected.size() + 4 || !term.starts_with('"') ||
        !term.ends_with(expected)) return {};
    term.remove_suffix(expected.size());
    if (!term.ends_with("\"^^")) return {};
    term.remove_suffix(3);
    term.remove_prefix(1);
    return detail::unescape(term, std::pmr::get_default_resource());
}

// For these grammars, XML whiteSpace collapse amounts to trimming the
// supported whitespace from the ends: internal spaces cannot match.
std::string_view trim_xml_space(std::string_view lexical) {
    const auto first = lexical.find_first_not_of(" \t\r\n");
    if (first == std::string_view::npos) return {};
    const auto last = lexical.find_last_not_of(" \t\r\n");
    return lexical.substr(first, last - first + 1);
}

// SHACL checks the lexical datatype, not whether the engine can use a
// value in an arithmetic expression. A valid decimal/scientific spelling
// can round to zero or infinity. Do not use from_chars/sparql numeric
// evaluation to decide whether the original RDF literal is well typed.
// RDF 1.1 uses XSD 1.1 float/double: decimal mantissa, optional signed exponent,
// or one of INF, +INF, -INF, NaN. The whiteSpace facet is collapse.
bool matches_floating_datatype(std::string_view term, std::string_view expected) {
    const auto decoded = decoded_typed_lexical(term, expected);
    if (!decoded) return false;
    const auto lexical = trim_xml_space(*decoded);
    if (lexical.empty()) return false;
    if (lexical == "INF" || lexical == "+INF" || lexical == "-INF" || lexical == "NaN") return true;
    const auto digit = [](char c) { return c >= '0' && c <= '9'; };
    std::size_t i = 0;
    if (lexical[i] == '+' || lexical[i] == '-') ++i;
    const auto before = i;
    while (i < lexical.size() && digit(lexical[i])) ++i;
    bool has_digits = i != before;
    if (i < lexical.size() && lexical[i] == '.') {
        const auto fraction = ++i;
        while (i < lexical.size() && digit(lexical[i])) ++i;
        has_digits |= i != fraction;
    }
    if (!has_digits) return false;
    if (i < lexical.size() && (lexical[i] == 'e' || lexical[i] == 'E')) {
        ++i;
        if (i < lexical.size() && (lexical[i] == '+' || lexical[i] == '-')) ++i;
        const auto exponent = i;
        while (i < lexical.size() && digit(lexical[i])) ++i;
        if (i == exponent) return false;
    }
    return i == lexical.size();
}

// The same calendar parser already checks the engine's bounded years,
// Gregorian day/time/fraction fields and mandatory dateTimeStamp zone.
// Decode and normalize whitespace only for this new datatype constraint.
// Do not widen SPARQL arithmetic, existing date/dateTime datatype checks,
// or the independently bounded SHACL range-parameter profile.
bool matches_stamp_datatype(std::string_view term, std::string_view expected) {
    const auto decoded = decoded_typed_lexical(term, expected);
    if (!decoded) return false;
    const auto lexical = trim_xml_space(*decoded);
    if (lexical.empty() || lexical.find_first_not_of("0123456789-+:TZ.") != std::string_view::npos)
        return false;
    const auto normalized = detail::literal(lexical, "dateTimeStamp", std::pmr::get_default_resource());
    const auto value = detail::rdf_value(normalized);
    return value.kind == detail::RdfKind::DateTime && value.zoned;
}

bool supported_datatype(std::string_view term) {
    if (!iri(term)) return false;
    const auto type = term.substr(1, term.size() - 2);
    if (type == rdf_lang_string || floating_datatype(term) || stamp_datatype(term)) return true;
    if (!type.starts_with(detail::xsd)) return false;
    const auto local = type.substr(detail::xsd.size());
    constexpr std::string_view supported[] = {"string", "boolean", "decimal", "integer", "dateTime", "date",
        "nonPositiveInteger", "negativeInteger", "nonNegativeInteger", "positiveInteger",
        "byte", "short", "int", "long", "unsignedByte", "unsignedShort", "unsignedInt", "unsignedLong"};
    return std::find(std::begin(supported), std::end(supported), local) != std::end(supported);
}

bool matches_datatype(std::string_view term, std::string_view expected) {
    if (floating_datatype(expected)) return matches_floating_datatype(term, expected);
    if (stamp_datatype(expected)) return matches_stamp_datatype(term, expected);
    using detail::RdfKind;
    const auto rdf = detail::rdf_value(term);
    if (rdf.kind != RdfKind::String && rdf.kind != RdfKind::Language &&
        rdf.kind != RdfKind::Boolean && rdf.kind != RdfKind::Integer && rdf.kind != RdfKind::Decimal &&
        rdf.kind != RdfKind::Date && rdf.kind != RdfKind::DateTime)
        return false;  // Includes an ill-typed literal carrying the right datatype IRI.
    const auto actual = rdf.kind == RdfKind::String && rdf.datatype.empty() ? xsd_string : rdf.datatype;
    return actual == expected.substr(1, expected.size() - 2);
}

struct CompiledShapes {
    std::map<std::string, Shape> rules;
    std::map<std::string, TermSet, std::less<>> allowlists, language_ranges, closed_paths, ignored_paths;
    std::map<std::string, std::vector<std::string>, std::less<>> logical_lists;
    std::map<std::string, std::unique_ptr<detail::BoundedRegex>, std::less<>> patterns;
};
struct ListCell {
    std::string first, rest;
};

void shacl_stop(std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
}

CompiledShapes compile_shapes(const Store& source, bool value_types, std::stop_token stop) {
    shacl_stop(stop);
    Query query;
    query.projection = {"s", "p", "o"};
    query.patterns.push_back({{true, "s"}, {true, "p"}, {true, "o"}});
    CompiledShapes result;
    std::map<std::string, ListCell, std::less<>> cells;
    std::map<std::string, std::string, std::less<>> inverse_paths, alternative_paths;
    std::map<std::string, std::pair<ForwardPath, std::string>, std::less<>> repeating_paths;
    TermSet annotated_blanks;
    std::size_t rows = 0;
    source.select_parallel(query, [&](const Store::Row& row) {
        detail::observe_recovery_stage(detail::RecoveryStage::ShaclShapeRow);
        shacl_stop(stop);
        if (++rows > shape_budget || row[0].size() > term_budget ||
            row[1].size() > term_budget || row[2].size() > term_budget)
            throw std::length_error("SHACL shape graph exceeds the supported budget");
        const auto subject = row[0], p = row[1], object = row[2];
        if (p == rdfs_label || p == rdfs_comment) {
            if (value_types && detail::rdf_value(subject).kind == detail::RdfKind::Blank)
                annotated_blanks.emplace(subject);
            return;
        }
        if (!shape_id(subject)) shape_error("shape must be an IRI or blank node");
        if (value_types && (p == rdf_first || p == rdf_rest)) {
            if (subject == rdf_nil) shape_error("rdf:nil cannot have rdf:first or rdf:rest");
            auto& cell = cells[std::string(subject)];
            auto& edge = p == rdf_first ? cell.first : cell.rest;
            if (!edge.empty()) shape_error("SHACL list cells require single rdf:first and rdf:rest values");
            if (p == rdf_rest && !shape_id(object))
                shape_error("SHACL rdf:rest must refer to an IRI or blank list node");
            edge = object;
            return;
        }
        if (value_types && p == "<http://www.w3.org/ns/shacl#inversePath>") {
            // Admit only a single predicate, never a nested inverse operand.
            if (detail::rdf_value(subject).kind != detail::RdfKind::Blank || !iri(object) ||
                !inverse_paths.try_emplace(std::string(subject), object).second)
                shape_error("sh:inversePath requires a blank node with one IRI operand");
            return;
        }
        if (value_types && p == "<http://www.w3.org/ns/shacl#alternativePath>") {
            if (detail::rdf_value(subject).kind != detail::RdfKind::Blank ||
                detail::rdf_value(object).kind != detail::RdfKind::Blank ||
                !alternative_paths.try_emplace(std::string(subject), object).second)
                shape_error("sh:alternativePath requires a blank node with one blank list operand");
            return;
        }
        if (value_types && (p == "<http://www.w3.org/ns/shacl#oneOrMorePath>" ||
                            p == "<http://www.w3.org/ns/shacl#zeroOrOnePath>" ||
                            p == "<http://www.w3.org/ns/shacl#zeroOrMorePath>")) {
            const bool optional = p == "<http://www.w3.org/ns/shacl#zeroOrOnePath>";
            const bool star = p == "<http://www.w3.org/ns/shacl#zeroOrMorePath>";
            const auto kind = optional ? ForwardPath::ZeroOrOne :
                star ? ForwardPath::ZeroOrMore : ForwardPath::OneOrMore;
            if (detail::rdf_value(subject).kind != detail::RdfKind::Blank || !iri(object) ||
                !repeating_paths.try_emplace(std::string(subject), kind, object).second) {
                const auto key = p.substr(sh.size(), p.size() - sh.size() - 1);
                shape_error(std::string("sh:") + std::string(key) + " requires a blank node with one IRI operand");
            }
            return;
        }
        auto& shape = result.rules[std::string(subject)];
        if (p == rdf_type) {
            // A directly declared RDFS class can also be an explicit SHACL
            // node/property shape; its IRI acts as an implicit class target.
            if (value_types && object == rdfs_class) {
                if (!iri(subject)) shape_error("an implicit class target must be an IRI");
                shape.implicit_class = true;
                return;
            }
            const auto kind = object == "<http://www.w3.org/ns/shacl#NodeShape>" ? ShapeKind::Node :
                object == "<http://www.w3.org/ns/shacl#PropertyShape>" ? ShapeKind::Property : ShapeKind::Unknown;
            if (kind == ShapeKind::Unknown || (shape.kind != ShapeKind::Unknown && shape.kind != kind))
                shape_error("only NodeShape and PropertyShape types are supported");
            shape.kind = kind;
            return;
        }
        if (!p.starts_with(sh)) shape_error(p);
        const auto key = p.substr(sh.size());
        const auto* numeric = value_types ? numeric_constraint(key) : nullptr;
        if (key == "targetNode>") {
            const auto kind = value_node_kind(object);
            if (!value_types && kind != Iri)
                shape_error("sh:targetNode must be an IRI in the supported subset");
            if (kind != Iri && kind != Literal)
                shape_error("sh:targetNode requires an IRI or literal");
            // Explicit targets need not exist in the selected data graph.
            // Preserve their RDF tokens; do not coerce numeric spellings.
            shape.targets.emplace(object);
        } else if (value_types && key == "targetClass>") {
            if (!iri(object)) shape_error("sh:targetClass requires an IRI");
            shape.target_classes.emplace(object);
        } else if (value_types && (key == "targetSubjectsOf>" || key == "targetObjectsOf>")) {
            const bool subject = key == "targetSubjectsOf>";
            if (!iri(object))
                shape_error(subject ? "sh:targetSubjectsOf requires an IRI" : "sh:targetObjectsOf requires an IRI");
            auto& predicates = subject ? shape.target_subjects_of : shape.target_objects_of;
            predicates.emplace(object);
        } else if (key == "property>") {
            if (!shape_id(object)) shape_error("sh:property must refer to a property shape");
            shape.children.emplace(object);
        } else if (key == "path>") {
            const bool complex_path = value_types && detail::rdf_value(object).kind == detail::RdfKind::Blank;
            if ((!iri(object) && !complex_path) || !shape.path.empty())
                shape_error("sh:path requires a predicate, single inverse, bounded flat sequence or alternative or single-predicate repetition");
            shape.path = object;
        } else if (key == "minCount>" || key == "maxCount>") {
            auto& bound = key == "minCount>" ? shape.minimum : shape.maximum;
            if (bound) shape_error("cardinality bounds must be single values");
            bound = bound_term(object, "cardinality");
        } else if (value_types && key == "qualifiedValueShape>") {
            if (!shape.qualified_shape.empty() || !shape_id(object))
                shape_error("sh:qualifiedValueShape requires one resource-valued leaf shape");
            shape.qualified_shape = object;
        } else if (value_types && (key == "qualifiedMinCount>" || key == "qualifiedMaxCount>")) {
            auto& bound = key == "qualifiedMinCount>" ? shape.qualified_min : shape.qualified_max;
            if (bound) shape_error("qualified cardinality bounds must be single values");
            bound = bound_term(object, "qualified cardinality");
        } else if (value_types && key == "qualifiedValueShapesDisjoint>") {
            if (shape.qualified_disjoint)
                shape_error("sh:qualifiedValueShapesDisjoint requires one boolean");
            shape.qualified_disjoint = boolean_parameter(object, "sh:qualifiedValueShapesDisjoint");
        } else if (value_types && (key == "minLength>" || key == "maxLength>")) {
            auto& bound = key == "minLength>" ? shape.min_length : shape.max_length;
            if (bound) shape_error("string length bounds must be single values");
            bound = bound_term(object, "string length");
        } else if (numeric) {
            const auto label = std::string("sh:") + std::string(key.substr(0, key.size() - 1));
            const auto value = detail::rdf_value(object);
            const bool numeric_value = detail::is_numeric(value.kind) &&
                (value.kind < detail::RdfKind::Float || !std::isnan(value.number));
            const bool calendar_value = (value.kind == detail::RdfKind::Date ||
                value.kind == detail::RdfKind::DateTime) &&
                (value.datatype == "http://www.w3.org/2001/XMLSchema#dateTime" ||
                 value.datatype == "http://www.w3.org/2001/XMLSchema#date");
            if (!numeric_value && !calendar_value)
                shape_error(label + " requires a supported numeric literal other than NaN or a valid xsd:dateTime/xsd:date literal");
            if (std::any_of(shape.numeric_bounds.begin(), shape.numeric_bounds.end(),
                            [&](const NumericBound& prior) { return prior.constraint == numeric; }))
                shape_error(label + " must be a single value");
            shape.numeric_bounds.push_back({numeric, std::string(object)});
        } else if (value_types && (key == "equals>" || key == "disjoint>")) {
            if (!iri(object)) shape_error("sh:equals and sh:disjoint require a comparison property IRI");
            auto& paths = key == "equals>" ? shape.equal_paths : shape.disjoint_paths;
            paths.emplace(object);
        } else if (value_types && (key == "lessThan>" || key == "lessThanOrEquals>")) {
            if (!iri(object)) shape_error("sh:lessThan and sh:lessThanOrEquals require a comparison property IRI");
            auto& paths = key == "lessThan>" ? shape.strict_order_paths : shape.inclusive_order_paths;
            paths.emplace(object);
        } else if (value_types && key == "datatype>") {
            if (!shape.datatype.empty() || !supported_datatype(object))
                shape_error("sh:datatype requires one supported datatype IRI");
            shape.datatype = object;
        } else if (value_types && key == "nodeKind>") {
            const auto mask = node_kind_mask(object);
            if (shape.allowed_node_kinds || !mask)
                shape_error("sh:nodeKind requires one of the six standard node kind IRIs");
            shape.allowed_node_kinds = mask;
            shape.node_kind = object;
        } else if (value_types && (key == "or>" || key == "and>" || key == "xone>")) {
            auto& list = key == "or>" ? shape.or_list : key == "and>" ? shape.and_list : shape.xone_list;
            if (!list.empty() || !shape_id(object))
                shape_error("sh:" + std::string(key.substr(0, key.size() - 1)) + " requires one RDF list");
            list = object;
        } else if (value_types && key == "node>") {
            if (!shape.node_shape.empty() || !shape_id(object))
                shape_error("sh:node requires one resource-valued node shape");
            shape.node_shape = object;
        } else if (value_types && key == "not>") {
            if (!shape.not_shape.empty() || !shape_id(object))
                shape_error("sh:not requires one resource-valued leaf node shape");
            shape.not_shape = object;
        } else if (value_types && key == "in>") {
            if (!shape.in_list.empty() || !shape_id(object))
                shape_error("sh:in requires one RDF list");
            shape.in_list = object;
        } else if (value_types && key == "languageIn>") {
            if (!shape.language_list.empty() || !shape_id(object))
                shape_error("sh:languageIn requires one RDF list");
            shape.language_list = object;
        } else if (value_types && key == "uniqueLang>") {
            if (shape.unique_language) shape_error("sh:uniqueLang must be a single value");
            shape.unique_language = boolean_parameter(object, "sh:uniqueLang");
        } else if (value_types && key == "severity>") {
            if (!shape.severity.empty() || !iri(object))
                shape_error("sh:severity requires one IRI");
            shape.severity = object;
        } else if (value_types && key == "message>") {
            const auto text = detail::rdf_value(object);
            if (text.kind != detail::RdfKind::String && text.kind != detail::RdfKind::Language)
                shape_error("sh:message requires a string or language-tagged literal");
            const auto canonical = detail::canonical_term(object);
            shape.messages.emplace(canonical ? *canonical : object);
        } else if (value_types && (key == "name>" || key == "description>")) {
            const auto text = detail::rdf_value(object);
            if (text.kind != detail::RdfKind::String && text.kind != detail::RdfKind::Language)
                shape_error("sh:name and sh:description require string or language-tagged literals");
            shape.form_metadata = true;
        } else if (value_types && key == "order>") {
            const auto order = detail::rdf_value(object);
            if (shape.form_order || (order.kind != detail::RdfKind::Integer && order.kind != detail::RdfKind::Decimal) ||
                !std::isfinite(order.number))
                shape_error("sh:order requires one finite integer or decimal literal");
            shape.form_metadata = shape.form_order = true;
        } else if (value_types && key == "defaultValue>") {
            const auto kind = value_node_kind(object);
            if (shape.form_default || (kind != Iri && kind != Literal))
                shape_error("sh:defaultValue requires one IRI or literal in the supported subset");
            shape.form_metadata = shape.form_default = true;
        } else if (value_types && key == "deactivated>") {
            if (shape.deactivated) shape_error("sh:deactivated must be a single value");
            shape.deactivated = boolean_parameter(object, "sh:deactivated");
        } else if (value_types && key == "closed>") {
            if (shape.closed) shape_error("sh:closed must be a single value");
            shape.closed = boolean_parameter(object, "sh:closed");
        } else if (value_types && key == "ignoredProperties>") {
            if (!shape.ignored_properties.empty() || !shape_id(object))
                shape_error("sh:ignoredProperties requires one RDF list");
            shape.ignored_properties = object;
        } else if (value_types && (key == "pattern>" || key == "flags>")) {
            auto& parameter = key == "pattern>" ? shape.pattern : shape.pattern_flags;
            if (!parameter.empty()) shape_error("sh:pattern and sh:flags must be single values");
            parameter = object;
        } else if (value_types && key == "hasValue>") {
            const auto kind = value_node_kind(object);
            // This profile cannot use a blank shapes-graph label to name
            // a required value in the separately selected data graph.
            if (kind != Iri && kind != Literal)
                shape_error("sh:hasValue requires an IRI or literal in the supported subset");
            const auto canonical = detail::canonical_term(object);
            shape.required_values.emplace(canonical ? std::string_view(*canonical) : object);
        } else if (value_types && key == "class>") {
            if (!iri(object)) shape_error("sh:class requires an IRI");
            shape.classes.emplace(object);
        } else {
            shape_error(p);
        }
    }, 1, stop);
    std::set<std::string_view> used_inverse_paths, used_alternative_paths, used_repeating_paths, consumed;
    std::size_t list_steps = 0;
    const auto plain_blank = [&](const std::string& id) {
        return detail::rdf_value(id).kind == detail::RdfKind::Blank &&
               !inverse_paths.contains(id) && !alternative_paths.contains(id) && !repeating_paths.contains(id) &&
               !result.rules.contains(id) && !annotated_blanks.contains(id);
    };
    const auto read_flat_path = [&](std::string_view node, std::string_view error) {
        std::set<std::string_view> visited;
        std::vector<PathStep> steps;
        while (node != rdf_nil) {
            shacl_stop(stop);
            if (visited.size() == flat_path_predicate_limit || !visited.emplace(node).second) shape_error(error);
            const auto cell = cells.find(node);
            if (cell == cells.end() || !plain_blank(cell->first) || cell->second.first.empty() ||
                cell->second.rest.empty()) shape_error(error);
            if (++list_steps > list_steps_budget)
                throw std::length_error("SHACL list traversal exceeds the supported budget");
            consumed.emplace(cell->first);
            const auto& member = cell->second.first;
            if (iri(member)) {
                steps.push_back({member, false});
            } else {
                const auto step = inverse_paths.find(member);
                if (step == inverse_paths.end() || cells.contains(member) || alternative_paths.contains(member) ||
                    repeating_paths.contains(member) || result.rules.contains(member) || annotated_blanks.contains(member))
                    shape_error(error);
                steps.push_back({step->second, true});
                used_inverse_paths.emplace(step->first);
            }
            node = cell->second.rest;
        }
        if (steps.size() < 2) shape_error(error);
        return steps;
    };
    for (auto& [id, shape] : result.rules) {
        shacl_stop(stop);
        if (shape.implicit_class) {
            if (shape.kind == ShapeKind::Unknown)
                shape_error("implicit class targets require explicit NodeShape or PropertyShape type");
            shape.target_classes.emplace(id);
        }
        if (shape.orders_values() && shape.path.empty())
            shape_error("sh:lessThan and sh:lessThanOrEquals require a property shape");
        if (shape.path.empty() || iri(shape.path)) continue;
        const auto inverse = inverse_paths.find(shape.path);
        const auto alternative = alternative_paths.find(shape.path);
        const auto repetition = repeating_paths.find(shape.path);
        const bool is_list = cells.contains(shape.path);
        const bool annotated = result.rules.contains(shape.path) || annotated_blanks.contains(shape.path);
        if (repetition != repeating_paths.end()) {
            if (alternative != alternative_paths.end() || inverse != inverse_paths.end() || is_list || annotated)
                shape_error("a repeating path blank node requires exactly one repetition triple");
            shape.forward_path = repetition->second.first;
            shape.forward_predicates.push_back(repetition->second.second);
            used_repeating_paths.emplace(repetition->first);
        } else if (alternative != alternative_paths.end()) {
            if (inverse != inverse_paths.end() || is_list || annotated)
                shape_error("an alternative path blank node requires exactly one sh:alternativePath triple");
            shape.flat_steps = read_flat_path(alternative->second,
                "SHACL alternative paths require two to four predicate IRIs or single inverse branches in a plain blank RDF list");
            shape.forward_path = ForwardPath::Alternative;
            used_alternative_paths.emplace(alternative->first);
        } else if (inverse != inverse_paths.end() || !is_list) {
            if (inverse == inverse_paths.end() || is_list || annotated)
                shape_error("an inverse path blank node requires exactly one sh:inversePath triple");
            shape.inverse_predicate = inverse->second;
            used_inverse_paths.emplace(inverse->first);
        } else {
            shape.flat_steps = read_flat_path(shape.path,
                "SHACL sequence paths require two to four predicate IRIs or single inverse steps in a plain blank RDF list");
            shape.forward_path = ForwardPath::Sequence;
        }
    }
    if (used_inverse_paths.size() != inverse_paths.size())
        shape_error("sh:inversePath node must be the path of a property shape");
    if (used_alternative_paths.size() != alternative_paths.size())
        shape_error("sh:alternativePath node must be the path of a property shape");
    if (used_repeating_paths.size() != repeating_paths.size())
        shape_error("a repeating path node must be the path of a property shape");
    const auto walk_list = [&](std::string_view node, const auto& add_member) {
        std::set<std::string_view> visited;
        while (node != rdf_nil) {
            shacl_stop(stop);
            if (++list_steps > list_steps_budget)
                throw std::length_error("SHACL list traversal exceeds the supported budget");
            if (!visited.insert(node).second) shape_error("SHACL list cannot contain a cycle");
            const auto cell = cells.find(node);
            if (cell == cells.end() || cell->second.first.empty() || cell->second.rest.empty())
                shape_error("SHACL list cells require rdf:first and rdf:rest");
            add_member(cell->second.first);
            consumed.insert(cell->first);
            node = cell->second.rest;
        }
    };
    const auto defined_shape = [&](const std::string& member) {
        return result.rules.contains(member) && !cells.contains(member) &&
               !inverse_paths.contains(member) && !alternative_paths.contains(member) &&
               !repeating_paths.contains(member);
    };
    const auto valid_logical_leaf = [&](const std::string& member) {
        return defined_shape(member) && result.rules.at(member).logical_leaf();
    };
    for (const auto& [id, shape] : result.rules) {
        shacl_stop(stop);
        const auto compile_logical_list = [&](const std::string& list, std::string_view predicate) {
            if (list.empty()) return;
            auto [it, fresh] = result.logical_lists.try_emplace(list);
            if (fresh) {
                std::string_view node = list;
                std::set<std::string_view> visited, members;
                while (node != rdf_nil) {
                    shacl_stop(stop);
                    const auto cell = cells.find(node);
                    if (it->second.size() == logical_branch_limit || !visited.emplace(node).second ||
                        cell == cells.end() || cell->second.first.empty() || cell->second.rest.empty() ||
                        result.rules.contains(cell->first) || inverse_paths.contains(node) ||
                        alternative_paths.contains(node) || repeating_paths.contains(node) ||
                        annotated_blanks.contains(node))
                        shape_error(std::string(predicate) + " requires a plain acyclic RDF list of two to four defined leaf node shapes");
                    if (++list_steps > list_steps_budget)
                        throw std::length_error("SHACL list traversal exceeds the supported budget");
                    const auto& member = cell->second.first;
                    if (!members.emplace(member).second || !valid_logical_leaf(member))
                        shape_error(std::string(predicate) + " branches must be distinct defined targetless leaf node shapes using only datatype, nodeKind and class");
                    consumed.emplace(cell->first);
                    it->second.emplace_back(member);
                    node = cell->second.rest;
                }
                if (it->second.size() < 2)
                    shape_error(std::string(predicate) + " requires two to four leaf node shapes");
            }
        };
        compile_logical_list(shape.or_list, "sh:or");
        compile_logical_list(shape.and_list, "sh:and");
        compile_logical_list(shape.xone_list, "sh:xone");
        if (!shape.not_shape.empty() && !valid_logical_leaf(shape.not_shape))
            shape_error("sh:not requires a defined targetless leaf node shape using only datatype, nodeKind and class");
        if (!shape.node_shape.empty()) {
            if (!defined_shape(shape.node_shape) || !result.rules.at(shape.node_shape).node_conformance_shape())
                shape_error("sh:node requires a defined targetless node shape with simple term checks and at most four leaf properties");
            if (!shape.path.empty() && (shape.forward_path != ForwardPath::None ||
                (!iri(shape.path) && shape.inverse_predicate.empty())))
                shape_error("sh:node on a property requires a direct predicate or single inverse path");
            for (const auto& child : result.rules.at(shape.node_shape).children) {
                shacl_stop(stop);
                if (!defined_shape(child) || !result.rules.at(child).node_conformance_property())
                    shape_error("sh:node child requires a defined targetless direct or single inverse leaf property with simple checks or cardinality");
                const auto& property = result.rules.at(child);
                if (!iri(property.path) && property.inverse_predicate.empty())
                    shape_error("sh:node child requires a direct predicate or single inverse path");
            }
        }
        if (!shape.qualified_shape.empty() || shape.qualified_min || shape.qualified_max || shape.qualified_disjoint) {
            if (shape.qualified_shape.empty() || (!shape.qualified_min && !shape.qualified_max) ||
                !valid_logical_leaf(shape.qualified_shape))
                shape_error("qualified cardinality requires one defined targetless leaf node shape and at least one bound");
            if (shape.path.empty() || shape.kind == ShapeKind::Node || shape.forward_path != ForwardPath::None ||
                (!iri(shape.path) && shape.inverse_predicate.empty()))
                shape_error("qualified cardinality requires a direct predicate or single inverse property path");
        }
        if (!shape.in_list.empty()) {
            auto [it, fresh] = result.allowlists.try_emplace(shape.in_list);
            if (fresh) walk_list(shape.in_list, [&](const std::string& value) {
                const auto kind = value_node_kind(value);
                // A shapes-graph blank label cannot name a value in a different
                // data graph in this standalone profile.
                if (kind != Iri && kind != Literal)
                    shape_error("sh:in list members must be IRIs or literals in the supported subset");
                const auto canonical = detail::canonical_term(value);
                it->second.emplace(canonical ? *canonical : value);
            });
        }
        if (!shape.language_list.empty()) {
            auto [it, fresh] = result.language_ranges.try_emplace(shape.language_list);
            if (fresh) walk_list(shape.language_list, [&](const std::string& value) {
                it->second.emplace(language_range(value));
            });
        }
        if (!shape.ignored_properties.empty()) {
            if (!shape.closed) shape_error("sh:ignoredProperties requires sh:closed");
            auto [it, fresh] = result.ignored_paths.try_emplace(shape.ignored_properties);
            if (fresh) walk_list(shape.ignored_properties, [&](const std::string& value) {
                if (!iri(value)) shape_error("sh:ignoredProperties list members must be IRIs");
                it->second.emplace(value);
            });
        }
        if (shape.closed && !shape.path.empty())
            shape_error("sh:closed is supported only on node shapes");
        if (!shape.pattern_flags.empty() && shape.pattern.empty())
            shape_error("sh:flags requires sh:pattern");
        if (!shape.pattern.empty()) {
            if (result.patterns.size() == pattern_rule_budget)
                throw std::length_error("SHACL pattern rules exceed the supported budget");
            const auto pattern = pattern_parameter(shape.pattern, "sh:pattern");
            const auto flags = shape.pattern_flags.empty() ? detail::Text{} :
                pattern_parameter(shape.pattern_flags, "sh:flags");
            // Validate rule syntax even when its targets have no values.
            result.patterns.emplace(id, std::make_unique<detail::BoundedRegex>(pattern, flags));
        }
        if (shape.path.empty()) {
            if (shape.form_metadata) shape_error("SHACL form metadata requires a property shape in the supported subset");
            if (shape.unique_language) shape_error("sh:uniqueLang requires a property shape");
            if (shape.kind == ShapeKind::Property || shape.minimum || shape.maximum)
                shape_error("a property shape requires sh:path");
        } else if (shape.kind == ShapeKind::Node || (!value_types && !shape.children.empty())) {
            shape_error("node shapes cannot have sh:path; legacy nested property shapes are not supported");
        }
        TermSet* allowed = nullptr;
        if (shape.closed.value_or(false))
            allowed = &result.closed_paths.try_emplace(id).first->second;
        for (const auto& child : shape.children) {
            const auto property = result.rules.find(child);
            if (property == result.rules.end() || property->second.path.empty())
                shape_error("sh:property refers to a missing or non-property shape");
            // Only a direct predicate path authorises an outgoing edge.
            if (allowed && iri(property->second.path))
                allowed->insert(property->second.path);
        }
    }
    if (value_types) {
        // A bounded DAG is supported, never recursive SHACL. Validate all
        // declared links before evaluation, even disabled/unreachable shapes.
        std::map<std::string_view, std::size_t> heights;
        std::set<std::string_view> active;
        const auto height = [&](const auto& self, const std::string& id, std::size_t depth) -> std::size_t {
            shacl_stop(stop);
            if (depth > property_nesting_limit)
                shape_error("SHACL property nesting exceeds the supported depth");
            if (active.contains(id)) shape_error("recursive SHACL property shapes are not supported");
            if (const auto known = heights.find(id); known != heights.end()) {
                if (known->second > property_nesting_limit - depth)
                    shape_error("SHACL property nesting exceeds the supported depth");
                return known->second;
            }
            active.emplace(id);
            std::size_t longest = 0;
            for (const auto& child : result.rules.at(id).children)
                longest = std::max(longest, self(self, result.rules.find(child)->first, depth + 1) + 1);
            active.erase(id);
            heights.emplace(id, longest);
            return longest;
        };
        for (const auto& [id, shape] : result.rules) height(height, id, 0);

        // SHACL 1.0 sibling shapes depend on the shapes graph, not which
        // parents or sibling properties are targeted/active for this focus.
        // All property links and qualified leaf declarations were already
        // checked above. Form the union over every parent of each Q, subtract
        // Q's own leaf resource (not merely Q's property identifier), dedup.
        // Each relevant parent's distinct leaf inventory can contain at most
        // nine resources (own + eight others); the cross-parent union can
        // contain at most eight siblings. Borrow stable strings from rules.
        const bool has_disjoint = std::any_of(result.rules.begin(), result.rules.end(),
            [](const auto& entry) { return entry.second.qualified_disjoint.value_or(false); });
        if (has_disjoint) {
            for (const auto& [parent_id, parent] : result.rules) {
                shacl_stop(stop);
                bool relevant = false;
                for (const auto& child : parent.children) {
                    shacl_stop(stop);
                    relevant |= result.rules.at(child).qualified_disjoint.value_or(false);
                }
                if (!relevant) continue;
                std::map<std::string_view, const std::string*> leaves;
                for (const auto& child : parent.children) {
                    shacl_stop(stop);
                    const auto& leaf = result.rules.at(child).qualified_shape;
                    if (leaf.empty()) continue;
                    leaves.try_emplace(leaf, &leaf);
                    if (leaves.size() > qualified_sibling_limit + 1)
                        shape_error("qualified disjoint sibling shapes exceed the supported eight distinct leaf limit");
                }
                for (const auto& child : parent.children) {
                    shacl_stop(stop);
                    auto& q = result.rules.at(child);
                    if (!q.qualified_disjoint.value_or(false)) continue;
                    for (const auto& [leaf, resource] : leaves) {
                        shacl_stop(stop);
                        if (leaf == q.qualified_shape) continue;
                        auto& siblings = q.qualified_siblings;
                        if (std::any_of(siblings.begin(), siblings.end(), [&](const auto* s) { return *s == leaf; }))
                            continue;
                        if (siblings.size() == qualified_sibling_limit)
                            shape_error("qualified disjoint sibling shapes exceed the supported eight distinct leaf limit");
                        siblings.push_back(resource);
                    }
                }
            }
            // Fix a deterministic order independent of parent-link discovery.
            for (auto& [id, shape] : result.rules) {
                shacl_stop(stop);
                std::sort(shape.qualified_siblings.begin(), shape.qualified_siblings.end(),
                          [](const auto* left, const auto* right) { return *left < *right; });
            }
        }
    }
    if (consumed.size() != cells.size())
        shape_error("RDF list cells must belong to a sh:in or sh:languageIn rule, sh:ignoredProperties, or a supported forward path; bounded sh:or lists are also supported, as are bounded sh:and and sh:xone lists");
    shacl_stop(stop);
    return result;
}


std::vector<ShaclResult> validate(const Dataset& dataset, std::string_view data_graph,
                                  std::string_view shapes_graph, bool value_types, std::stop_token stop) {
    shacl_stop(stop);
    if (shapes_graph.empty() || data_graph == shapes_graph)
        throw std::invalid_argument("SHACL requires a separate named shapes graph");
    std::optional<Store> data, shapes;
    dataset.visit_graphs([&](std::string_view name, const Store& graph) {
        shacl_stop(stop);
        if (name == data_graph) data = graph;
        if (name == shapes_graph) shapes = graph;
    });
    if (!data || !shapes) throw std::invalid_argument("SHACL data or shapes graph does not exist");
    const auto schema = compile_shapes(*shapes, value_types, stop);
    using Kind = ShaclResult::Kind;
    std::size_t type_steps = 0, relationship_steps = 0, closure_nodes = 0, report_bytes = 0;
    std::size_t length_bytes = 0, language_bytes = 0, pattern_bytes = 0;
    std::size_t inverse_edges = 0, inverse_value_bytes = 0;
    std::size_t forward_path_edges = 0, forward_path_value_bytes = 0;
    std::size_t remaining_pattern_work = pattern_match_budget;
    std::size_t closed_edges = 0, closed_predicate_bytes = 0, numeric_bytes = 0, pair_bytes = 0;
    const auto step = [&] {
        shacl_stop(stop);
        if (++type_steps > type_budget) throw std::length_error("SHACL class and value checks exceed the supported budget");
    };
    std::map<std::string, std::set<std::string, std::less<>>> subclasses;
    const auto subclass_set = [&](const std::string& expected) -> const std::set<std::string, std::less<>>& {
        auto [it, fresh] = subclasses.try_emplace(expected);
        auto& descendants = it->second;
        if (fresh) {
            std::vector<std::string> remaining;
            const auto visit = [&](std::string_view id) {
                if (id.size() > term_budget)
                    throw std::length_error("SHACL subclass term exceeds the supported budget");
                if (descendants.emplace(id).second) {
                    if (++closure_nodes > closure_budget)
                        throw std::length_error("SHACL subclass closure exceeds the supported budget");
                    remaining.emplace_back(id);
                }
            };
            visit(expected);
            while (!remaining.empty()) {
                auto current = std::move(remaining.back());
                remaining.pop_back();
                Query child_query;
                child_query.projection = {"child"};
                child_query.patterns.push_back({{true, "child"}, {false, std::string(rdfs_subclass)}, {false, current}});
                data->select_parallel(child_query, [&](const Store::Row& row) { step(); visit(row[0]); }, 1, stop);
            }
        }
        return descendants;
    };
    const auto matches_class = [&](std::string_view term, const std::string& expected) {
        if (!shape_id(term)) return false;
        const auto& descendants = subclass_set(expected);
        Query type_query;
        type_query.projection = {"type"};
        type_query.patterns.push_back({{false, std::string(term)}, {false, std::string(rdf_type)}, {true, "type"}});
        bool match = false;
        data->select_parallel(type_query, [&](const Store::Row& row) { step(); match |= descendants.contains(row[0]); }, 1, stop);
        return match;
    };
    // All explicit target selectors form a union. A property shape shared
    // by multiple node shapes still checks each focus once.
    using FocusCheck = std::pair<std::string, std::string>;
    std::set<FocusCheck> work;
    std::vector<const FocusCheck*> pending;
    const auto enqueue = [&](const std::string& id, std::string_view node) {
        shacl_stop(stop);
        // A disabled property shape remains a declared path of a closed
        // parent, but contributes no validation work through that parent.
        if (schema.rules.at(id).deactivated.value_or(false)) return;
        if (node.size() > term_budget) throw std::length_error("SHACL focus term exceeds the supported budget");
        const auto [entry, fresh] = work.emplace(id, node);
        if (work.size() > checks_budget)
            throw std::length_error("SHACL property checks exceed the supported budget");
        if (fresh) pending.push_back(&*entry);
    };
    for (const auto& [id, shape] : schema.rules) {
        shacl_stop(stop);
        // Compilation still checks every shape. Only evaluation is skipped;
        // an active child with its own targets can still be evaluated.
        if (shape.deactivated.value_or(false)) continue;
        const auto add_focus = [&](std::string_view node) {
            if (!shape.path.empty() || shape.constrains_values()) enqueue(id, node);
            if (shape.path.empty())
                for (const auto& child : shape.children) enqueue(child, node);
        };
        for (const auto& node : shape.targets) add_focus(node);
        for (const auto& target_class : shape.target_classes) {
            for (const auto& type : subclass_set(target_class)) {
                Query focus_query;
                focus_query.projection = {"focus"};
                focus_query.patterns.push_back({{true, "focus"}, {false, std::string(rdf_type)}, {false, type}});
                data->select_parallel(focus_query, [&](const Store::Row& row) { step(); add_focus(row[0]); }, 1, stop);
            }
        }
        const auto select_relationship = [&](const std::string& predicate, bool subject) {
            const Query::Term focus{true, "focus"}, other{true, "other"};
            Query query;
            query.projection = {"focus"};
            query.patterns.push_back({subject ? focus : other, {false, predicate}, subject ? other : focus});
            // Charge matched edges before deduplicating the work. Thousands
            // of links to the same focus must not bypass the traversal cap.
            data->select_parallel(query, [&](const Store::Row& row) {
                if (++relationship_steps > relationship_budget)
                    throw std::length_error("SHACL relationship targets exceed the supported budget");
                add_focus(row[0]);
            }, 1, stop);
        };
        for (const auto& predicate : shape.target_subjects_of) select_relationship(predicate, true);
        for (const auto& predicate : shape.target_objects_of) select_relationship(predicate, false);
    }

    std::vector<ShaclResult> violations;
    // Initial checks retain the original lexical order. Nested property
    // checks may add new focus/shape pairs; set entries remain stable.
    std::sort(pending.begin(), pending.end(), [](const auto* a, const auto* b) { return *a < *b; });
    for (std::size_t i = 0; i < pending.size(); ++i) {
        const auto& [id, node] = *pending[i];
        detail::observe_recovery_stage(detail::RecoveryStage::ShaclFocusCheck);
        shacl_stop(stop);
        const auto& shape = schema.rules.at(id);
        if (!shape.minimum && !shape.maximum && !shape.constrains_values() &&
            (shape.path.empty() || shape.children.empty())) continue;
        const auto* allowlist = shape.in_list.empty() ? nullptr : &schema.allowlists.at(shape.in_list);
        const auto* ranges = shape.language_list.empty() ? nullptr : &schema.language_ranges.at(shape.language_list);
        const bool unique_language = shape.unique_language.value_or(false);
        auto* pattern = shape.pattern.empty() ? nullptr : schema.patterns.at(id).get();
        // One count per full, lower-case tag, scoped to this focus and property.
        std::map<std::string, std::uint64_t, std::less<>> language_counts;
        std::size_t message_bytes = 0;
        for (const auto& message : shape.messages) message_bytes += sizeof(std::string) + message.size();
        const auto append = [&](Kind kind, std::uint64_t count, std::uint64_t bound,
                                std::string_view value = {}, std::string_view expected = {},
                                std::optional<std::uint64_t> length = {},
                                std::optional<std::string_view> result_path = {},
                                std::string_view comparison = {}) {
            shacl_stop(stop);
            const auto path = result_path.value_or(shape.path);
            // Check lengths before allocating copies of potentially large RDF values.
            const auto inverse = result_path ? std::string_view{} : std::string_view(shape.inverse_predicate);
            const std::size_t fixed = id.size() + node.size() + path.size() + inverse.size() + sizeof(ShaclResult) + message_bytes + shape.severity.size();
            if (fixed > report_budget - report_bytes || value.size() > report_budget - report_bytes - fixed ||
                expected.size() > report_budget - report_bytes - fixed - value.size() ||
                comparison.size() > report_budget - report_bytes - fixed - value.size() - expected.size())
                throw std::length_error("SHACL validation report exceeds the supported budget");
            report_bytes += fixed + value.size() + expected.size() + comparison.size();
            violations.push_back({id, node, std::string(path), count, bound, kind, std::string(value),
                                  std::string(expected), length, std::string(inverse), std::string(comparison),
                                  {shape.messages.begin(), shape.messages.end()}, shape.severity});
        };
        // Only retain matches to compiled terms, never arbitrary data values.
        // The views refer to immutable strings in the compiled rules.
        std::set<std::string_view, std::less<>> present;
        const bool pair_rules = !shape.equal_paths.empty() || !shape.disjoint_paths.empty() || shape.orders_values();
        TermSet value_terms;
        const auto charge_pair_term = [&](std::string_view value) {
            if (value.size() > pair_bytes_budget - pair_bytes)
                throw std::length_error("SHACL property pair checks exceed the supported byte budget");
            pair_bytes += value.size();
        };
        const auto retain_pair_term = [&](TermSet& terms, std::string_view value) {
            step();
            charge_pair_term(value);
            // Compare RDF term identity, including blank nodes in this data graph,
            // not SPARQL numeric/string value equality or any shape-graph label.
            const auto canonical = detail::canonical_term(value);
            if (canonical) terms.emplace(*canonical);
            else terms.emplace(value);
        };
        const auto read_path = [&](std::string_view from, std::string_view predicate, bool inverse, const auto& visit) {
            // A literal cannot be an RDF subject, but can be an inverse focus.
            if (!inverse && !shape_id(from)) return;
            Query query;
            query.projection = {"value"};
            const Query::Term focus{false, std::string(from)}, value{true, "value"};
            query.patterns.push_back({inverse ? value : focus, {false, std::string(predicate)},
                                      inverse ? focus : value});
            data->select_parallel(query, [&](const Store::Row& row) {
                if (inverse) {
                    if (++inverse_edges > inverse_edges_budget ||
                        row[0].size() > inverse_value_bytes_budget - inverse_value_bytes)
                        throw std::length_error("SHACL inverse path checks exceed the supported edge or byte budget");
                    inverse_value_bytes += row[0].size();
                }
                visit(row[0]);
            }, 1, stop);
        };
        const auto charge_range_bytes = [&](std::string_view value, std::string_view bound = {}) {
            const auto remaining = numeric_bytes_budget - numeric_bytes;
            if (value.size() > remaining || bound.size() > remaining - value.size())
                throw std::length_error("SHACL numeric checks exceed the supported byte budget (shared numeric/calendar range, calendar/floating datatype and disjunction leaf checks; includes sh:and and sh:xone and sh:not and qualified cardinality and sh:node)");
            numeric_bytes += value.size() + bound.size();
        };
        // Report-free simple term checks, also used by prior logical and
        // qualified leaf constraints. Every active predicate runs.
        const auto simple_conforms = [&](const Shape& branch, std::string_view value) {
            bool conforms = true;
            if (!branch.datatype.empty()) {
                step();
                charge_range_bytes(value);
                if (!matches_datatype(value, branch.datatype)) conforms = false;
            }
            if (branch.allowed_node_kinds) {
                step();
                charge_range_bytes(value);
                if (!(branch.allowed_node_kinds & value_node_kind(value))) conforms = false;
            }
            for (const auto& required : branch.classes) {
                step();
                charge_range_bytes(value);
                if (!matches_class(value, required)) conforms = false;
            }
            return conforms;
        };
        const auto node_conforms = [&](const std::string& id, std::string_view focus) {
            // No worklist, report allocation, memoized answers, or unbounded
            // recursion. Each active invocation consumes shared work, even a
            // missing field; every matched RDF value, including pure
            // cardinality, is charged independently of term predicates.
            step();
            const auto& nested = schema.rules.at(id);
            if (nested.deactivated.value_or(false)) return true;
            charge_range_bytes(focus);
            bool conforms = simple_conforms(nested, focus);
            for (const auto& child : nested.children) {
                step();
                const auto& property = schema.rules.at(child);
                if (property.deactivated.value_or(false)) continue;
                charge_range_bytes(focus);
                std::uint64_t count = 0;
                const bool inverse = !property.inverse_predicate.empty();
                read_path(focus, inverse ? property.inverse_predicate : property.path, inverse,
                          [&](std::string_view term) {
                    detail::observe_recovery_stage(detail::RecoveryStage::ShaclNodeChildValue);
                    step();
                    charge_range_bytes(term);
                    ++count;
                    if (!simple_conforms(property, term)) conforms = false;
                });
                if ((property.minimum && count < *property.minimum) ||
                    (property.maximum && count > *property.maximum)) conforms = false;
                // Continue other children despite false: later processing
                // refusal or cancellation must abort, not be hidden.
            }
            return conforms;
        };
        std::uint64_t qualified_count = 0;
        const auto check_value = [&](std::string_view value) {
            shacl_stop(stop);
            // On a property shape sh:property validates each value node.
            // Charge duplicate witnesses too, before deduplicating work.
            if (!shape.path.empty()) {
                for (const auto& child : shape.children) { step(); enqueue(child, value); }
            }
            if (pair_rules) retain_pair_term(value_terms, value);
            for (const auto& bound : shape.numeric_bounds) {
                step();
                // Charge both terms per comparison, including valid values.
                charge_range_bytes(value, bound.term);
                const auto order = detail::compare_values(value, bound.term, false, std::pmr::get_default_resource());
                // Shared SPARQL comparison keeps integer/decimal and calendar
                // fractional digits exact, normalizing explicit timezones.
                // Return code 2 is unordered (NaN), never a relational success.
                const auto& rule = *bound.constraint;
                const bool matches = order && *order != 2 &&
                    ((rule.inclusive && *order == 0) || (rule.lower ? *order > 0 : *order < 0));
                if (!matches) append(rule.kind, 0, 0, value, bound.term);
            }
            if (!shape.datatype.empty()) {
                step();
                // Calendar fractions and floating lexical forms can be long,
                // including valid inputs; share the range token budget.
                if (calendar_datatype(shape.datatype) || floating_datatype(shape.datatype)) charge_range_bytes(value);
                if (!matches_datatype(value, shape.datatype)) append(Kind::Datatype, 0, 0, value, shape.datatype);
            }
            for (const auto& required : shape.classes) {
                step();
                if (!matches_class(value, required)) append(Kind::Class, 0, 0, value, required);
            }
            if (shape.allowed_node_kinds) {
                step();
                if (!(shape.allowed_node_kinds & value_node_kind(value)))
                    append(Kind::NodeKind, 0, 0, value, shape.node_kind);
            }
            const auto leaf_conforms = [&](const std::string& id) {
                step();
                const auto& leaf = schema.rules.at(id);
                return leaf.deactivated.value_or(false) || simple_conforms(leaf, value);
            };
            const auto check_logical = [&](const std::string& list, Kind kind) {
                if (list.empty()) return;
                const auto& members = schema.logical_lists.at(list);
                std::size_t conforming = 0;
                // Never short-circuit after an earlier member determines truth.
                // Branch findings are not emitted.
                for (const auto& id : members) conforming += leaf_conforms(id);
                const bool conforms = kind == Kind::Or ? conforming > 0 :
                                      kind == Kind::And ? conforming == members.size() : conforming == 1;
                if (!conforms) append(kind, 0, 0, value, list);
            };
            check_logical(shape.or_list, Kind::Or);
            check_logical(shape.and_list, Kind::And);
            check_logical(shape.xone_list, Kind::Xone);
            if (!shape.not_shape.empty() && leaf_conforms(shape.not_shape))
                append(Kind::Not, 0, 0, value, shape.not_shape);
            if (!shape.node_shape.empty() && !node_conforms(shape.node_shape, value))
                append(Kind::Node, 0, 0, value, shape.node_shape);
            // For the admitted direct/inverse path, a fixed predicate
            // and focus identify exactly one RDF triple per distinct value.
            // Evaluate the leaf once even when both bounds apply, never
            // stop at the threshold or swallow a processing refusal.
            if (!shape.qualified_shape.empty()) {
                const bool own_conforms = leaf_conforms(shape.qualified_shape);
                bool sibling_conforms = false;
                // Even when own does not conform, or an earlier sibling
                // already matched, a later processing failure MUST abort.
                for (const auto* sibling : shape.qualified_siblings)
                    sibling_conforms |= leaf_conforms(*sibling);
                if (own_conforms && !sibling_conforms) ++qualified_count;
            }
            if (shape.min_length || shape.max_length) {
                // Bound actual lexical work, even if validation produces no violations.
                if (value.size() > length_bytes_budget - length_bytes)
                    throw std::length_error("SHACL string length checks exceed the supported byte budget");
                length_bytes += value.size();
                const auto length = string_length(value);
                if (shape.min_length) {
                    step();
                    if (!length || *length < *shape.min_length)
                        append(Kind::MinLength, 0, *shape.min_length, value, {}, length);
                }
                if (shape.max_length) {
                    step();
                    if (!length || *length > *shape.max_length)
                        append(Kind::MaxLength, 0, *shape.max_length, value, {}, length);
                }
            }
            if (pattern) {
                step();
                if (value.size() > pattern_bytes_budget - pattern_bytes)
                    throw std::length_error("SHACL pattern checks exceed the supported byte budget");
                pattern_bytes += value.size();
                detail::Text decoded;
                const auto representation = string_representation(value, decoded);
                if (!representation || !pattern->matches(*representation, remaining_pattern_work))
                    append(Kind::Pattern, 0, 0, value, shape.pattern);
            }
            if (ranges || unique_language) {
                step();
                if (value.size() > language_bytes_budget - language_bytes)
                    throw std::length_error("SHACL language checks exceed the supported byte budget");
                language_bytes += value.size();
                const auto language = detail::rdf_value(value).language;
                const auto tag = lower_language(language);
                if (ranges) {
                    bool matches = false;
                    if (!tag.empty()) {
                        for (const auto& range : *ranges) {
                            step();
                            if (range == "*" || tag == range ||
                                (tag.starts_with(range) && tag.size() > range.size() && tag[range.size()] == '-')) {
                                matches = true;
                                break;
                            }
                        }
                    }
                    if (!matches) append(Kind::LanguageIn, 0, 0, value, shape.language_list);
                }
                if (unique_language && !tag.empty()) ++language_counts[tag];
            }
            if (allowlist) step();
            if (!shape.required_values.empty()) step(); // Count even after all values are found.
            const bool needs_values = present.size() != shape.required_values.size();
            if (allowlist || needs_values) {
                // RDF term identity, never numeric or language-string coercion.
                const auto canonical = detail::canonical_term(value);
                const auto term = canonical ? std::string_view(*canonical) : value;
                if (allowlist && !allowlist->contains(term))
                    append(Kind::In, 0, 0, value, shape.in_list);
                if (needs_values) {
                    const auto entry = shape.required_values.find(term);
                    if (entry != shape.required_values.end()) present.emplace(*entry);
                }
            }
        };
        std::uint64_t count = 0;
        if (shape.path.empty()) {
            // On a node shape the focus is the one and only value node.
            check_value(node);
            if (shape.closed.value_or(false) && shape_id(node)) {
                const auto& paths = schema.closed_paths.at(id);
                // Reuse a shared RDF list instead of copying it for every closed shape.
                const auto* ignored = shape.ignored_properties.empty() ? nullptr
                    : &schema.ignored_paths.at(shape.ignored_properties);
                Query outgoing;
                outgoing.projection = {"predicate", "value"};
                outgoing.patterns.push_back({{false, node}, {true, "predicate"}, {true, "value"}});
                data->select_parallel(outgoing, [&](const Store::Row& row) {
                    const auto predicate = row[0];
                    // Budget permitted edges too; an all-valid hub must not bypass the cap.
                    if (++closed_edges > closed_edges_budget ||
                        predicate.size() > closed_predicate_bytes_budget - closed_predicate_bytes)
                        throw std::length_error("SHACL closed shape checks exceed the supported edge or byte budget");
                    closed_predicate_bytes += predicate.size();
                    if (!paths.contains(predicate) && (!ignored || !ignored->contains(predicate)))
                        append(Kind::Closed, 0, 0, row[1], {}, {}, predicate);
                }, 1, stop);
            }
        } else if (shape.forward_path != ForwardPath::None) {
            const bool sequence = shape.forward_path == ForwardPath::Sequence;
            const bool star = shape.forward_path == ForwardPath::ZeroOrMore;
            const bool repeat = shape.forward_path == ForwardPath::OneOrMore || star;
            const bool optional = shape.forward_path == ForwardPath::ZeroOrOne;
            const auto charge = [&](std::string_view term) {
                // Charge each matched edge, even duplicate terminal values.
                if (++forward_path_edges > forward_path_edges_budget ||
                    term.size() > forward_path_value_bytes_budget - forward_path_value_bytes)
                    throw std::length_error(sequence
                        ? "SHACL sequence path checks exceed the supported edge or byte budget"
                        : (repeat || optional) ? "SHACL repeating path checks exceed the supported edge or byte budget"
                        : "SHACL alternative path checks exceed the supported edge or byte budget");
                forward_path_value_bytes += term.size();
            };
            TermSet terminals;
            const auto terminal = [&](std::string_view term) -> const std::string* {
                charge(term);
                const auto [at, fresh] = terminals.emplace(term);
                if (!fresh) return nullptr;
                ++count;
                check_value(term);
                return &*at;
            };
            if (sequence) {
                TermSet frontier{std::string(node)};
                for (std::size_t i = 0; i < shape.flat_steps.size() && !frontier.empty(); ++i) {
                    const auto& step = shape.flat_steps[i];
                    if (i + 1 == shape.flat_steps.size()) {
                        for (const auto& focus : frontier) read_path(focus, step.predicate, step.inverse, terminal);
                        break;
                    }
                    TermSet next;
                    for (const auto& focus : frontier) {
                        read_path(focus, step.predicate, step.inverse, [&](std::string_view term) {
                            charge(term); // Even duplicate witnesses and dead ends consume the shared budget.
                            // A literal can be the object of the next inverse step only.
                            if (shape.flat_steps[i + 1].inverse || shape_id(term)) next.emplace(term);
                        });
                    }
                    // Deduplicate at this step only. A later step can visit the same RDF term again.
                    frontier = std::move(next);
                }
            } else if (optional) {
                // The zero-length value is the focus itself, even without a
                // triple in the data graph or when the focus is a literal.
                // Do not store or charge a fictitious matched edge for it.
                count = 1;
                check_value(node);
                read_path(node, shape.forward_predicates[0], false, [&](std::string_view term) {
                    if (term == node) charge(term); // An actual self-edge still consumes the budget.
                    else terminal(term);
                });
            } else if (repeat) {
                // Expand the focus first. One-or-more counts it only if an
                // actual edge leads back to it. Zero-or-more counts it once
                // without charging an edge, even for an absent or literal focus.
                if (star) {
                    count = 1;
                    check_value(node);
                }
                // Set entries remain stable until this traversal ends.
                std::vector<std::string_view> pending{node};
                while (!pending.empty()) {
                    const auto current = pending.back();
                    pending.pop_back();
                    read_path(current, shape.forward_predicates[0], false, [&](std::string_view term) {
                        if (star && term == node) {
                            charge(term); // Real edges back to the focus still count as work.
                            return;
                        }
                        const auto* reached = terminal(term);
                        if (reached && *reached != node && shape_id(*reached))
                            pending.emplace_back(*reached);
                    });
                }
            } else {
                for (const auto& branch : shape.flat_steps)
                    read_path(node, branch.predicate, branch.inverse, terminal);
            }
        } else {
            const bool inverse = !shape.inverse_predicate.empty();
            read_path(node, inverse ? shape.inverse_predicate : shape.path, inverse,
                      [&](std::string_view value) { ++count; check_value(value); });
        }
        const auto compare_property = [&](const std::string& predicate, Kind kind) {
            step(); // Also charge comparisons between empty sets.
            TermSet other_terms;
            if (predicate != shape.path) {
                read_path(node, predicate, false, [&](std::string_view value) { retain_pair_term(other_terms, value); });
            }
            const auto& other = predicate == shape.path ? value_terms : other_terms;
            // Equals reports the symmetric difference, disjoint the intersection.
            // Charge the left set again for each comparison property.
            for (const auto& value : value_terms) {
                step();
                if (other.contains(value) == (kind == Kind::Disjoint))
                    append(kind, 0, 0, value, predicate);
            }
            if (kind == Kind::Equals && &other != &value_terms) {
                for (const auto& value : other) {
                    step();
                    if (!value_terms.contains(value)) append(kind, 0, 0, value, predicate);
                }
            }
        };
        for (const auto& predicate : shape.equal_paths) compare_property(predicate, Kind::Equals);
        for (const auto& predicate : shape.disjoint_paths) compare_property(predicate, Kind::Disjoint);
        const auto compare_order = [&](const std::string& predicate, Kind kind) {
            step();
            if (value_terms.empty()) return;
            TermSet other_terms;
            if (predicate != shape.path)
                read_path(node, predicate, false, [&](std::string_view value) { retain_pair_term(other_terms, value); });
            const auto& other = predicate == shape.path ? value_terms : other_terms;
            const bool inclusive = kind == Kind::LessThanOrEquals;
            for (const auto& value : value_terms) {
                // Check every pair, even with a conforming first match.
                for (const auto& limit : other) {
                    step();
                    charge_pair_term(value);
                    charge_pair_term(limit);
                    const auto order = detail::compare_values(value, limit, false, std::pmr::get_default_resource());
                    if (!order || (*order != -1 && !(inclusive && *order == 0)))
                        append(kind, 0, 0, value, predicate, {}, {}, limit);
                }
            }
        };
        for (const auto& predicate : shape.strict_order_paths) compare_order(predicate, Kind::LessThan);
        for (const auto& predicate : shape.inclusive_order_paths) compare_order(predicate, Kind::LessThanOrEquals);
        for (const auto& [tag, occurrences] : language_counts) {
            if (occurrences > 1) append(Kind::UniqueLang, occurrences, 0, {}, tag);
        }
        if (shape.minimum && count < *shape.minimum) append(Kind::MinCount, count, *shape.minimum);
        if (shape.maximum && count > *shape.maximum) append(Kind::MaxCount, count, *shape.maximum);
        if (shape.qualified_min && qualified_count < *shape.qualified_min)
            append(Kind::QualifiedMinCount, qualified_count, *shape.qualified_min, {}, shape.qualified_shape);
        if (shape.qualified_max && qualified_count > *shape.qualified_max)
            append(Kind::QualifiedMaxCount, qualified_count, *shape.qualified_max, {}, shape.qualified_shape);
        for (const auto& required : shape.required_values) {
            step();
            if (!present.contains(required)) append(Kind::HasValue, 0, 0, {}, required);
        }
    }
    shacl_stop(stop);
    std::sort(violations.begin(), violations.end(), [](const auto& a, const auto& b) {
        return std::tie(a.source_shape, a.focus_node, a.path, a.kind, a.value, a.expected, a.comparison_value)
             < std::tie(b.source_shape, b.focus_node, b.path, b.kind, b.value, b.expected, b.comparison_value);
    });
    shacl_stop(stop);
    return violations;
}

}  // namespace

ShaclViolation::ShaclViolation(std::vector<ShaclResult> violations)
    : std::runtime_error("dataset transaction rejected by SHACL validation"), violations_(std::move(violations)) {}

std::vector<ShaclResult> validate_shacl(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph) {
    return validate_shacl(dataset, data_graph, shapes_graph, {});
}

std::vector<ShaclResult> validate_shacl(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph, std::stop_token stop) {
    return validate(dataset, data_graph, shapes_graph, true, stop);
}

std::vector<CardinalityViolation> validate_shacl_cardinality(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph) {
    return validate(dataset, data_graph, shapes_graph, false, {});
}

}  // namespace triplebit
