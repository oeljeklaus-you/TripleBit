// Strict, bounded resident star only. No generic executor body included.
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
#include "rmwg_root.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace triplebit::detail {
namespace {

constexpr std::size_t max_inputs = 3;
constexpr std::size_t merge_buffer_rows = 4096;  // Exact c488 generic cap.

struct RootPlan {
    std::size_t count = 0;
    std::array<Id, max_inputs> predicates{};
    std::array<bool, max_inputs> reverse{};
    std::array<std::size_t, max_inputs> group_upper{};
    std::array<std::uint8_t, max_inputs + 1> projection{};
};
static_assert(sizeof(RootPlan) <= 128);

void check_cancelled(std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
}

bool variable(const Query::Term& term) noexcept {
    return term.variable && !term.text.empty() && term.text.size() <= 128 &&
           !term.text.starts_with('@');
}

std::optional<RootPlan> root_plan(const Graph& graph, const Query& query,
                                  std::stop_token stop) {
    const auto k = query.patterns.size();
    if (k < 2 || k > max_inputs || query.projection.size() != k + 1 ||
        stop.stop_requested() || graph.on_disk() || graph.has_dataset_blanks() ||
        graph.has_statistics() || query.form != Query::Form::Select ||
        query.group || query.has_dataset_clause() || query.distinct || query.limit ||
        query.offset || !query.order.empty() || !query.aggregates.empty() ||
        !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values || !query.select_expressions.empty() ||
        !query.construct_template.empty() || !query.describe_iris.empty())
        return {};
    // The original merge_key tries the first pattern's S endpoint, then O.
    const auto& first = query.patterns.front();
    std::string_view hub;
    for (const auto* term : {&first.subject, &first.object}) {
        if (!variable(*term)) continue;
        if (std::all_of(query.patterns.begin(), query.patterns.end(), [&](const auto& p) {
            return !p.predicate.variable &&
                   ((p.subject.variable && p.subject.text == term->text) ||
                    (p.object.variable && p.object.text == term->text));
        })) {
            hub = term->text;
            break;
        }
    }
    if (hub.empty()) return {};
    std::array<std::string_view, max_inputs> leaves{};
    RootPlan plan;
    plan.count = k;
    // Shape and projection are proved before dictionary/header work.
    for (std::size_t i = 0; i < k; ++i) {
        const auto& p = query.patterns[i];
        if (!variable(p.subject) || !variable(p.object) || p.predicate.variable ||
            p.subject.text == p.object.text ||
            (p.subject.text == hub) == (p.object.text == hub))
            return {};
        plan.reverse[i] = p.object.text == hub;
        leaves[i] = plan.reverse[i] ? p.subject.text : p.object.text;
        for (std::size_t j = 0; j < i; ++j)
            if (leaves[i] == leaves[j]) return {};
    }
    unsigned projected = 0;
    for (std::size_t i = 0; i <= k; ++i) {
        const auto& name = query.projection[i];
        std::size_t slot = name == hub ? 0 : k + 1;
        if (slot != 0) {
            for (std::size_t j = 0; j < k; ++j)
                if (name == leaves[j]) { slot = j + 1; break; }
        }
        if (slot > k || (projected & (1U << slot))) return {};
        projected |= 1U << slot;
        plan.projection[i] = static_cast<std::uint8_t>(slot);
    }
    const auto cap = merge_buffer_rows / k;
    std::array<Graph::InitialMergeBlock, max_inputs> headers{};
    Id lower_bound = 0;
    auto smallest = std::numeric_limits<std::uint64_t>::max();
    std::uint64_t largest = 0;
    for (std::size_t i = 0; i < k; ++i) {
        if (stop.stop_requested()) return {};
        const auto& p = query.patterns[i];
        if (!graph.initial_merge_block(p.predicate.text, plan.reverse[i], cap, headers[i]))
            return {};
        const auto& h = headers[i];
        // Authoritative ordinary dictionary lookup, not inferred from a
        // raw string hit, and exact fixed-predicate resident estimate.
        const auto predicate = graph.lookup(p.predicate.text);
        if (!predicate || predicate != h.predicate ||
            graph.estimate(0, predicate, 0) != h.total ||
            !h.group_upper || h.group_upper > cap)
            return {};
        plan.predicates[i] = predicate;
        plan.group_upper[i] = h.group_upper;
        lower_bound = std::max(lower_bound, h.minimum);
        smallest = std::min(smallest, h.total);
        largest = std::max(largest, h.total);
    }
    // No statistics => costed_pair is empty. Exact fixed predicate counts
    // and ratio <16 are the original natural MergeJoin selection.
    if (!smallest || largest / smallest >= 16) return {};
    for (std::size_t i = 0; i < k; ++i) {
        const auto& h = headers[i];
        if (h.successor && h.rows >= 65 && h.maximum < lower_bound &&
            lower_bound - h.minimum >= 64) return plan;
    }
    return {};
}

struct Scan {
    Graph::Cursor cursor;
    std::size_t endpoint = 0;
    Triple triple{};
    Id key() const { return triple[endpoint]; }
    Id leaf() const { return triple[endpoint == 0 ? 2 : 0]; }
    void advance() {
        if (!cursor.next(triple)) triple[endpoint] = 0;
    }
};

void run_root(const Graph& graph, const RootPlan& plan,
              const std::function<void(const Store::Row&)>& emit,
              std::stop_token stop) {
    const auto k = plan.count;
    check_cancelled(stop);
    // Same cursor storage ownership/reservation as the old merge scans;
    // no additional cursor array on the stack.
    std::vector<Scan> scans;
    scans.reserve(k);
    for (std::size_t i = 0; i < k; ++i) {
        auto& scan = scans.emplace_back();
        scan.endpoint = plan.reverse[i] ? 2U : 0U;
        scan.cursor.reset(graph, Triple{0, plan.predicates[i], 0}, plan.reverse[i]);
    }
    for (auto& scan : scans) scan.advance();

    Id lower = std::numeric_limits<Id>::max(), upper = 0;
    for (const auto& scan : scans) {
        const auto key = scan.key();
        if (!key) return;
        lower = std::min(lower, key);
        upper = std::max(upper, key);
    }
    // Same exact first advance predicate and physical proof as prior RMWG.
    // A declined window does not change the cursor or its held row.
    if (upper - lower >= 64) {
        for (auto& scan : scans) {
            const auto key = scan.key();
            if (key && key < upper && upper - key >= 64) {
                check_cancelled(stop);
                if (scan.cursor.try_merge_window(upper, scan.endpoint == 2,
                                                 scan.triple, stop) && !scan.key())
                    return;
            }
        }
    }

    // Complete groups were proved before any cursor setup. The old
    // streamed branch is therefore unreachable for this immutable graph.
    // Only independent leaf IDs are needed, not a copy of each triple.
    std::array<std::vector<Id>, max_inputs> groups;
    Store::Row row(k + 1);
    Id target = 1;
    for (;;) {
        check_cancelled(stop);
        bool converged = true;
        for (auto& scan : scans) {
            while (scan.key() != 0 && scan.key() < target) {
                check_cancelled(stop);
                scan.advance();
            }
            if (scan.key() == 0) return;
            if (scan.key() > target) {
                target = scan.key();
                converged = false;
            }
        }
        if (!converged) continue;

        for (std::size_t i = 0; i < k; ++i) {
            auto& group = groups[i];
            auto& scan = scans[i];
            group.clear();
            while (scan.key() == target) {
                check_cancelled(stop);
                if (group.size() >= plan.group_upper[i] || !scan.leaf())
                    throw std::logic_error("resident merge root group bound invariant");
                group.push_back(scan.leaf());
                scan.advance();
            }
            if (group.empty()) throw std::logic_error("resident merge root convergence invariant");
        }
        // Old choose_pattern chooses the smallest complete group, then
        // bound-count, then first ordinal. Each remaining star pattern has
        // exactly two bound fields (hub/predicate), and distinct leaf slots
        // stay unbound. Thus stable ascending size/ordinal is exact.
        std::array<std::size_t, max_inputs> order{0, 1, 2};
        for (std::size_t i = 1; i < k; ++i) {
            const auto value = order[i];
            auto j = i;
            while (j && groups[value].size() < groups[order[j - 1]].size()) {
                order[j] = order[j - 1];
                --j;
            }
            order[j] = value;
        }
        std::array<std::size_t, max_inputs> indices{};
        std::array<Id, max_inputs + 1> bound{};
        bound[0] = target;
        for (;;) {
            check_cancelled(stop);
            for (std::size_t depth = 0; depth < k; ++depth) {
                const auto input = order[depth];
                bound[input + 1] = groups[input][indices[depth]];
            }
            for (std::size_t i = 0; i <= k; ++i)
                row[i] = graph.term(bound[plan.projection[i]]);
            emit(row);
            // Exact ordered depth-first product, deepest dimension fastest.
            bool more = false;
            for (auto depth = k; depth != 0;) {
                --depth;
                const auto input = order[depth];
                if (++indices[depth] < groups[input].size()) {
                    more = true;
                    break;
                }
                indices[depth] = 0;
            }
            if (!more) break;
        }
        if (target == std::numeric_limits<Id>::max()) return;
        ++target;
    }
}

}  // namespace

bool try_rmw_root_select(const Graph& graph, const Query& query,
                         const std::function<void(const Store::Row&)>& emit,
                         std::stop_token cancellation) {
    const auto plan = root_plan(graph, query, cancellation);
    if (!plan) return false;
    // All false returns precede cursor allocation and user callbacks.
    // No exception or partial output can ever fall through to the generic.
    run_root(graph, *plan, emit, cancellation);
    return true;
}

}  // namespace triplebit::detail
#endif
