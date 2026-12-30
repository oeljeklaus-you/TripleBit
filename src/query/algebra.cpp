#include "algebra.hpp"
#include "blank_scope.hpp"
#include "profile_clock.hpp"
#include "parallel/parallel_scan.hpp"
#include "query_functions.hpp"
#include "common/external_sort.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/triple_template.hpp"
#include "sparql/grouped_exists.hpp"
#include "sparql/group_key_exists.hpp"
#include "sparql/aggregate_exists.hpp"
#include "sparql/iri_reference.hpp"
#include "storage/recovery_test.hpp"
#include "constant_lookup.hpp"

#include <algorithm>
#include <bit>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstring>
#include <functional>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <utility>

namespace triplebit::detail {
namespace {

struct Binding : std::pmr::map<std::string_view, Text> {
    using Base = std::pmr::map<std::string_view, Text>;
    using Base::Base;
    Binding(const Binding& other, std::pmr::memory_resource* memory) : Base(other, memory) {}
    mutable std::uint64_t blank_scope = 0;
};
using Emit = std::function<bool(const Binding&)>;
using Op = Query::Expression::Op;
using Path = Query::Step::PathExpression;
using Memory = std::pmr::memory_resource;

Path legacy_path(const Query::Step& step) {
    Path sequence(Path::Kind::Sequence);
    for (const auto& edge : step.path) {
        Path atom(Path::Kind::Predicate);
        atom.predicate = edge.predicate;
        if (edge.inverse) {
            Path inverse(Path::Kind::Inverse);
            inverse.children.push_back(std::move(atom));
            atom = std::move(inverse);
        }
        sequence.children.push_back(std::move(atom));
    }
    if (step.path_repeat == 0) return sequence;
    Path repeated(step.path_repeat == '*' ? Path::Kind::Star :
                  step.path_repeat == '+' ? Path::Kind::Plus : Path::Kind::Optional);
    repeated.children.push_back(std::move(sequence));
    return repeated;
}

std::size_t path_cursors(const Path& path) {
    if (path.children.empty()) return 1;
    std::size_t live = 0;
    for (const auto& child : path.children) {
        const auto count = path_cursors(child);
        live = path.kind == Path::Kind::Sequence ? live + count : std::max(live, count);
    }
    return live;
}

struct Correlation {
    const Binding& row;
    const Correlation* parent;
};

std::optional<std::string_view> bound(const Binding& row, std::string_view variable,
                                      const Correlation* correlation = nullptr) {
    const auto it = row.find(variable);
    if (it != row.end()) return it->second;
    for (auto parent = correlation; parent; parent = parent->parent) {
        const auto match = parent->row.find(variable);
        if (match != parent->row.end()) return match->second;
    }
    return std::nullopt;
}

std::optional<std::string_view> resolve(const Query::Term& term, const Binding& row,
                                        const Correlation* correlation = nullptr) {
    return term.variable ? bound(row, term.text, correlation) : std::optional<std::string_view>{term.text};
}

Value boolean(std::optional<bool> value, Memory* memory) {
    if (!value) return {};
    return literal(*value ? "true" : "false", "boolean", memory);
}

Text integer(std::uint64_t value, Memory* memory);

bool string_literal(const RdfValue& value) {
    return value.kind == RdfKind::String || value.kind == RdfKind::Language;
}

char ascii_lower(char c) {
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

bool same_language(std::string_view a, std::string_view b) {
    return std::equal(a.begin(), a.end(), b.begin(), b.end(),
                      [](char x, char y) { return ascii_lower(x) == ascii_lower(y); });
}

Text string_result(std::string_view text, std::string_view language, Memory* memory) {
    auto result = literal(text, {}, memory);
    if (!language.empty()) {
        result += '@';
        result += language;
    }
    return result;
}

bool language_tag(std::string_view tag) {
    const auto alpha = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); };
    bool first = true, empty = true;
    for (char c : tag) {
        if (c == '-') {
            if (empty) return false;
            first = false;
            empty = true;
        } else {
            if (!alpha(c) && (first || c < '0' || c > '9')) return false;
            empty = false;
        }
    }
    return !empty;
}

Value substring(const RdfValue& value, const RdfValue& start, const RdfValue* length, Memory* memory) {
    if (!string_literal(value) || !is_numeric(start.kind) || (length && !is_numeric(length->kind))) return {};
    const auto begin = std::floor(start.number + 0.5L);
    const auto end = length ? begin + std::floor(length->number + 0.5L) : std::numeric_limits<long double>::infinity();
    const auto text = unescape(value.lexical, memory);
    std::string_view remaining = text;
    Text result(memory);
    for (std::size_t i = 1; !remaining.empty(); ++i) {
        const auto previous = remaining;
        unsigned cp;
        if (!next_scalar(remaining, cp)) return {};
        if (i >= begin && i < end) result += previous.substr(0, previous.size() - remaining.size());
    }
    return string_result(result, value.language, memory);
}

Value string_search(Op op, const RdfValue& left, const RdfValue& right, Memory* memory) {
    if (!string_literal(left) || !string_literal(right) ||
        (!right.language.empty() && !same_language(left.language, right.language))) return {};
    const auto text = unescape(left.lexical, memory);
    const auto term = unescape(right.lexical, memory);
    switch (op) {
        case Op::StrStarts: return boolean(text.starts_with(term), memory);
        case Op::StrEnds: return boolean(text.ends_with(term), memory);
        case Op::Contains: return boolean(text.find(term) != Text::npos, memory);
        default: break;
    }
    const auto match = text.find(term);
    if (match == Text::npos) return string_result({}, {}, memory);
    const std::string_view view = text;
    return string_result(op == Op::StrBefore ? view.substr(0, match) : view.substr(match + term.size()),
                         left.language, memory);
}

struct ExpressionContext {
    const Correlation* correlation = nullptr;
    std::function<bool(const Query::Group&, const Binding&)> exists;
};

Value expression(const Query::Expression& expr, const Binding& row, Memory* memory,
                 const ExpressionContext& context = {}) {
    if (expr.op == Op::Now) return QueryFunctions::current().now(memory);
    if (expr.op == Op::Rand) return format_number(std::generate_canonical<double, 53>(function_random()), RdfKind::Double, memory);
    if (expr.op == Op::Uuid) return Text("<urn:uuid:" + uuid_v4() + ">", memory);
    if (expr.op == Op::StrUuid) return literal(uuid_v4(), {}, memory);
    if (expr.op == Op::BNode) {
        if (expr.args.empty()) {
            std::uint64_t fresh = 0;
            return QueryFunctions::current().blank(fresh, {}, memory);
        }
        const auto arg = expression(expr.args.front(), row, memory, context);
        if (!arg) return {};
        const auto term = rdf_value(*arg);
        if (term.kind != RdfKind::String) return {};
        return QueryFunctions::current().blank(row.blank_scope, unescape(term.lexical, memory), memory);
    }
    if (expr.op == Op::Extension) {
        auto iri = std::string_view(expr.term.text);
        if (expr.args.size() != 1 || !iri.starts_with('<') || !iri.ends_with('>')) return {};
        iri.remove_prefix(1);
        iri.remove_suffix(1);
        if (!iri.starts_with(xsd)) return {};
        const auto arg = expression(expr.args.front(), row, memory, context);
        return arg ? constructor_cast(iri.substr(xsd.size()), *arg, memory) : std::nullopt;
    }
    if (expr.op == Op::Term) {
        const auto value = resolve(expr.term, row, context.correlation);
        return value ? Value{Text(*value, memory)} : std::nullopt;
    }
    if (expr.op == Op::Exists || expr.op == Op::NotExists) {
        if (!expr.pattern || !context.exists) throw std::invalid_argument("EXISTS requires a FILTER, BIND or supported SELECT projection or ordering graph pattern");
        const bool matched = context.exists(*expr.pattern, row);
        return boolean(matched == (expr.op == Op::Exists), memory);
    }
    if ((expr.op == Op::In || expr.op == Op::NotIn) && expr.args.size() == 1) {
        return boolean(expr.op == Op::NotIn, memory);
    }
    if (expr.op == Op::Coalesce) {
        for (const auto& argument : expr.args) {
            if (auto value = expression(argument, row, memory, context)) return value;
        }
        return {};
    }
    if (expr.op == Op::Concat) {
        Text combined(memory), language(memory);
        bool first = true;
        for (const auto& argument : expr.args) {
            const auto value = expression(argument, row, memory, context);
            if (!value) return {};
            const auto rdf = rdf_value(*value);
            if (!string_literal(rdf)) return {};
            if (first) language = rdf.language;
            else if (!same_language(language, rdf.language)) language.clear();
            first = false;
            combined += unescape(rdf.lexical, memory);
        }
        return string_result(combined, language, memory);
    }
    const auto a = expression(expr.args.at(0), row, memory, context);
    const auto effective = [](const Value& value) { return value ? ebv(*value) : std::nullopt; };
    if (expr.op == Op::If) {
        const auto condition = effective(a);
        return condition ? expression(expr.args.at(*condition ? 1 : 2), row, memory, context) : std::nullopt;
    }
    if (expr.op == Op::Bound) return boolean(a.has_value(), memory);
    if (expr.op == Op::Not) {
        const auto result = effective(a);
        return result ? boolean(!*result, memory) : std::nullopt;
    }
    if (expr.op == Op::And || expr.op == Op::Or) {
        const auto left = effective(a);
        const bool disjunction = expr.op == Op::Or;
        if (left == disjunction) return boolean(disjunction, memory);
        const auto right = effective(expression(expr.args.at(1), row, memory, context));
        if (right == disjunction) return boolean(disjunction, memory);
        return left && right ? boolean(!disjunction, memory) : std::nullopt;
    }
    if (!a) return {};
    if (expr.op == Op::In || expr.op == Op::NotIn) {
        bool failed = false;
        for (std::size_t i = 1; i < expr.args.size(); ++i) {
            const auto candidate = expression(expr.args[i], row, memory, context);
            const auto equal = candidate ? compare_values(*a, *candidate, true, memory) : std::nullopt;
            if (equal == 0) return boolean(expr.op == Op::In, memory);
            if (!equal) failed = true;
        }
        if (failed) return {};
        return boolean(expr.op == Op::NotIn, memory);
    }
    const auto rdf = rdf_value(*a);
    if (expr.op == Op::Positive || expr.op == Op::Negative) {
        return numeric_unary(rdf, expr.op == Op::Negative, memory);
    }
    switch (expr.op) {
        case Op::IsIri: return boolean(rdf.kind == RdfKind::Iri, memory);
        case Op::IsBlank: return boolean(rdf.kind == RdfKind::Blank, memory);
        case Op::IsLiteral: return boolean(rdf.kind >= RdfKind::String, memory);
        case Op::IsNumeric: return boolean(is_numeric(rdf.kind), memory);
        case Op::DatePart: return date_part(expr.term.text, rdf, memory);
        case Op::Iri: {
            if (rdf.kind == RdfKind::Iri) return a;
            if (rdf.kind != RdfKind::String) return {};
            const auto value = unescape(rdf.lexical, memory);
            if (std::any_of(value.begin(), value.end(), [](unsigned char c) {
                    return c <= 0x20 || std::string_view("<>\"{}|^\\\x60").find(c) != std::string_view::npos;
                })) return {};
            // RFC 3987 pct-encoded is '%' followed by exactly two ASCII hex
            // digits. Validate the unescaped string, without decoding or
            // normalizing escapes, before constructing/resolving the IRI.
            const auto hex = [](unsigned char c) {
                return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'F') ||
                       (c >= 'a' && c <= 'f');
            };
            for (std::size_t i = 0; i < value.size(); ++i) {
                if (value[i] != '%') continue;
                if (value.size() - i < 3 || !hex(value[i + 1]) || !hex(value[i + 2])) return {};
                i += 2;
            }
            Text iri("<", memory);
            if (!iri_scheme(value).empty()) iri += value;
            else if (!expr.term.text.empty()) iri += resolve_relative_iri(expr.term.text, value);
            else return {};
            iri += '>';
            return iri;
        }
        case Op::Digest:
            if (rdf.kind != RdfKind::String) return {};
            return digest(expr.term.text, unescape(rdf.lexical, memory), memory);
        case Op::Abs: return numeric_unary(rdf, rdf.lexical.starts_with('-'), memory);
        case Op::Ceil: return numeric_round(rdf, Rounding::Ceil, memory);
        case Op::Floor: return numeric_round(rdf, Rounding::Floor, memory);
        case Op::Round: return numeric_round(rdf, Rounding::Nearest, memory);
        case Op::EncodeForUri: {
            if (!string_literal(rdf)) return {};
            Text encoded(memory);
            constexpr char digits[] = "0123456789ABCDEF";
            for (unsigned char c : unescape(rdf.lexical, memory)) {
                if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                    c == '-' || c == '_' || c == '~' || c == '.') encoded += static_cast<char>(c);
                else {
                    encoded += '%';
                    encoded += digits[c >> 4];
                    encoded += digits[c & 15];
                }
            }
            return literal(encoded, {}, memory);
        }
        case Op::LCase:
        case Op::UCase: {
            if (!string_literal(rdf)) return {};
            const auto mapped = unicode_case(unescape(rdf.lexical, memory), expr.op == Op::UCase, memory);
            return mapped ? Value(string_result(*mapped, rdf.language, memory)) : std::nullopt;
        }
        case Op::StrLen: {
            if (!string_literal(rdf)) return {};
            const auto text = unescape(rdf.lexical, memory);
            const auto count = std::count_if(text.begin(), text.end(), [](unsigned char c) {
                return (c & 0xc0U) != 0x80U;
            });
            return integer(static_cast<std::uint64_t>(count), memory);
        }
        case Op::Str:
            if (rdf.kind == RdfKind::Iri || rdf.kind >= RdfKind::String) {
                return literal(unescape(rdf.lexical, memory), {}, memory);
            }
            return {};
        case Op::Lang:
            return rdf.kind >= RdfKind::String ? Value(literal(rdf.language, {}, memory)) : std::nullopt;
        case Op::Datatype: {
            if (rdf.kind < RdfKind::String) return {};
            Text iri("<", memory);
            if (rdf.kind == RdfKind::String) { iri += xsd; iri += "string"; }
            else iri += rdf.datatype;
            iri += '>';
            return iri;
        }
        default: break;
    }
    const auto b = expression(expr.args.at(1), row, memory, context);
    if (!b) return {};
    switch (expr.op) {
        case Op::Add: return numeric_binary(NumericOp::Add, rdf, rdf_value(*b), memory);
        case Op::Subtract: return numeric_binary(NumericOp::Subtract, rdf, rdf_value(*b), memory);
        case Op::Multiply: return numeric_binary(NumericOp::Multiply, rdf, rdf_value(*b), memory);
        case Op::Divide: return numeric_binary(NumericOp::Divide, rdf, rdf_value(*b), memory);
        case Op::Regex:
        case Op::Replace: {
            const auto pattern = rdf_value(*b);
            if (!string_literal(rdf) || pattern.kind != RdfKind::String) return {};
            const auto argument = [&](std::size_t i) -> Value {
                const auto evaluated = expression(expr.args[i], row, memory, context);
                if (!evaluated) return {};
                const auto string = rdf_value(*evaluated);
                return string.kind == RdfKind::String ? Value{unescape(string.lexical, memory)} : std::nullopt;
            };
            const bool replace = expr.op == Op::Replace;
            const auto flag_index = replace ? 3U : 2U;
            auto flags = expr.args.size() > flag_index ? argument(flag_index) : Value{Text(memory)};
            if (!flags) return {};
            auto replacement = replace ? argument(2) : Value{};
            if (replace && !replacement) return {};
            const auto result = regex_function(unescape(rdf.lexical, memory), unescape(pattern.lexical, memory),
                                               *flags, replacement, memory);
            if (!result || !replace) return result;
            return string_result(*result, rdf.language, memory);
        }
        case Op::StrDt: {
            if (rdf.kind != RdfKind::String || rdf_value(*b).kind != RdfKind::Iri) return {};
            auto term = literal(unescape(rdf.lexical, memory), {}, memory);
            if (*b != "<http://www.w3.org/2001/XMLSchema#string>") { term += "^^"; term += *b; }
            return term;
        }
        case Op::StrLang: {
            const auto lang = rdf_value(*b);
            if (rdf.kind != RdfKind::String || lang.kind != RdfKind::String) return {};
            auto tag = unescape(lang.lexical, memory);
            if (!language_tag(tag)) return {};
            std::transform(tag.begin(), tag.end(), tag.begin(), ascii_lower);
            return string_result(unescape(rdf.lexical, memory), tag, memory);
        }
        case Op::Substr: {
            const auto start = rdf_value(*b);
            if (expr.args.size() == 2) return substring(rdf, start, nullptr, memory);
            const auto third = expression(expr.args[2], row, memory, context);
            if (!third) return {};
            const auto length = rdf_value(*third);
            return substring(rdf, start, &length, memory);
        }
        case Op::StrStarts: case Op::StrEnds: case Op::Contains: case Op::StrBefore: case Op::StrAfter:
            return string_search(expr.op, rdf, rdf_value(*b), memory);
        default: break;
    }
    if (expr.op == Op::SameTerm) return boolean(same_term(*a, *b, memory), memory);
    if (expr.op == Op::LangMatches) {
        const auto range = rdf_value(*b);
        if (rdf.kind != RdfKind::String || range.kind != RdfKind::String) return {};
        auto tag = unescape(rdf.lexical, memory);
        auto prefix = unescape(range.lexical, memory);
        std::transform(tag.begin(), tag.end(), tag.begin(), ascii_lower);
        std::transform(prefix.begin(), prefix.end(), prefix.begin(), ascii_lower);
        return boolean(prefix == "*" ? !tag.empty() : tag == prefix ||
                       (tag.starts_with(prefix) && tag.size() > prefix.size() && tag[prefix.size()] == '-'), memory);
    }
    const auto order = compare_values(*a, *b, expr.op == Op::Equal || expr.op == Op::NotEqual, memory);
    if (!order) return {};
    switch (expr.op) {
        case Op::Equal: return boolean(*order == 0, memory);
        case Op::NotEqual: return boolean(*order != 0, memory);
        case Op::Less: return boolean(*order < 0, memory);
        case Op::LessEqual: return boolean(*order <= 0, memory);
        case Op::Greater: return boolean(*order > 0 && *order != 2, memory);
        case Op::GreaterEqual: return boolean(*order >= 0 && *order != 2, memory);
        default: throw std::logic_error("unknown filter operator");
    }
}

struct Source {
    const Graph& graph;
    std::string_view scope;
    const Correlation* correlation = nullptr;
};

struct FilterProbe {
    std::string_view variable;
    Id value;
    long double savings;
};

// Only a mandatory triple can guarantee that the variable belongs to every
// solution. Prebinding an OPTIONAL-only variable would create new solutions.
std::optional<FilterProbe> filter_probe(const Graph& graph, const Query::Group& group) {
    if (!graph.has_statistics() || group.filters.empty()) return {};
    std::optional<FilterProbe> best;
    for (const auto& filter : group.filters) {
        if (filter.op != Op::SameTerm || filter.args.size() != 2 ||
            filter.args[0].op != Op::Term || filter.args[1].op != Op::Term) continue;
        const auto& a = filter.args[0].term;
        const auto& b = filter.args[1].term;
        if (a.variable == b.variable) continue;
        const auto& variable = a.variable ? a.text : b.text;
        const auto& constant = a.variable ? b.text : a.text;
        if (constant.starts_with("_:")) continue;
        const auto value = graph.lookup(constant);
        if (!value) continue;
        for (const auto& step : group.steps) {
            if (step.kind != Query::Step::Kind::Triple || step.has_path()) break;
            const auto& p = step.pattern;
            if (p.predicate.variable || !p.subject.variable || !p.object.variable || p.subject.text == p.object.text) continue;
            const bool subject = p.subject.text == variable;
            if (!subject && p.object.text != variable) continue;
            const auto pred = graph.lookup(p.predicate.text);
            const auto* stats = graph.statistics(pred);
            if (!stats) continue;
            const auto& end = subject ? stats->subjects : stats->objects;
            const auto matches = value == end.mode ? end.peak : graph.estimate(subject ? value : 0, pred, subject ? 0 : value);
            const auto cost = matches + 1.0L + std::log2(1.0L + end.distinct);
            const auto savings = stats->rows - cost;
            if (savings > 0 && (!best || savings > best->savings))
                best = FilterProbe{variable, value, savings};
        }
    }
    return best;
}

// SELECT subqueries use the same solution modifiers and allocator as the outer query.
void algebra_rows(Source source, const Query& query, const RowConsumer& consume, QueryPlan* plan,
                  QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
                  std::size_t workspace, Budget* parent_memory, std::size_t workers = 1,
                  bool operator_details = false);

std::size_t basic_run_end(const Query::Group& group, std::size_t first) {
    auto end = first + 1;
    while (end < group.steps.size() && group.steps[end].kind == Query::Step::Kind::Triple &&
           !group.steps[end].has_path()) ++end;
    return end;
}

class OperatorTrace {
public:
    explicit OperatorTrace(std::vector<QueryProfile::OperatorProfile>& details) : details_(details) {}

    void add(const Query::Group& group, std::size_t parent = 0) {
        for (std::size_t i = 0, end = 0; i < group.steps.size(); i = end) {
            const auto& step = group.steps[i];
            using Kind = Query::Step::Kind;
            end = step.kind == Kind::Triple && !step.has_path() ? basic_run_end(group, i) : i + 1;
            std::string_view path = "group-join";
            switch (step.kind) {
                case Kind::Triple:
                    path = step.has_path() ? "property-path" : end > i + 1 ? "basic-graph-pattern" : "indexed-scan";
                    break;
                case Kind::Optional: path = "left-join"; break;
                case Kind::Graph: path = "named-graph"; break;
                case Kind::Union: path = "union"; break;
                case Kind::Minus: path = "minus"; break;
                case Kind::Subquery: path = "subquery"; break;
                case Kind::Values: path = "values"; break;
                case Kind::Bind: path = "bind"; break;
                default: break;
            }
            if (!indices_.emplace(&step, details_.size()).second) continue;
            details_.push_back({path, parent});
            const auto id = details_.size();
            if (step.group) add(*step.group, id);
            for (const auto& branch : step.branches) add(*branch, id);
        }
    }

    QueryProfile::OperatorProfile* find(const Query::Step& step) {
        const auto found = indices_.find(&step);
        return found == indices_.end() ? nullptr : &details_[found->second];
    }

private:
    std::vector<QueryProfile::OperatorProfile>& details_;
    std::map<const Query::Step*, std::size_t> indices_;
};

class OperatorSample {
public:
    explicit OperatorSample(QueryProfile::OperatorProfile* output) : output_(output) {
        if (output_) {
            ++output_->input_rows;
            resume();
        }
    }
    ~OperatorSample() { pause(); }

    void estimate_scan(const Graph& graph, const Triple& values, bool missing_term = false) {
        if (!output_) return;
        // Do not open another cursor or collect any estimates on ordinary queries.
        const auto candidates = missing_term ? 0 : graph.estimate(values[0], values[1], values[2]);
        auto& total = output_->scan_candidate_upper_bound;
        const auto previous = total.value_or(0);
        total = previous + std::min(candidates, std::numeric_limits<std::uint64_t>::max() - previous);
    }

    void yield() {
        if (output_) ++output_->output_rows;
        pause();
    }
    void resume() {
        if (output_) start_ = Clock::now();
    }

private:
    using Clock = std::chrono::steady_clock;
    void pause() {
        if (start_) {
            output_->elapsed_ns += std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - *start_).count();
            start_.reset();
        }
    }
    QueryProfile::OperatorProfile* output_;
    std::optional<Clock::time_point> start_;
};

class Evaluator {
public:
    Evaluator(Budget* memory, std::size_t workspace, std::stop_token stop, std::span<const NamedGraphView> named, QueryProfile* profile,
              ProfileClock& clock, OperatorTrace* trace)
        : memory_(memory), workspace_(workspace), stop_(stop), named_(named), profile_(profile), clock_(clock), trace_(trace) {}

    void check() const {
        if (stop_.stop_requested()) throw std::runtime_error("query cancelled");
    }

    Value project_expression(Source source, const Query::Expression& expr, const Binding& row) {
        // Query-level expressions run on the root active graph (or the
        // subquery's active graph), not the last GRAPH step in WHERE.
        const ExpressionContext context{nullptr, [&](const Query::Group& inner, const Binding& outer) {
            return exists(source, inner, outer);
        }};
        return expression(expr, row, memory_, context);
    }

    void outgoing(Source source, std::string_view resource, const auto& emit) {
        auto scan = clock_.measure(Phase::Scan);
        check();
        const auto subject = id(source, resource);
        if (subject == 0) return;
        Graph::Cursor cursor;
        cursor.reset(source.graph, {subject, 0, 0}, false, scan_stats());
        Triple edge;
        while (cursor.next(edge)) {
            check();
            const auto predicate = name(source, edge[1]);
            const auto object = name(source, edge[2]);
            emit({resource, predicate, object});
        }
    }

    bool group(Source source, const Query::Group& group, const Binding& row, const Emit& emit,
               bool apply_filters = true, bool single_optional = false) {
        if (group.steps.size() > 256) {
            throw std::runtime_error("algebra graph pattern exceeds the execution nesting limit");
        }
        const auto early = apply_filters && !source.correlation && source.graph.on_disk()
            ? required_language_filter_boundary(group) : group.steps.size();
        const bool range_filters = apply_filters && source.graph.on_disk() && !source.correlation &&
            !group.has_anonymous && group.steps.size() >= 3 && !group.filters.empty() &&
            group.filters.size() <= 4 &&
            std::any_of(group.filters.begin(), group.filters.end(), [](const auto& filter) { return filter.op == Op::And; });
        const auto finish = [&](const Binding& matched) {
            if (apply_filters && early == group.steps.size() && !passes(source, group, matched)) return false;
            if (!group.has_anonymous) return emit(matched);
            Binding visible(memory_);
            for (const auto& [key, value] : matched) {
                if (!key.starts_with("@blank:")) visible.try_emplace(key, value);
            }
            return emit(visible);
        };
        if (apply_filters && !source.correlation) {
            if (source.graph.on_disk() && row.empty()) {
                if (const auto constraint = required_disk_iri_filter(group, !source.graph.has_statistics())) {
                    check();
                    if (const auto term = id(source, constraint->second)) {
                        Binding seed(memory_);
                        seed.try_emplace(constraint->first, name(source, term));
                        if (profile_) ++profile_->algebra.filter_index_bindings;
                        return walk(source, group, 0, seed, finish, single_optional, early, range_filters);
                    }
                }
            }
            const auto probe = filter_probe(source.graph, group);
            if (probe && !bound(row, probe->variable)) {
                Binding seed(row, memory_);
                seed.try_emplace(probe->variable, name(source, probe->value));
                if (profile_) ++profile_->algebra.filter_index_bindings;
                return walk(source, group, 0, seed, finish, single_optional, early, range_filters);
            }
        }
        return walk(source, group, 0, row, finish, single_optional, early, range_filters);
    }

private:
    bool exists(Source source, const Query::Group& inner, const Binding& outer) {
        // Keep substituted bindings outside the inner solution's domain.
        // MINUS and joins inside the pattern see only their own bindings.
        check();
        const Correlation correlation{outer, source.correlation};
        Binding seed(memory_);
        if (profile_) ++profile_->algebra.exists_checks;
        const bool matched = group({source.graph, source.scope, &correlation}, inner, seed,
                                   [](const Binding&) { return true; });
        if (profile_) profile_->algebra.exists_matches += matched;
        return matched;
    }

    bool passes(Source source, const Query::Group& pattern, const Binding& row) {
        if (pattern.filters.empty()) return true;
        auto work = clock_.measure(Phase::Filter);
        const ExpressionContext context{source.correlation, [&](const Query::Group& inner, const Binding& outer) {
            return exists(source, inner, outer);
        }};
        return std::all_of(pattern.filters.begin(), pattern.filters.end(), [&](const auto& filter) {
            check();
            const auto value = expression(filter, row, memory_, context);
            const bool pass = value && ebv(*value).value_or(false);
            if (profile_) {
                ++profile_->algebra.filter_evaluations;
                profile_->algebra.filter_passes += pass;
            }
            return pass;
        });
    }

    bool bind(Source source, Binding& row, const Query::Term& term, std::string_view value) {
        if (!term.variable) return term.text == value;
        if (source.correlation) {
            if (const auto existing = bound(row, term.text, source.correlation)) return *existing == value;
        }
        const auto [it, added] = row.try_emplace(term.text, value);
        return added || it->second == value;
    }

    Id id(Source source, std::string_view text) {
        if (text.starts_with("_:") && !source.scope.empty()) {
            text.remove_prefix(2);
            if (!text.starts_with(source.scope)) return 0;
            text.remove_prefix(source.scope.size());
            Text lexical("_:", memory_);
            lexical += text;
            return source.graph.lookup(lexical);
        }
        return source.graph.lookup(text);
    }

    Text name(Source source, Id id, bool read_ahead = false) {
        Text text(memory_);
        if (source.graph.on_disk()) source.graph.read_term(id, text, read_ahead ? &term_pages_ : nullptr);
        else text = source.graph.term(id);
        if (text.starts_with("_:") && !source.scope.empty()) text.insert(2, source.scope);
        return text;
    }

    // Cache only tiny fixed-subject/predicate OPTIONAL scans on disk. Cache
    // raw IDs, not bindings: join compatibility, blank-node scope, filters and
    // OPTIONAL fallback still run on every input row.
    static constexpr std::size_t optional_scan_objects = 8;
    struct OptionalScan {
        const Graph* graph;
        const Query::Pattern* pattern;
        Triple values;
        std::array<Id, optional_scan_objects> objects;
        std::size_t count;
    };

    // Constant query terms outlive this Evaluator. Only a fixed term in a
    // repeated disk OPTIONAL scan is eligible; changing row/correlation
    // values and graph-local blank labels always take the normal path.
    struct OptionalConstant {
        const Graph* graph;
        const Query::Term* term;
        Id value;
    };
    Id optional_constant(Source source, const Query::Term& term, std::string_view lexical,
                         bool single_optional) {
        if (!single_optional || !source.graph.on_disk() || term.variable || lexical.starts_with("_:"))
            return id(source, lexical);
        for (std::size_t i = 0; i < optional_constant_count_; ++i) {
            const auto& entry = optional_constants_[i];
            if (entry.graph == &source.graph && entry.term == &term) {
                observe_recovery_stage(RecoveryStage::DiskConstantReuse);
                return entry.value;
            }
        }
        observe_recovery_stage(RecoveryStage::DiskConstantLookup);
        const auto value = id(source, lexical);
        if (optional_constant_count_ < optional_constants_.size())
            optional_constants_[optional_constant_count_++] = {&source.graph, &term, value};
        return value;
    }

    // A direct nested callback can probe a subject using the dictionary
    // ID just emitted by this scan. The hint names the *live* Binding and
    // active immutable graph, not a lexical cache: a copied/projected row,
    // different variable or graph cannot match. Never keep a hint after the
    // callback returns, even after an exception or early LIMIT/ASK stop.
    struct SubjectHint {
        const Binding* binding = nullptr;
        const Graph* graph = nullptr;
        std::string_view variable;
        Id id = 0;
    };

    bool scan(Source source, const Query::Pattern& pattern, const Binding& row, const Emit& emit,
              OperatorSample& sample, bool single_optional) {
        const bool reusable = single_optional && source.graph.on_disk() && !pattern.subject.variable &&
                              !pattern.subject.text.starts_with("_:") && !pattern.predicate.variable &&
                              pattern.object.variable &&
                              !bound(row, pattern.object.text, source.correlation);
        if (reusable) {
            for (std::size_t i = 0; i < optional_scan_count_; ++i) {
                const auto& entry = optional_scans_[i];
                if (entry.graph != &source.graph || entry.pattern != &pattern) continue;
                sample.estimate_scan(source.graph, entry.values);
                for (std::size_t j = 0; j < entry.count; ++j) {
                    check();
                    Binding next(row, memory_);
                    if (bind(source, next, pattern.object, name(source, entry.objects[j])) && emit(next)) return true;
                }
                return false;
            }
        }
        const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
        Triple values{};
        for (std::size_t i = 0; i < terms.size(); ++i) {
            if (const auto term = resolve(*terms[i], row, source.correlation)) {
                if (i == 0 && single_optional && source.graph.on_disk() && !source.correlation &&
                    terms[i]->variable && term->starts_with("<") && subject_hint_.binding == &row &&
                    subject_hint_.graph == &source.graph && subject_hint_.variable == terms[i]->text) {
                    values[i] = subject_hint_.id;
                    observe_recovery_stage(RecoveryStage::DiskOptionalSubjectReuse);
                } else {
                    values[i] = optional_constant(source, *terms[i], *term, single_optional);
                }
                if (values[i] == 0) {
                    sample.estimate_scan(source.graph, values, true);
                    return false;
                }
            }
        }
        sample.estimate_scan(source.graph, values);
        // Use read-ahead only for broad scans, not random point or join
        // probes, where reading a page for a single term can add work.
        const bool read_ahead = source.graph.on_disk() && values[0] == 0 && values[2] == 0 &&
            source.graph.estimate(0, values[1], 0) >= 8192;
        Graph::Cursor cursor;
        cursor.reset(source.graph, values, false, scan_stats());
        Triple triple;
        std::optional<OptionalScan> candidate;
        if (reusable && optional_scan_count_ < optional_scans_.size()) {
            candidate.emplace(OptionalScan{&source.graph, &pattern, values, {}, 0});
        }
        while (cursor.next(triple)) {
            check();
            if (candidate) {
                if (candidate->count == candidate->objects.size()) candidate.reset();
                else candidate->objects[candidate->count++] = triple[2];
            }
            Binding next(row, memory_);
            bool compatible = true;
            for (std::size_t i = 0; i < terms.size(); ++i) {
                if (values[i] == 0 && !bind(source, next, *terms[i], name(source, triple[i], read_ahead))) {
                    compatible = false;
                    break;
                }
            }
            if (!compatible) continue;
            if (source.graph.on_disk() && !source.correlation && values[0] == 0 &&
                pattern.subject.variable) {
                const auto subject = bound(next, pattern.subject.text);
                if (subject && subject->starts_with("<")) {
                    struct RestoreHint {
                        SubjectHint& target;
                        SubjectHint previous;
                        ~RestoreHint() { target = previous; }
                    } restore{subject_hint_, subject_hint_};
                    subject_hint_ = {&next, &source.graph, pattern.subject.text, triple[0]};
                    if (emit(next)) return true;
                    continue;
                }
            }
            if (emit(next)) return true;
        }
        // An early stop never publishes a partial result. Entries are never
        // evicted, including while a downstream callback re-enters the evaluator.
        if (candidate && optional_scan_count_ < optional_scans_.size()) {
            optional_scans_[optional_scan_count_++] = *candidate;
        }
        return false;
    }

    struct RangeGuard {
        std::size_t value_slot, center_slot;
        std::int32_t upper_offset, lower_offset;
        Id cached_center_id = 0;
        std::optional<std::int32_t> cached_center;
    };

    static std::optional<std::int32_t> small_integer(std::string_view term) {
        // For exactly xsd:integer, the complete lexical check and int32
        // conversion suffice. Avoid the general RDF numeric evaluator's
        // duplicate lexical scan/long-double construction on this narrow
        // guard. Derived integer types still need their datatype range
        // checks, and all unsupported values reach the ordinary evaluator.
        constexpr std::string_view suffix = "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
        std::string_view lexical;
        if (term.starts_with('"') && term.ends_with(suffix) && term.size() > 1 + suffix.size()) {
            lexical = term.substr(1, term.size() - suffix.size() - 1);
        } else {
            const auto value = rdf_value(term);
            if (value.kind != RdfKind::Integer) return std::nullopt;
            lexical = value.lexical;
        }
        if (lexical.starts_with('+')) {
            lexical.remove_prefix(1);
            if (lexical.empty() || lexical.front() == '-') return std::nullopt;
        }
        if (lexical.empty()) return std::nullopt;
        std::int32_t result;
        const auto [end, ec] = std::from_chars(lexical.data(), lexical.data() + lexical.size(), result);
        if (ec != std::errc{} || end != lexical.data() + lexical.size()) return std::nullopt;
        return result;
    }

    static bool variable(const Query::Expression& x) {
        return x.op == Op::Term && x.term.variable;
    }

    static std::optional<RangeGuard> compile_range(const Query::Expression& first,
                                                    const Query::Expression& second,
                                                    const std::vector<std::string_view>& columns) {
        // A pure conjunction may put either bound first. Retain the same
        // strict comparison and arithmetic restrictions.
        const bool reversed = first.op == Op::Greater && second.op == Op::Less;
        const auto& hi = reversed ? second : first;
        const auto& lo = reversed ? first : second;
        const auto part = [](const auto& e, Op cmp, Op math) -> std::optional<std::int32_t> {
            if (e.op != cmp || e.args.size() != 2 || !variable(e.args[0])) return std::nullopt;
            const auto& r = e.args[1];
            if (r.op != math || r.args.size() != 2 || !variable(r.args[0])) return std::nullopt;
            const auto& n = r.args[1];
            return n.op == Op::Term && !n.term.variable ? small_integer(n.term.text) : std::nullopt;
        };
        const auto upper = part(hi, Op::Less, Op::Add);
        const auto lower = part(lo, Op::Greater, Op::Subtract);
        if (!upper || !lower ||
            hi.args[0].term.text != lo.args[0].term.text ||
            hi.args[1].args[0].term.text != lo.args[1].args[0].term.text) return std::nullopt;
        const auto value = std::find(columns.begin(), columns.end(), hi.args[0].term.text);
        const auto center = std::find(columns.begin(), columns.end(), hi.args[1].args[0].term.text);
        if (value == columns.end() || center == columns.end() || value == center) return std::nullopt;
        return RangeGuard{static_cast<std::size_t>(value - columns.begin()),
                          static_cast<std::size_t>(center - columns.begin()), *upper, *lower};
    }

    struct ConstantIntegerWindow {
        std::size_t slot = 0;
        std::optional<std::int32_t> lower, upper;
    };

    // Accept only the exact canonical lexical form of xsd:integer in an
    // int32 range. Do not reinterpret leading zeros, + prefixes, -0,
    // derived datatypes, floating/decimal values or malformed terms.
    static std::optional<std::int32_t> canonical_integer32(std::string_view term) {
        constexpr std::string_view suffix = "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
        if (!term.starts_with('"') || !term.ends_with(suffix) || term.size() <= 1 + suffix.size())
            return std::nullopt;
        const auto lexical = term.substr(1, term.size() - 1 - suffix.size());
        const auto digits = lexical.front() == '-' ? lexical.substr(1) : lexical;
        if (digits.empty() || digits.front() == '+' || (digits.front() == '0' && lexical != "0"))
            return std::nullopt;
        std::int32_t value;
        const auto [end, error] = std::from_chars(lexical.data(), lexical.data() + lexical.size(), value);
        if (error != std::errc{} || end != lexical.data() + lexical.size()) return std::nullopt;
        return value;
    }

    static std::size_t constant_integer_windows(const Query::Group& group,
            const std::vector<std::string_view>& columns, std::array<ConstantIntegerWindow, 4>& windows) {
        // All leaves must be precisely ?var >= constant or ?var < constant,
        // and every variable must have one complete nonempty window. The
        // original final FILTER still evaluates surviving full rows. Any
        // additional expression or unsupported shape disables the shortcut.
        std::size_t count = 0;
        const auto compile = [&](auto&& self, const Query::Expression& expr) -> bool {
            if (expr.op == Op::And && expr.args.size() == 2)
                return self(self, expr.args[0]) && self(self, expr.args[1]);
            if ((expr.op != Op::GreaterEqual && expr.op != Op::Less) || expr.args.size() != 2 ||
                !variable(expr.args[0]) || expr.args[1].op != Op::Term || expr.args[1].term.variable)
                return false;
            const auto bound = canonical_integer32(expr.args[1].term.text);
            const auto column = std::find(columns.begin(), columns.end(), expr.args[0].term.text);
            if (!bound || column == columns.end()) return false;
            const auto slot = static_cast<std::size_t>(column - columns.begin());
            auto at = std::find_if(windows.begin(), windows.begin() + count,
                                   [&](const auto& window) { return window.slot == slot; });
            if (at == windows.begin() + count) {
                if (count == windows.size()) return false;
                at = windows.begin() + count++;
                at->slot = slot;
            }
            auto& endpoint = expr.op == Op::GreaterEqual ? at->lower : at->upper;
            if (endpoint) return false;
            endpoint = *bound;
            return true;
        };
        for (const auto& filter : group.filters) if (!compile(compile, filter)) return 0;
        for (std::size_t i = 0; i < count; ++i)
            if (!windows[i].lower || !windows[i].upper || *windows[i].lower >= *windows[i].upper) return 0;
        return count;
    }

    bool disk_group(Source source, std::span<const Query::Step> steps, const Binding& row, const Emit& emit,
                    const Query::Group* filtered) {
        std::vector<JoinPattern> patterns;
        std::vector<std::string_view> columns;
        patterns.reserve(steps.size());
        // All resolve() views reference this group's input terms or stable
        // incoming/correlated bindings, and source scope is fixed here.
        ConstantLookup lookups;
        for (const auto& step : steps) {
            const std::array terms{&step.pattern.subject, &step.pattern.predicate, &step.pattern.object};
            JoinPattern pattern{};
            for (std::size_t i = 0; i < terms.size(); ++i) {
                if (const auto term = resolve(*terms[i], row, source.correlation)) {
                    const auto value = lookups.get(*term, steps.size() > 1,
                        [&](std::string_view lexical) { return id(source, lexical); });
                    if (!value) return false;
                    pattern[i].constant = value;
                } else {
                    const auto found = std::find(columns.begin(), columns.end(), terms[i]->text);
                    const auto slot = static_cast<std::size_t>(found - columns.begin());
                    if (found == columns.end()) columns.push_back(terms[i]->text);
                    pattern[i] = {slot, 0, true};
                }
            }
            patterns.push_back(pattern);
        }
        // Only deterministic range windows in one mandatory BGP. Do not
        // move across left joins or skip another filter with volatile effects.
        std::array<RangeGuard, 4> ranges{};
        std::size_t range_count = 0;
        if (filtered) {
            // Flatten only AND, not OR/NOT or arbitrary calls. All leaves
            // must be simple term comparisons or complete strict integer
            // windows before any guard is permitted to reject a row.
            std::array<const Query::Expression*, 12> leaves{};
            std::size_t count = 0;
            const auto flatten = [&](auto&& self, const Query::Expression& expr) -> bool {
                if (expr.op == Op::And && expr.args.size() == 2)
                    return self(self, expr.args[0]) && self(self, expr.args[1]);
                if (count == leaves.size()) return false;
                leaves[count++] = &expr;
                return true;
            };
            bool safe = true;
            for (const auto& filter : filtered->filters) {
                if (!flatten(flatten, filter)) { safe = false; break; }
            }
            std::array<bool, 12> paired{};
            for (std::size_t i = 0; safe && i < count; ++i) {
                if (paired[i]) continue;
                const auto& expr = *leaves[i];
                if ((expr.op == Op::Equal || expr.op == Op::NotEqual) &&
                    expr.args.size() == 2 && expr.args[0].op == Op::Term && expr.args[1].op == Op::Term)
                    continue;
                if (range_count == ranges.size()) { safe = false; break; }
                bool found = false;
                for (std::size_t j = i + 1; j < count; ++j) {
                    if (paired[j]) continue;
                    if (const auto range = compile_range(expr, *leaves[j], columns)) {
                        ranges[range_count++] = *range;
                        paired[j] = true;
                        found = true;
                        break;
                    }
                }
                if (!found) safe = false;
            }
            if (!safe) range_count = 0;
        }
        // The existing variable-relative optimizer is unchanged; only try
        // constant windows when no relative guard was compiled.
        std::array<ConstantIntegerWindow, 4> constant_windows{};
        const auto constant_count = filtered && !range_count
            ? constant_integer_windows(*filtered, columns, constant_windows) : std::size_t{0};
        // One immutable graph view and mandatory BGP only. Numeric values
        // (including out-of-profile terms) often repeat across joined
        // subjects. Cache exact dictionary IDs, never textual approximations;
        // a direct-map collision is a harmless re-decode. The fixed cache
        // has no unbounded growth or lifetime beyond this subplan.
        struct IntegerEntry {
            Id id = 0;
            std::optional<std::int32_t> value;
        };
        std::array<IntegerEntry, 64> value_cache{};
        static_assert(sizeof(value_cache) <= 1024);
        JoinGuard guard;
        if (range_count) guard = [&](std::span<const Id> bound_ids, std::span<const std::size_t> introduced) {
            const auto new_binding = [&](auto slot) {
                return std::find(introduced.begin(), introduced.end(), slot) != introduced.end();
            };
            for (std::size_t i = 0; i < range_count; ++i) {
                auto& range = ranges[i];
                if (!bound_ids[range.value_slot] || !bound_ids[range.center_slot] ||
                    (!new_binding(range.value_slot) && !new_binding(range.center_slot))) continue;
                auto work = clock_.measure(Phase::Filter);
                const auto center_id = bound_ids[range.center_slot];
                // This cache belongs to one mandatory BGP on one immutable
                // graph view. A different center ID always refreshes it.
                if (range.cached_center_id != center_id) {
                    range.cached_center = small_integer(name(source, center_id));
                    range.cached_center_id = center_id;
                }
                const auto center = range.cached_center;
                if (!center) continue;
                const auto value_id = bound_ids[range.value_slot];
                observe_recovery_stage(RecoveryStage::DiskRangeValueProbe);
                auto& cached = value_cache[value_id % value_cache.size()];
                if (cached.id != value_id) {
                    observe_recovery_stage(RecoveryStage::DiskRangeValueDecode);
                    cached = {value_id, small_integer(name(source, value_id))};
                }
                const auto value = cached.value;
                // Widen before arithmetic; out-of-profile terms still reach
                // the ordinary final evaluator, which sees all passing rows.
                if (value && center &&
                    (*value >= static_cast<std::int64_t>(*center) + range.upper_offset ||
                     *value <= static_cast<std::int64_t>(*center) - range.lower_offset)) return false;
            }
            return true;
        };
        if (constant_count) guard = [&](std::span<const Id> bound_ids, std::span<const std::size_t> introduced) {
            for (std::size_t i = 0; i < constant_count; ++i) {
                const auto& window = constant_windows[i];
                const auto value_id = bound_ids[window.slot];
                if (!value_id || std::find(introduced.begin(), introduced.end(), window.slot) == introduced.end())
                    continue;
                auto work = clock_.measure(Phase::Filter);
                auto& cached = value_cache[value_id % value_cache.size()];
                if (cached.id != value_id) cached = {value_id, canonical_integer32(name(source, value_id))};
                // Only proven outside canonical integers can reject a
                // partial binding. Every unknown/error/noncanonical value
                // reaches the unchanged complete-row FILTER evaluator.
                if (cached.value && (*cached.value < *window.lower || *cached.value >= *window.upper)) return false;
            }
            return true;
        };
        if (profile_) ++profile_->bgp_subplans;
        return execute_index_join(source.graph, patterns, columns.size(), [&](std::span<const Id> matched) {
            if (profile_) ++profile_->bgp_rows;
            Binding next(row, memory_);
            for (std::size_t i = 0; i < matched.size(); ++i) {
                next.try_emplace(columns[i], name(source, matched[i]));
            }
            return emit(next);
        }, stop_, scan_stats(), (range_count || constant_count) ? &guard : nullptr);
    }

    bool basic_group(Source source, std::span<const Query::Step> steps, const Binding& row, const Emit& emit,
                     const Query::Group* filtered = nullptr) {
        if (source.graph.on_disk()) return disk_group(source, steps, row, emit, filtered);
        Query plan;
        std::vector<std::string_view> columns;
        plan.patterns.reserve(steps.size());
        for (const auto& step : steps) {
            auto pattern = step.pattern;
            const std::array input{&step.pattern.subject, &step.pattern.predicate, &step.pattern.object};
            const std::array output{&pattern.subject, &pattern.predicate, &pattern.object};
            for (std::size_t i = 0; i < input.size(); ++i) {
                if (!input[i]->variable) continue;
                if (auto value = bound(row, input[i]->text, source.correlation)) {
                    if (value->starts_with("_:") && !source.scope.empty()) {
                        value->remove_prefix(2);
                        if (!value->starts_with(source.scope)) return false;
                        value->remove_prefix(source.scope.size());
                        *output[i] = {false, "_:" + std::string(*value)};
                    } else {
                        *output[i] = {false, std::string(*value)};
                    }
                } else if (std::find(columns.begin(), columns.end(), input[i]->text) == columns.end()) {
                    columns.push_back(input[i]->text);
                    plan.projection.push_back(input[i]->text);
                }
            }
            plan.patterns.push_back(std::move(pattern));
        }
        if (profile_) ++profile_->bgp_subplans;
        bool done = false;
        execute_basic(source.graph, plan, [&](const Store::Row& matched) {
            if (profile_) ++profile_->bgp_rows;
            Binding next(row, memory_);
            for (std::size_t i = 0; i < matched.size(); ++i) {
                Text value(matched[i], memory_);
                if (value.starts_with("_:") && !source.scope.empty()) value.insert(2, source.scope);
                next.try_emplace(columns[i], std::move(value));
            }
            return done = emit(next);
        }, stop_, scan_stats());
        return done;
    }

    QueryProfile::Scan* scan_stats() const { return profile_ ? &profile_->algebra.scans : nullptr; }

    using PathEmit = std::function<bool(Id)>;
    using PathIds = std::pmr::map<std::string_view, Id>;

    bool path_edges(Source source, const Path& path, const PathIds& ids, bool backwards, Id start,
                    const PathEmit& emit) {
        if (start == 0) return false;  // A bound term outside the dictionary has no incident edges.
        const auto traverse = [&](bool inverse, Id predicate, bool excluded) {
            Graph::Cursor cursor;
            cursor.reset(source.graph, inverse ? Triple{0, predicate, start} : Triple{start, predicate, 0},
                         false, scan_stats());
            std::pmr::set<Id> reached(memory_);
            Triple triple;
            while (cursor.next(triple)) {
                check();
                const auto target = triple[inverse ? 0 : 2];
                if (excluded) {
                    if (std::any_of(path.excluded.begin(), path.excluded.end(), [&](const auto& edge) {
                        return edge.inverse == (inverse != backwards) && ids.at(edge.predicate) == triple[1];
                    })) continue;
                    if (!reached.insert(target).second) continue;
                }
                if (emit(target)) return true;
            }
            return false;
        };
        if (path.kind == Path::Kind::Predicate) {
            const auto predicate = ids.at(path.predicate);
            return predicate != 0 && traverse(backwards, predicate, false);
        }
        const bool forward = path.excluded.empty() || std::any_of(path.excluded.begin(), path.excluded.end(),
            [](const auto& edge) { return !edge.inverse; });
        const bool reverse = std::any_of(path.excluded.begin(), path.excluded.end(),
            [](const auto& edge) { return edge.inverse; });
        return (forward && traverse(backwards, 0, true)) || (reverse && traverse(!backwards, 0, true));
    }

    bool follow(Source source, const Path& path, const PathIds& ids, bool backwards, Id start,
                const PathEmit& emit) {
        check();
        using Kind = Path::Kind;
        switch (path.kind) {
        case Kind::Predicate:
        case Kind::Negated:
            return path_edges(source, path, ids, backwards, start, emit);
        case Kind::Inverse:
            return follow(source, path.children.at(0), ids, !backwards, start, emit);
        case Kind::Alternative:
            return std::any_of(path.children.begin(), path.children.end(), [&](const auto& child) {
                return follow(source, child, ids, backwards, start, emit);
            });
        case Kind::Sequence: {
            const auto sequence = [&](auto&& self, std::size_t depth, Id current) -> bool {
                if (depth == path.children.size()) return emit(current);
                const auto index = backwards ? path.children.size() - depth - 1 : depth;
                return follow(source, path.children[index], ids, backwards, current,
                              [&](Id next) { return self(self, depth + 1, next); });
            };
            return sequence(sequence, 0, start);
        }
        case Kind::Optional:
        case Kind::Star:
        case Kind::Plus:
            break;
        }

        const auto& child = path.children.at(0);
        std::pmr::set<Id> reached(memory_);
        if (path.kind != Kind::Plus) {
            reached.insert(start);
            if (emit(start)) return true;
        }
        if (path.kind == Kind::Optional) {
            return follow(source, child, ids, backwards, start,
                          [&](Id next) { return reached.insert(next).second && emit(next); });
        }
        std::pmr::vector<Id> pending(memory_);
        pending.push_back(start);
        while (!pending.empty()) {
            const auto current = pending.back();
            pending.pop_back();
            if (follow(source, child, ids, backwards, current, [&](Id next) {
                if (!reached.insert(next).second) return false;
                // The start is expanded once, even when a nonempty route reaches it.
                if (next != start) pending.push_back(next);
                return emit(next);
            })) return true;
        }
        return false;
    }

    // A term outside the active graph's subject/object node set can only
    // match zero-length routes. Preserve syntax-level endpoint domains:
    // sequence introduces fresh variable junctions (SPARQL 1.1 18.2.2.4),
    // so a variable-to-variable segment cannot introduce this term.
    // This is evaluated only for a candidate identity on a missing node;
    // ordinary edge traversal and its multiset semantics are unchanged.
    using IdentityEmit = std::function<bool()>;
    bool follow_absent(const Path& path, bool backwards, bool first_var,
                       bool last_var, const IdentityEmit& emit) {
        check();
        using Kind = Path::Kind;
        if (first_var && last_var) return false;
        switch (path.kind) {
        case Kind::Predicate:
        case Kind::Negated:
            return false;
        case Kind::Inverse:
            return follow_absent(path.children.at(0), !backwards, first_var, last_var, emit);
        case Kind::Alternative:
            return std::any_of(path.children.begin(), path.children.end(), [&](const auto& child) {
                return follow_absent(child, backwards, first_var, last_var, emit);
            });
        case Kind::Sequence: {
            const auto sequence = [&](auto&& self, std::size_t depth) -> bool {
                if (depth == path.children.size()) return emit();
                const auto index = backwards ? path.children.size() - depth - 1 : depth;
                return follow_absent(path.children[index], backwards, depth == 0 ? first_var : true,
                    depth + 1 == path.children.size() ? last_var : true,
                    [&] { return self(self, depth + 1); });
            };
            return sequence(sequence, 0);
        }
        case Kind::Optional:
        case Kind::Star:
            return emit();
        case Kind::Plus:
            // ALP starts with one application from a fixed term to a
            // variable. Repeated identities then yield only one endpoint.
            return follow_absent(path.children.at(0), backwards, false, true,
                                 [] { return true; }) && emit();
        }
        return false;
    }

    bool path(Source source, const Query::Step& step, const Binding& row, const Emit& emit) {
        const auto subject = resolve(step.pattern.subject, row, source.correlation);
        const auto object = resolve(step.pattern.object, row, source.correlation);
        const bool backwards = !subject && object.has_value();
        const auto from = backwards ? object : subject;
        const auto to = backwards ? subject : object;
        const auto& first = backwards ? step.pattern.object : step.pattern.subject;
        const auto& last = backwards ? step.pattern.subject : step.pattern.object;
        const auto end = to ? id(source, *to) : 0;
        const auto legacy = !step.path_expression ? std::optional<Path>{legacy_path(step)} : std::nullopt;
        const auto& expr = step.path_expression ? *step.path_expression : *legacy;
        PathIds ids(memory_);
        bool has_sequence = false;
        const auto compile = [&](auto&& self, const Path& node) -> void {
            check();
            const auto remember = [&](std::string_view predicate) {
                const auto [entry, added] = ids.try_emplace(predicate, 0);
                if (added) entry->second = source.graph.lookup(predicate);
            };
            if (node.kind == Path::Kind::Predicate) remember(node.predicate);
            if (node.kind == Path::Kind::Sequence) has_sequence = true;
            for (const auto& edge : node.excluded) remember(edge.predicate);
            for (const auto& child : node.children) self(self, child);
        };
        compile(compile, expr);

        const auto substituted = [&](const Query::Term& term) {
            return source.correlation && bound(source.correlation->row, term.text, source.correlation->parent);
        };
        const bool first_var = first.variable && !substituted(first);
        const bool last_var = last.variable && !substituted(last);
        const bool variable_domain = from && first_var && last_var;
        std::optional<bool> start_in_graph;
        const auto graph_node = [&](Id start) {
            if (!start) return false;
            if (!start_in_graph) {
                Graph::Cursor cursor;
                Triple triple;
                cursor.reset(source.graph, {start, 0, 0}, false, scan_stats());
                start_in_graph = cursor.next(triple);
                if (!*start_in_graph) {
                    cursor.reset(source.graph, {0, 0, start}, false, scan_stats());
                    start_in_graph = cursor.next(triple);
                }
            }
            return *start_in_graph;
        };
        const auto visit = [&](Id start) {
            if (to && end == 0 && (start != 0 || !from || *from != *to)) return false;
            const auto start_name = start != 0 ? name(source, start) : Text(*from, memory_);
            const auto emit_target = [&](Id target) {
                Binding next(row, memory_);
                if (!bind(source, next, first, start_name)) return false;
                const bool compatible = target == start ? bind(source, next, last, start_name) :
                                                           bind(source, next, last, name(source, target));
                if (!compatible) return false;
                if (profile_) ++profile_->algebra.path_rows;
                return emit(next);
            };
            bool absent_handled = false;
            return follow(source, expr, ids, backwards, start, [&](Id target) {
                if (to && target != end) return false;
                // A zero-length match between two variables ranges over graph
                // nodes. A tentative VALUES binding alone cannot introduce one.
                if (target == start && from && (variable_domain || has_sequence) &&
                    !graph_node(start)) {
                    if (variable_domain || absent_handled) return false;
                    absent_handled = true;
                    // Re-evaluate only the absent-node identities once; the
                    // ordinary traversal can overcount them across alternatives.
                    return follow_absent(expr, backwards, first_var, last_var,
                                         [&] { return emit_target(start); });
                }
                return emit_target(target);
            });
        };
        if (from) return visit(id(source, *from));
        // Zero-length matches with two unbound ends range over subjects and objects.
        std::pmr::set<Id> starts(memory_);
        Graph::Cursor cursor;
        cursor.reset(source.graph, {}, false, scan_stats());
        Triple triple;
        while (cursor.next(triple)) {
            check();
            if (starts.insert(triple[0]).second && visit(triple[0])) return true;
            if (starts.insert(triple[2]).second && visit(triple[2])) return true;
        }
        return false;
    }

    bool compatible(const Binding& right, Binding& joined) {
        for (const auto& [key, value] : right) {
            auto [at, inserted] = joined.try_emplace(key, value);
            if (!inserted && at->second != value) return false;
        }
        return true;
    }

    static bool plain_triples(const Query::Group& pattern) {
        return std::all_of(pattern.steps.begin(), pattern.steps.end(), [](const auto& step) {
            return step.kind == Query::Step::Kind::Triple && !step.has_path();
        });
    }

    // One deterministic exact IRI constraint on a mandatory indexed term.
    // A fixed-predicate object probe can use OPS even without statistics.
    // With statistics, leave object selection to the existing costed probe.
    // Keep the FILTER and return the dictionary spelling of the binding.
    // Do not seed rows around additional operators or filters.
    static std::optional<std::pair<std::string_view, std::string_view>>
    required_disk_iri_filter(const Query::Group& group, bool object_without_statistics) {
        if (group.has_anonymous || group.steps.size() < 2 || group.filters.size() != 1) return {};
        const auto& filter = group.filters.front();
        if (filter.op != Op::SameTerm || filter.args.size() != 2 ||
            filter.args[0].op != Op::Term || filter.args[1].op != Op::Term) return {};
        const auto& a = filter.args[0].term;
        const auto& b = filter.args[1].term;
        if (a.variable == b.variable) return {};
        const auto& variable = a.variable ? a.text : b.text;
        const auto& constant = a.variable ? b.text : a.text;
        if (rdf_value(constant).kind != RdfKind::Iri || !plain_triples(group)) return {};
        const auto indexed = std::any_of(group.steps.begin(), group.steps.end(), [&](const auto& step) {
            const auto& pattern = step.pattern;
            if (pattern.predicate.variable && pattern.predicate.text == variable) return true;
            return object_without_statistics && !pattern.predicate.variable && pattern.subject.variable &&
                   pattern.subject.text != variable && pattern.object.variable && pattern.object.text == variable;
        });
        if (!indexed) return {};
        return std::pair<std::string_view, std::string_view>{variable, constant};
    }

    static std::size_t required_language_filter_boundary(const Query::Group& group) {
        const auto end = group.steps.size();
        if (end < 2 || group.has_anonymous || group.filters.size() != 1) return end;

        // Only the deterministic LANGMATCHES(LANG(?term), constant) shape. An
        // unbound term, expression depending on optional output, volatile
        // expression, or additional filter keeps the original placement.
        const auto& filter = group.filters.front();
        if (filter.op != Op::LangMatches || filter.args.size() != 2) return end;
        const auto& lang = filter.args[0];
        const auto& range = filter.args[1];
        if (lang.op != Op::Lang || lang.args.size() != 1 || range.op != Op::Term ||
            range.term.variable || lang.args[0].op != Op::Term || !lang.args[0].term.variable) return end;
        const auto& variable = lang.args[0].term.text;

        std::size_t boundary = 0;
        bool always_bound = false;
        for (; boundary < end; ++boundary) {
            const auto& step = group.steps[boundary];
            if (step.kind != Query::Step::Kind::Triple || step.has_path()) break;
            for (const auto* term : {&step.pattern.subject, &step.pattern.predicate, &step.pattern.object}) {
                always_bound |= term->variable && term->text == variable;
            }
        }
        if (!always_bound || boundary == end) return end;
        for (auto i = boundary; i < end; ++i) {
            const auto& step = group.steps[i];
            if (step.kind != Query::Step::Kind::Optional || !step.group || step.group->has_anonymous ||
                !step.group->filters.empty() || step.group->steps.size() != 1 || !plain_triples(*step.group)) return end;
        }
        // The mandatory BGP binds the term, and plain left joins cannot replace
        // a binding. Pass, false, and error therefore apply to the same bag.
        return boundary;
    }

    bool excluded(Source source, const Query::Group& right, const Binding& left) {
        if (left.empty()) return false;
        Binding seed(memory_);
        if (plain_triples(right)) {
            // Every variable in a plain BGP is bound by every match. Restrict
            // its indexed probes using only shared bindings.
            for (const auto& step : right.steps) {
                for (const auto* term : {&step.pattern.subject, &step.pattern.predicate, &step.pattern.object}) {
                    if (term->variable) {
                        if (auto value = bound(left, term->text)) seed.try_emplace(term->text, *value);
                    }
                }
            }
            return !seed.empty() && group(source, right, seed, [](const Binding&) { return true; });
        }
        // MINUS against an independent UNION of nonempty plain BGPs needs
        // only one compatible right mapping with a nonempty shared domain.
        // Probe each branch with *its own* shared variables: a variable in
        // another branch is not necessarily present in this branch. This
        // cannot be applied to OPTIONAL, VALUES, anonymous projections,
        // filters or correlated groups, whose domains may differ.
        if (source.graph.on_disk() && !source.correlation && !right.has_anonymous &&
            right.filters.empty() && right.steps.size() == 1 &&
            right.steps.front().kind == Query::Step::Kind::Union) {
            const auto& branches = right.steps.front().branches;
            if (std::all_of(branches.begin(), branches.end(), [](const auto& branch) {
                    return !branch->has_anonymous && branch->filters.empty() &&
                           !branch->steps.empty() && plain_triples(*branch);
                })) {
                auto work = clock_.measure(Phase::Union);
                for (const auto& branch : branches) {
                    check();
                    if (profile_) ++profile_->algebra.union_branches;
                    if (excluded(source, *branch, left)) {
                        if (profile_) ++profile_->algebra.union_rows;
                        return true;
                    }
                }
                return false;
            }
        }
        // A variable in a UNION, OPTIONAL or VALUES schema may be unbound.
        return group(source, right, seed, [&](const Binding& candidate) {
            auto work = clock_.measure(Phase::Minus);
            bool shared = false;
            for (const auto& [key, value] : candidate) {
                if (auto match = bound(left, key)) {
                    if (*match != value) return false;
                    shared = true;
                }
            }
            return shared;
        });
    }

public:
    bool values(const Query::Step::InlineData& table, const Binding& row, const Emit& emit,
                const Correlation* correlation = nullptr) {
        auto work = clock_.measure(Phase::Values);
        for (const auto& record : table.rows) {
            check();
            if (record.size() != table.columns.size()) throw std::invalid_argument("invalid VALUES row width");
            Binding next(row, memory_);
            bool matches = true;
            for (std::size_t i = 0; i < record.size(); ++i) {
                if (!record[i]) continue;
                const std::string_view value = *record[i];
                if (correlation) {
                    if (const auto existing = bound(next, table.columns[i], correlation)) {
                        if (*existing == value) continue;
                        matches = false;
                        break;
                    }
                }
                const auto [entry, added] = next.try_emplace(table.columns[i], value);
                if (!added && entry->second != value) {
                    matches = false;
                    break;
                }
            }
            if (!matches) continue;
            if (profile_) ++profile_->algebra.values_rows;
            if (emit(next)) return true;
        }
        return false;
    }

private:
    bool walk(Source source, const Query::Group& parent, std::size_t i, const Binding& row, const Emit& emit,
              bool single_optional = false, std::size_t early_filter = std::numeric_limits<std::size_t>::max(),
              bool range_filters = false) {
        check();
        if (depth_ == 512) throw std::runtime_error("algebra graph pattern exceeds the execution nesting limit");
        struct Depth { std::size_t& value; ~Depth() { --value; } } guard{depth_};
        ++depth_;
        if (i == parent.steps.size()) return emit(row);
        if (i == early_filter && !passes(source, parent, row)) return false;
        const auto& step = parent.steps[i];
        OperatorSample sample(trace_ ? trace_->find(step) : nullptr);
        const auto resume = [&](std::size_t at, const Binding& next) {
            auto downstream = clock_.measure(Phase::Other);
            sample.yield();
            const auto done = walk(source, parent, at, next, emit, false, early_filter);
            sample.resume();
            return done;
        };
        const auto proceed = [&](const Binding& next) { return resume(i + 1, next); };
        if (step.kind == Query::Step::Kind::Triple) {
            if (!step.has_path()) {
                const auto end = basic_run_end(parent, i);
                if (end - i > 1) {
                    auto work = clock_.measure(Phase::Join);
                    return basic_group(source, std::span(parent.steps).subspan(i, end - i), row,
                                       [&](const Binding& next) { return resume(end, next); },
                                       range_filters && i == 0 && end == parent.steps.size() ? &parent : nullptr);
                }
            }
            auto work = clock_.measure(step.has_path() ? Phase::Path : Phase::Scan);
            return step.has_path() ? path(source, step, row, proceed)
                                   : scan(source, step.pattern, row, proceed, sample, single_optional);
        }
        if (step.kind == Query::Step::Kind::Graph) {
            auto work = clock_.measure(Phase::Graph);
            const auto wanted = resolve(step.graph, row, source.correlation);
            for (std::size_t j = 0; j < named_.size(); ++j) {
                const auto& named = named_[j];
                if (wanted && named.name != *wanted) continue;
                Binding seed(memory_);
                // A plain unfiltered named-graph BGP binds each of its
                // variables. Restrict probes to shared outer terms; retain
                // the independent evaluation for other graph algebra.
                // The active graph's scope still protects local blank IDs.
                if (!row.empty() && named.graph->on_disk() && !source.correlation &&
                    !step.group->has_anonymous && step.group->filters.empty() && plain_triples(*step.group)) {
                    for (const auto& triple : step.group->steps) {
                        for (const auto* term : {&triple.pattern.subject, &triple.pattern.predicate, &triple.pattern.object}) {
                            if (term->variable) {
                                if (auto value = bound(row, term->text)) seed.try_emplace(term->text, *value);
                            }
                        }
                    }
                }
                // GRAPH evaluates its group in isolation, then binds the graph name.
                const auto scope = named.graph->has_dataset_blanks() ? std::string{} : named_blank_scope(j);
                if (group({*named.graph, scope, source.correlation}, *step.group, seed, [&](const Binding& right) {
                    auto match = clock_.measure(Phase::Graph);
                    Binding joined(row, memory_);
                    return compatible(right, joined) && bind(source, joined, step.graph, named.name) && proceed(joined);
                })) return true;
            }
            return false;
        }
        if (step.kind == Query::Step::Kind::Union) {
            auto work = clock_.measure(Phase::Union);
            for (const auto& branch : step.branches) {
                if (profile_) ++profile_->algebra.union_branches;
                Binding seed(memory_);
                // Every variable in an unfiltered plain BGP is bound in
                // each of its solutions. Probe only the branch's shared
                // bindings rather than enumerating incompatible rows.
                // Branch-local filters and other algebra must still be
                // evaluated independently; never seed them with outer vars.
                if (!row.empty() && source.graph.on_disk() && !source.correlation &&
                    !branch->has_anonymous && branch->filters.empty() && plain_triples(*branch)) {
                    for (const auto& triple : branch->steps) {
                        for (const auto* term : {&triple.pattern.subject, &triple.pattern.predicate, &triple.pattern.object}) {
                            if (term->variable) {
                                if (auto value = bound(row, term->text)) seed.try_emplace(term->text, *value);
                            }
                        }
                    }
                }
                // Each branch applies its filters before joining outer bindings.
                if (group(source, *branch, seed, [&](const Binding& right) {
                    auto match = clock_.measure(Phase::Union);
                    Binding joined(row, memory_);
                    if (!compatible(right, joined)) return false;
                    if (profile_) ++profile_->algebra.union_rows;
                    return proceed(joined);
                })) return true;
            }
            return false;
        }
        if (step.kind == Query::Step::Kind::Minus) {
            auto work = clock_.measure(Phase::Minus);
            if (!excluded(source, *step.group, row)) return proceed(row);
            if (profile_) ++profile_->algebra.minus_excluded;
            return false;
        }
        if (step.kind == Query::Step::Kind::Subquery) {
            bool done = false;
            const auto& inner = *step.subquery;
            // A plain, bag-preserving SELECT subquery without modifiers
            // may restrict probes by its *projected*, always-bound shared
            // variables. Do not seed hidden locals, unbound projections,
            // filters, expressions, DISTINCT, aggregation, ORDER/Slice,
            // VALUES or correlation (which require independent evaluation).
            if (!row.empty() && source.graph.on_disk() && !source.correlation &&
                inner.form == Query::Form::Select && !inner.distinct && !inner.limit && inner.offset == 0 &&
                inner.order.empty() && inner.aggregates.empty() && inner.group_by.empty() &&
                inner.group_expressions.empty() && inner.having.empty() && !inner.trailing_values &&
                inner.select_expressions.empty() && !inner.has_dataset_clause() &&
                inner.group && !inner.group->has_anonymous && inner.group->filters.empty() &&
                !inner.group->steps.empty() && plain_triples(*inner.group) && !inner.projection.empty() &&
                std::all_of(inner.projection.begin(), inner.projection.end(), [&](const auto& name) {
                    return std::any_of(inner.group->steps.begin(), inner.group->steps.end(), [&](const auto& step) {
                        const auto matches = [&](const Query::Term& term) { return term.variable && term.text == name; };
                        return matches(step.pattern.subject) || matches(step.pattern.predicate) || matches(step.pattern.object);
                    });
                })) {
                Binding seed(memory_);
                for (const auto& name : inner.projection)
                    if (auto value = bound(row, name)) seed.try_emplace(name, *value);
                if (!seed.empty()) {
                    return group(source, *inner.group, seed, [&](const Binding& right) {
                        Binding joined(row, memory_);
                        for (const auto& name : inner.projection) {
                            if (auto value = bound(right, name)) {
                                auto [entry, inserted] = joined.try_emplace(name, *value);
                                if (!inserted && entry->second != *value) return false;
                            }
                        }
                        return proceed(joined);
                    });
                }
            }
            // Evaluate the subquery independently, then join only its projected columns.
            algebra_rows({source.graph, source.scope}, inner, [&](const Store::Row& projected) {
                Binding joined(row, memory_);
                for (std::size_t j = 0; j < projected.size(); ++j) {
                    if (projected[j].empty()) continue;
                    const auto& key = inner.projection[j];
                    if (auto existing = bound(joined, key, source.correlation)) {
                        if (*existing != projected[j]) return false;
                    } else {
                        joined.try_emplace(key, projected[j]);
                    }
                }
                done = proceed(joined);
                return done;
            }, nullptr, nullptr, stop_, named_, workspace_, memory_);
            return done;
        }
        if (step.kind == Query::Step::Kind::Values) return values(*step.values, row, proceed, source.correlation);
        if (step.kind == Query::Step::Kind::Bind) {
            auto work = clock_.measure(Phase::Bind);
            const ExpressionContext context{source.correlation, [&](const Query::Group& inner, const Binding& outer) {
                return exists(source, inner, outer);
            }};
            auto value = expression(step.assignment, row, memory_, context);
            if (!value) {
                if (profile_) ++profile_->algebra.bind_errors;
                return proceed(row);
            }
            Binding next(row, memory_);
            next.blank_scope = row.blank_scope;
            if (!source.correlation || !bound(row, step.target, source.correlation)) {
                next.try_emplace(step.target, std::move(*value));
            }
            if (profile_) ++profile_->algebra.bind_rows;
            return proceed(next);
        }
        const bool optional = step.kind == Query::Step::Kind::Optional;
        const auto phase = optional ? Phase::Optional : Phase::Join;
        auto work = clock_.measure(phase);
        const bool flat = optional && plain_triples(*step.group);
        // A UNION made solely of independent, unfiltered nonempty BGPs can
        // inherit the left binding for its branch-specific indexed probes.
        // Keep the ordinary OPTIONAL fallback for zero compatible results.
        // Arbitrary branch algebra/filter/correlation must remain isolated.
        const bool union_seed = optional && source.graph.on_disk() && !source.correlation &&
            !step.group->has_anonymous && step.group->filters.empty() && step.group->steps.size() == 1 &&
            step.group->steps.front().kind == Query::Step::Kind::Union &&
            std::all_of(step.group->steps.front().branches.begin(), step.group->steps.front().branches.end(),
                [](const auto& branch) {
                    return !branch->has_anonymous && branch->filters.empty() &&
                           !branch->steps.empty() && plain_triples(*branch);
                });
        // A single unfiltered plain triple is seeded with the entire left
        // binding; scan() only adds compatible terms, and group() does not
        // project any of them away. Reuse that completed row rather than
        // allocating and merging another map per match. Correlation,
        // anonymous variables, filters and other algebra retain the general
        // join, including the existing blank-scope handling.
        const bool reuse_seeded = flat && source.graph.on_disk() && !source.correlation &&
            !step.group->has_anonymous && step.group->filters.empty() && step.group->steps.size() == 1;
        bool matched = false;
        Binding empty(memory_);
        // The parser wraps a SELECT subquery in a single Group step.
        // Pass the left row only through that transparent wrapper; the
        // subquery itself chooses compatible projected seeds or evaluates
        // independently before its ordinary join. No outer group filters.
        const bool subquery_seed = source.graph.on_disk() && !source.correlation &&
            !step.group->has_anonymous && step.group->filters.empty() &&
            step.group->steps.size() == 1 &&
            step.group->steps.front().kind == Query::Step::Kind::Subquery;
        // A sole constant GRAPH wrapping a nonempty plain BGP is also a
        // transparent OPTIONAL right-hand wrapper. Pass the left binding
        // through to the existing GRAPH operator, which seeds only its
        // shared terms and retains ordinary graph scope/compatibility.
        // Restrict this shortcut to disk views and IRI-valued shared
        // bindings: literals and graph-scoped blanks retain independent
        // evaluation, as do variable graphs, filters, paths and nesting.
        const bool graph_seed = optional && source.graph.on_disk() && !source.correlation &&
            !step.group->has_anonymous && step.group->filters.empty() && step.group->steps.size() == 1 &&
            [&] {
                const auto& graph_step = step.group->steps.front();
                if (graph_step.kind != Query::Step::Kind::Graph || graph_step.graph.variable ||
                    !graph_step.group || graph_step.group->has_anonymous || !graph_step.group->filters.empty() ||
                    graph_step.group->steps.empty() || !plain_triples(*graph_step.group) ||
                    std::none_of(named_.begin(), named_.end(), [&](const auto& named) {
                        return named.name == graph_step.graph.text && named.graph->on_disk();
                    })) return false;
                bool shared = false;
                for (const auto& triple : graph_step.group->steps) {
                    for (const auto* term : {&triple.pattern.subject, &triple.pattern.predicate, &triple.pattern.object}) {
                        if (!term->variable) continue;
                        if (const auto value = bound(row, term->text)) {
                            if (!value->starts_with("<")) return false;
                            shared = true;
                        }
                    }
                }
                return shared;
            }();
        const auto& seed = (flat || union_seed || subquery_seed || graph_seed) ? row : empty;
        if (group(source, *step.group, seed, [&](const Binding& right) {
            auto match = clock_.measure(phase);
            if (reuse_seeded) {
                matched = true;
                if (profile_) ++profile_->algebra.optional_matches;
                return proceed(right);
            }
            Binding joined(row, memory_);
            if (!compatible(right, joined) || (optional && !passes(source, *step.group, joined))) return false;
            matched = true;
            if (optional && profile_) ++profile_->algebra.optional_matches;
            return proceed(joined);
        }, !optional, flat && step.group->steps.size() == 1)) return true;
        if (!optional || matched) return false;
        if (profile_) ++profile_->algebra.optional_fallbacks;
        return proceed(row);
    }

    Budget* memory_;
    std::size_t workspace_;
    std::stop_token stop_;
    std::span<const NamedGraphView> named_;
    QueryProfile* profile_;
    ProfileClock& clock_;
    OperatorTrace* trace_;
    Graph::TermPages term_pages_;
    std::array<OptionalScan, 8> optional_scans_;
    std::size_t optional_scan_count_ = 0;
    std::array<OptionalConstant, 16> optional_constants_{};
    static_assert(sizeof(optional_constants_) <= 512);
    std::size_t optional_constant_count_ = 0;
    SubjectHint subject_hint_;
    std::size_t depth_ = 0;
};

void key_part(Text& key, std::string_view value) {
    const auto length = static_cast<std::uint64_t>(value.size());
    for (unsigned i = 0; i < 8; ++i) key.push_back(static_cast<char>(length >> (8 * i)));
    key += value;
}

std::string_view next_part(std::string_view& data) {
    if (data.size() < 8) throw std::runtime_error("truncated query sort row");
    std::uint64_t length = 0;
    for (unsigned i = 0; i < 8; ++i) length |= std::uint64_t{static_cast<unsigned char>(data[i])} << (8 * i);
    data.remove_prefix(8);
    if (length > data.size()) throw std::runtime_error("invalid query sort field length");
    const auto part = data.substr(0, length);
    data.remove_prefix(length);
    return part;
}

Text integer(std::uint64_t value, Memory* memory) {
    char bytes[32];
    const auto end = std::to_chars(bytes, bytes + sizeof(bytes), value).ptr;
    return literal(std::string_view(bytes, end), "integer", memory);
}

bool needs_distinct_keys(const Query::Aggregate& spec) {
    // SAMPLE stops at the first bound value, even with DISTINCT.
    return spec.distinct && spec.kind != Query::Aggregate::Kind::Sample;
}

class Accumulator {
public:
    Accumulator(const Query::Aggregate& spec, Memory* memory)
        : spec_(&spec), memory_(memory), distinct_(memory), exact_("0", memory),
          concatenated_(memory), separator_(unescape(spec.separator, memory)) {}

    void add(const Binding& row, SortBuffer* distinct_values, std::size_t index, std::uint64_t ordinal) {
        if (skip_input()) return;
        if (!spec_->star) {
            const auto value = expression(spec_->expression, row, memory_);
            add_input(value ? std::optional<std::string_view>{*value} : std::nullopt,
                      distinct_values, index, ordinal);
            return;
        }
        // DISTINCT * must still use the complete original WHERE solution,
        // not the precomputed conditional-aggregate fields.
        if (needs_distinct_keys(*spec_) && !accept_distinct(distinct_values, index, ordinal, [&](Text& key) {
            for (const auto& [variable, term] : row) {
                key_part(key, variable);
                key_part(key, term);
            }
        })) return;
        add_value({});
    }

    // A pre-evaluated optional RDF term follows the same error, lexical
    // DISTINCT and spill/replay path as an ordinary non-star expression.
    // The caller retains ownership of the term until this call returns.
    void add_input(std::optional<std::string_view> value, SortBuffer* distinct_values,
                   std::size_t index, std::uint64_t ordinal) {
        if (skip_input()) return;
        if (!value) {
            input_error();
            return;
        }
        if (needs_distinct_keys(*spec_) && !accept_distinct(distinct_values, index, ordinal, [&](Text& key) {
            key += *value;
        })) return;
        add_value(*value);
    }

    void add_count(std::uint64_t n) { count_ += n; }

    // SPARQL 1.1 ListEval preserves expression errors; COUNT drops them,
    // SUM and AVG do not. An actual empty group never calls input_error.
    // Keep the existing error policy of the other aggregate kinds.
    void input_error() {
        if (spec_->kind == Kind::Sum || spec_->kind == Kind::Avg) failed_ = true;
    }

    bool skip_input() const { return failed_ || (spec_->kind == Kind::Sample && best_); }
    bool exact_numeric() const { return promoted_ <= RdfKind::Decimal; }

    void add_integers(const std::array<std::int64_t, 64>& column, std::uint64_t mask) {
        if (failed_ || !mask) return;
        count_ += std::popcount(mask);
        std::int64_t subtotal = 0;
        const auto commit = [&] {
            char buffer[32];
            const auto last = std::to_chars(buffer, buffer + sizeof(buffer), subtotal).ptr;
            exact_ = add_decimals(exact_, std::string_view(buffer, last - buffer), memory_);
            subtotal = 0;
        };
        while (mask) {
            const auto value = column[std::countr_zero(mask)];
            if ((value > 0 && subtotal > std::numeric_limits<std::int64_t>::max() - value) ||
                (value < 0 && subtotal < std::numeric_limits<std::int64_t>::min() - value)) commit();
            subtotal += value;
            mask &= mask - 1;
        }
        if (subtotal) commit();
    }

    void add_value(std::string_view value) {
        if (failed_) return;
        ++count_;
        switch (spec_->kind) {
            case Kind::Count: break;
            case Kind::Sum:
            case Kind::Avg: {
                const auto numeric = rdf_value(value);
                if (!is_numeric(numeric.kind)) { failed_ = true; break; }
                if (promoted_ <= RdfKind::Decimal && numeric.kind <= RdfKind::Decimal) {
                    exact_ = add_decimals(exact_, numeric.lexical, memory_);
                } else if (promoted_ <= RdfKind::Decimal) {
                    const auto prior = literal(exact_, "decimal", memory_);
                    total_ = rdf_value(prior).number;
                }
                total_ += numeric.number;
                promoted_ = std::max(promoted_, numeric.kind);
                break;
            }
            case Kind::Min:
            case Kind::Max: {
                const auto order = best_ ? order_terms(value, *best_, memory_) : 0;
                if (!best_ || (spec_->kind == Kind::Min ? order < 0 : order > 0)) {
                    best_.emplace(value, memory_);
                }
                break;
            }
            case Kind::Sample: best_.emplace(value, memory_); break;
            case Kind::GroupConcat: {
                const auto rdf = rdf_value(value);
                if (rdf.kind < RdfKind::String && rdf.kind != RdfKind::Iri) { failed_ = true; break; }
                if (count_ > 1) concatenated_ += separator_;
                concatenated_ += unescape(rdf.lexical, memory_);
                break;
            }
        }
    }

    Value finish() {
        if (failed_) return {};
        switch (spec_->kind) {
            case Kind::Count: return integer(count_, memory_);
            case Kind::Sum:
                if (promoted_ <= RdfKind::Decimal) {
                    if (promoted_ == RdfKind::Decimal && exact_.find('.') == Text::npos) exact_ += ".0";
                    return literal(exact_, promoted_ == RdfKind::Integer ? "integer" : "decimal", memory_);
                }
                return format_number(total_, promoted_, memory_);
            case Kind::Avg:
                if (count_ == 0) return integer(0, memory_);
                if (promoted_ <= RdfKind::Decimal) {
                    return literal(divide_decimal(exact_, count_, memory_), "decimal", memory_);
                }
                return format_number(total_ / count_, promoted_, memory_);
            case Kind::GroupConcat: return literal(concatenated_, {}, memory_);
            default: return std::move(best_);
        }
    }

private:
    // False means either a duplicate eager key or a queued disk key; only
    // the surviving disk record may enter add_value during ordinary replay.
    template<class WriteKey>
    bool accept_distinct(SortBuffer* distinct_values, std::size_t index, std::uint64_t ordinal,
                         const WriteKey& write_key) {
        Text key(memory_);
        if (distinct_values) {
            // A private sort record starts with the aggregate index.
            key.append(reinterpret_cast<const char*>(&index), sizeof(index));
        }
        write_key(key);
        if (distinct_values) {
            SortRow record{std::move(key), ordinal};
            distinct_values->add(record);
            return false;
        }
        return distinct_.insert(std::move(key)).second;
    }

    using Kind = Query::Aggregate::Kind;
    const Query::Aggregate* spec_;
    Memory* memory_;
    std::pmr::set<Text> distinct_;
    Text exact_;
    Text concatenated_;
    Text separator_;
    Value best_;
    std::uint64_t count_ = 0;
    long double total_ = 0;
    RdfKind promoted_ = RdfKind::Integer;
    bool failed_ = false;
};

struct AggregateGroup {
    AggregateGroup(Memory* memory, const std::vector<Query::Aggregate>& specs)
        : values(memory), accumulators(memory) {
        accumulators.reserve(specs.size());
        for (const auto& spec : specs) accumulators.emplace_back(spec, memory);
    }

    Binding values;
    std::pmr::vector<Accumulator> accumulators;
    std::uint64_t batch_lanes = 0;
};

// Rows in a batch may belong to different hash groups. Disk grouping flushes
// each finished key before releasing its accumulator.
class AggregateBatch {
    using Kind = Query::Aggregate::Kind;
    using Integers = std::array<std::int64_t, 64>;
    struct TermSlice { std::uint32_t offset, size; };
    using Terms = std::array<TermSlice, 64>;

    static bool numeric(Kind kind) { return kind == Kind::Sum || kind == Kind::Avg; }
    struct BinaryColumn {
        Op op;
        std::array<std::int32_t, 64> left{}, right{};
        std::uint64_t pending = 0;

        template<class Arithmetic>
        void compute(Integers& dest, std::uint64_t mask, Arithmetic arithmetic) {
            while (mask) {
                const auto lane = std::countr_zero(mask);
                dest[lane] = arithmetic(static_cast<std::int64_t>(left[lane]), static_cast<std::int64_t>(right[lane]));
                mask &= mask - 1;
            }
        }

        void materialize(Integers& dest, std::uint64_t mask) {
            switch (op) {
                case Op::Add: compute(dest, mask, std::plus<>{}); break;
                case Op::Subtract: compute(dest, mask, std::minus<>{}); break;
                case Op::Multiply: compute(dest, mask, std::multiplies<>{}); break;
                default: throw std::logic_error("unexpected integer column operation");
            }
            pending &= ~mask;
        }
    };

    static bool binary_terms(const Query::Expression& expr) {
        return (expr.op == Op::Add || expr.op == Op::Subtract || expr.op == Op::Multiply) &&
               expr.args.size() == 2 && expr.args[0].op == Op::Term && expr.args[1].op == Op::Term;
    }
public:
    static bool eligible(const std::vector<Query::Aggregate>& specs, std::size_t workspace) {
        if (specs.empty()) return false;
        auto allowance = workspace / 32;
        bool batched = false;
        for (const auto& spec : specs) {
            if (spec.distinct) continue;
            batched = true;
            if (spec.kind == Kind::Count) continue;
            const auto bytes = numeric(spec.kind) ? sizeof(Integers) + (binary_terms(spec.expression) ? sizeof(BinaryColumn) : 0)
                                                  : sizeof(Terms);
            if (bytes > allowance) return false;
            allowance -= bytes;
        }
        return batched;
    }

    AggregateBatch(const std::vector<Query::Aggregate>& specs, Memory* memory, QueryProfile::AlgebraProfile* stats,
                   std::size_t workspace)
        : specs_(specs), memory_(memory), stats_(stats), valid_(specs.size(), 0, memory),
          column_index_(memory), integers_(memory), expression_index_(memory), expressions_(memory),
          terms_(memory), bytes_(memory), byte_limit_(std::min<std::size_t>(65536, workspace / 64)) {
        if (std::all_of(specs.begin(), specs.end(), [](const auto& s) { return s.kind == Kind::Count && !s.distinct; }))
            return;
        for (const auto& spec : specs) {
            std::size_t index = 0, expr = no_expression;
            if (!spec.distinct && numeric(spec.kind)) {
                index = integers_.size();
                integers_.emplace_back();
                if (binary_terms(spec.expression)) {
                    expr = expressions_.size();
                    expressions_.push_back(BinaryColumn{spec.expression.op});
                }
            } else if (!spec.distinct && spec.kind != Kind::Count) {
                index = terms_.size();
                terms_.emplace_back();
            }
            column_index_.push_back(index);
            expression_index_.push_back(expr);
        }
    }

    bool count_only() const { return column_index_.empty(); }

    void add(AggregateGroup& group, const Binding& row, SortBuffer* distinct_values, std::uint64_t ordinal) {
        add_lane(group, [&](std::size_t col) {
            const auto& spec = specs_[col];
            auto& accumulator = group.accumulators[col];
            if (spec.distinct) {
                accumulator.add(row, distinct_values, col, ordinal);
                return false;
            }
            if (spec.kind == Kind::Count) return !spec.star && present(col, row);
            if (accumulator.skip_input() || (spec.kind == Kind::Sample && (valid_[col] & group.batch_lanes))) return false;
            const auto& expr = specs_[col].expression;
            if (expression_index_[col] != no_expression && accumulator.exact_numeric()) {
                auto& binary = expressions_[expression_index_[col]];
                const auto left = resolve(expr.args[0].term, row);
                const auto right = resolve(expr.args[1].term, row);
                if (!left || !right) {
                    accumulator.input_error();
                    return false;
                }
                if (narrow_integer(*left, binary.left[lanes_]) && narrow_integer(*right, binary.right[lanes_])) {
                    binary.pending |= std::uint64_t{1} << lanes_;
                    return true;
                }
            }
            const auto take = [&](std::string_view value) {
                if (!numeric(spec.kind)) {
                    const auto kind = spec.kind == Kind::GroupConcat ? rdf_value(value).kind : RdfKind::String;
                    if (value.size() > byte_limit_ - bytes_.size() || (kind < RdfKind::String && kind != RdfKind::Iri)) {
                        const auto pending = valid_[col] & group.batch_lanes;
                        reduce_terms(accumulator, col, pending);
                        valid_[col] &= ~pending;
                        accumulator.add_value(value);
                        return false;
                    }
                    terms_[column_index_[col]][lanes_] = {static_cast<std::uint32_t>(bytes_.size()),
                                                         static_cast<std::uint32_t>(value.size())};
                    bytes_.append(value);
                    return true;
                }
                std::int64_t integer;
                auto& column = integers_[column_index_[col]];
                if (accumulator.exact_numeric() && machine_integer(value, integer)) {
                    column[lanes_] = integer;
                    return true;
                }
                // Apply earlier exact values before a decimal, float, large integer,
                // or invalid RDF term changes this group's accumulator state.
                const auto pending = valid_[col] & group.batch_lanes;
                reduce_integers(accumulator, col, pending);
                valid_[col] &= ~pending;
                accumulator.add_value(value);
                return false;
            };
            if (expr.op == Op::Term) {
                const auto value = resolve(expr.term, row);
                if (!value) {
                    accumulator.input_error();
                    return false;
                }
                return take(*value);
            }
            const auto value = expression(expr, row, memory_);
            if (!value) {
                accumulator.input_error();
                return false;
            }
            return take(*value);
        });
    }

    void pack(const Binding& row, Text& record) const {
        for (std::size_t first = 0; first < specs_.size(); first += 8) {
            unsigned byte = 0;
            for (std::size_t col = first; col < std::min(first + 8, specs_.size()); ++col) {
                if (!specs_[col].star && present(col, row)) byte |= 1U << (col - first);
            }
            record.push_back(static_cast<char>(byte));
        }
    }

    void add_packed(AggregateGroup& group, std::string_view record) {
        if (record.size() != (specs_.size() + 7) / 8) throw std::runtime_error("invalid grouped count record");
        add_lane(group, [&](std::size_t col) {
            return static_cast<unsigned char>(record[col / 8]) & (1U << (col % 8));
        });
    }

    void flush() {
        if (!lanes_) return;
        for (std::size_t i = 0; i < group_count_; ++i) {
            auto& group = *groups_[i];
            for (std::size_t col = 0; col < specs_.size(); ++col) {
                if (specs_[col].distinct) continue;
                const auto mask = specs_[col].star ? group.batch_lanes : (valid_[col] & group.batch_lanes);
                if (specs_[col].kind == Kind::Count) group.accumulators[col].add_count(std::popcount(mask));
                else if (numeric(specs_[col].kind)) reduce_integers(group.accumulators[col], col, mask);
                else reduce_terms(group.accumulators[col], col, mask);
            }
            group.batch_lanes = 0;
        }
        if (stats_) {
            if (count_only()) ++stats_->count_batches;
            if (!integers_.empty()) ++stats_->numeric_batches;
            if (!terms_.empty()) ++stats_->term_batches;
        }
        bytes_.clear();
        std::fill(valid_.begin(), valid_.end(), 0);
        group_count_ = lanes_ = 0;
    }

private:
    static bool machine_integer(std::string_view term, std::int64_t& result) {
        constexpr std::string_view suffix = "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
        if (!term.starts_with('"') || !term.ends_with(suffix) || term.size() <= 1 + suffix.size()) return false;
        auto lexical = term.substr(1, term.size() - 1 - suffix.size());
        if (lexical.starts_with('+')) {
            lexical.remove_prefix(1);
            if (lexical.empty() || lexical.front() == '-') return false;
        }
        const auto end = lexical.data() + lexical.size();
        const auto [last, error] = std::from_chars(lexical.data(), end, result);
        return error == std::errc{} && last == end;
    }

    static bool narrow_integer(std::string_view term, std::int32_t& result) {
        std::int64_t value;
        if (!machine_integer(term, value) || !std::in_range<std::int32_t>(value)) return false;
        result = static_cast<std::int32_t>(value);
        return true;
    }

    void reduce_terms(Accumulator& accumulator, std::size_t col, std::uint64_t mask) {
        const auto& slices = terms_[column_index_[col]];
        while (mask) {
            const auto [offset, size] = slices[std::countr_zero(mask)];
            accumulator.add_value(std::string_view(bytes_).substr(offset, size));
            mask &= mask - 1;
        }
    }

    void reduce_integers(Accumulator& accumulator, std::size_t col, std::uint64_t mask) {
        auto& values = integers_[column_index_[col]];
        if (expression_index_[col] != no_expression) {
            auto& expr = expressions_[expression_index_[col]];
            const auto pending = expr.pending & mask;
            expr.materialize(values, pending);
            if (stats_) stats_->integer_expression_rows += std::popcount(pending);
        }
        accumulator.add_integers(values, mask);
    }

    bool present(std::size_t col, const Binding& row) const {
        const auto& expr = specs_[col].expression;
        return expr.op == Op::Term ? resolve(expr.term, row).has_value()
                                   : expression(expr, row, memory_).has_value();
    }

    template<class Present>
    void add_lane(AggregateGroup& group, Present present) {
        const auto bit = std::uint64_t{1} << lanes_;
        if (!group.batch_lanes) groups_[group_count_++] = &group;
        group.batch_lanes |= bit;
        for (std::size_t col = 0; col < specs_.size(); ++col) {
            if (present(col)) valid_[col] |= bit;
        }
        if (++lanes_ == 64) flush();
    }

    const std::vector<Query::Aggregate>& specs_;
    Memory* memory_;
    QueryProfile::AlgebraProfile* stats_;
    std::pmr::vector<std::uint64_t> valid_;
    std::pmr::vector<std::size_t> column_index_;
    std::pmr::vector<Integers> integers_;
    static constexpr auto no_expression = std::numeric_limits<std::size_t>::max();
    std::pmr::vector<std::size_t> expression_index_;
    std::pmr::vector<BinaryColumn> expressions_;
    std::pmr::vector<Terms> terms_;
    Text bytes_;
    std::size_t byte_limit_;
    std::array<AggregateGroup*, 64> groups_;
    unsigned lanes_ = 0, group_count_ = 0;
};

void describe(const Query::Group& group, QueryPlan& plan);

void describe_filter(const Query::Expression& filter, QueryPlan& plan) {
    if (filter.pattern) {
        plan.operators.emplace_back(filter.op == Op::NotExists ? "not-exists" : "exists");
        describe(*filter.pattern, plan);
    }
    for (const auto& child : filter.args) describe_filter(child, plan);
}

void describe(const Query::Group& group, QueryPlan& plan) {
    for (std::size_t i = 0; i < group.steps.size(); ++i) {
        const auto& step = group.steps[i];
        if (step.kind == Query::Step::Kind::Optional) plan.operators.emplace_back("left-join");
        else if (step.kind == Query::Step::Kind::Graph) plan.operators.emplace_back("named-graph");
        else if (step.kind == Query::Step::Kind::Union) plan.operators.emplace_back("union");
        else if (step.kind == Query::Step::Kind::Minus) plan.operators.emplace_back("minus");
        else if (step.kind == Query::Step::Kind::Subquery) {
            plan.operators.emplace_back("subquery");
            if (step.subquery->group) describe(*step.subquery->group, plan);
            for (const auto& item : step.subquery->group_expressions) describe_filter(item.expression, plan);
            for (const auto& aggregate : step.subquery->aggregates) describe_filter(aggregate.expression, plan);
            for (const auto& item : step.subquery->having) describe_filter(item, plan);
            for (const auto& item : step.subquery->select_expressions) describe_filter(item.expression, plan);
            for (const auto& item : step.subquery->order) describe_filter(item.expression, plan);
        }
        else if (step.kind == Query::Step::Kind::Values) plan.operators.emplace_back("values");
        else if (step.kind == Query::Step::Kind::Bind) {
            plan.operators.emplace_back("bind");
            describe_filter(step.assignment, plan);
        }
        else if (step.has_path()) plan.operators.emplace_back("property-path");
        else if (step.kind == Query::Step::Kind::Triple) {
            const auto first = i;
            while (i + 1 < group.steps.size() && group.steps[i + 1].kind == Query::Step::Kind::Triple &&
                   !group.steps[i + 1].has_path()) ++i;
            plan.operators.emplace_back(i == first ? "indexed-scan" : "basic-graph-pattern");
        }
        if (step.group) describe(*step.group, plan);
        for (const auto& branch : step.branches) describe(*branch, plan);
    }
    if (!group.filters.empty()) plan.operators.emplace_back("filter");
    for (const auto& filter : group.filters) describe_filter(filter, plan);
}

constexpr std::size_t cursor_reserve = 16384;

std::size_t scan_count(const Query::Group& group);

std::size_t expression_peak(const Query::Expression& value) {
    std::size_t peak = value.pattern ? scan_count(*value.pattern) : 0;
    for (const auto& child : value.args) peak = std::max(peak, expression_peak(child));
    return peak;
}

std::size_t solution_expression_peak(const Query& query) {
    std::size_t peak = 0;
    for (const auto& item : query.select_expressions)
        peak = std::max(peak, expression_peak(item.expression));
    // GROUP key, aggregate argument, HAVING, projection and order graph
    // probes run sequentially on each live row, before or after grouping.
    for (const auto& item : query.group_expressions)
        peak = std::max(peak, expression_peak(item.expression));
    for (const auto& aggregate : query.aggregates)
        peak = std::max(peak, expression_peak(aggregate.expression));
    for (const auto& item : query.having)
        peak = std::max(peak, expression_peak(item));
    for (const auto& item : query.order)
        peak = std::max(peak, expression_peak(item.expression));
    return peak;
}

bool expression_has_pattern(const Query::Expression& value) {
    return value.pattern || std::any_of(value.args.begin(), value.args.end(), expression_has_pattern);
}

std::size_t scan_count(const Query::Group& group) {
    std::size_t result = group.steps.size();
    std::size_t peak = 0;
    for (const auto& step : group.steps) {
        if (step.kind == Query::Step::Kind::Bind)
            peak = std::max(peak, expression_peak(step.assignment));
        if (step.group) result += scan_count(*step.group);
        if (step.subquery) {
            const auto& inner = *step.subquery;
            result += 1 + inner.projection.size() / (cursor_reserve / sizeof(std::string_view));
            result += (inner.group ? scan_count(*inner.group) : inner.patterns.size()) + solution_expression_peak(inner);
        }
        std::size_t branch_peak = 0;
        for (const auto& branch : step.branches) branch_peak = std::max(branch_peak, scan_count(*branch));
        result += branch_peak;
        result += step.path_expression ? path_cursors(*step.path_expression) : step.path.size();
    }
    for (const auto& filter : group.filters) peak = std::max(peak, expression_peak(filter));
    return result + peak;
}

// Only count a two-edge mandatory star when its leaves are independent.
// Keep IDs in the exact eager SO/OS order and avoid enumerating the
// Cartesian products of leaf bindings. No planner estimate is a count.
struct FactorizedStarCount {
    std::array<Id, 2> predicates;
    std::array<std::size_t, 2> hub_positions;
};

std::optional<FactorizedStarCount> plan_factorized_star_count(
        const Graph& graph, const Query::Group& root, const Query& query) {
    if (graph.on_disk() || graph.has_dataset_blanks() ||
        query.form != Query::Form::Select || query.has_dataset_clause() ||
        query.distinct || query.limit || query.offset || !query.order.empty() ||
        !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values ||
        query.projection.size() != 1 || query.aggregates.size() != 1 ||
        root.steps.size() != 2 || !root.filters.empty() || root.has_anonymous) return {};
    const auto& aggregate = query.aggregates.front();
    if (aggregate.kind != Query::Aggregate::Kind::Count || !aggregate.star ||
        aggregate.distinct || aggregate.alias.empty()) return {};
    // Public SPARQL syntax lowers COUNT(*) AS ?n to one hidden
    // aggregate and a direct variable projection of that exact alias.
    // Admit only that parser-normal shape, or the original direct Query
    // API form. Arbitrary SELECT expressions and modifiers still fall back.
    const bool direct = !aggregate.hidden && query.select_expressions.empty() &&
        query.projection.front() == aggregate.alias;
    const auto parsed = [&] {
        if (!aggregate.hidden || aggregate.alias != "@aggregate:0" ||
            query.select_expressions.size() != 1 ||
            query.projection.front().empty() || query.projection.front().starts_with('@') ||
            aggregate.expression.op != Op::Term || aggregate.expression.term.variable ||
            !aggregate.expression.term.text.empty() || !aggregate.expression.args.empty() ||
            aggregate.expression.pattern) return false;
        const auto& selected = query.select_expressions.front();
        const auto& expression = selected.expression;
        return selected.alias == query.projection.front() &&
            expression.op == Op::Term && expression.term.variable &&
            expression.term.text == aggregate.alias && expression.args.empty() &&
            !expression.pattern;
    }();
    if (!direct && !parsed) return {};

    FactorizedStarCount plan{};
    std::array<std::array<std::string_view, 2>, 2> endpoints{};
    std::array<std::uint64_t, 2> input_rows{};
    for (std::size_t i = 0; i < root.steps.size(); ++i) {
        const auto& step = root.steps[i];
        const auto& [s, p, o] = step.pattern;
        if (step.kind != Query::Step::Kind::Triple || step.has_path() ||
            p.variable || p.text.size() < 2 || p.text.front() != '<' || p.text.back() != '>' ||
            !s.variable || !o.variable || s.text.empty() || o.text.empty() || s.text == o.text)
            return {};
        endpoints[i] = {s.text, o.text};
        plan.predicates[i] = graph.lookup(p.text);
        if (!plan.predicates[i]) return {};
        input_rows[i] = graph.eager_count(0, plan.predicates[i], 0);
    }
    if (plan.predicates[0] == plan.predicates[1]) return {};
    unsigned common = 0;
    for (std::size_t a = 0; a < 2; ++a) {
        for (std::size_t b = 0; b < 2; ++b) {
            if (endpoints[0][a] != endpoints[1][b]) continue;
            ++common;
            plan.hub_positions = {2 * a, 2 * b};
        }
    }
    if (common != 1) return {};

    // Keep the ordinary evaluator for small or heavily skewed predicates.
    // The product of all input rows is a conservative exact upper bound
    // for the output bag; do not enter this path if it cannot fit uint64_t.
    const auto smaller = std::min(input_rows[0], input_rows[1]);
    const auto larger = std::max(input_rows[0], input_rows[1]);
    if (smaller < 128 || larger / smaller >= 16 ||
        larger > std::numeric_limits<std::uint64_t>::max() / smaller) return {};
    return plan;
}

std::uint64_t run_factorized_star_count(const Graph& graph,
                                       const FactorizedStarCount& plan,
                                       QueryProfile::Scan* stats, std::stop_token stop) {
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    std::array<Graph::Cursor, 2> cursors;
    std::array<Triple, 2> rows{};
    std::array<bool, 2> live{};
    const auto advance = [&](std::size_t i) {
        check();
        const Id previous = live[i] ? rows[i][plan.hub_positions[i]] : 0;
        live[i] = cursors[i].next(rows[i]);
        if (live[i] && (rows[i][plan.hub_positions[i]] == 0 ||
                        rows[i][plan.hub_positions[i]] < previous))
            throw std::logic_error("factorized star cursor order");
    };
    const auto key = [&](std::size_t i) { return rows[i][plan.hub_positions[i]]; };
    for (std::size_t i = 0; i < cursors.size(); ++i) {
        check();
        cursors[i].reset(graph, {0, plan.predicates[i], 0}, plan.hub_positions[i] == 2, stats);
        advance(i);
    }
    std::uint64_t count = 0;
    const auto max = std::numeric_limits<std::uint64_t>::max();
    while (live[0] && live[1]) {
        check();
        const auto target = std::max(key(0), key(1));
        for (std::size_t i = 0; i < cursors.size(); ++i)
            while (live[i] && key(i) < target) advance(i);
        if (!live[0] || !live[1] || key(0) != key(1)) continue;
        const auto hub = key(0);
        std::array<std::uint64_t, 2> multiplicities{};
        for (std::size_t i = 0; i < cursors.size(); ++i) {
            while (live[i] && key(i) == hub) {
                if (multiplicities[i] == max)
                    throw std::overflow_error("factorized star degree overflow");
                ++multiplicities[i];
                advance(i);
            }
        }
        if (multiplicities[0] > max / multiplicities[1])
            throw std::overflow_error("factorized star product overflow");
        const auto product = multiplicities[0] * multiplicities[1];
        if (product > max - count)
            throw std::overflow_error("factorized star count overflow");
        count += product;
    }
    check();
    return count;
}

#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
struct FactorizedBridgeCount {
    // Center always in physical SO orientation; outer roles identify the
    // matching endpoint as 0 (subject) or 2 (object).
    std::array<Id, 3> predicates{};
    std::array<std::size_t, 2> outer_hub{};
    std::array<std::uint64_t, 3> totals{};
    bool sparse = false;
};
std::optional<FactorizedBridgeCount> plan_factorized_bridge_count(
        const Graph& graph, const Query::Group& root, const Query& query) {
    if (graph.on_disk() || graph.has_dataset_blanks() ||
        query.form != Query::Form::Select || query.has_dataset_clause() ||
        query.distinct || query.limit || query.offset || !query.order.empty() ||
        !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values ||
        query.projection.size() != 1 || query.aggregates.size() != 1 ||
        root.steps.size() != 3 || !root.filters.empty() || root.has_anonymous) return {};
    const auto& aggregate = query.aggregates.front();
    if (aggregate.kind != Query::Aggregate::Kind::Count || !aggregate.star ||
        aggregate.distinct || aggregate.alias.empty()) return {};
    const bool direct = !aggregate.hidden && query.select_expressions.empty() &&
        query.projection.front() == aggregate.alias;
    const auto parsed = [&] {
        if (!aggregate.hidden || aggregate.alias != "@aggregate:0" ||
            query.select_expressions.size() != 1 ||
            query.projection.front().empty() || query.projection.front().starts_with('@') ||
            aggregate.expression.op != Op::Term || aggregate.expression.term.variable ||
            !aggregate.expression.term.text.empty() || !aggregate.expression.args.empty() ||
            aggregate.expression.pattern) return false;
        const auto& selected = query.select_expressions.front();
        const auto& expression = selected.expression;
        return selected.alias == query.projection.front() &&
            expression.op == Op::Term && expression.term.variable &&
            expression.term.text == aggregate.alias && expression.args.empty() &&
            !expression.pattern;
    }();
    if (!direct && !parsed) return {};
    std::array<std::array<std::string_view, 2>, 3> endpoints{};
    std::array<Id, 3> predicates{};
    std::array<std::uint64_t, 3> totals{};
    for (std::size_t i = 0; i < 3; ++i) {
        const auto& step = root.steps[i];
        const auto& [s, p, o] = step.pattern;
        if (step.kind != Query::Step::Kind::Triple || step.has_path() ||
            p.variable || p.text.size() < 2 || p.text.front() != '<' || p.text.back() != '>' ||
            !s.variable || !o.variable || s.text.empty() || o.text.empty() || s.text == o.text)
            return {};
        endpoints[i] = {s.text, o.text};
        predicates[i] = graph.lookup(p.text);
        if (!predicates[i]) return {};
        for (std::size_t j = 0; j < i; ++j)
            if (predicates[i] == predicates[j]) return {};
        totals[i] = graph.eager_count(0, predicates[i], 0);
        if (!totals[i]) return {};
    }
    const auto occurrences = [&](std::string_view v) {
        unsigned count = 0;
        for (auto& e : endpoints) for (auto name : e) if (name == v) ++count;
        return count;
    };
    // A unique central edge connects both degree-two variables. A valid
    // outer edge connects just that hub to a degree-one leaf, not another
    // parallel bridge or detached component.
    std::optional<std::size_t> center;
    for (std::size_t i = 0; i < 3; ++i)
        if (occurrences(endpoints[i][0]) == 2 && occurrences(endpoints[i][1]) == 2) {
            if (center) return {};
            center = i;
        }
    if (!center) return {};
    FactorizedBridgeCount plan;
    plan.predicates[1] = predicates[*center];plan.totals[1] = totals[*center];
    std::array<bool, 2> seen{};
    for (std::size_t i = 0; i < 3; ++i) {
        if (i == *center) continue;
        for (std::size_t h = 0; h < 2; ++h) for (std::size_t d = 0; d < 2; ++d) {
            if (endpoints[i][d] != endpoints[*center][h]) continue;
            if (seen[h] || occurrences(endpoints[i][1-d]) != 1) return {};
            seen[h] = true;
            plan.predicates[2*h] = predicates[i];plan.totals[2*h] = totals[i];
            plan.outer_hub[h] = 2*d;
        }
    }
    if (!seen[0] || !seen[1]) return {};
    const auto max = std::numeric_limits<std::uint64_t>::max();
    const auto l=plan.totals[0], c=plan.totals[1], r=plan.totals[2];
    if (l > max / c || r > max / (l*c)) return {};
    const auto small=std::min(l,r);
    plan.sparse = c >= 1024 && small <= 64 && small <= c/16;
    const bool dense = c >= 128 && c <= 65536 && l >= 4*c && r >= 4*c;
    if (!dense && !plan.sparse) return {};
    return plan;
}
std::optional<std::uint64_t> run_factorized_bridge_count(
        const Graph& graph, const FactorizedBridgeCount& p,
        QueryProfile::Scan* stats, std::stop_token stop) {
    const auto max = std::numeric_limits<std::uint64_t>::max();
    const auto check = [&] { if (stop.stop_requested()) throw std::runtime_error("query cancelled"); };
    const auto degree = [&](Id pred, std::size_t role, Id endpoint) {
        check();
        if (!endpoint) throw std::logic_error("factorized bridge zero endpoint");
        return graph.eager_count(role == 0 ? endpoint : 0, pred, role == 2 ? endpoint : 0);
    };
    std::uint64_t count=0;
    const auto accumulate = [&](std::uint64_t a, std::uint64_t b) {
        if (a && b > max/a) throw std::overflow_error("factorized bridge degree overflow");
        const auto product=a*b;
        if (product > max-count) throw std::overflow_error("factorized bridge count overflow");
        count+=product;
    };
    if (p.sparse) {
        // Discover an entire small side (<=64 rows), never an unbounded
        // support index. Admit central prefix seeks only after exact preflight.
        struct Support {Id hub{};std::uint64_t degree{},middle{};};
        static_assert(sizeof(Graph::Cursor)+sizeof(std::array<Support,64>) <= cursor_reserve,
                      "bridge fixed cursor and support fit ordinary cursor reserve");
        std::array<Support,64> support{};
        const std::size_t left = p.totals[0] <= p.totals[2] ? 0 : 1;
        const auto opposite=1-left;
        Graph::Cursor cursor;
        check();cursor.reset(graph,{0,p.predicates[2*left],0},p.outer_hub[left]==2,stats);
        Triple row;std::size_t used=0;std::uint64_t discovered=0;
        while (true) {
            check();if (!cursor.next(row)) break;
            const auto hub=row[p.outer_hub[left]];
            if (!hub || ++discovered>p.totals[2*left] || (used && hub<support[used-1].hub))
                throw std::logic_error("factorized bridge support cardinality/order");
            if (!used || hub!=support[used-1].hub) {
                if (used==support.size()) throw std::logic_error("factorized bridge support capacity");
                support[used++]={hub,0,0};
            }
            ++support[used-1].degree;
        }
        if (discovered!=p.totals[2*left]) throw std::logic_error("factorized bridge support total");
        std::uint64_t middle=0,nonempty=0;
        for (std::size_t i=0;i<used;++i) {
            auto& v=support[i];
            v.middle=degree(p.predicates[1],2*left,v.hub);
            if(v.middle>p.totals[1]-middle) throw std::logic_error("factorized bridge support overlap");
            middle+=v.middle;nonempty+=v.middle!=0;
        }
        // Overflow-free cost comparison: discovery/lookup/seeks are bounded.
        const auto allowance=p.totals[1]/4, overhead=discovered+used+32*nonempty;
        if (overhead>allowance || middle>(allowance-overhead)/2) return {};
        for (std::size_t i=0;i<used;++i) {
            const auto& v=support[i]; if (!v.middle) continue;
            const Triple pattern{left==0?v.hub:0,p.predicates[1],left==1?v.hub:0};
            check();cursor.reset(graph,pattern,left==1,stats);
            std::uint64_t observed=0;
            while (true) {
                check();if(!cursor.next(row))break;
                if(row[2*left]!=v.hub || ++observed>v.middle)
                    throw std::logic_error("factorized bridge middle prefix cardinality");
                accumulate(v.degree,degree(p.predicates[2*opposite],p.outer_hub[opposite],row[2*opposite]));
            }
            if(observed!=v.middle)throw std::logic_error("factorized bridge middle prefix total");
        }
        check();return count;
    }
    static_assert(sizeof(Graph::Cursor) <= cursor_reserve,
                  "bridge dense cursor fits ordinary cursor reserve");
    Graph::Cursor cursor;Triple row;
    check();cursor.reset(graph,{0,p.predicates[1],0},false,stats);
    std::uint64_t scanned=0,nonzero=0;
    while (true) {
        check();if(!cursor.next(row))break;
        const auto l=degree(p.predicates[0],p.outer_hub[0],row[0]);
        const auto r=degree(p.predicates[2],p.outer_hub[1],row[2]);
        accumulate(l,r); nonzero+=l!=0 && r!=0;
        if(++scanned==32 && (nonzero<24 || count<512))return {};
        if(scanned>p.totals[1])throw std::logic_error("factorized bridge middle cardinality");
    }
    if(scanned!=p.totals[1])throw std::logic_error("factorized bridge middle total");
    check();return count;
}
#endif

void algebra_rows(Source source, const Query& query, const RowConsumer& emit, QueryPlan* plan,
                  QueryProfile* profile, std::stop_token stop, std::span<const NamedGraphView> named,
                  std::size_t workspace, Budget* parent_memory, std::size_t workers, bool operator_details) {
    const auto& graph = source.graph;
    ProfileClock clock(profile);
    auto planning = clock.measure(Phase::Planning);
    Query::Group basic;
    if (!query.group) {
        basic.steps.reserve(query.patterns.size());
        for (const auto& pattern : query.patterns) {
            Query::Step step;
            step.pattern = pattern;
            basic.steps.push_back(std::move(step));
        }
    }
    const auto& root = query.group ? *query.group : basic;
    const bool explicit_group = !query.group_by.empty() || !query.group_expressions.empty();
    const bool grouped = explicit_group || !query.aggregates.empty();
    const bool group_key_exists = std::any_of(query.group_expressions.begin(), query.group_expressions.end(),
        [](const auto& item) { return group_key_has_witness(item.expression); });
    if (group_key_exists && !group_key_exists_scope(query, root))
        throw std::invalid_argument("GROUP BY EXISTS requires 1-4 independent fresh aliased direct witnesses of nonempty plain triples/fixed IRI GRAPH");
    const bool having_exists = std::any_of(query.having.begin(), query.having.end(), expression_has_pattern);
    if (having_exists && (query.form != Query::Form::Select || !grouped || !query.group))
        throw std::invalid_argument("EXISTS in HAVING requires grouped or aggregate SELECT with a group");
    const bool projection_exists = std::any_of(query.select_expressions.begin(), query.select_expressions.end(),
        [](const auto& item) { return expression_has_pattern(item.expression); });
    if (projection_exists && (query.form != Query::Form::Select ||
        (!grouped && !query.having.empty()) ||
        (grouped && (!query.group || !grouped_projection_exists_scope(query)))))
        throw std::invalid_argument("grouped SELECT EXISTS projection requires group keys or preceding SELECT aliases in plain triple/GRAPH witnesses");
    const bool aggregate_exists = std::any_of(query.aggregates.begin(), query.aggregates.end(),
        [](const auto& aggregate) { return expression_has_pattern(aggregate.expression); });
    if (aggregate_exists && (query.form != Query::Form::Select || !query.group ||
        std::any_of(query.aggregates.begin(), query.aggregates.end(), [](const auto& aggregate) {
            return expression_has_pattern(aggregate.expression) && !conditional_exists_aggregate(aggregate);
        })))
        throw std::invalid_argument("EXISTS aggregate argument requires COUNT/SUM IF(EXISTS or NOT EXISTS, bounded arithmetic or term branches) with plain triple/GRAPH witness");
    const bool order_exists = std::any_of(query.order.begin(), query.order.end(),
        [](const auto& item) { return expression_has_pattern(item.expression); });
    // Parsed solution expressions always retain their group, so the
    // dataset never routes a cross-graph expression to a basic-only Store.
    if (order_exists && (query.form != Query::Form::Select || !query.group ||
        (!grouped && !query.having.empty()) ||
        (grouped && !grouped_order_exists_scope(query))))
        throw std::invalid_argument("grouped SELECT EXISTS ordering requires group keys or SELECT aliases in plain triple/GRAPH witnesses");
    std::size_t limit = graph.on_disk() ? graph.memory_budget() : std::numeric_limits<std::size_t>::max();
    if (workspace) limit = std::min(limit, workspace);
    for (const auto& source : named) {
        if (source.graph->on_disk()) limit = std::min(limit, source.graph->memory_budget());
    }
    const bool spillable = limit != std::numeric_limits<std::size_t>::max();
    const bool ask = query.form == Query::Form::Ask;
    const bool construct = query.form == Query::Form::Construct;
    const bool describe_query = query.form == Query::Form::Describe;
    const bool graph_result = query.returns_graph();
    const bool skip_solutions = describe_query && (query.projection.empty() || query.limit == 0);
    const bool disk_distinct = spillable && query.distinct && !ask;
    const bool disk_aggregate_distinct = spillable &&
        std::any_of(query.aggregates.begin(), query.aggregates.end(), needs_distinct_keys);
    const auto keep = !query.order.empty() && (!query.distinct || disk_distinct) ? row_window(query) : std::nullopt;
    if (disk_distinct && !query.group && query.order.empty() && !grouped && !query.trailing_values &&
        query.select_expressions.empty()) {
        for (const auto& name : query.projection) {
            const auto bound_in_pattern = [&](const Query::Pattern& pattern) {
                const auto matches = [&](const Query::Term& term) { return term.variable && term.text == name; };
                return matches(pattern.subject) || matches(pattern.predicate) || matches(pattern.object);
            };
            if (!std::any_of(query.patterns.begin(), query.patterns.end(), bound_in_pattern)) {
                throw std::invalid_argument("unbound projected variable ?" + name);
            }
        }
    }
    const auto count_scan = spillable || source.correlation || aggregate_exists
        ? std::nullopt : plan_count_scan(graph, root, query, workers);
    const auto star_count = spillable || parent_memory || source.correlation ||
        !source.scope.empty() || !named.empty() || aggregate_exists
        ? std::nullopt : plan_factorized_star_count(graph, root, query);
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
    // Any explicit finite workspace is spillable, even for a resident graph.
    // Leave that path and all bounded/nested/correlated work unchanged.
    const auto bridge_count = skip_solutions || spillable || workspace || parent_memory || source.correlation ||
        !source.scope.empty() || !named.empty() || aggregate_exists
        ? std::nullopt : plan_factorized_bridge_count(graph, root, query);
#endif
    // A single mandatory fixed-predicate triple binds both endpoints in
    // every solution. For non-distinct counts of either endpoint (or *),
    // aggregate exact dictionary IDs before materializing group terms.
    const auto id_group_candidate = [&] {
        if (!graph.on_disk() || parent_memory || source.correlation || !source.scope.empty() || aggregate_exists ||
            limit < 256 * 1024 || query.group_by.size() != 1 || !query.group_expressions.empty() ||
            query.aggregates.empty() || root.steps.size() != 1 || !root.filters.empty() ||
            root.has_anonymous) return false;
        const auto& step = root.steps.front();
        const auto& [s, p, o] = step.pattern;
        if (step.kind != Query::Step::Kind::Triple || step.has_path() ||
            p.variable || !s.variable || !o.variable || s.text == o.text ||
            (query.group_by.front() != s.text && query.group_by.front() != o.text)) return false;
        return std::all_of(query.aggregates.begin(), query.aggregates.end(), [&](const auto& spec) {
            return spec.kind == Query::Aggregate::Kind::Count && !spec.distinct &&
                (spec.star || (spec.expression.op == Op::Term && spec.expression.term.variable &&
                    (spec.expression.term.text == s.text || spec.expression.term.text == o.text)));
        });
    }();
    if (plan) {
        plan->strategy = QueryPlan::Strategy::Algebra;
        plan->workers = count_scan ? count_scan->workers : 1;
        if (count_scan) plan->operators.emplace_back(count_scan->metadata ? "eager-index-count" : "count-id-scan");
        if (star_count) plan->operators.emplace_back("factorized-star-count");
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
        if (bridge_count && !profile) plan->operators.emplace_back("factorized-bridge-count-candidate");
#endif
        if (id_group_candidate) plan->operators.emplace_back("bounded-group-id-count");
        if (!skip_solutions) {
            if (const auto probe = filter_probe(source.graph, root))
                plan->operators.emplace_back("filter-index-probe ?" + std::string(probe->variable));
            describe(root, *plan);
        }
        if (!query.group_expressions.empty()) plan->operators.emplace_back("group-expression");
        if (group_key_exists)
            for (const auto& item : query.group_expressions) describe_filter(item.expression, *plan);
        if (spillable && explicit_group) plan->operators.emplace_back("group-sort");
        if (disk_aggregate_distinct) plan->operators.emplace_back("aggregate-distinct-sort");
        if (grouped) plan->operators.emplace_back("aggregate");
        if (aggregate_exists)
            for (const auto& aggregate : query.aggregates) describe_filter(aggregate.expression, *plan);
        if (!query.having.empty()) {
            plan->operators.emplace_back("having");
            if (having_exists)
                for (const auto& item : query.having) describe_filter(item, *plan);
        }
        if (query.trailing_values) plan->operators.emplace_back("trailing-values");
        if (!query.select_expressions.empty()) {
            plan->operators.emplace_back("select-expression");
            for (const auto& item : query.select_expressions) describe_filter(item.expression, *plan);
        }
        if (disk_distinct) plan->operators.emplace_back("external-distinct");
        if (!query.order.empty()) {
            plan->operators.emplace_back(keep ? "top-k-sort" : "sort");
            if (order_exists)
                for (const auto& item : query.order) describe_filter(item.expression, *plan);
        }
        if (query.offset) plan->operators.emplace_back("offset");
        if (construct) plan->operators.emplace_back(spillable ? "external-construct" : "construct");
        if (describe_query) plan->operators.emplace_back(spillable ? "external-describe" : "describe");
        if (!profile) return;
        profile->actual_strategy = plan->strategy;
        profile->workers = 1;
    }
    // Reserve space for live cursors, call frames and scratch file I/O buffers outside PMR.
    if (spillable && !parent_memory) {
        const auto count = (skip_solutions ? 0 : scan_count(root) + solution_expression_peak(query)) + (describe_query ? 1 : 0);
        if (count >= limit / cursor_reserve) throw std::runtime_error("query algebra memory budget exceeded by cursors");
        limit -= (count + 1) * cursor_reserve;
        if (query.projection.size() > limit / sizeof(std::string_view)) throw BudgetExceeded();
        limit -= query.projection.size() * sizeof(std::string_view);
    }
    auto* stats = profile ? &profile->algebra : nullptr;
    Budget local_memory(limit, stats ? &stats->peak_workspace_bytes : nullptr);
    auto& memory = parent_memory ? *parent_memory : local_memory;
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
    std::optional<std::uint64_t> bridge_result;
    // This is after the ordinary explain-only return and workspace checks,
    // and only the explicit unbounded top-level resident path can admit.
    if (bridge_count && !skip_solutions && (!query.limit || *query.limit!=0)) {
        auto work=clock.measure(Phase::Aggregate);
        bridge_result=run_factorized_bridge_count(graph,*bridge_count,stats ? &stats->scans : nullptr,stop);
        if(bridge_result && plan)plan->operators.emplace_back(bridge_count->sparse ?
            "factorized-bridge-count-sparse" : "factorized-bridge-count");
    }
#endif
    std::optional<OperatorTrace> trace;
    if (operator_details && profile && !spillable && !skip_solutions && !count_scan && !star_count
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
        && !bridge_result
#endif
    ) {
        trace.emplace(profile->operators);
        trace->add(root);
    }
    Evaluator evaluator(&memory, limit, stop, named, profile, clock, trace ? &*trace : nullptr);
    planning.finish();
    evaluator.check();
    if (query.limit == 0 && !describe_query) return;

    auto remaining = query.limit;
    auto offset = query.offset;
    Store::Row projected(query.projection.size());
    std::pmr::set<Text> distinct(&memory);
    Store::Row triple(graph_result ? 3 : 0);
    std::pmr::set<Text> graph_seen(&memory);
    std::optional<SortBuffer> graph_sort;
    std::optional<SortBuffer> resource_sort;
    const RowCompare key_less = [](const SortRow& a, const SortRow& b) { return a.data < b.data; };
    const RowCompare key_equal = [](const SortRow& a, const SortRow& b) { return a.data == b.data; };
    const auto spill_stats = [](QueryProfile::AlgebraProfile::Spill& spill) {
        return SortCounters{spill.peak_rows, spill.runs, spill.bytes, spill.merge_passes};
    };
    if (graph_result && spillable) {
        std::optional<SortCounters> graph_stats;
        if (stats) {
            graph_stats.emplace(construct
                ? SortCounters{stats->construct_peak_triples, stats->construct_spill_runs,
                               stats->construct_spill_bytes, stats->construct_merge_passes}
                : spill_stats(stats->describe_graph_sort));
        }
        graph_sort.emplace(memory, limit / 2, true, std::nullopt,
                           key_less, key_equal, graph_stats, stop);
        if (describe_query) {
            const auto resource_stats = stats ? std::optional{spill_stats(stats->describe_resource_sort)} : std::nullopt;
            resource_sort.emplace(memory, limit / 2, true, std::nullopt,
                                  key_less, key_equal, resource_stats, stop);
        }
    }
    const auto emit_triple = [&](std::string_view key) {
        for (auto& term : triple) term = next_part(key);
        if (profile) ++profile->output_rows;
        auto writing = clock.measure(Phase::Output);
        emit(triple);
    };
    const auto append_graph = [&](const std::array<std::string_view, 3>& values,
                                  const Query::Pattern* pattern, std::uint64_t ordinal) {
        if (stats) {
            if (construct) ++stats->construct_candidates;
            else ++stats->describe_candidates;
        }
        SortRow key{Text(&memory)};
        for (std::size_t i = 0; i < values.size(); ++i) {
            const auto value = values[i];
            if (!value.starts_with("_:")) {
                key_part(key.data, value);
                continue;
            }
            // Preserve input blank-node identity without colliding with
            // per-solution template nodes.
            const bool fresh = pattern && !(i == 0 ? pattern->subject : pattern->object).variable;
            Text label(fresh ? "_:template_" : "_:input_", &memory);
            if (fresh) {
                char digits[20];
                const auto end = std::to_chars(digits, digits + sizeof(digits), ordinal).ptr;
                label.append(digits, end);
                label += '_';
            }
            label += value.substr(2);
            key_part(key.data, label);
        }
        auto dedup = clock.measure(Phase::Distinct);
        if (graph_sort) graph_sort->add(key);
        else if (const auto [entry, fresh] = graph_seen.insert(std::move(key.data)); fresh) emit_triple(*entry);
    };
    std::uint64_t construction_solution = 0;
    const auto construct_graph = [&] {
        if (construction_solution == std::numeric_limits<std::uint64_t>::max()) {
            throw std::length_error("CONSTRUCT blank node scope exhausted");
        }
        const auto ordinal = construction_solution++;
        for (const auto& pattern : query.construct_template) {
            evaluator.check();
            if (const auto values = instantiate_triple(pattern, query.projection, projected)) {
                append_graph(*values, &pattern, ordinal);
            }
        }
    };
    const auto expand_resource = [&](std::string_view resource) {
        if (stats) ++stats->describe_resources;
        const auto append = [&](const std::array<std::string_view, 3>& values) {
            append_graph(values, nullptr, 0);
        };
        evaluator.outgoing(source, resource, append);
        for (std::size_t i = 0; i < named.size(); ++i) {
            const auto scope = named[i].graph->has_dataset_blanks() ? std::string{} : named_blank_scope(i);
            evaluator.outgoing({*named[i].graph, scope}, resource, append);
        }
    };
    std::pmr::set<Text> resources(&memory);
    const auto record_resource = [&](std::string_view value) {
        evaluator.check();
        const auto kind = rdf_value(value).kind;
        if (kind != RdfKind::Iri && kind != RdfKind::Blank) return;
        auto dedup = clock.measure(Phase::Distinct);
        if (resource_sort) {
            SortRow key{Text(value, &memory)};
            resource_sort->add(key);
        } else if (const auto [entry, fresh] = resources.emplace(value); fresh) {
            dedup.finish();
            expand_resource(*entry);
        }
    };
    const auto finish_graph = [&] {
        if (!graph_sort) return;
        auto dedup = clock.measure(Phase::Distinct);
        if (resource_sort) {
            resource_sort->finish([&](const SortRow& row) {
                expand_resource(row.data);
                return false;
            });
        }
        graph_sort->finish([&](const SortRow& row) {
            emit_triple(row.data);
            return false;
        });
    };
    const auto output = [&] {
        auto project = clock.measure(Phase::Project);
        evaluator.check();
        if (profile && !disk_distinct) ++profile->solutions;
        Text key(&memory);
        if (query.distinct && !disk_distinct && !ask) {
            auto unique = clock.measure(Phase::Distinct);
            for (const auto term : projected) key_part(key, term);
            if (!distinct.insert(std::move(key)).second) return false;
        }
        if (offset != 0) {
            --offset;
            if (profile) ++profile->offset_rows;
            return false;
        }
        if (construct) construct_graph();
        else if (describe_query) {
            for (const auto term : projected) record_resource(term);
        } else {
            if (profile) ++profile->output_rows;
            auto writing = clock.measure(Phase::Output);
            if (emit(projected)) return true;
        }
        return ask || (remaining && --*remaining == 0);
    };
    const auto project = [&](const Binding& row) {
        auto work = clock.measure(Phase::Project);
        for (std::size_t i = 0; i < projected.size(); ++i) {
            projected[i] = bound(row, query.projection[i]).value_or(std::string_view{});
        }
        return output();
    };
    const auto passes_having = [&](const Binding& row) {
        if (query.having.empty()) return true;
        auto work = clock.measure(Phase::Having);
        const bool passes = std::all_of(query.having.begin(), query.having.end(), [&](const auto& condition) {
            evaluator.check();
            // The group row contains only grouping keys and hidden aggregate
            // bindings. A member binding is not a correlation parameter;
            // trailing VALUES and projected aliases have not been joined yet.
            const auto value = having_exists && expression_has_pattern(condition)
                ? evaluator.project_expression(source, condition, row)
                : expression(condition, row, &memory);
            return value && ebv(*value).value_or(false);
        });
        if (stats) {
            if (passes) ++stats->having_passes;
            else ++stats->having_rejections;
        }
        return passes;
    };
    const auto prepare = [&](const Binding& row, const auto& consume) {
        const auto extend = [&](const Binding& joined) {
            if (query.select_expressions.empty()) return consume(joined);
            auto work = clock.measure(Phase::Project);
            Binding extended(joined, &memory);
            extended.blank_scope = joined.blank_scope;
            for (const auto& item : query.select_expressions) {
                evaluator.check();
                if (auto value = projection_exists ? evaluator.project_expression(source, item.expression, extended)
                                                   : expression(item.expression, extended, &memory)) {
                    extended.try_emplace(item.alias, std::move(*value));
                }
            }
            return consume(extended);
        };
        return query.trailing_values ? evaluator.values(*query.trailing_values, row, extend) : extend(row);
    };

    if (describe_query) {
        for (const auto& iri : query.describe_iris) record_resource(iri);
    }
    if (skip_solutions) {
        finish_graph();
        return;
    }
    Binding empty(&memory);
    if (!grouped && (ask || (query.order.empty() && !disk_distinct))) {
        evaluator.group(source, root, empty, [&](const Binding& row) {
            return passes_having(row) && prepare(row, project);
        });
        finish_graph();
        return;
    }

    const auto precedes = [&](const SortRow& a, const SortRow& b) {
        evaluator.check();
        std::string_view first = a.data, second = b.data;
        for (const auto& key : query.order) {
            const auto left = next_part(first), right = next_part(second);
            const auto order = left.empty() || right.empty() ? int(!left.empty()) - int(!right.empty()) :
                                                               order_terms(left, right, &memory);
            if (order != 0) return key.descending ? order > 0 : order < 0;
        }
        return a.ordinal < b.ordinal;
    };
    const auto projection = [&](const SortRow& row) {
        std::string_view data = row.data;
        for (std::size_t i = 0; i < query.order.size(); ++i) next_part(data);
        return data;
    };
    const auto output_sorted = [&](const SortRow& row) {
        auto work = clock.measure(Phase::Project);
        auto data = projection(row);
        for (auto& term : projected) term = next_part(data);
        return output();
    };
    const auto order_stats = stats ? std::optional<SortCounters>{
        {stats->sort_peak_rows, stats->sort_spill_runs, stats->sort_spill_bytes, stats->sort_merge_passes}} : std::nullopt;
    SortBuffer sorter(memory, limit, spillable, keep, precedes, {}, order_stats, stop);
    std::optional<SortBuffer> unique;
    if (disk_distinct) {
        // Group identical projected RDF terms, keeping the earliest ORDER BY
        // representative. Apply the requested result order to survivors only.
        unique.emplace(memory, limit, spillable, std::nullopt,
            [&](const SortRow& a, const SortRow& b) {
                evaluator.check();
                const auto comparison = projection(a).compare(projection(b));
                return comparison == 0 ? precedes(a, b) : comparison < 0;
            }, [&](const SortRow& a, const SortRow& b) { return projection(a) == projection(b); }, order_stats, stop);
    }
    auto& collector = unique ? *unique : sorter;
    std::uint64_t ordinal = 0;
    const auto finish = [&](const Binding& binding) {
        if (ask || (query.order.empty() && !unique)) return project(binding);
        auto work = clock.measure(unique ? Phase::Distinct : Phase::Sort);
        SortRow row{Text(collector.row_memory()), ordinal++};
        if (unique) {
            if (profile) ++profile->solutions;
            if (stats) ++stats->distinct_input_rows;
        } else if (stats) {
            ++stats->sort_input_rows;
        }
        for (const auto& order : query.order) {
            // The sort key is evaluated once while the full extended
            // solution and its active graph are still available. The
            // comparator consumes encoded RDF keys, never re-runs EXISTS.
            const auto value = order_exists && expression_has_pattern(order.expression)
                ? evaluator.project_expression(source, order.expression, binding)
                : expression(order.expression, binding, &memory);
            key_part(row.data, value ? std::string_view(*value) : std::string_view{});
        }
        if (!collector.accepts(row)) return false;
        for (const auto& variable : query.projection) {
            key_part(row.data, bound(binding, variable).value_or(std::string_view{}));
        }
        collector.add(row);
        return false;
    };
    if (grouped) {
        std::optional<SortBuffer> distinct_values, distinct_replay;
        if (disk_aggregate_distinct) {
            const bool needs_replay = std::any_of(query.aggregates.begin(), query.aggregates.end(), [](const auto& spec) {
                return needs_distinct_keys(spec) && spec.kind != Query::Aggregate::Kind::Count;
            });
            const auto distinct_stats = stats ? std::optional<SortCounters>{
                {stats->aggregate_distinct_peak_rows, stats->aggregate_distinct_spill_runs,
                 stats->aggregate_distinct_spill_bytes, stats->aggregate_distinct_merge_passes}} : std::nullopt;
            // Share one sort allowance between deduplication and replay.
            distinct_values.emplace(memory, needs_replay ? limit / 2 : limit, true, std::nullopt,
                [](const SortRow& a, const SortRow& b) {
                    const auto comparison = a.data.compare(b.data);
                    return comparison == 0 ? a.ordinal < b.ordinal : comparison < 0;
                }, [](const SortRow& a, const SortRow& b) {
                    return a.data == b.data;
                }, distinct_stats, stop);
            if (needs_replay) {
                // Keep the earliest occurrence of each term and restore input
                // order for floating-point sums, concatenation and tied extrema.
                const auto replay_stats = stats ? std::optional<SortCounters>{
                    {stats->aggregate_replay_peak_rows, stats->aggregate_replay_spill_runs,
                     stats->aggregate_replay_spill_bytes, stats->aggregate_replay_merge_passes}} : std::nullopt;
                distinct_replay.emplace(memory, limit / 2, true, std::nullopt,
                    [](const SortRow& a, const SortRow& b) { return a.ordinal < b.ordinal; },
                    RowCompare{}, replay_stats, stop);
            }
        }
        const auto make_key = [&](const Binding& row) {
            Text key(&memory);
            for (const auto& variable : query.group_by) key_part(key, bound(row, variable).value_or(std::string_view{}));
            for (const auto& item : query.group_expressions) {
                if (item.alias.empty()) {
                    evaluator.check();
                    const auto value = expression(item.expression, row, &memory);
                    key_part(key, value ? std::string_view(*value) : std::string_view{});
                } else {
                    key_part(key, bound(row, item.alias).value_or(std::string_view{}));
                }
            }
            return key;
        };
        const auto group_variables = [&](const auto& visit) {
            for (const auto& name : query.group_by) visit(name);
            for (const auto& item : query.group_expressions) {
                if (!item.alias.empty()) visit(item.alias);
            }
        };
        const auto seed_group = [&](AggregateGroup& group, const Binding& row) {
            group_variables([&](std::string_view name) {
                if (const auto term = bound(row, name)) group.values.try_emplace(name, *term);
            });
        };
        std::optional<AggregateBatch> batch;
        // Packed/scalar batch paths do not have the graph expression
        // context. Only conditional-witness queries use the exact row path.
        if (!aggregate_exists && AggregateBatch::eligible(query.aggregates, limit))
            batch.emplace(query.aggregates, &memory, stats, limit);
        const bool packed_counts = batch && batch->count_only();
        std::uint64_t aggregate_ordinal = 0;
        const auto accumulate = [&](AggregateGroup& group, const Binding& row,
                                    std::optional<std::string_view> precomputed = std::nullopt) {
            auto work = clock.measure(Phase::Aggregate);
            auto* values = distinct_values ? &*distinct_values : nullptr;
            if (batch) return batch->add(group, row, values, aggregate_ordinal++);
            for (std::size_t i = 0; i < group.accumulators.size(); ++i) {
                evaluator.check();
                const auto& spec = query.aggregates[i];
                if (aggregate_exists && has_conditional_aggregate_witness(spec)) {
                    if (precomputed) {
                        // A nonempty encoded RDF term is a bound value.
                        // The zero-length field denotes an expression error.
                        const auto value = next_part(*precomputed);
                        group.accumulators[i].add_input(value.empty() ? std::nullopt :
                            std::optional<std::string_view>{value}, values, i, aggregate_ordinal);
                    } else {
                        const auto value = evaluator.project_expression(source, spec.expression, row);
                        group.accumulators[i].add_input(value ? std::optional<std::string_view>{*value} :
                            std::nullopt, values, i, aggregate_ordinal);
                    }
                } else {
                    group.accumulators[i].add(row, values, i, aggregate_ordinal);
                }
            }
            if (precomputed && !precomputed->empty())
                throw std::runtime_error("unexpected aggregate witness sort fields");
            ++aggregate_ordinal;
        };
        const auto aggregate_index = [](const SortRow& row) {
            std::size_t index;
            std::memcpy(&index, row.data.data(), sizeof(index));
            return index;
        };
        const auto emit_group = [&](AggregateGroup& group) {
            auto work = clock.measure(Phase::Aggregate);
            if (distinct_values) {
                distinct_values->finish([&](SortRow& row) {
                    const auto index = aggregate_index(row);
                    if (query.aggregates[index].kind == Query::Aggregate::Kind::Count) {
                        group.accumulators[index].add_value({});
                    } else {
                        distinct_replay->add(row);
                    }
                    return false;
                });
            }
            if (distinct_replay) {
                distinct_replay->finish([&](const SortRow& row) {
                    const auto index = aggregate_index(row);
                    group.accumulators[index].add_value(std::string_view(row.data).substr(sizeof(index)));
                    return false;
                });
            }
            const auto finish_aggregates = [&](bool hidden) {
                for (std::size_t i = 0; i < group.accumulators.size(); ++i) {
                    const auto& aggregate = query.aggregates[i];
                    if (aggregate.hidden != hidden) continue;
                    if (auto value = group.accumulators[i].finish()) {
                        group.values.try_emplace(aggregate.alias, std::move(*value));
                    }
                }
            };
            finish_aggregates(true);
            if (!passes_having(group.values)) return false;
            finish_aggregates(false);
            work.finish();
            return prepare(group.values, finish);
        };
        const bool aliases = std::any_of(query.group_expressions.begin(), query.group_expressions.end(),
            [](const auto& item) { return !item.alias.empty(); });
        const auto group_input = [&](const auto& consume) {
            evaluator.group(source, root, empty, [&](const Binding& row) {
                if (stats) ++stats->aggregate_input_rows;
                if (!aliases) return consume(row);
                auto work = clock.measure(Phase::Group);
                Binding extended(row, &memory);
                if (aggregate_exists || group_key_exists) extended.blank_scope = row.blank_scope;
                for (const auto& item : query.group_expressions) {
                    if (item.alias.empty()) continue;
                    evaluator.check();
                    // Each independent witness sees the same original full
                    // WHERE solution and active graph, never a sibling alias.
                    // Spill retains only its boolean alias for make_key,
                    // and no witness is re-evaluated while grouping.
                    auto value = group_key_exists
                        ? evaluator.project_expression(source, item.expression, row)
                        : expression(item.expression, extended, &memory);
                    if (value) extended.try_emplace(item.alias, std::move(*value));
                }
                return consume(extended);
            });
        };
        // Keep a small bounded ID table; if cardinality or lexical keys
        // exceed its allowance, discard the trial before producing any rows
        // and replay the original spillable grouping path. No result is
        // emitted until the complete scan and key materialization succeed.
        Budget id_group_memory(id_group_candidate ? std::min<std::size_t>(limit / 8, 64 * 1024) : 0,
                               nullptr, &memory);
        std::pmr::map<Text, std::uint64_t> id_groups(&id_group_memory);
        std::uint64_t id_rows = 0;
        bool id_group_complete = false;
        if (id_group_candidate) {
            auto work = clock.measure(Phase::Group);
            try {
                const auto& [s, p, o] = root.steps.front().pattern;
                const auto predicate = graph.lookup(p.text);
                if (predicate) {
                    std::pmr::map<Id, std::uint64_t> counts(&id_group_memory);
                    Graph::Cursor cursor;
                    const bool group_object = query.group_by.front() == o.text;
                    cursor.reset(graph, {0, predicate, 0}, group_object, stats ? &stats->scans : nullptr);
                    Triple triple;
                    while (cursor.next(triple)) {
                        evaluator.check();
                        ++counts[triple[group_object ? 2 : 0]];
                        ++id_rows;
                    }
                    while (!counts.empty()) {
                        evaluator.check();
                        auto count = counts.extract(counts.begin());
                        Text term(&id_group_memory), key(&id_group_memory);
                        graph.read_term(count.key(), term);
                        key_part(key, term);
                        id_groups[std::move(key)] += count.mapped();
                    }
                }
                id_group_complete = true;
            } catch (const BudgetExceeded&) {
                id_groups.clear();
            }
        }
        if (id_group_complete) {
            if (stats) {
                stats->aggregate_input_rows = id_rows;
                stats->aggregate_groups = id_groups.size();
                // The ID table holds one logical row per distinct group.
                // Preserve the existing grouping profile contract.
                stats->group_peak_rows = std::max(stats->group_peak_rows, id_groups.size());
            }
            while (!id_groups.empty()) {
                evaluator.check();
                auto node = id_groups.extract(id_groups.begin());
                AggregateGroup group(&memory, query.aggregates);
                std::string_view key = node.key();
                group.values.try_emplace(query.group_by.front(), next_part(key));
                for (auto& accumulator : group.accumulators) accumulator.add_count(node.mapped());
                if (emit_group(group)) {
                    finish_graph();
                    return;
                }
            }
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
        } else if (bridge_result) {
            auto work=clock.measure(Phase::Aggregate);
            if(stats) {
                stats->aggregate_input_rows=*bridge_result;
                stats->aggregate_groups=1;
            }
            AggregateGroup group(&memory,query.aggregates);
            group.accumulators.front().add_count(*bridge_result);
            evaluator.check();
            work.finish();
            if(emit_group(group)){finish_graph();return;}
#endif
        } else if (star_count) {
            auto work = clock.measure(Phase::Aggregate);
            const auto count = run_factorized_star_count(graph, *star_count, stats ? &stats->scans : nullptr, stop);
            if (stats) {
                // As for the metadata count, this is logical cardinality.
                // scans.rows counts the physically decoded input triples.
                stats->aggregate_input_rows = count;
                stats->aggregate_groups = 1;
            }
            AggregateGroup group(&memory, query.aggregates);
            group.accumulators.front().add_count(count);
            evaluator.check();
            work.finish();
            if (emit_group(group)) {
                finish_graph();
                return;
            }
        } else if (count_scan) {
            auto work = clock.measure(Phase::Aggregate);
            const auto result = run_count_scan(graph, *count_scan, profile, stop);
            if (stats) {
                stats->aggregate_input_rows = result.matched;
                stats->aggregate_groups = count_scan->per_predicate ? result.predicates.size() : 1;
            }
            const auto output_count = [&](Id predicate, std::uint64_t rows) {
                evaluator.check();
                AggregateGroup group(&memory, query.aggregates);
                if (predicate) group.values.try_emplace(query.group_by.front(), graph.term(predicate));
                for (std::size_t i = 0; i < count_scan->bound.size(); ++i)
                    if (count_scan->bound[i]) group.accumulators[i].add_count(rows);
                return emit_group(group);
            };
            // Match the ordinary group-key order before OFFSET or LIMIT.
            std::pmr::map<Text, std::pair<Id, std::uint64_t>> ordered(&memory);
            for (const auto& item : result.predicates) {
                Text key(&memory);
                key_part(key, graph.term(item.first));
                ordered.emplace(std::move(key), item);
            }
            work.finish();
            if (!count_scan->per_predicate && output_count(0, result.matched)) {
                finish_graph();
                return;
            }
            for (const auto& entry : ordered) {
                if (output_count(entry.second.first, entry.second.second)) {
                    finish_graph();
                    return;
                }
            }
        } else if (!explicit_group && batch) {
            AggregateGroup group(&memory, query.aggregates);
            group_input([&](const Binding& row) { accumulate(group, row); return false; });
            batch->flush();
            if (stats) stats->aggregate_groups = 1;
            if (emit_group(group)) {
                finish_graph();
                return;
            }
        } else if (spillable && explicit_group) {
            const auto group_stats = stats ? std::optional<SortCounters>{
                {stats->group_peak_rows, stats->group_spill_runs, stats->group_spill_bytes,
                 stats->group_merge_passes}} : std::nullopt;
            SortBuffer input(memory, limit, true, std::nullopt, [&](const SortRow& a, const SortRow& b) {
                evaluator.check();
                std::string_view first = a.data, second = b.data;
                const auto comparison = next_part(first).compare(next_part(second));
                return comparison == 0 ? a.ordinal < b.ordinal : comparison < 0;
            }, {}, group_stats, stop);
            // Keep only the bindings the aggregate will read. COUNT(DISTINCT *)
            // is the exception because it compares the complete solution.
            std::pmr::set<std::string_view> columns(&memory);
            group_variables([&](std::string_view name) { columns.insert(name); });
            const auto record_columns = [&](auto&& self, const Query::Expression& item) -> void {
                if (item.op == Op::Term && item.term.variable) columns.insert(item.term.text);
                for (const auto& argument : item.args) self(self, argument);
            };
            bool all_columns = false;
            for (const auto& aggregate : query.aggregates) {
                if (!aggregate.star) record_columns(record_columns, aggregate.expression);
                else if (aggregate.distinct) all_columns = true;
            }
            std::uint64_t sequence = 0;
            // COUNT(*) is additive, so coalesce duplicate exact group keys
            // before the external sort. Only for a single non-DISTINCT
            // COUNT(*) and a sufficiently large top-level workspace. Other
            // aggregate shapes keep the existing row path and expression
            // evaluation.
            const bool partial_counts = packed_counts && !parent_memory && limit >= 256 * 1024 &&
                query.aggregates.size() == 1 && query.aggregates.front().star;
            Budget partial_memory(partial_counts ? std::min<std::size_t>(limit / 8, 64 * 1024) : 0,
                                  nullptr, &memory);
            std::pmr::map<Text, std::uint64_t> partial(&partial_memory);
            bool combine = partial_counts;
            std::size_t sampled = 0;
            const auto flush_partial = [&] {
                while (!partial.empty()) {
                    evaluator.check();
                    SortRow record{Text(&memory), sequence++};
                    {
                        auto entry = partial.extract(partial.begin());
                        key_part(record.data, entry.key());
                        const auto count = entry.mapped();
                        // A singleton uses the identical one-byte record as
                        // the old packed COUNT(*) path. Only actual duplicate
                        // groups need an eight-byte partial count.
                        if (count == 1) record.data.push_back(char{0});
                        else record.data.append(reinterpret_cast<const char*>(&count), sizeof(count));
                    }
                    // Destroy the map node before buffering the sort record,
                    // rather than assigning a polymorphic node handle.
                    input.add(record);
                }
            };
            group_input([&](const Binding& row) {
                auto work = clock.measure(Phase::Group);
                auto key = make_key(row);
                if (combine) {
                    // Test lookup first, so an allocation failure cannot
                    // increment an existing group and then replay the row.
                    if (const auto entry = partial.find(key); entry != partial.end()) {
                        ++entry->second;
                    } else {
                        try {
                            partial.try_emplace(Text(key, &partial_memory), 1);
                        } catch (const BudgetExceeded&) {
                            // Flush already counted rows once, then pass this
                            // uncounted row through the original packed path.
                            combine = false;
                            flush_partial();
                        }
                    }
                    if (combine) {
                        if (++sampled == 1024 && partial.size() > sampled * 3 / 4) {
                            // Avoid significant overhead for mostly unique
                            // groups; the remaining rows use the old sorter.
                            combine = false;
                            flush_partial();
                        }
                        return false;
                    }
                }
                SortRow record{Text(&memory), sequence++};
                key_part(record.data, key);
                Text(&memory).swap(key);
                if (packed_counts) {
                    batch->pack(row, record.data);
                    input.add(record);
                    return false;
                }
                // Witness arguments must run on the full pre-group row,
                // before disk grouping drops witness-only bindings or their
                // blank scope. Store typed optional values as a fixed-count
                // prefix of length-encoded fields beside the ordinary row;
                // never add a synthetic variable to the Binding (in
                // particular, preserve the complete COUNT(DISTINCT *) key).
                if (aggregate_exists) {
                    auto aggregate_work = clock.measure(Phase::Aggregate);
                    for (const auto& spec : query.aggregates) {
                        if (!has_conditional_aggregate_witness(spec)) continue;
                        evaluator.check();
                        const auto value = evaluator.project_expression(source, spec.expression, row);
                        key_part(record.data, value ? std::string_view(*value) : std::string_view{});
                    }
                }
                for (const auto& [variable, term] : row) {
                    if (!all_columns && !columns.contains(variable)) continue;
                    key_part(record.data, variable);
                    key_part(record.data, term);
                }
                input.add(record);
                return false;
            });
            flush_partial();
            columns.clear();

            std::optional<AggregateGroup> active;
            Text active_key(&memory);
            bool stopped = false;
            auto merging = clock.measure(Phase::Group);
            input.finish([&](const SortRow& record) {
                std::string_view data = record.data;
                const auto key = next_part(data);
                const bool new_group = !active || active_key != key;
                if (new_group) {
                    if (batch) batch->flush();
                    if (active && emit_group(*active)) return stopped = true;
                    active.emplace(&memory, query.aggregates);
                    active_key = key;
                    if (stats) ++stats->aggregate_groups;
                }
                if (packed_counts) {
                    if (new_group) {
                        auto parts = key;
                        const auto restore = [&](std::string_view name) {
                            const auto value = next_part(parts);
                            if (!name.empty() && !value.empty()) active->values.try_emplace(name, value);
                        };
                        for (const auto& name : query.group_by) restore(name);
                        for (const auto& item : query.group_expressions) restore(item.alias);
                    }
                    auto work = clock.measure(Phase::Aggregate);
                    if (partial_counts && data.size() == sizeof(std::uint64_t)) {
                        // Flushed counts and original one-byte packed rows
                        // can occur in the same group after falling back.
                        batch->flush();
                        std::uint64_t count;
                        std::memcpy(&count, data.data(), sizeof(count));
                        active->accumulators.front().add_count(count);
                    } else {
                        batch->add_packed(*active, data);
                    }
                    return false;
                }
                std::optional<std::string_view> precomputed;
                if (aggregate_exists) {
                    const auto start = data;
                    for (const auto& spec : query.aggregates)
                        if (has_conditional_aggregate_witness(spec)) next_part(data);
                    precomputed = start.substr(0, start.size() - data.size());
                }
                Binding row(&memory);
                while (!data.empty()) {
                    const auto variable = next_part(data);
                    row.try_emplace(variable, next_part(data));
                }
                if (new_group) seed_group(*active, row);
                accumulate(*active, row, precomputed);
                return false;
            });
            if (batch) batch->flush();
            merging.finish();
            if (stopped || (active && emit_group(*active))) {
                finish_graph();
                return;
            }
        } else {
            std::pmr::map<Text, AggregateGroup> groups(&memory);
            if (!explicit_group) groups.try_emplace(Text(&memory), &memory, query.aggregates);
            group_input([&](const Binding& row) {
                auto work = clock.measure(Phase::Group);
                const auto [group, inserted] = groups.try_emplace(make_key(row), &memory, query.aggregates);
                if (inserted) seed_group(group->second, row);
                accumulate(group->second, row);
                return false;
            });
            if (batch) batch->flush();
            if (stats) stats->aggregate_groups = groups.size();
            while (!groups.empty()) {
                auto node = groups.extract(groups.begin());
                if (emit_group(node.mapped())) {
                    finish_graph();
                    return;
                }
            }
        }
    } else {
        evaluator.group(source, root, empty, [&](const Binding& row) {
            return passes_having(row) && prepare(row, finish);
        });
    }
    if (unique) {
        auto work = clock.measure(Phase::Distinct);
        unique->finish([&](SortRow& row) {
            if (stats) ++stats->distinct_unique_rows;
            if (query.order.empty()) return output_sorted(row);
            if (stats) ++stats->sort_input_rows;
            auto sorting = clock.measure(Phase::Sort);
            sorter.add(row);
            return false;
        });
    }
    if (!query.order.empty() && !ask) {
        auto work = clock.measure(Phase::Sort);
        sorter.finish(output_sorted);
    }
    finish_graph();
}

}  // namespace

void execute_algebra(const Graph& graph, const Query& query, const std::function<void(const Store::Row&)>& emit,
                     QueryPlan* plan, QueryProfile* profile, std::stop_token stop,
                     std::span<const NamedGraphView> named, std::size_t workspace, std::size_t workers,
                     bool operator_details) {
    QueryFunctions functions(graph, named);
    const Source source{graph, named.empty() || graph.has_dataset_blanks() ? std::string_view{} : default_blank_scope};
    algebra_rows(source, query, [&](const Store::Row& row) { emit(row); return false; },
                 plan, profile, stop, named, workspace, nullptr, workers, operator_details);
}

}  // namespace triplebit::detail
