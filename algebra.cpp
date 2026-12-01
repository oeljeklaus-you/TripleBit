#include "algebra.hpp"
#include "rdf_value.hpp"

#include <algorithm>
#include <charconv>
#include <map>
#include <set>
#include <stdexcept>

namespace triplebit::detail {
namespace {

using Binding = std::pmr::map<std::string_view, Text>;
using Emit = std::function<bool(const Binding&)>;
using Op = Query::Expression::Op;
using Memory = std::pmr::memory_resource;

class Budget final : public Memory {
public:
    explicit Budget(std::size_t remaining) : remaining_(remaining) {}
private:
    void* do_allocate(std::size_t bytes, std::size_t alignment) override {
        if (bytes > remaining_) throw std::runtime_error("query algebra memory budget exceeded");
        auto* result = std::pmr::new_delete_resource()->allocate(bytes, alignment);
        remaining_ -= bytes;
        return result;
    }
    void do_deallocate(void* p, std::size_t bytes, std::size_t alignment) override {
        std::pmr::new_delete_resource()->deallocate(p, bytes, alignment);
        remaining_ += bytes;
    }
    bool do_is_equal(const Memory& other) const noexcept override { return this == &other; }
    std::size_t remaining_;
};

std::optional<std::string_view> bound(const Binding& row, std::string_view variable) {
    const auto it = row.find(variable);
    if (it == row.end()) return std::nullopt;
    return it->second;
}

std::optional<std::string_view> resolve(const Query::Term& term, const Binding& row) {
    return term.variable ? bound(row, term.text) : std::optional<std::string_view>{term.text};
}

Value boolean(std::optional<bool> value, Memory* memory) {
    if (!value) return {};
    return literal(*value ? "true" : "false", "boolean", memory);
}

Value expression(const Query::Expression& expr, const Binding& row, Memory* memory) {
    if (expr.op == Op::Term) {
        const auto value = resolve(expr.term, row);
        return value ? Value{Text(*value, memory)} : std::nullopt;
    }
    const auto a = expression(expr.args.at(0), row, memory);
    const auto effective = [](const Value& value) { return value ? ebv(*value) : std::nullopt; };
    if (expr.op == Op::Bound) return boolean(a.has_value(), memory);
    if (expr.op == Op::Not) {
        const auto result = effective(a);
        return result ? boolean(!*result, memory) : std::nullopt;
    }
    if (expr.op == Op::And || expr.op == Op::Or) {
        const auto left = effective(a);
        const bool disjunction = expr.op == Op::Or;
        if (left == disjunction) return boolean(disjunction, memory);
        const auto right = effective(expression(expr.args.at(1), row, memory));
        if (right == disjunction) return boolean(disjunction, memory);
        return left && right ? boolean(!disjunction, memory) : std::nullopt;
    }
    if (!a) return {};
    const auto rdf = rdf_value(*a);
    switch (expr.op) {
        case Op::IsIri: return boolean(rdf.kind == RdfKind::Iri, memory);
        case Op::IsBlank: return boolean(rdf.kind == RdfKind::Blank, memory);
        case Op::IsLiteral: return boolean(rdf.kind >= RdfKind::String, memory);
        case Op::IsNumeric: return boolean(is_numeric(rdf.kind), memory);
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
    const auto b = expression(expr.args.at(1), row, memory);
    if (!b) return {};
    if (expr.op == Op::SameTerm) return boolean(same_term(*a, *b, memory), memory);
    if (expr.op == Op::LangMatches) {
        const auto range = rdf_value(*b);
        if (rdf.kind != RdfKind::String || range.kind != RdfKind::String) return {};
        auto tag = unescape(rdf.lexical, memory);
        auto prefix = unescape(range.lexical, memory);
        const auto lower = [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c; };
        std::transform(tag.begin(), tag.end(), tag.begin(), lower);
        std::transform(prefix.begin(), prefix.end(), prefix.begin(), lower);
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
};

class Evaluator {
public:
    Evaluator(Memory* memory, std::stop_token stop, std::span<const NamedGraphView> named)
        : memory_(memory), stop_(stop), named_(named) {}

    void check() const {
        if (stop_.stop_requested()) throw std::runtime_error("query cancelled");
    }

    bool group(Source source, const Query::Group& group, const Binding& row, const Emit& emit,
               bool apply_filters = true) {
        if (group.steps.size() > 256) {
            throw std::runtime_error("algebra graph pattern exceeds the execution nesting limit");
        }
        return walk(source, group, 0, row, [&](const Binding& matched) {
            return (!apply_filters || passes(group, matched)) && emit(matched);
        });
    }

private:
    bool passes(const Query::Group& group, const Binding& row) {
        return std::all_of(group.filters.begin(), group.filters.end(), [&](const auto& filter) {
            check();
            const auto value = expression(filter, row, memory_);
            return value && ebv(*value).value_or(false);
        });
    }

    bool bind(Binding& row, const Query::Term& term, std::string_view value) {
        if (!term.variable) return term.text == value;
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

    Text name(Source source, Id id) {
        Text text(memory_);
        if (source.graph.on_disk()) source.graph.read_term(id, text);
        else text = source.graph.term(id);
        if (text.starts_with("_:") && !source.scope.empty()) text.insert(2, source.scope);
        return text;
    }

    bool scan(Source source, const Query::Pattern& pattern, const Binding& row, const Emit& emit) {
        const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
        Triple values{};
        for (std::size_t i = 0; i < terms.size(); ++i) {
            if (const auto term = resolve(*terms[i], row)) {
                values[i] = id(source, *term);
                if (values[i] == 0) return false;
            }
        }
        Graph::Cursor cursor;
        cursor.reset(source.graph, values);
        Triple triple;
        while (cursor.next(triple)) {
            check();
            Binding next(row, memory_);
            bool compatible = true;
            for (std::size_t i = 0; i < terms.size(); ++i) {
                if (values[i] == 0 && !bind(next, *terms[i], name(source, triple[i]))) {
                    compatible = false;
                    break;
                }
            }
            if (compatible && emit(next)) return true;
        }
        return false;
    }

    bool path(Source source, const Query::Step& step, const Binding& row, const Emit& emit) {
        const auto subject = resolve(step.pattern.subject, row);
        const auto object = resolve(step.pattern.object, row);
        const bool backwards = !subject && object.has_value();
        const auto from = backwards ? object : subject;
        const auto to = backwards ? subject : object;
        const auto& first = backwards ? step.pattern.object : step.pattern.subject;
        const auto& last = backwards ? step.pattern.subject : step.pattern.object;
        const auto end = to ? id(source, *to) : 0;
        std::pmr::vector<Id> predicates(memory_);
        for (const auto& edge : step.path) predicates.push_back(source.graph.lookup(edge.predicate));
        const auto result = [&](std::string_view a, std::string_view b) {
            Binding next(row, memory_);
            return bind(next, first, a) && bind(next, last, b) && emit(next);
        };
        const auto visit = [&](Id start) {
            const auto a = name(source, start);
            const auto finish = [&](Id target) {
                return (!to || (end != 0 && target == end)) &&
                       result(a, name(source, target));
            };
            const auto neighbors = [&](std::size_t edge, Id current, const std::function<bool(Id)>& push) {
                if (predicates[edge] == 0) return false;
                const bool inverse = step.path[edge].inverse != backwards;
                Graph::Cursor cursor;
                cursor.reset(source.graph, inverse ? Triple{0, predicates[edge], current}
                                                   : Triple{current, predicates[edge], 0});
                Triple triple;
                while (cursor.next(triple)) {
                    check();
                    if (push(triple[inverse ? 0 : 2])) return true;
                }
                return false;
            };
            if (step.path_repeat == 0) {
                if (to && end == 0) return false;
                const auto traverse = [&](auto&& self, std::size_t depth, Id current) -> bool {
                    if (depth == step.path.size()) return finish(current);
                    const auto index = backwards ? step.path.size() - depth - 1 : depth;
                    return neighbors(index, current, [&](Id next) { return self(self, depth + 1, next); });
                };
                return traverse(traverse, 0, start);
            }
            std::pmr::set<Id> reached(memory_);
            if (step.path_repeat != '+') {
                reached.insert(start);
                if (finish(start)) return true;
            }
            if (step.path_repeat == '?') {
                return neighbors(0, start, [&](Id next) { return reached.insert(next).second && finish(next); });
            }
            std::pmr::vector<Id> pending(memory_);
            pending.push_back(start);
            while (!pending.empty()) {
                check();
                const auto current = pending.back();
                pending.pop_back();
                if (neighbors(0, current, [&](Id next) {
                    if (!reached.insert(next).second) return false;
                    // The start was already expanded even if a nonzero cycle reaches it.
                    if (next != start) pending.push_back(next);
                    return finish(next);
                })) return true;
            }
            return false;
        };
        if (from) {
            const auto start = id(source, *from);
            if (start != 0) return visit(start);
            return (step.path_repeat == '*' || step.path_repeat == '?') &&
                   (!to || *from == *to) && result(*from, *from);
        }
        // With both ends unbound, the zero-length domain is the set of
        // subjects and objects in the current graph, not the dictionary.
        std::pmr::set<Id> starts(memory_);
        Graph::Cursor cursor;
        cursor.reset(source.graph, {});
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

    bool walk(Source source, const Query::Group& parent, std::size_t i, const Binding& row, const Emit& emit) {
        check();
        if (depth_ == 512) throw std::runtime_error("algebra graph pattern exceeds the execution nesting limit");
        struct Depth { std::size_t& value; ~Depth() { --value; } } guard{depth_};
        ++depth_;
        if (i == parent.steps.size()) return emit(row);
        const auto& step = parent.steps[i];
        const auto proceed = [&](const Binding& next) { return walk(source, parent, i + 1, next, emit); };
        if (step.kind == Query::Step::Kind::Triple) {
            return step.path.empty() ? scan(source, step.pattern, row, proceed) : path(source, step, row, proceed);
        }
        if (step.kind == Query::Step::Kind::Graph) {
            const auto wanted = resolve(step.graph, row);
            for (std::size_t j = 0; j < named_.size(); ++j) {
                const auto& named = named_[j];
                if (wanted && named.name != *wanted) continue;
                Binding seed(memory_);
                // GRAPH evaluates its group in isolation, then binds the graph name.
                const auto scope = "g" + std::to_string(j + 1) + "_";
                if (group({*named.graph, scope}, *step.group, seed, [&](const Binding& right) {
                    Binding joined(row, memory_);
                    return compatible(right, joined) && bind(joined, step.graph, named.name) && proceed(joined);
                })) return true;
            }
            return false;
        }
        const bool optional = step.kind == Query::Step::Kind::Optional;
        const bool flat = optional && std::all_of(step.group->steps.begin(), step.group->steps.end(),
            [](const auto& child) { return child.kind == Query::Step::Kind::Triple && child.path.empty(); });
        bool matched = false;
        Binding empty(memory_);
        const auto& seed = flat ? row : empty;
        if (group(source, *step.group, seed, [&](const Binding& right) {
            Binding joined(row, memory_);
            if (!compatible(right, joined) || (optional && !passes(*step.group, joined))) return false;
            matched = true;
            return proceed(joined);
        }, !optional)) return true;
        return optional && !matched && proceed(row);
    }

    Memory* memory_;
    std::stop_token stop_;
    std::span<const NamedGraphView> named_;
    std::size_t depth_ = 0;
};

void key_part(Text& key, std::string_view value) {
    const auto length = static_cast<std::uint64_t>(value.size());
    for (unsigned i = 0; i < 8; ++i) key.push_back(static_cast<char>(length >> (8 * i)));
    key += value;
}

Text integer(std::uint64_t value, Memory* memory) {
    char bytes[32];
    const auto end = std::to_chars(bytes, bytes + sizeof(bytes), value).ptr;
    return literal(std::string_view(bytes, end), "integer", memory);
}

class Accumulator {
public:
    Accumulator(const Query::Aggregate& spec, Memory* memory)
        : spec_(&spec), memory_(memory), distinct_(memory), exact_("0", memory),
          concatenated_(memory), separator_(unescape(spec.separator, memory)) {}

    void add(const Binding& row) {
        if (failed_ || (spec_->kind == Kind::Sample && best_)) return;
        const auto value = spec_->star ? Value{} : expression(spec_->expression, row, memory_);
        if (!spec_->star && !value) return;
        if (spec_->distinct) {
            Text key(memory_);
            if (spec_->star) {
                for (const auto& [variable, term] : row) {
                    key_part(key, variable);
                    key_part(key, term);
                }
            } else key = *value;
            if (!distinct_.insert(std::move(key)).second) return;
        }
        ++count_;
        switch (spec_->kind) {
            case Kind::Count: break;
            case Kind::Sum:
            case Kind::Avg: {
                const auto numeric = rdf_value(*value);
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
                const auto order = best_ ? order_terms(*value, *best_, memory_) : 0;
                if (!best_ || (spec_->kind == Kind::Min ? order < 0 : order > 0)) {
                    best_.emplace(*value, memory_);
                }
                break;
            }
            case Kind::Sample: best_.emplace(*value, memory_); break;
            case Kind::GroupConcat: {
                const auto rdf = rdf_value(*value);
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
};

void describe(const Query::Group& group, QueryPlan& plan) {
    for (const auto& step : group.steps) {
        if (step.kind == Query::Step::Kind::Optional) plan.operators.emplace_back("left-join");
        else if (step.kind == Query::Step::Kind::Graph) plan.operators.emplace_back("named-graph");
        else if (!step.path.empty()) plan.operators.emplace_back("property-path");
        else if (step.kind == Query::Step::Kind::Triple) plan.operators.emplace_back("indexed-scan");
        if (step.group) describe(*step.group, plan);
    }
    if (!group.filters.empty()) plan.operators.emplace_back("filter");
}

}  // namespace

void execute_algebra(const Graph& graph, const Query& query, const std::function<void(const Store::Row&)>& emit,
                     QueryPlan* plan, QueryProfile* profile, std::stop_token stop,
                     std::span<const NamedGraphView> named) {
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
    const bool grouped = !query.group_by.empty() || !query.aggregates.empty();
    if (plan) {
        plan->strategy = QueryPlan::Strategy::Algebra;
        plan->workers = 1;
        describe(root, *plan);
        if (grouped) plan->operators.emplace_back("aggregate");
        if (!query.order.empty()) plan->operators.emplace_back("sort");
        if (!profile) return;
        profile->actual_strategy = plan->strategy;
        profile->workers = 1;
    }
    std::size_t limit = graph.on_disk() ? graph.memory_budget() : std::numeric_limits<std::size_t>::max();
    for (const auto& source : named) {
        if (source.graph->on_disk()) limit = std::min(limit, source.graph->memory_budget());
    }
    // Reserve space for live cursors and call frames outside the PMR resource.
    if (limit != std::numeric_limits<std::size_t>::max()) {
        const auto scan_count = [&](auto&& self, const Query::Group& group) -> std::size_t {
            std::size_t result = group.steps.size();
            for (const auto& step : group.steps) {
                if (step.group) result += self(self, *step.group);
                result += step.path.size();
            }
            return result;
        };
        constexpr std::size_t per_step = 16384;
        const auto count = scan_count(scan_count, root);
        if (count >= limit / per_step) throw std::runtime_error("query algebra memory budget exceeded by cursors");
        limit -= (count + 1) * per_step;
    }
    Budget memory(limit);
    Evaluator evaluator(&memory, stop, named);
    evaluator.check();
    if (query.limit == 0) return;

    const bool ask = query.form == Query::Form::Ask;
    auto remaining = query.limit;
    Store::Row projected(query.projection.size());
    std::pmr::set<Text> distinct(&memory);
    const auto output = [&](const Binding& row) {
        evaluator.check();
        if (profile) ++profile->solutions;
        if (ask) {
            if (profile) ++profile->output_rows;
            emit(projected);
            return true;
        }
        Text key(&memory);
        for (std::size_t i = 0; i < projected.size(); ++i) {
            projected[i] = bound(row, query.projection[i]).value_or(std::string_view{});
            if (query.distinct) key_part(key, projected[i]);
        }
        if (query.distinct && !distinct.insert(std::move(key)).second) return false;
        if (profile) ++profile->output_rows;
        emit(projected);
        return remaining && --*remaining == 0;
    };

    Binding empty(&memory);
    const Source source{graph, named.empty() ? "" : "g0_"};
    if (ask || (!grouped && query.order.empty())) {
        evaluator.group(source, root, empty, output);
        return;
    }

    struct Ordered {
        Binding row;
        std::pmr::vector<Value> keys;
    };
    std::pmr::vector<Ordered> ordered(&memory);
    const auto finish = [&](const Binding& binding) {
        if (query.order.empty()) return output(binding);
        Ordered row{Binding(binding, &memory), std::pmr::vector<Value>(&memory)};
        for (const auto& order : query.order) row.keys.push_back(expression(order.expression, binding, &memory));
        ordered.push_back(std::move(row));
        return false;
    };
    if (grouped) {
        std::pmr::map<Text, AggregateGroup> groups(&memory);
        if (query.group_by.empty()) groups.try_emplace(Text(&memory), &memory, query.aggregates);
        evaluator.group(source, root, empty, [&](const Binding& row) {
            Text key(&memory);
            for (const auto& variable : query.group_by) key_part(key, bound(row, variable).value_or(std::string_view{}));
            const auto [group, inserted] = groups.try_emplace(std::move(key), &memory, query.aggregates);
            if (inserted) {
                for (const auto& name : query.group_by) {
                    if (const auto term = bound(row, name)) group->second.values.try_emplace(name, *term);
                }
            }
            for (auto& accumulator : group->second.accumulators) {
                evaluator.check();
                accumulator.add(row);
            }
            return false;
        });
        for (auto& [key, group] : groups) {
            for (std::size_t i = 0; i < group.accumulators.size(); ++i) {
                if (auto value = group.accumulators[i].finish()) {
                    group.values.try_emplace(query.aggregates[i].alias, std::move(*value));
                }
            }
            if (finish(group.values)) return;
        }
    } else {
        evaluator.group(source, root, empty, finish);
    }
    std::sort(ordered.begin(), ordered.end(), [&](const Ordered& a, const Ordered& b) {
        evaluator.check();
        for (std::size_t i = 0; i < a.keys.size(); ++i) {
            const auto& left = a.keys[i];
            const auto& right = b.keys[i];
            const auto order = !left || !right ? int(left.has_value()) - int(right.has_value()) :
                                                order_terms(*left, *right, &memory);
            if (order != 0) return query.order[i].descending ? order > 0 : order < 0;
        }
        return false;
    });
    for (const auto& row : ordered) if (output(row.row)) return;
}

}  // namespace triplebit::detail
