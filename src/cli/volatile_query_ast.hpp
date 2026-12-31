#pragma once

#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <triplebit.hpp>

namespace triplebit::detail {

// Private stdin/stdout memory-session worker only. Owns lexical syntax,
// never a graph, graph ID, result, statistics, binding, or query plan.
class VolatileQueryAstMemo {
public:
    static constexpr std::size_t max_key_bytes = 1024;
    static constexpr std::size_t max_retained_logical = 8192;
    static constexpr std::size_t max_patterns = 16, max_projection = 16;
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
    struct Counters {
        std::uint64_t lookups=0,hits=0,parse_attempts=0,admitted=0,evicted=0;
    };
    Counters counters() const noexcept { return counters_; }
    void parsing() noexcept { ++counters_.parse_attempts; }
#endif

    // Exact raw byte equality, no graph-dependent key and no normalization.
    const Query* lookup(std::string_view raw) noexcept {
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
        ++counters_.lookups;
#endif
        if (!ast_ || raw.size() != key_size_ ||
            !std::equal(raw.begin(), raw.end(), key_.begin())) return nullptr;
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
        ++counters_.hits;
#endif
        return &*ast_;
    }
    void clear() noexcept {
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
        if (ast_) ++counters_.evicted;
#endif
        ast_.reset();
        std::fill_n(key_.begin(), key_size_, '\0');
        key_size_ = 0;
    }
    // Evict old storage before a different parse begins. Save at most one
    // new raw key on the stack; a failure never leaves a usable entry.
    void prepare(std::string_view raw) noexcept {
        clear();
        if (raw.empty() || raw.size() > max_key_bytes) return;
        std::copy(raw.begin(), raw.end(), key_.begin());
        key_size_ = raw.size();
    }
    // Called only after successful request execution and timer disarm.
    // Transfer already allocated eligible vectors/strings, no new heap
    // or AST copy. All other members in the retained Query are default.
    void accept(Query&& parsed) noexcept {
        if (!key_size_ || !retained_shape(parsed)) { clear(); return; }
        static_assert(std::is_nothrow_default_constructible_v<Query>);
        static_assert(std::is_nothrow_move_constructible_v<Query>);
        static_assert(std::is_nothrow_move_assignable_v<decltype(Query::patterns)>);
        static_assert(std::is_nothrow_move_assignable_v<decltype(Query::projection)>);
        Query flat;
        flat.patterns = std::move(parsed.patterns);
        flat.projection = std::move(parsed.projection);
        ast_.emplace(std::move(flat));
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
        ++counters_.admitted;
#endif
    }
private:
    static bool retained_shape(const Query& q) noexcept {
        // Flat ordinary SELECT only. Every semantic field not retained
        // must have exactly the value of a default Query.
        if (q.form != Query::Form::Select || q.group || q.distinct || q.limit || q.offset ||
            !q.order.empty() || !q.aggregates.empty() || !q.group_by.empty() ||
            !q.group_expressions.empty() || !q.having.empty() || q.trailing_values ||
            !q.select_expressions.empty() || !q.construct_template.empty() ||
            !q.describe_iris.empty() || q.has_dataset_clause() ||
            q.patterns.empty() || q.patterns.size() > max_patterns ||
            q.projection.empty() || q.projection.size() > max_projection) return false;
        // Conservative retained logical capacity bound, including the
        // fixed raw key, AST object, vector element capacities and owned
        // string capacities (even SSO). Not allocator/RSS accounting.
        std::size_t charge = sizeof(Query) + max_key_bytes;
        if (charge > max_retained_logical) return false;
        const auto vector_cost = [&](std::size_t count, std::size_t bytes) {
            if (count > (max_retained_logical - charge) / bytes) return false;
            charge += count * bytes;
            return true;
        };
        if (!vector_cost(q.patterns.capacity(), sizeof(Query::Pattern)) ||
            !vector_cost(q.projection.capacity(), sizeof(std::string))) return false;
        const auto string_cost = [&](const std::string& s) {
            if (s.capacity() >= max_retained_logical - charge) return false;
            charge += s.capacity() + 1;
            return true;
        };
        for (const auto& p : q.patterns) {
            for (const auto* term : {&p.subject, &p.predicate, &p.object}) {
                if (term->text.empty() || (term->variable && term->text.starts_with('@')) ||
                    (!term->variable && term->text.starts_with("_:")) || !string_cost(term->text)) return false;
            }
        }
        for (const auto& name : q.projection)
            if (name.empty() || name.starts_with('@') || !string_cost(name)) return false;
        return true;
    }

    std::array<char,max_key_bytes> key_{};
    std::size_t key_size_ = 0;
    std::optional<Query> ast_;
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
    Counters counters_;
#endif
};
}
#endif
