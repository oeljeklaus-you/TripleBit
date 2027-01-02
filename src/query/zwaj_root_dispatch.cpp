// Separate-TU ordered star operator. Generic c488 execute_query/JoinState
// remain in their original TU and unchanged. No planner or ABI type punning.
#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP == 1
#include "zwaj_root_dispatch.hpp"
#include "query/parallel/query_workers.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <unordered_set>
#include <vector>

namespace triplebit::detail {
namespace {

constexpr std::size_t max_patterns = 32;
constexpr std::size_t max_projection = 64;
constexpr std::size_t merge_buffer_rows = 4096;
constexpr std::uint8_t hub_slot = 32;

void check(std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
}

bool variable(const Query::Term& t) noexcept {
    return t.variable && !t.text.empty() && t.text.size() <= 128 &&
           !t.text.starts_with('@');
}

bool plain_iri(std::string_view s) noexcept {
    return s.size() >= 3 && s.size() <= 4096 && s.front() == '<' &&
           s.back() == '>' && s.find('\\') == std::string_view::npos &&
           s.find('"') == std::string_view::npos;
}

struct StarPlan {
    std::array<Id, max_patterns> predicates{};
    std::array<std::uint8_t, max_patterns> endpoints{};
    std::array<std::uint8_t, max_projection> projection{};
    std::size_t count = 0;
    std::size_t width = 0;
};
static_assert(sizeof(StarPlan) <= 256);

// Only the strict root shape. Source-derived natural merge criterion:
// K>=16 => costed_pair cannot choose the 2-pattern indexed route; analyzed
// graphs are conservatively declined; all patterns have exactly the common
// S/O hub with fixed predicate, so the old smallest/largest estimate rule
// is exact. No graph scan, extra index, retained statistics or callback here.
std::optional<StarPlan> plan_star(const Graph& graph, const Query& q,
                                  std::stop_token stop) {
    if (graph.on_disk() || graph.has_statistics() || graph.has_dataset_blanks() ||
        q.form != Query::Form::Select || q.group || q.has_dataset_clause() ||
        q.patterns.size() < 16 || q.patterns.size() > max_patterns ||
        q.projection.empty() || q.projection.size() > max_projection ||
        q.distinct || q.limit || q.offset || !q.order.empty() ||
        !q.aggregates.empty() || !q.group_by.empty() || !q.group_expressions.empty() ||
        !q.having.empty() || q.trailing_values || !q.select_expressions.empty() ||
        !q.construct_template.empty() || !q.describe_iris.empty()) return {};
    const auto& first = q.patterns.front();
    if (!variable(first.subject) || !variable(first.object) ||
        first.subject.text == first.object.text) return {};
    for (const auto& x : q.patterns) {
        check(stop);
        if (!variable(x.subject) || !variable(x.object) || x.subject.text == x.object.text ||
            x.predicate.variable || !plain_iri(x.predicate.text)) return {};
    }
    const auto common = [&](std::string_view name) {
        return std::all_of(q.patterns.begin(), q.patterns.end(), [&](const auto& p) {
            return (p.subject.text == name) != (p.object.text == name);
        });
    };
    const bool s = common(first.subject.text), o = common(first.object.text);
    if (s == o) return {};
    const std::string_view hub = s ? first.subject.text : first.object.text;
    StarPlan plan;
    plan.count = q.patterns.size();
    plan.width = q.projection.size();
    std::array<std::string_view, max_patterns> leaves{};
    for (std::size_t i = 0; i < plan.count; ++i) {
        const auto& p = q.patterns[i];
        const bool reverse = p.object.text == hub;
        plan.endpoints[i] = reverse ? 2 : 0;
        leaves[i] = reverse ? p.subject.text : p.object.text;
    }
    auto sorted = leaves;
    std::sort(sorted.begin(), sorted.begin() + plan.count);
    if (std::adjacent_find(sorted.begin(), sorted.begin() + plan.count) != sorted.begin() + plan.count)
        return {};
    for (std::size_t i = 0; i < plan.width; ++i) {
        if (q.projection[i] == hub) {
            plan.projection[i] = hub_slot;
            continue;
        }
        const auto found = std::find(leaves.begin(), leaves.begin() + plan.count, q.projection[i]);
        if (found == leaves.begin() + plan.count) return {}; // old generic emits its own error
        plan.projection[i] = static_cast<std::uint8_t>(found - leaves.begin());
    }
    auto smallest = std::numeric_limits<std::uint64_t>::max();
    std::uint64_t largest = 0;
    for (std::size_t i = 0; i < plan.count; ++i) {
        check(stop);
        const auto id = graph.lookup(q.patterns[i].predicate.text);
        if (!id) return {}; // old generic missing-constant handling
        if (std::find(plan.predicates.begin(), plan.predicates.begin()+i,id) != plan.predicates.begin()+i)
            return {}; // narrower than old direct group, preserve generic
        plan.predicates[i] = id;
        const auto rows = graph.estimate(0, id, 0);
        if (!rows) return {};
        smallest = std::min(smallest, rows);
        largest = std::max(largest, rows);
    }
    if (largest / smallest >= 16) return {};
    return plan;
}

struct Scan {
    Graph::Cursor cursor;
    std::uint8_t endpoint = 0;
    Triple triple{};
    Id key() const { return triple[endpoint]; }
    void advance() { if (!cursor.next(triple)) triple[endpoint] = 0; }
};

using Groups = std::vector<std::vector<Triple>>;
using Leaves = std::array<Id, max_patterns>;

struct RowHash {
    std::size_t operator()(const std::vector<Id>& row) const {
        std::size_t hash = 0;
        for (const auto id : row)
            hash ^= std::hash<Id>{}(id) + 0x9e3779b9U + (hash << 6) + (hash >> 2);
        return hash;
    }
};

struct DynamicDistinct {
    explicit DynamicDistinct(std::size_t width) : projected(width) {}
    std::vector<Id> projected;
    std::unordered_set<std::vector<Id>, RowHash> seen;
};

struct Order {
    std::array<std::uint8_t, max_patterns> index{};
    std::size_t count = 0;
};

// Exact old choose_pattern ordering for independent leaves with one bound
// hub and fixed predicate: every remaining pattern has two bound positions,
// so smaller cardinality wins, then original pattern index. No dependence
// on a different leaf's value; sorting once is therefore equivalent to
// choosing at every DFS frame. No generic JoinState copy or hidden ABI.
template<class Count>
Order order_peers(std::size_t n, std::optional<std::size_t> streamed, Count count) {
    Order order;
    for (std::size_t i = 0; i < n; ++i)
        if (!streamed || i != *streamed) order.index[order.count++] = static_cast<std::uint8_t>(i);
    std::sort(order.index.begin(), order.index.begin() + order.count,
              [&](auto a, auto b) { return count(a) != count(b) ? count(a) < count(b) : a < b; });
    return order;
}

class StarRun {
public:
    StarRun(const Graph& graph, const Query& query, const StarPlan& plan,
            const std::function<void(const Store::Row&)>& emit, std::stop_token stop)
        : graph_(graph), query_(query), plan_(plan), emit_(emit), stop_(stop),
          scans_(plan.count), groups_(plan.count), row_(plan.width) {
        for (std::size_t i = 0; i < plan_.count; ++i) {
            auto& scan = scans_[i];
            scan.endpoint = plan_.endpoints[i];
            scan.cursor.reset(graph_, Triple{0, plan_.predicates[i], 0}, scan.endpoint == 2);
        }
        for (auto& scan : scans_) scan.advance();
    }

    void run() {
        Id target = 1;
        const auto per_input = merge_buffer_rows / plan_.count;
        for (;;) {
            check(stop_);
            bool converged = true;
            for (auto& scan : scans_) {
                while (scan.key() != 0 && scan.key() < target) {
                    check(stop_);
                    scan.advance();
                }
                if (scan.key() == 0) return;
                if (scan.key() > target) {
                    target = scan.key();
                    converged = false;
                }
            }
            if (!converged) continue;
            std::optional<std::size_t> streamed;
            bool peers_buffered = true;
            std::size_t buffered_rows = 0;
            for (std::size_t i = 0; i < scans_.size(); ++i) {
                auto& group = groups_[i];
                auto& scan = scans_[i];
                group.clear();
                while (scan.key() == target && group.size() < per_input) {
                    check(stop_);
                    group.push_back(scan.triple);
                    scan.advance();
                }
                buffered_rows += group.size();
                if (scan.key() == target) {
                    if (streamed) {
                        peers_buffered = false;
                        break;
                    }
                    streamed = i;
                }
            }
            if (peers_buffered) {
                const auto singleton_rows = streamed ? per_input + scans_.size() - 1 : scans_.size();
                if (buffered_rows == singleton_rows) {
                    // Cardinality certificate: every complete peer has one
                    // current row, and the streamed prefix has per_input.
                    // Match the old direct-group ownership check before its
                    // first callback, including complete streamed prefix.
                    for (std::size_t i = 0; i < plan_.count; ++i) {
                        if (streamed && i == *streamed) {
                            if (groups_[i].size() != per_input || scans_[i].key() != target ||
                                !valid_row(i, scans_[i].triple, target))
                                throw std::logic_error("ZWAJ invalid streamed group");
                            for (const auto& t : groups_[i])
                                if (!valid_row(i, t, target)) throw std::logic_error("ZWAJ invalid prefix");
                        } else {
                            if (groups_[i].size() != 1 || (scans_[i].key() && scans_[i].key() <= target) ||
                                !valid_row(i, groups_[i].front(), target))
                                throw std::logic_error("ZWAJ invalid singleton group");
                        }
                    }
                    for (std::size_t i = 0; i < plan_.count; ++i)
                        if (!streamed || i != *streamed) set_leaf(i, groups_[i].front(), target);
                    if (!streamed) output(target);
                    else stream(*streamed, target, [&](const Triple& t) {
                        set_leaf(*streamed, t, target);
                        output(target);
                    });
                } else {
                    const auto order = order_peers(plan_.count, streamed,
                        [&](std::size_t i) { return groups_[i].size(); });
                    if (!streamed) buffered_product(order, target);
                    else stream(*streamed, target, [&](const Triple& t) {
                        set_leaf(*streamed, t, target);
                        buffered_product(order, target);
                    });
                }
            } else {
                // Original first-stream seed and exact point-cursor fallback.
                // Later group buffers may be stale: do not inspect them.
                if (!streamed) throw std::logic_error("ZWAJ missing streamed seed");
                std::array<std::uint64_t, max_patterns> counts{};
                bool any_zero = false;
                for (std::size_t i = 0; i < plan_.count; ++i) {
                    if (i == *streamed) continue;
                    check(stop_);
                    const auto v = bound(i, target);
                    counts[i] = graph_.estimate(v[0], v[1], v[2]);
                    any_zero |= counts[i] == 0;
                }
                const auto order = order_peers(plan_.count, streamed,
                    [&](std::size_t i) { return counts[i]; });
                if (!any_zero && points_.empty()) points_.resize(plan_.count - 1);
                stream(*streamed, target, [&](const Triple& t) {
                    set_leaf(*streamed, t, target);
                    if (!any_zero) point_product(order, target);
                });
            }
            if (target == std::numeric_limits<Id>::max()) return;
            ++target;
        }
    }

private:
    bool valid_row(std::size_t i, const Triple& t, Id target) const noexcept {
        const auto end = plan_.endpoints[i];
        return t[end] == target && t[1] == plan_.predicates[i] && t[2-end] != 0;
    }

    void set_leaf(std::size_t i, const Triple& t, Id target) {
        if (!valid_row(i, t, target))
            throw std::logic_error("ZWAJ strict star cursor invariant");
        leaves_[i] = t[2-plan_.endpoints[i]];
    }

    void output(Id target) {
        check(stop_);
        const auto id_at = [&](std::size_t i) {
            const auto slot = plan_.projection[i];
            return slot == hub_slot ? target : leaves_[slot];
        };
        // The old output_ids reads query.distinct for each row, even if a
        // same-thread callback changes the original query after admission.
        // Remaining/offset and projection were already frozen in the old
        // path. Preserve lazy seen-set semantics without normal-path heap.
        if (query_.distinct) {
            if (!distinct_) distinct_.emplace(plan_.width);
            for (std::size_t i = 0; i < plan_.width; ++i) distinct_->projected[i] = id_at(i);
            if (!distinct_->seen.insert(distinct_->projected).second) return;
        }
        for (std::size_t i = 0; i < plan_.width; ++i) row_[i] = graph_.term(id_at(i));
        emit_(row_);
        // Callback-triggered cancellation must stop before further cursor advance.
        check(stop_);
    }

    template<class Emit>
    void stream(std::size_t i, Id target, Emit emit) {
        for (const auto& row : groups_[i]) {
            check(stop_);
            emit(row);
        }
        auto& scan = scans_[i];
        while (scan.key() == target) {
            check(stop_);
            emit(scan.triple);
            check(stop_);
            scan.advance();
        }
    }

    void buffered_product(const Order& order, Id target) {
        std::array<std::size_t, max_patterns> pos{};
        if (!order.count) { output(target); return; }
        for (;;) {
            check(stop_);
            for (std::size_t d = 0; d < order.count; ++d) {
                const auto i = order.index[d];
                if (groups_[i].empty()) throw std::logic_error("ZWAJ empty converged group");
                set_leaf(i, groups_[i][pos[d]], target);
            }
            output(target);
            auto d = order.count;
            while (d) {
                --d;
                const auto i = order.index[d];
                if (++pos[d] < groups_[i].size()) break;
                pos[d] = 0;
            }
            if (!d && pos[0] == 0) return;
        }
    }

    Triple bound(std::size_t i, Id target) const {
        Triple values{0, plan_.predicates[i], 0};
        values[plan_.endpoints[i]] = target;
        return values;
    }

    void point_product(const Order& order, Id target) {
        if (!order.count) { output(target); return; }
        std::size_t depth = 0;
        const auto reset = [&](std::size_t d) {
            // Exact old JoinState::start point orientation and fixed values.
            points_[d].reset(graph_, bound(order.index[d], target), false);
        };
        reset(0);
        for (;;) {
            check(stop_);
            Triple t{};
            if (points_[depth].next(t)) {
                set_leaf(order.index[depth], t, target);
                if (depth + 1 == order.count) output(target);
                else reset(++depth);
            } else {
                if (depth == 0) return;
                --depth;
            }
        }
    }

    const Graph& graph_;
    const Query& query_;
    const StarPlan& plan_;
    const std::function<void(const Store::Row&)>& emit_;
    std::stop_token stop_;
    std::vector<Scan> scans_;
    Groups groups_;
    Leaves leaves_{};
    Store::Row row_;
    std::optional<DynamicDistinct> distinct_;
    // Only needed when original buffering proof fails. Same at most K-1
    // cursor frames as old generic branch, no persistent state or full result.
    std::vector<Graph::Cursor> points_;
};

}  // namespace

bool try_zwaj_root(const Graph& graph, const Query& query,
                   const std::function<void(const Store::Row&)>& emit,
                   std::stop_token stop) {
    check(stop);
    const auto plan = plan_star(graph, query, stop);
    if (!plan) return false; // no cursors, output or mutable semantic state
    QueryWorkers reservation(1); // preserve original serial reservation lifetime
    StarRun run(graph, query, *plan, emit, stop);
    run.run();
    return true;
}

}  // namespace triplebit::detail
#endif
