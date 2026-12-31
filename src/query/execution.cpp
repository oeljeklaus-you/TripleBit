#include "algebra.hpp"
#include "dataset_merge.hpp"
#include "profile_clock.hpp"
#include "rdf/rdf_value.hpp"
#include "query/parallel/parallel_scan.hpp"
#include "constant_lookup.hpp"
#include "storage/ordered_probe_test.hpp"
#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
#include "bound_repeat_estimate_test.hpp"
#endif
#endif

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <condition_variable>
#include <deque>
#include <iterator>
#include <limits>
#include <mutex>
#include <span>
#include <stdexcept>
#include <type_traits>
#include <unordered_set>

namespace triplebit {
namespace {

using detail::Graph;
using detail::Phase;
using detail::ProfileClock;
using detail::Triple;

void check_cancelled(std::stop_token cancellation) {
    if (cancellation.stop_requested()) throw std::runtime_error("query cancelled");
}

using Operand = detail::JoinOperand;
using Pattern = detail::JoinPattern;

Triple constants(const Pattern& pattern) {
    return {pattern[0].constant, pattern[1].constant, pattern[2].constant};
}

std::uint64_t estimate(const Graph& storage, Triple values) {
    return storage.estimate(values[0], values[1], values[2]);
}

constexpr std::size_t merge_buffer_rows = 4096;

struct CostedPair {
    std::size_t first, second, slot;
    long double rows, cost;
    bool prefer_index;
};

// Remove the two most frequent keys before interpolating the remaining join.
// Exact opposite-side degrees are available in memory and on checkpointed disk
// graphs. WAL-backed disk estimates use the analyzed residual mean instead.
long double joined_rows(const Graph& graph, const Graph::PredicateStats& left, bool left_object,
                        const Graph::PredicateStats& right, bool right_object) {
    const auto& a = left_object ? left.objects : left.subjects;
    const auto& b = right_object ? right.objects : right.subjects;
    const auto opposite = [&](Id key, const Graph::PredicateStats& stats, bool object) -> long double {
        if (graph.has_exact_degrees())
            return graph.estimate(object ? 0 : key, stats.predicate, object ? key : 0);
        const auto& end = object ? stats.objects : stats.subjects;
        return end.distinct > 1 ? static_cast<long double>(stats.rows - end.peak) / (end.distinct - 1) : 0;
    };
    long double rows = 0, l = left.rows - a.peak, r = right.rows - b.peak;
    auto nl = a.distinct - 1, nr = b.distinct - 1;
    if (a.mode == b.mode) {
        rows = static_cast<long double>(a.peak) * b.peak;
    } else {
        const auto at_b = std::min(l, opposite(b.mode, left, left_object));
        const auto at_a = std::min(r, opposite(a.mode, right, right_object));
        rows = at_a * a.peak + at_b * b.peak;
        l -= at_b;
        r -= at_a;
        nl -= at_b > 0;
        nr -= at_a > 0;
    }
    if (nl && nr) rows += l * r / std::max(nl, nr);
    return rows;
}

std::optional<CostedPair> costed_pair(const Graph& graph, const std::vector<Pattern>& patterns) {
    // Bound planning work for long machine-generated BGPs. Constants retain
    // their existing value-specific posting estimates.
    if (!graph.has_statistics() || patterns.size() < 2 || patterns.size() > 32) return {};
    for (const auto& p : patterns) {
        if (p[1].variable || !p[0].variable || !p[2].variable || p[0].slot == p[2].slot ||
            !graph.statistics(p[1].constant)) return {};
    }
    std::optional<CostedPair> best;
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        for (std::size_t j = i + 1; j < patterns.size(); ++j) {
            const auto& a = patterns[i];
            const auto& b = patterns[j];
            const auto common = [&](std::size_t end) { return a[end].slot == b[0].slot || a[end].slot == b[2].slot; };
            if (common(0) == common(2)) continue;  // Need exactly one equijoin key.
            const bool ao = common(2);
            const auto slot = a[ao ? 2 : 0].slot;
            const bool bo = b[2].slot == slot;
            const auto& left = *graph.statistics(a[1].constant);
            const auto& right = *graph.statistics(b[1].constant);
            const auto rows = joined_rows(graph, left, ao, right, bo);
            const auto& le = ao ? left.objects : left.subjects;
            const auto& re = bo ? right.objects : right.subjects;
            const bool reverse = right.rows < left.rows;
            const long double seed = std::min(left.rows, right.rows);
            const auto target_keys = reverse ? le.distinct : re.distinct;
            const auto probes = seed * (1 + std::log2(1.0L + target_keys));
            const auto merge = static_cast<long double>(left.rows) + right.rows;
            const bool oversized = std::max(le.peak, re.peak) > merge_buffer_rows / patterns.size();
            const auto cost = seed + rows;
            if (!best || cost < best->cost)
                best = CostedPair{reverse ? j : i, reverse ? i : j, slot, rows, cost, oversized || probes < merge};
        }
    }
    return best;
}

struct Candidate {
    std::size_t pattern;
    Triple values{};
};

Candidate choose_pattern(const Graph& storage, const std::vector<Pattern>& patterns,
                         const std::vector<bool>& chosen, const std::vector<Id>& bindings,
                         const std::vector<std::vector<Triple>>* groups,
                         std::span<std::optional<std::uint64_t>> base_predicate_rows = {},
                         Graph::DegreeCache* degrees = nullptr) {
    Candidate candidate{patterns.size()};
    auto best = std::numeric_limits<std::uint64_t>::max();
    unsigned best_bound = 0;
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        if (chosen[i]) continue;
        Triple values{};
        unsigned bound = 0;
        for (std::size_t j = 0; j < values.size(); ++j) {
            const auto& operand = patterns[i][j];
            values[j] = operand.variable ? bindings[operand.slot] : operand.constant;
            bound += values[j] != 0;
        }
        std::uint64_t count;
        if (groups) {
            count = (*groups)[i].size();
        } else if (!base_predicate_rows.empty()) {
            auto& base = base_predicate_rows[i];
            if (!base) base = storage.disk_base_predicate_rows(values[1]);
            count = storage.estimate(values[0], values[1], values[2], base, degrees);
        } else {
            count = estimate(storage, values);
        }
        if (count == 0) return {patterns.size()};
        if (candidate.pattern == patterns.size() || count < best ||
            (count == best && bound > best_bound)) {
            candidate = {i, values};
            best = count;
            best_bound = bound;
        }
    }
    return candidate;
}

bool same_variables(const Pattern& pattern, const Triple& triple) {
    for (std::size_t i = 0; i < pattern.size(); ++i) {
        if (!pattern[i].variable) continue;
        for (std::size_t j = 0; j < i; ++j) {
            if (pattern[j].variable && pattern[j].slot == pattern[i].slot &&
                triple[j] != triple[i]) return false;
        }
    }
    return true;
}

struct RowHash {
    std::size_t operator()(const std::pmr::vector<Id>& row) const {
        std::size_t hash = 0;
        for (const auto id : row) {
            hash ^= std::hash<Id>{}(id) + 0x9e3779b9U + (hash << 6) + (hash >> 2);
        }
        return hash;
    }
};

class QueryMemory final : public std::pmr::memory_resource {
public:
    explicit QueryMemory(std::size_t remaining) : remaining_(remaining) {}

private:
    void* do_allocate(std::size_t bytes, std::size_t alignment) override {
        if (bytes > remaining_) throw std::runtime_error("disk query memory budget exceeded");
        auto* result = std::pmr::new_delete_resource()->allocate(bytes, alignment);
        remaining_ -= bytes;
        return result;
    }
    void do_deallocate(void* pointer, std::size_t bytes, std::size_t alignment) override {
        std::pmr::new_delete_resource()->deallocate(pointer, bytes, alignment);
        remaining_ += bytes;
    }
    bool do_is_equal(const std::pmr::memory_resource& other) const noexcept override {
        return this == &other;
    }
    std::size_t remaining_;
};

std::size_t query_memory(const Graph& storage, const Query& query) {
    if (!storage.on_disk()) return std::numeric_limits<std::size_t>::max();
    // Covers fixed query state and one 10 KiB compressed chunk plus restart
    // offsets per active cursor. Variable-sized results use the resource above.
    constexpr std::size_t fixed = 16384;
    constexpr std::size_t pattern_bytes = 16384;
    constexpr std::size_t column_bytes = 128;
    auto remaining = storage.memory_budget() - fixed;
    if (query.patterns.size() > remaining / pattern_bytes) {
        throw std::runtime_error("disk query memory budget exceeded by join state");
    }
    remaining -= query.patterns.size() * pattern_bytes;
    if (query.projection.size() > remaining / column_bytes) {
        throw std::runtime_error("disk query memory budget exceeded by projection");
    }
    return remaining - query.projection.size() * column_bytes;
}

using Domains = std::unordered_map<std::size_t, std::unordered_set<Id>>;

std::optional<std::size_t> merge_key(const std::vector<Pattern>& patterns) {
    // A common S/O variable and fixed predicates make every scan naturally ordered
    // on the join key, including scans where the other endpoint is bound.
    if (patterns.size() > 1 && !patterns.front()[1].variable) {
        for (const auto endpoint : {0U, 2U}) {
            const auto& candidate = patterns.front()[endpoint];
            if (!candidate.variable) continue;
            const auto slot = candidate.slot;
            const auto supports_merge = [&](const Pattern& pattern) {
                return !pattern[1].variable &&
                       ((pattern[0].variable && pattern[0].slot == slot) ||
                        (pattern[2].variable && pattern[2].slot == slot));
            };
            if (std::all_of(patterns.begin(), patterns.end(), supports_merge)) {
                return slot;
            }
        }
    }
    return std::nullopt;
}

bool reduce_domains(const Graph& storage, const std::vector<Pattern>& patterns,
                    std::size_t slot_count, Domains& domains, QueryProfile* profile,
                    std::stop_token cancellation) {
    struct Incident {
        std::size_t pattern, endpoint;
        std::uint64_t estimate;
    };
    std::vector<std::vector<Incident>> incidents(slot_count);
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const auto& pattern = patterns[i];
        const auto count = estimate(storage, constants(pattern));
        if (count == 0) return false;
        for (std::size_t endpoint = 0; endpoint < pattern.size(); ++endpoint) {
            const auto& term = pattern[endpoint];
            if (!term.variable) continue;
            auto& incident = incidents[term.slot];
            if (incident.empty() || incident.back().pattern != i) {
                incident.push_back({i, endpoint, count});
            }
        }
    }
    // Only initialize selective domains. The final join remains streaming,
    // and a fixed budget bounds the extra work and memory of reduction.
    std::vector<std::size_t> shared;
    for (std::size_t slot = 0; slot < incidents.size(); ++slot) {
        auto& incident = incidents[slot];
        if (incident.size() < 2) continue;
        std::stable_sort(incident.begin(), incident.end(), [](const auto& a, const auto& b) {
            return a.estimate < b.estimate;
        });
        shared.push_back(slot);
    }
    std::stable_sort(shared.begin(), shared.end(), [&](auto a, auto b) {
        return incidents[a].front().estimate < incidents[b].front().estimate;
    });
    std::uint64_t scan_budget = 4096;
    std::uint64_t probe_budget = 8192;
    const auto scan_values = [](const Pattern& pattern, std::size_t slot, Id value) {
        Triple values{};
        for (std::size_t i = 0; i < pattern.size(); ++i) {
            const auto& operand = pattern[i];
            values[i] = operand.variable && operand.slot == slot ? value : operand.constant;
        }
        return values;
    };
    const auto matches_domains = [&](const Pattern& pattern, const Triple& triple, std::size_t current) {
        if (!same_variables(pattern, triple)) return false;
        for (std::size_t i = 0; i < pattern.size(); ++i) {
            const auto& operand = pattern[i];
            if (!operand.variable || operand.slot == current) continue;
            const auto domain = domains.find(operand.slot);
            if (domain != domains.end() && !domain->second.contains(triple[i])) return false;
        }
        return true;
    };
    for (const auto slot : shared) {
        check_cancelled(cancellation);
        const auto& incident = incidents[slot];
        const auto& seed = incident.front();
        if (seed.estimate > scan_budget) break;
        scan_budget -= seed.estimate;
        const auto& pattern = patterns[seed.pattern];
        auto& domain = domains[slot];
        Graph::Cursor cursor;
        cursor.reset(storage, scan_values(pattern, slot, 0), false,
                     profile ? &profile->patterns[seed.pattern].reduction : nullptr);
        Triple triple{};
        while (cursor.next(triple)) {
            check_cancelled(cancellation);
            if (matches_domains(pattern, triple, slot)) domain.insert(triple[seed.endpoint]);
        }
        for (auto edge = std::next(incident.begin()); edge != incident.end(); ++edge) {
            if (domain.size() > probe_budget) break;
            probe_budget -= domain.size();
            const auto& adjacent = patterns[edge->pattern];
            std::erase_if(domain, [&](Id candidate) {
                cursor.reset(storage, scan_values(adjacent, slot, candidate), false,
                             profile ? &profile->patterns[edge->pattern].reduction : nullptr);
                while (cursor.next(triple)) {
                    check_cancelled(cancellation);
                    if (matches_domains(adjacent, triple, slot)) return false;
                }
                return true;
            });
        }
        if (domain.empty()) return false;
    }
    return true;
}

using Groups = std::vector<std::vector<Triple>>;
using PatternStats = std::vector<QueryProfile::PatternProfile>;

class JoinState {
public:
    JoinState(const Graph& storage, const std::vector<Pattern>& patterns,
              std::size_t slots, const Domains& domains, PatternStats* stats,
              QueryProfile::Scan* probe = nullptr)
        : bindings(slots), storage_(storage), patterns_(patterns), domains_(domains),
          stats_(stats), probe_(probe), chosen_(patterns.size()), frames_(patterns.size()) {
        // Fixed predicate counts belong to the pinned base snapshot, so the
        // planner can use the same count for every binding in this join.
        // Cache exact base degree lookups within this immutable join.
        // The WAL adjustment and final estimate are still computed on each
        // branch. Bound the auxiliary state; no cache crosses joins.
        if (storage.on_disk() && patterns.size() >= 2 && patterns.size() <= 32 &&
            std::all_of(patterns.begin(), patterns.end(), [](const Pattern& pattern) {
                return !pattern[1].variable && pattern[1].constant != 0;
            })) {
            base_predicate_rows_.resize(patterns.size());
            degrees_.emplace();
        }
    }

    std::vector<Id> bindings;

    template<class Emit>
    bool seed(std::size_t index, const Triple& triple, std::stop_token stop, Emit& emit,
              const Groups* groups = nullptr) {
        auto& root = frames_.front();
        root.pattern = index;
        if (!bind(root, triple)) {
            clear(root);
            return false;
        }
        chosen_[index] = true;
        if (stats_) ++(*stats_)[index].intermediate_rows;
        const bool done = run(emit, groups, stop, 1);
        chosen_[index] = false;
        clear(root);
        return done;
    }

    template<class Emit, class Guard = std::nullptr_t>
    bool run(Emit& emit, const Groups* groups = nullptr, std::stop_token stop = {}, std::size_t first = 0,
             std::optional<std::size_t> first_pattern = {}, Guard guard = nullptr) {
        if (stop.stop_requested()) return true;
        if (frames_.size() - first == 2 && !groups) {
            if (auto done = ordered_pair(emit, stop, first, guard, first_pattern)) return *done;
        }
        if (!start(frames_[first], groups, first_pattern)) return false;
        auto depth = first;
        while (!stop.stop_requested()) {
            auto& frame = frames_[depth];
            clear(frame);
            Triple triple{};
            if (!next(frame, groups, triple)) {
                chosen_[frame.pattern] = false;
                if (depth == first) return false;
                --depth;
                continue;
            }
            if (!bind(frame, triple)) continue;
            if constexpr (!std::is_same_v<Guard, std::nullptr_t>) {
                if (!guard(bindings, std::span(frame.introduced).first(frame.introduced_count))) continue;
            }
            if (depth + 1 == frames_.size()) {
                if (emit()) return true;
            } else {
                if (frame.stats) ++frame.stats->intermediate_rows;
                if (depth + 3 == frames_.size() && !groups) {
                    if (auto done = ordered_pair(emit, stop, depth + 1, guard)) {
                        if (*done) return true;
                        continue;
                    }
                }
                if (start(frames_[depth + 1], groups)) ++depth;
            }
        }
        return true;
    }

private:
    struct Frame {
        Graph::Cursor cursor;
        QueryProfile::PatternProfile* stats = nullptr;
        std::size_t pattern = 0;
        std::size_t next_row = 0;
        std::array<std::size_t, 3> introduced{};
        std::size_t introduced_count = 0;
    };

    // A broad final two-pattern star/chain can stream one ordered seed
    // through exact monotone target probes instead of replanning and
    // opening a random point cursor for every seed. This is narrowly
    // eligible on immutable disk bases; WAL overlays retain the original
    // order and indexed join. Both existing frames are reused, not buffered.
    template<class Emit, class Guard>
    std::optional<bool> ordered_pair(Emit& emit, std::stop_token stop, std::size_t first,
                                    Guard& guard, std::optional<std::size_t> forced = {}) {
        if (base_predicate_rows_.empty() || !storage_.has_exact_degrees() || !domains_.empty())
            return {};
        std::array<std::size_t,2> remaining{};
        std::size_t count = 0;
        for (std::size_t i = 0; i < patterns_.size(); ++i) {
            if (!chosen_[i]) {
                if (count == remaining.size()) return {};
                remaining[count++] = i;
            }
        }
        if (count != 2) return {};
        struct OrderedPair {
            std::size_t left, right, key_slot, right_key_pos;
            Triple left_values;
        };
        const auto eligible = [&](std::size_t a, std::size_t b) -> std::optional<OrderedPair> {
            const auto& left = patterns_[a];
            const auto& right = patterns_[b];
            Triple values{};
            for (std::size_t i=0; i<values.size(); ++i)
                values[i] = left[i].variable ? bindings[left[i].slot] : left[i].constant;
            // Opposite endpoint must already be bound, so every returned
            // triple has a unique shared-key ID in ascending index order.
            if ((values[0] == 0) == (values[2] == 0) || !values[1]) return {};
            const auto key_pos = values[0] == 0 ? 0U : 2U;
            if (!left[key_pos].variable || !right[0].variable || !right[2].variable ||
                right[0].slot == right[2].slot || bindings[right[0].slot] ||
                bindings[right[2].slot]) return {};
            const auto key_slot = left[key_pos].slot;
            if (right[0].slot != key_slot && right[2].slot != key_slot) return {};
            return OrderedPair{a,b,key_slot,right[2].slot == key_slot ? 2U : 0U,values};
        };
        auto candidate = eligible(remaining[0], remaining[1]);
        if (!candidate) candidate = eligible(remaining[1], remaining[0]);
        if (!candidate || (forced && *forced != candidate->left)) return {};
        const auto [a,b,key_slot,right_key_pos,left_values] = *candidate;
        const auto target_predicate = patterns_[b][1].constant;
        // Same exact estimates and tie-break as choose_pattern when these
        // two patterns remain: the seed has two bound fields, target only
        // one. Avoid altering selective probes or choosing a new seed.
        const auto rows = [&](std::size_t i, Triple v) {
            auto& base = base_predicate_rows_[i];
            if (!base) base = storage_.disk_base_predicate_rows(v[1]);
            return storage_.estimate(v[0], v[1], v[2], base, degrees_ ? &*degrees_ : nullptr);
        };
        const auto seed_rows = rows(a,left_values);
        // Keep the existing selective index path below one full chunk;
        // the measured reference candidate sets contain 1024–3472 keys.
        if (seed_rows < 1024 || seed_rows > rows(b,{0,target_predicate,0})) return {};

        detail::observe_ordered_probe(detail::OrderedProbeStage::Pair);
        auto& left = frames_[first];
        auto& right = frames_[first+1];
        left.pattern = a;
        right.pattern = b;
        left.stats = stats_ ? &(*stats_)[a] : nullptr;
        right.stats = stats_ ? &(*stats_)[b] : nullptr;
        const auto accepted = [&](const Frame& frame) {
            if constexpr (!std::is_same_v<Guard,std::nullptr_t>)
                return guard(bindings, std::span(frame.introduced).first(frame.introduced_count));
            else return true;
        };
        left.cursor.reset(storage_, left_values, false, left.stats ? &left.stats->probe : probe_,
                          degrees_ ? &*degrees_ : nullptr);
        Graph::Cursor::OrderedProbe seek;
        while (!stop.stop_requested()) {
            clear(left);
            Triple seed{};
            if (!left.cursor.next(seed)) break;
            if (!bind(left,seed) || !accepted(left)) continue;
            if (left.stats) ++left.stats->intermediate_rows;
            if (!seek.initialized)
                right.cursor.reset(storage_, {0,target_predicate,0}, right_key_pos == 2,
                                   right.stats ? &right.stats->probe : probe_);
            detail::observe_ordered_probe(detail::OrderedProbeStage::Key);
            right.cursor.seek_ordered_key(seek,bindings[key_slot]);
            while (!stop.stop_requested()) {
                clear(right);
                Triple target{};
                if (!right.cursor.next(target)) break;
                if (!bind(right,target) || !accepted(right)) continue;
                if (emit()) {
                    clear(right);
                    clear(left);
                    return true;
                }
            }
            clear(right);
        }
        clear(left);
        return stop.stop_requested();
    }

    bool start(Frame& frame, const Groups* groups, std::optional<std::size_t> first = {}) {
        const auto [index, values] = first
            ? Candidate{*first, constants(patterns_[*first])}
            : choose_pattern(storage_, patterns_, chosen_, bindings, groups, base_predicate_rows_,
                             degrees_ ? &*degrees_ : nullptr);
        if (index == patterns_.size()) return false;
        frame.pattern = index;
        frame.stats = stats_ ? &(*stats_)[index] : nullptr;
        if (!groups) frame.cursor.reset(storage_, values, false, frame.stats ? &frame.stats->probe : probe_,
                                        degrees_ ? &*degrees_ : nullptr);
        else if (frame.stats) ++frame.stats->group_opens;
        frame.next_row = 0;
        chosen_[index] = true;
        return true;
    }

    bool next(Frame& frame, const Groups* groups, Triple& triple) {
        if (!groups) return frame.cursor.next(triple);
        const auto& rows = (*groups)[frame.pattern];
        if (frame.next_row == rows.size()) return false;
        triple = rows[frame.next_row++];
        if (frame.stats) ++frame.stats->group_rows;
        return true;
    }

    bool bind(Frame& frame, const Triple& triple) {
        for (std::size_t i = 0; i < triple.size(); ++i) {
            const auto& term = patterns_[frame.pattern][i];
            if (!term.variable) continue;
            auto& value = bindings[term.slot];
            if (value != 0) {
                if (value != triple[i]) return false;
                continue;
            }
            const auto domain = domains_.find(term.slot);
            if (domain != domains_.end() && !domain->second.contains(triple[i])) return false;
            value = triple[i];
            frame.introduced[frame.introduced_count++] = term.slot;
        }
        return true;
    }

    void clear(Frame& frame) {
        while (frame.introduced_count != 0) bindings[frame.introduced[--frame.introduced_count]] = 0;
    }

    const Graph& storage_;
    const std::vector<Pattern>& patterns_;
    const Domains& domains_;
    PatternStats* stats_;
    QueryProfile::Scan* probe_;
    std::vector<bool> chosen_;
    std::vector<Frame> frames_;
    std::vector<std::optional<std::uint64_t>> base_predicate_rows_;
    std::optional<Graph::DegreeCache> degrees_;
};

#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
enum class BreReductionStatus { Empty, Complete, Partial };
struct BreReduction {
    BreReductionStatus status;
    bool branchy;
};

bool bre_shape(const Graph& storage, const std::vector<Pattern>& patterns) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    // This initial implementation cannot prove actual alternate posting ownership.
    (void)storage;
    (void)patterns;
    return false;
#else
    if (storage.on_disk() || storage.has_statistics() || patterns.size() < 4 ||
        patterns.size() > 32) return false;
    return std::all_of(patterns.begin(), patterns.end(), [](const Pattern& p) {
        return !p[1].variable && p[1].constant != 0 && p[0].variable &&
               p[2].variable && p[0].slot != p[2].slot;
    });
#endif
}

BreReduction bre_reduce_domains(const Graph& storage, const std::vector<Pattern>& patterns,
                    std::size_t slot_count, Domains& domains, QueryProfile* profile,
                    std::stop_token cancellation) {
    struct Incident {
        std::size_t pattern, endpoint;
        std::uint64_t estimate;
    };
    std::vector<std::vector<Incident>> incidents(slot_count);
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const auto& pattern = patterns[i];
        const auto count = estimate(storage, constants(pattern));
        if (count == 0) return {BreReductionStatus::Empty, false};
        for (std::size_t endpoint = 0; endpoint < pattern.size(); ++endpoint) {
            const auto& term = pattern[endpoint];
            if (!term.variable) continue;
            auto& incident = incidents[term.slot];
            if (incident.empty() || incident.back().pattern != i) {
                incident.push_back({i, endpoint, count});
            }
        }
    }
    // Only initialize selective domains. The final join remains streaming,
    // and a fixed budget bounds the extra work and memory of reduction.
    std::vector<std::size_t> shared;
    bool branchy = false, complete = true;
    for (std::size_t slot = 0; slot < incidents.size(); ++slot) {
        auto& incident = incidents[slot];
        if (incident.size() < 2) continue;
        branchy = branchy || incident.size() >= 3;
        std::stable_sort(incident.begin(), incident.end(), [](const auto& a, const auto& b) {
            return a.estimate < b.estimate;
        });
        shared.push_back(slot);
    }
    std::stable_sort(shared.begin(), shared.end(), [&](auto a, auto b) {
        return incidents[a].front().estimate < incidents[b].front().estimate;
    });
    std::uint64_t scan_budget = 4096;
    std::uint64_t probe_budget = 8192;
    const auto scan_values = [](const Pattern& pattern, std::size_t slot, Id value) {
        Triple values{};
        for (std::size_t i = 0; i < pattern.size(); ++i) {
            const auto& operand = pattern[i];
            values[i] = operand.variable && operand.slot == slot ? value : operand.constant;
        }
        return values;
    };
    const auto matches_domains = [&](const Pattern& pattern, const Triple& triple, std::size_t current) {
        if (!same_variables(pattern, triple)) return false;
        for (std::size_t i = 0; i < pattern.size(); ++i) {
            const auto& operand = pattern[i];
            if (!operand.variable || operand.slot == current) continue;
            const auto domain = domains.find(operand.slot);
            if (domain != domains.end() && !domain->second.contains(triple[i])) return false;
        }
        return true;
    };
    for (const auto slot : shared) {
        check_cancelled(cancellation);
        const auto& incident = incidents[slot];
        const auto& seed = incident.front();
        if (seed.estimate > scan_budget) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
            ++detail::bre_counters.scan_budget_skips;
#endif
            complete = false; break;
        }
        scan_budget -= seed.estimate;
        const auto& pattern = patterns[seed.pattern];
        auto& domain = domains[slot];
        Graph::Cursor cursor;
        cursor.reset(storage, scan_values(pattern, slot, 0), false,
                     profile ? &profile->patterns[seed.pattern].reduction : nullptr);
        Triple triple{};
        while (cursor.next(triple)) {
            check_cancelled(cancellation);
            if (matches_domains(pattern, triple, slot)) domain.insert(triple[seed.endpoint]);
        }
        for (auto edge = std::next(incident.begin()); edge != incident.end(); ++edge) {
            if (domain.size() > probe_budget) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
                ++detail::bre_counters.probe_budget_skips;
#endif
                complete = false; break;
            }
            probe_budget -= domain.size();
            const auto& adjacent = patterns[edge->pattern];
            std::erase_if(domain, [&](Id candidate) {
                cursor.reset(storage, scan_values(adjacent, slot, candidate), false,
                             profile ? &profile->patterns[edge->pattern].reduction : nullptr);
                while (cursor.next(triple)) {
                    check_cancelled(cancellation);
                    if (matches_domains(adjacent, triple, slot)) return false;
                }
                return true;
            });
        }
        if (domain.empty()) return {BreReductionStatus::Empty, branchy};
    }
    return {complete ? BreReductionStatus::Complete : BreReductionStatus::Partial, branchy};
}

struct BreEntry {
    std::uint64_t estimate;
    Id subject, object;
};
struct BreCache {
    std::array<BreEntry, 32> entries;
    std::uint32_t valid = 0;
};
static_assert(sizeof(Id) == 4);
static_assert(sizeof(BreEntry) == 16);
static_assert(sizeof(BreCache) <= 528);

// Only a complete, branchy, natural resident serial reduction enters here.
// Separate frames and chooser preserve ordinary JoinState signatures/layout.
class BreJoinState {
public:
    BreJoinState(const Graph& storage, const std::vector<Pattern>& patterns,
                 std::size_t slots, const Domains& domains)
        : bindings(slots), storage_(storage), patterns_(patterns), domains_(domains),
          chosen_(patterns.size()), frames_(patterns.size()) {}

    std::vector<Id> bindings;

    template<class Emit>
    bool run(Emit& emit, std::stop_token stop) {
        if (stop.stop_requested()) return true;
        if (!start(frames_.front())) return false;
        std::size_t depth = 0;
        while (!stop.stop_requested()) {
            auto& frame = frames_[depth];
            clear(frame);
            Triple triple{};
            if (!frame.cursor.next(triple)) {
                chosen_[frame.pattern] = false;
                if (depth == 0) return false;
                --depth;
                continue;
            }
            if (!bind(frame, triple)) continue;
            if (depth + 1 == frames_.size()) {
                if (emit()) return true;
            } else if (start(frames_[depth + 1])) {
                ++depth;
            }
        }
        return true;
    }

private:
    struct Frame {
        Graph::Cursor cursor;
        std::size_t pattern = 0;
        std::array<std::size_t, 3> introduced{};
        std::size_t introduced_count = 0;
    };

    Candidate choose() {
        Candidate candidate{patterns_.size()};
        auto best = std::numeric_limits<std::uint64_t>::max();
        unsigned best_bound = 0;
        for (std::size_t i = 0; i < patterns_.size(); ++i) {
            if (chosen_[i]) continue;
            Triple values{};
            unsigned bound = 0;
            for (std::size_t j = 0; j < values.size(); ++j) {
                const auto& operand = patterns_[i][j];
                values[j] = operand.variable ? bindings[operand.slot] : operand.constant;
                bound += values[j] != 0;
            }
            std::uint64_t count;
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
            ++detail::bre_counters.candidates;
#endif
            if (!values[0] && !values[2]) {
                count = estimate(storage_, values);
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
                ++detail::bre_counters.unbound;
#endif
            } else {
                const auto mask = std::uint32_t{1} << i;
                auto& entry = cache_.entries[i];
                if ((cache_.valid & mask) && entry.subject == values[0] &&
                    entry.object == values[2]) {
                    count = entry.estimate;
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
                    ++detail::bre_counters.hits;
                    if (count == 0) ++detail::bre_counters.zero_hits;
                    if (count != estimate(storage_, values))
                        throw std::logic_error("BRE exact key estimator mismatch");
#endif
                } else {
                    count = estimate(storage_, values);
                    entry = {count, values[0], values[2]};
                    cache_.valid |= mask;
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
                    ++detail::bre_counters.misses;
#endif
                }
            }
            if (count == 0) return {patterns_.size()};
            if (candidate.pattern == patterns_.size() || count < best ||
                (count == best && bound > best_bound)) {
                candidate = {i, values};
                best = count;
                best_bound = bound;
            }
        }
        return candidate;
    }

    bool start(Frame& frame) {
        const auto [index, values] = choose();
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
        const auto expected = choose_pattern(storage_, patterns_, chosen_, bindings, nullptr);
        if (index != expected.pattern || values != expected.values)
            throw std::logic_error("BRE exact dynamic chooser mismatch");
        ++detail::bre_counters.oracle_choices;
#endif
        if (index == patterns_.size()) return false;
        frame.pattern = index;
        frame.cursor.reset(storage_, values, false);
        chosen_[index] = true;
        return true;
    }

    bool bind(Frame& frame, const Triple& triple) {
        for (std::size_t i = 0; i < triple.size(); ++i) {
            const auto& term = patterns_[frame.pattern][i];
            if (!term.variable) continue;
            auto& value = bindings[term.slot];
            if (value != 0) {
                if (value != triple[i]) return false;
                continue;
            }
            const auto domain = domains_.find(term.slot);
            if (domain != domains_.end() && !domain->second.contains(triple[i])) return false;
            value = triple[i];
            frame.introduced[frame.introduced_count++] = term.slot;
        }
        return true;
    }

    void clear(Frame& frame) {
        while (frame.introduced_count != 0) bindings[frame.introduced[--frame.introduced_count]] = 0;
    }

    const Graph& storage_;
    const std::vector<Pattern>& patterns_;
    const Domains& domains_;
    std::vector<bool> chosen_;
    std::vector<Frame> frames_;
    BreCache cache_;
};

#endif
constexpr std::size_t join_seed_batch = 32;
constexpr std::size_t join_buffer_bytes = 2 * 1024 * 1024;

void join_parallel(const Graph& storage, const std::vector<Pattern>& patterns, std::size_t slots,
                   Candidate seed, const std::vector<std::size_t>& projection, std::size_t result_rows,
                   detail::QueryWorkers& workers, QueryProfile* profile,
                   const std::function<bool(std::span<const Id>)>& consume, std::stop_token cancellation) {
    struct Batch {
        std::vector<Id> ids;
        std::size_t rows = 0;
    };
    struct WorkerStats {
        PatternStats patterns;
        std::uint64_t batches = 0;
        std::uint64_t seeds = 0;
        std::uint64_t solutions = 0;
    };
    std::vector<WorkerStats> stats(profile ? workers.size() : 0);
    for (auto& worker : stats) worker.patterns.resize(patterns.size());
    Graph::Cursor input;
    input.reset(storage, seed.values, false, profile ? &profile->patterns[seed.pattern].probe : nullptr);
    std::mutex input_mutex;
    bool exhausted = false;
    std::mutex output_mutex;
    std::condition_variable_any output_ready;
    std::deque<Batch> output;
    std::exception_ptr failure;
    auto active = workers.size();
    const Domains no_domains;
    const auto publish = [&](Batch& batch, std::stop_token stop) {
        std::unique_lock lock(output_mutex);
        if (!output_ready.wait(lock, stop, [&] { return output.size() < workers.size(); }) ||
            stop.stop_requested()) return false;
        output.push_back(std::move(batch));
        lock.unlock();
        output_ready.notify_all();
        batch = {};
        return true;
    };
    workers.run([&](std::size_t index, std::stop_token stop) {
        try {
            auto* local = profile ? &stats[index] : nullptr;
            JoinState state(storage, patterns, slots, no_domains, local ? &local->patterns : nullptr);
            std::array<Triple, join_seed_batch> seeds;
            Batch batch;
            const auto emit = [&] {
                if (batch.rows == 0) batch.ids.reserve(result_rows * projection.size());
                for (const auto slot : projection) batch.ids.push_back(state.bindings[slot]);
                if (local) ++local->solutions;
                return ++batch.rows == result_rows && !publish(batch, stop);
            };
            while (!stop.stop_requested()) {
                std::size_t count = 0;
                {
                    std::lock_guard lock(input_mutex);
                    if (!exhausted) {
                        while (count < seeds.size() && input.next(seeds[count])) ++count;
                        exhausted = count < seeds.size();
                    }
                }
                if (count == 0) break;
                if (local) {
                    ++local->batches;
                    local->seeds += count;
                }
                for (std::size_t row = 0; row < count && !stop.stop_requested(); ++row) {
                    if (state.seed(seed.pattern, seeds[row], stop, emit)) break;
                }
            }
            if (batch.rows != 0 && !stop.stop_requested()) publish(batch, stop);
        } catch (...) {
            std::lock_guard lock(output_mutex);
            if (!failure) failure = std::current_exception();
        }
        {
            std::lock_guard lock(output_mutex);
            --active;
        }
        output_ready.notify_all();
    }, [&](std::stop_token stop) {
        for (;;) {
            Batch batch;
            {
                std::unique_lock lock(output_mutex);
                if (!output_ready.wait(lock, stop, [&] { return failure || !output.empty() || active == 0; }) ||
                    stop.stop_requested()) return;
                if (failure) std::rethrow_exception(failure);
                if (output.empty()) break;
                batch = std::move(output.front());
                output.pop_front();
            }
            output_ready.notify_all();
            auto values = std::span<const Id>(batch.ids);
            for (std::size_t i = 0; i < batch.rows; ++i) {
                if (consume(values.first(projection.size()))) return;
                values = values.subspan(projection.size());
            }
        }
    }, cancellation);
    // Cancellation can leave workers finishing a probe or unwinding an error.
    if (failure) std::rethrow_exception(failure);
    if (!profile) return;
    for (const auto& local : stats) {
        if (local.batches != 0) ++profile->join_active_workers;
        profile->join_batches += local.batches;
        profile->join_seed_rows += local.seeds;
        profile->join_produced_rows += local.solutions;
        for (std::size_t i = 0; i < local.patterns.size(); ++i) {
            auto& probe = profile->patterns[i].probe;
            const auto& extra = local.patterns[i].probe;
            probe.opens += extra.opens;
            probe.rows += extra.rows;
            probe.chunks += extra.chunks;
            probe.decoded_bytes += extra.decoded_bytes;
            profile->patterns[i].intermediate_rows += local.patterns[i].intermediate_rows;
        }
    }
}

void execute_query(const Graph& storage, const Query& query,
                   const detail::RowConsumer& emit, std::size_t workers = 1,
                   QueryPlan* plan = nullptr, QueryProfile* profile = nullptr,
                   std::stop_token cancellation = {}, std::optional<Store::JoinAlgorithm> algorithm = {},
#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
                   bool operator_details = false, bool bre_natural_select = false) {
#else
                   bool operator_details = false) {
#endif
    check_cancelled(cancellation);
    if (algorithm && query.patterns.size() < 2) throw std::invalid_argument("join profiling requires at least two basic patterns");
    if (query.has_dataset_clause()) throw std::invalid_argument("FROM requires a Dataset with registered graph IRIs");
    if (query.returns_graph() || query.group || !query.order.empty() ||
        !query.aggregates.empty() || !query.group_by.empty() ||
        !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values || !query.select_expressions.empty() ||
        (storage.on_disk() && query.distinct && query.form == Query::Form::Select)) {
        if (algorithm) throw std::invalid_argument("join profiling requires a basic graph pattern");
        detail::execute_algebra(storage, query, [&](const auto& row) { emit(row); }, plan, profile,
                                cancellation, {}, 0, workers, operator_details);
        return;
    }
    ProfileClock clock(profile);
    auto planning = clock.measure(Phase::Planning);
    QueryMemory memory(query_memory(storage, query));
    std::vector<Pattern> patterns;
    patterns.reserve(query.patterns.size());
    std::unordered_map<std::string_view, std::size_t> slots;
    detail::ConstantLookup lookups;
    const bool reuse_constants = storage.on_disk() && query.patterns.size() > 1;
    const auto constant_id = [&](std::string_view key) {
        return lookups.get(key, reuse_constants, [&](std::string_view term) { return storage.lookup(term); });
    };
    bool missing_constant = false;
    for (const auto& source : query.patterns) {
        check_cancelled(cancellation);
        Pattern pattern{};
        const std::array terms{&source.subject, &source.predicate, &source.object};
        for (std::size_t i = 0; i < terms.size(); ++i) {
            const auto& term = *terms[i];
            if (term.variable) {
                const auto found = slots.try_emplace(term.text, slots.size()).first;
                pattern[i] = {found->second, 0, true};
            } else if (const auto found = constant_id(term.text); found != 0) {
                pattern[i] = {0, found, false};
            } else {
                missing_constant = true;
            }
        }
        patterns.push_back(pattern);
    }

    std::vector<std::size_t> projection;
    for (const auto& name : query.projection) {
        const auto found = slots.find(name);
        if (found == slots.end()) throw std::invalid_argument("unbound projected variable ?" + name);
        projection.push_back(found->second);
    }
    using Strategy = QueryPlan::Strategy;
    const bool existence_only = query.form == Query::Form::Ask;
    const bool skipped = missing_constant || query.limit == 0;
    const auto window = detail::row_window(query);
    const auto pair = skipped ? std::nullopt : costed_pair(storage, patterns);
    const auto hub = skipped || storage.on_disk() ? std::nullopt : merge_key(patterns);
    auto strategy = Strategy::Empty;
    std::size_t selected_workers = skipped ? 0 : 1;
    if (!skipped && patterns.empty()) {
        strategy = Strategy::Identity;
    } else if (!skipped && patterns.size() == 1) {
        strategy = Strategy::SerialScan;
        const auto& [subject, predicate, object] = patterns.front();
        const auto independent = subject.variable && object.variable && subject.slot != object.slot &&
            (!predicate.variable || (predicate.slot != subject.slot && predicate.slot != object.slot));
        if (!storage.on_disk() && !existence_only && workers > 1 && independent &&
            (!window || *window >= 1024)) {
            selected_workers = detail::scan_worker_count(storage, predicate.constant, workers);
            if (selected_workers > 1) strategy = Strategy::ParallelScan;
        }
    } else if (hub) {
        auto smallest = std::numeric_limits<std::uint64_t>::max();
        std::uint64_t largest = 0;
        for (const auto& pattern : patterns) {
            const auto count = estimate(storage, constants(pattern));
            smallest = std::min(smallest, count);
            largest = std::max(largest, count);
        }
        if (smallest == 0) selected_workers = 0;
        else {
            const bool indexed = pair && patterns.size() == 2 ? pair->prefer_index : largest / smallest >= 16;
            strategy = indexed ? Strategy::IndexedJoin : Strategy::MergeJoin;
        }
    } else if (!skipped) {
        strategy = storage.on_disk() ? Strategy::IndexedJoin : Strategy::SemiJoin;
    }

    if (algorithm) {
        if (storage.on_disk() && *algorithm != Store::JoinAlgorithm::Indexed)
            throw std::invalid_argument("bounded readers support indexed join profiling");
        if (*algorithm == Store::JoinAlgorithm::Merge && !merge_key(patterns))
            throw std::invalid_argument("merge profiling requires an ordered endpoint shared by every pattern");
        if (strategy != Strategy::Empty) {
            switch (*algorithm) {
                case Store::JoinAlgorithm::Indexed: strategy = Strategy::IndexedJoin; break;
                case Store::JoinAlgorithm::Merge: strategy = Strategy::MergeJoin; break;
                case Store::JoinAlgorithm::Candidate: strategy = Strategy::SemiJoin; break;
            }
        }
    }
    const auto seed = [&] {
        if (pair) return Candidate{pair->first, constants(patterns[pair->first])};
        if (strategy == Strategy::Empty || strategy == Strategy::Identity ||
            (!plan && (storage.on_disk() || workers < 2 || patterns.size() < 2))) {
            return Candidate{patterns.size()};
        }
        return choose_pattern(storage, patterns, std::vector<bool>(patterns.size()),
                              std::vector<Id>(slots.size()), nullptr);
    }();
    const auto serial_strategy = strategy == Strategy::ParallelScan ? Strategy::SerialScan : strategy;
    const auto row_bytes = std::max<std::size_t>(1, projection.size()) * sizeof(Id);
    if (!storage.on_disk() && workers > 1 && patterns.size() > 1 && seed.pattern != patterns.size() &&
        estimate(storage, seed.values) >= 4096 && row_bytes <= join_buffer_bytes / 5) {
        const auto fit = (join_buffer_bytes / row_bytes - 1) / 2;
        selected_workers = std::min({workers, detail::query_worker_limit(), fit});
        if (selected_workers > 1) strategy = Strategy::ParallelJoin;
    }
    const bool explain_only = plan && !profile;
    if (strategy == Strategy::ParallelScan) {
        selected_workers = std::min(selected_workers, detail::query_worker_limit());
        if (selected_workers < 2) strategy = serial_strategy;
    }
    detail::QueryWorkers reservation(explain_only ? 0 : selected_workers);
    const auto runtime_strategy = selected_workers > 1 && reservation.size() == 0 ? serial_strategy : strategy;
    const auto object_hub = [&](const Pattern& pattern) {
        return hub && (!pattern[0].variable || pattern[0].slot != *hub);
    };
    if (plan) {
        plan->strategy = strategy;
        if (pair) {
            constexpr auto maximum = std::numeric_limits<std::uint64_t>::max();
            const auto rounded = std::round(pair->rows);
            plan->estimated_join = QueryPlan::JoinEstimate{pair->first, pair->second,
                rounded >= maximum ? maximum : static_cast<std::uint64_t>(rounded)};
        }
        plan->workers = selected_workers;
        if (strategy == Strategy::SerialScan) plan->operators.emplace_back("column-scan");
        plan->patterns.reserve(patterns.size());
        for (const auto& pattern : patterns) {
            const auto missing = std::any_of(pattern.begin(), pattern.end(), [](const Operand& operand) {
                return !operand.variable && operand.constant == 0;
            });
            QueryPlan::PatternPlan scan;
            if (!missing) {
                const auto values = constants(pattern);
                Graph::Cursor cursor;
                cursor.reset(storage, values, strategy == Strategy::MergeJoin && object_hub(pattern));
                scan = std::move(cursor).describe();
                scan.estimated_rows = estimate(storage, values);
            }
            if (const auto* stats = storage.statistics(pattern[1].constant)) {
                scan.subjects = QueryPlan::PatternPlan::EndpointStats{stats->subjects.distinct, stats->subjects.peak};
                scan.objects = QueryPlan::PatternPlan::EndpointStats{stats->objects.distinct, stats->objects.peak};
            }
            plan->patterns.push_back(scan);
        }
        if (seed.pattern != patterns.size() && strategy != Strategy::MergeJoin) plan->first_pattern = seed.pattern;
        if (query.offset) plan->operators.emplace_back("offset");
        if (!profile) return;
    }
    if (profile) {
        profile->actual_strategy = runtime_strategy;
        profile->workers = selected_workers > 1 ? std::max(std::size_t{1}, reservation.size()) : selected_workers;
        profile->patterns.resize(patterns.size());
    }
    planning.finish();
    if (strategy == Strategy::Empty) return;

    Store::Row row(projection.size());
    std::pmr::vector<Id> projected(projection.size(), &memory);
    std::pmr::unordered_set<std::pmr::vector<Id>, RowHash> seen(&memory);
    std::pmr::vector<std::pmr::string> lexical(&memory);
    if (storage.on_disk()) lexical.resize(projection.size());
    auto remaining = query.limit;
    auto offset = query.offset;
    const auto output_ids = [&](std::span<const Id> ids) {
        auto project = clock.measure(Phase::Project);
        check_cancelled(cancellation);
        if (profile) ++profile->solutions;
        if (query.distinct && !existence_only) {
            auto distinct = clock.measure(Phase::Distinct);
            std::copy(ids.begin(), ids.end(), projected.begin());
            if (!seen.insert(projected).second) return false;
        }
        if (offset != 0) {
            --offset;
            if (profile) ++profile->offset_rows;
            return false;
        }
        if (existence_only) {
            if (profile) ++profile->output_rows;
            auto output = clock.measure(Phase::Output);
            emit(row);
            return true;
        }
        if (profile) ++profile->output_rows;
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (storage.on_disk()) {
                storage.read_term(ids[i], lexical[i]);
                row[i] = lexical[i];
            } else {
                row[i] = storage.term(ids[i]);
            }
        }
        auto output = clock.measure(Phase::Output);
        return emit(row) || (remaining && --*remaining == 0);
    };

    if (patterns.empty()) {
        output_ids({});
        return;
    }
    if (runtime_strategy == Strategy::SerialScan) {
        const auto& pattern = patterns.front();
        std::array<unsigned, 3> slot_column{};
        std::array<std::pair<unsigned, unsigned>, 2> equalities{};
        std::size_t filters = 0;
        for (unsigned col = 0; col < pattern.size(); ++col) {
            if (!pattern[col].variable) continue;
            slot_column[pattern[col].slot] = col;
            for (unsigned other = 0; other < col; ++other) {
                if (pattern[other].variable && pattern[other].slot == pattern[col].slot) {
                    equalities[filters++] = {other, col};
                    break;
                }
            }
        }
        Graph::Cursor cursor;
        cursor.reset(storage, constants(pattern), false, profile ? &profile->patterns.front().probe : nullptr);
        Graph::Cursor::Batch batch;
        std::vector<Id> ids(projection.size());
        for (;;) {
            check_cancelled(cancellation);
            auto cap = batch.capacity;
            if (existence_only) cap = 1;
            else if (remaining && *remaining < cap && offset < cap)
                cap = std::min<std::uint64_t>(cap, *remaining + offset);
            {
                auto scan = clock.measure(Phase::Scan);
                if (!cursor.next_batch(batch, cap)) return;
            }
            if (filters) {
                auto work = clock.measure(Phase::Filter);
                for (std::size_t i = 0; i < filters; ++i)
                    batch.equal_columns(equalities[i].first, equalities[i].second);
            }
            if (profile) {
                ++profile->column_batches;
                profile->column_input_rows += batch.size;
                profile->column_selected_rows += std::popcount(batch.selected);
            }
            for (auto mask = batch.selected; mask; mask &= mask - 1) {
                const auto row = std::countr_zero(mask);
                for (std::size_t i = 0; i < projection.size(); ++i) ids[i] = batch.columns[slot_column[projection[i]]][row];
                if (output_ids(ids)) return;
            }
        }
    }
    if (runtime_strategy == Strategy::ParallelJoin) {
        auto work = clock.measure(Phase::Join);
        const auto capacity = join_buffer_bytes / (row_bytes * (2 * reservation.size() + 1));
        const auto target = existence_only ? 1 : std::min<std::uint64_t>(128, window.value_or(128));
        const auto batch_rows = std::min<std::size_t>(capacity, target);
        join_parallel(storage, patterns, slots.size(), seed, projection, batch_rows,
                      reservation, profile, output_ids, cancellation);
        return;
    }

    Domains domains;
#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
    bool bre_reduced = false;
    // Dataset::select's no-dataset-clause default Store route intentionally
    // shares this direct natural provenance; algebra execute_basic does not.
    if (bre_natural_select && workers == 1 && runtime_strategy == Strategy::SemiJoin &&
        !pair && !hub && !plan && !profile && !algorithm && !operator_details &&
        query.form == Query::Form::Select && !query.distinct && !query.limit && !query.offset &&
        bre_shape(storage, patterns)) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
        ++detail::bre_counters.reductions;
#endif
        const auto reduced = [&] {
            auto work = clock.measure(Phase::Reduction);
            return bre_reduce_domains(storage, patterns, slots.size(), domains, nullptr, cancellation);
        }();
        bre_reduced = true;
        if (reduced.status == BreReductionStatus::Empty) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
            ++detail::bre_counters.empty;
#endif
            return;
        }
        if (reduced.status == BreReductionStatus::Complete && reduced.branchy) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
            ++detail::bre_counters.selected;
#endif
            auto work = clock.measure(Phase::Join);
            BreJoinState bre(storage, patterns, slots.size(), domains);
            std::vector<Id> ids(projection.size());
            const auto emit_bre = [&] {
                for (std::size_t i = 0; i < projection.size(); ++i)
                    ids[i] = bre.bindings[projection[i]];
                return output_ids(ids);
            };
            bre.run(emit_bre, cancellation);
            return;
        }
        // Keep this exact domain state and run the actual generic operator.
        // No second reduction, cache initialization or alternate root.
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
        ++detail::bre_counters.fallback;
        if (reduced.status == BreReductionStatus::Partial) ++detail::bre_counters.partial;
        else ++detail::bre_counters.nonbranch;
#endif
    }
#endif
    JoinState join(storage, patterns, slots.size(), domains, profile ? &profile->patterns : nullptr);
    std::vector<Id> serial_ids(projection.size());
    const auto output = [&] {
        for (std::size_t i = 0; i < projection.size(); ++i) serial_ids[i] = join.bindings[projection[i]];
        return output_ids(serial_ids);
    };
    if (runtime_strategy == Strategy::ParallelScan) {
        auto work = clock.measure(Phase::Scan);
        const auto& pattern = patterns.front();
        detail::scan_parallel(storage, pattern[1].constant, reservation, [&](const Triple& triple) {
            for (std::size_t i = 0; i < pattern.size(); ++i) {
                if (pattern[i].variable) join.bindings[pattern[i].slot] = triple[i];
            }
            return output();
        }, profile ? &profile->patterns.front() : nullptr, cancellation);
        return;
    }

    struct MergeInput {
        Graph::Cursor cursor;
        std::size_t endpoint;
        Triple triple{};

        Id key() const { return triple[endpoint]; }
        void advance() {
            if (!cursor.next(triple)) triple[endpoint] = 0;
        }
    };
    if (runtime_strategy != Strategy::MergeJoin) {
#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
        if (runtime_strategy == Strategy::SemiJoin && !bre_reduced) {
#ifdef TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE
            ++detail::bre_counters.legacy_reductions;
#endif
            auto work = clock.measure(Phase::Reduction);
            if (!reduce_domains(storage, patterns, slots.size(), domains, profile, cancellation)) return;
        }
#else
        if (runtime_strategy == Strategy::SemiJoin) {
            auto work = clock.measure(Phase::Reduction);
            if (!reduce_domains(storage, patterns, slots.size(), domains, profile, cancellation)) return;
        }
#endif
        auto work = clock.measure(patterns.size() == 1 ? Phase::Scan : Phase::Join);
        join.run(output, nullptr, cancellation, 0, pair ? std::optional{pair->first} : std::nullopt);
        return;
    }

    auto work = clock.measure(Phase::Join);
    std::vector<MergeInput> scans;
    scans.reserve(patterns.size());
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const bool reverse = object_hub(patterns[i]);
        auto& scan = scans.emplace_back(MergeInput{Graph::Cursor{}, reverse ? 2U : 0U});
        scan.cursor.reset(storage, constants(patterns[i]), reverse,
                          profile ? &profile->patterns[i].merge : nullptr);
    }

    // Merge on hub ID. Preserve matching groups for the final join, with a
    // per-input cap so a high-degree hub cannot force materialization.
    const auto per_input = merge_buffer_rows / scans.size();
    Groups groups(scans.size());
    for (auto& scan : scans) scan.advance();
    Id target = 1;
    for (;;) {
        check_cancelled(cancellation);
        bool converged = true;
        for (auto& scan : scans) {
            while (scan.key() != 0 && scan.key() < target) {
                check_cancelled(cancellation);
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
        for (std::size_t i = 0; i < scans.size(); ++i) {
            auto& group = groups[i];
            auto& scan = scans[i];
            group.clear();
            while (scan.key() == target && group.size() < per_input) {
                check_cancelled(cancellation);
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
        if (profile) profile->merge_peak_buffer_rows = std::max(profile->merge_peak_buffer_rows, buffered_rows);
        join.bindings[*hub] = target;
        if (streamed) {
            if (profile) ++profile->merge_streamed_groups;
            const auto seed = [&](const Triple& triple) {
                check_cancelled(cancellation);
                if (profile) ++profile->merge_streamed_rows;
                return join.seed(*streamed, triple, cancellation, output, peers_buffered ? &groups : nullptr);
            };
            // Replay the buffered prefix, then consume the rest directly from the
            // ordered cursor. Complete peer groups can be reused for every seed.
            for (const auto& triple : groups[*streamed]) {
                if (seed(triple)) return;
            }
            auto& scan = scans[*streamed];
            while (scan.key() == target) {
                if (seed(scan.triple)) return;
                scan.advance();
            }
        } else if (join.run(output, &groups, cancellation)) {
            return;
        }
        if (target == std::numeric_limits<Id>::max()) return;
        ++target;
    }
}

void check_workers(std::size_t workers) {
    if (workers == 0 || workers > Store::max_query_workers) {
        throw std::invalid_argument("thread count must be in 1..64");
    }
}

}  // namespace

bool detail::execute_index_join(const Graph& graph, const std::vector<JoinPattern>& patterns, std::size_t slots,
                                const std::function<bool(std::span<const Id>)>& consume, std::stop_token stop,
                                QueryProfile::Scan* probe, const JoinGuard* guard) {
    const Domains domains;
    JoinState join(graph, patterns, slots, domains, nullptr, probe);
    auto emit = [&] { return consume(join.bindings); };
    const auto pair = costed_pair(graph, patterns);
    const auto first = pair ? std::optional{pair->first} : std::nullopt;
    const bool done = guard ? join.run(emit, nullptr, stop, 0, first, std::cref(*guard))
                            : join.run(emit, nullptr, stop, 0, first);
    check_cancelled(stop);
    return done;
}

void detail::execute_basic(const Graph& graph, const Query& query, const RowConsumer& consume, std::stop_token stop,
                           QueryProfile::Scan* scans) {
    QueryProfile local;
    execute_query(graph, query, consume, 1, nullptr, scans ? &local : nullptr, stop);
    if (!scans) return;
    for (const auto& pattern : local.patterns) {
        for (const auto* phase : {&pattern.reduction, &pattern.merge, &pattern.probe}) {
            scans->opens += phase->opens;
            scans->rows += phase->rows;
            scans->chunks += phase->chunks;
            scans->disk_reads += phase->disk_reads;
            scans->disk_hits += phase->disk_hits;
            scans->decoded_bytes += phase->decoded_bytes;
        }
    }
}

void Store::select(const Query& query, const std::function<void(const Row&)>& emit) const {
    select_parallel(query, emit, 1);
}

void Store::construct(const Query& query, const std::function<void(const Row&)>& emit,
                      std::size_t workers, std::stop_token stop) const {
    if (query.form != Query::Form::Construct) throw std::invalid_argument("expected a CONSTRUCT query");
    check_workers(workers);
    const auto graph = graph_;
    execute_query(*graph, query, [&](const Row& row) { emit(row); return false; }, workers, nullptr, nullptr, stop);
    check_cancelled(stop);
}

void Store::describe(const Query& query, const std::function<void(const Row&)>& emit,
                     std::size_t workers, std::stop_token stop) const {
    if (query.form != Query::Form::Describe) throw std::invalid_argument("expected a DESCRIBE query");
    check_workers(workers);
    const auto graph = graph_;
    execute_query(*graph, query, [&](const Row& row) { emit(row); return false; }, workers, nullptr, nullptr, stop);
    check_cancelled(stop);
}

void Store::select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                            std::size_t workers, std::stop_token cancellation) const {
    if (query.form != Query::Form::Select) throw std::invalid_argument("expected a SELECT query");
    check_workers(workers);
    const auto graph = graph_;  // Keep the graph alive across callbacks.
#ifdef TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE
    execute_query(*graph, query, [&](const Row& row) { emit(row); return false; },
                  workers, nullptr, nullptr, cancellation, {}, false, true);
#else
    execute_query(*graph, query, [&](const Row& row) { emit(row); return false; },
                  workers, nullptr, nullptr, cancellation);
#endif
    check_cancelled(cancellation);
}

bool Store::ask(const Query& query) const {
    return ask_parallel(query, 1);
}

bool Store::ask_parallel(const Query& query, std::size_t workers, std::stop_token cancellation) const {
    check_workers(workers);
    if (query.form != Query::Form::Ask) throw std::invalid_argument("expected an ASK query");
    bool matched = false;
    const auto graph = graph_;
    execute_query(*graph, query, [&](const Row&) { return matched = true; },
                  workers, nullptr, nullptr, cancellation);
    check_cancelled(cancellation);
    return matched;
}

QueryPlan Store::explain(const Query& query, std::size_t workers) const {
    check_workers(workers);
    QueryPlan plan;
    execute_query(*graph_, query, {}, workers, &plan);
    return plan;
}

namespace {

QueryProfile profile_graph(std::shared_ptr<const Graph> graph, const Query& query,
                           const std::function<void(const Store::Row&)>& emit, std::size_t workers,
                           std::stop_token cancellation, std::optional<Store::JoinAlgorithm> algorithm,
                           bool operator_details = false, bool runtime_only = false) {
    check_workers(workers);
    QueryProfile result;
    // The transport consumes the result and runtime statistics, not the
    // explanatory duplicate cursor/degree/estimate probes. Basic disk
    // joins choose and execute their actual pair/JoinState independently of
    // the explanation seed. Retain plans for explicit diagnostics, complex
    // algebra, graph results and eager/parallel execution.
    const bool omit_plan = runtime_only && graph->on_disk() && !query.patterns.empty() &&
        !query.returns_graph() && !query.group && !query.has_dataset_clause() && query.order.empty() &&
        query.aggregates.empty() && query.group_by.empty() && query.group_expressions.empty() &&
        query.having.empty() && !query.trailing_values && query.select_expressions.empty() &&
        !(query.distinct && query.form == Query::Form::Select);
    const bool ask = query.form == Query::Form::Ask;
    execute_query(*graph, query, [&](const Store::Row& row) {
        if (!ask) emit(row);
        return ask;
    }, workers, omit_plan ? nullptr : &result.plan, &result, cancellation, algorithm, operator_details);
    check_cancelled(cancellation);
    return result;
}

}  // namespace

QueryProfile Store::profile(const Query& query, const std::function<void(const Row&)>& emit,
                            std::size_t workers, std::stop_token cancellation) const {
    return profile_graph(graph_, query, emit, workers, cancellation, {});
}

QueryProfile Store::profile_runtime(const Query& query, const std::function<void(const Row&)>& emit,
                                    std::size_t workers, std::stop_token cancellation) const {
    return profile_graph(graph_, query, emit, workers, cancellation, {}, false, true);
}

QueryProfile Store::profile_join(const Query& query, JoinAlgorithm algorithm,
                                const std::function<void(const Row&)>& emit, std::stop_token cancellation) const {
    return profile_graph(graph_, query, emit, 1, cancellation, algorithm);
}

void Dataset::visit_graphs(const std::function<void(std::string_view, const Store&)>& visit) const {
    visit({}, default_);
    for (const auto& [name, graph] : named_) visit(name, graph);
}

void Dataset::add_graph(std::string name, Store graph) {
    if (name.size() < 3 || !name.starts_with('<') || !name.ends_with('>') ||
        name.find_first_of(" <>\t\r\n", 1) != name.size() - 1) {
        throw std::invalid_argument("expected a named graph IRI in angle brackets");
    }
    if (auto canonical = detail::canonical_term(name)) name = std::move(*canonical);
    if (!named_.try_emplace(std::move(name), std::move(graph)).second) {
        throw std::invalid_argument("duplicate named graph IRI");
    }
}

bool Dataset::uses_default_store(const Query& query) const {
    return !query.has_dataset_clause() &&
        (named_.empty() || (!query.group && query.form != Query::Form::Describe));
}

void Dataset::run(const Query& query, const std::function<void(const Store::Row&)>& emit,
                  QueryPlan* plan, QueryProfile* profile, std::stop_token stop, std::size_t workspace,
                  bool operator_details) const {
    check_cancelled(stop);
    const auto lookup = [&](const std::string& iri) -> const Store& {
        const auto found = named_.find(iri);
        if (found == named_.end()) throw std::invalid_argument("unregistered dataset graph " + iri);
        return found->second;
    };
    auto graph = default_.graph_;
    std::vector<std::shared_ptr<const detail::Graph>> pinned;
    std::vector<detail::NamedGraphView> named;
    const auto include = [&](std::string_view name, const Store& store) {
        pinned.push_back(store.graph_);
        named.push_back({name, pinned.back().get()});
    };
    if (query.has_dataset_clause()) {
        for (const auto& name : query.from_named) include(name, lookup(name));
        std::vector<const detail::Graph*> sources;
        std::unordered_set<std::string_view> included;
        for (const auto& name : query.from_graphs) {
            if (!included.insert(name).second) continue;
            pinned.push_back(lookup(name).graph_);
            sources.push_back(pinned.back().get());
            if (sources.size() == 1 || pinned.back()->on_disk()) graph = pinned.back();
        }
        if (sources.empty()) {
            graph = Store{}.graph_;
        } else if (sources.size() > 1 && (!plan || profile)) {
            const auto start = profile ? std::chrono::steady_clock::now() : std::chrono::steady_clock::time_point{};
            auto budget = workspace ? workspace : std::numeric_limits<std::size_t>::max();
            const auto account = [&](const detail::Graph* source) {
                if (source->on_disk()) budget = std::min(budget, source->memory_budget());
            };
            for (auto* source : sources) account(source);
            for (const auto& source : named) account(source.graph);
            const bool disk = budget != std::numeric_limits<std::size_t>::max();
            constexpr std::size_t cursor_workspace = 16 * 1024;
            const auto input_workspace = disk ? std::max(cursor_workspace, budget / 8) : budget;
            if (disk && budget < 160 * 1024) {
                throw std::runtime_error("multiple FROM sources require at least 160 KiB of disk workspace");
            }
            detail::DatasetMergeInput buffer(sources, input_workspace, stop);
            std::istream input(&buffer);
            input.exceptions(std::ios::badbit);
            if (disk) {
                detail::DatasetMergeDirectory scratch;
                const auto path = scratch.snapshot();
                Store::build_snapshot(input, path, budget - input_workspace - cursor_workspace);
                check_cancelled(stop);
                graph = Store::open_disk(path, budget).graph_;
            } else {
                graph = Store::build(input).graph_;
            }
            if (profile) {
                profile->dataset_merge_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                    std::chrono::steady_clock::now() - start).count();
            }
        }
    } else {
        for (const auto& [name, store] : named_) include(name, store);
    }
    detail::execute_algebra(*graph, query, emit, plan, profile, stop, named, workspace, 1, operator_details);
    check_cancelled(stop);
}

void Dataset::select(const Query& query, const std::function<void(const Store::Row&)>& emit,
                     std::size_t workers, std::stop_token stop) const {
    if (uses_default_store(query)) return default_.select_parallel(query, emit, workers, stop);
    check_workers(workers);
    if (query.form != Query::Form::Select) throw std::invalid_argument("expected a SELECT query");
    run(query, emit, nullptr, nullptr, stop);
}

void Dataset::construct(const Query& query, const std::function<void(const Store::Row&)>& emit,
                        std::size_t workers, std::stop_token stop) const {
    if (uses_default_store(query)) return default_.construct(query, emit, workers, stop);
    check_workers(workers);
    if (query.form != Query::Form::Construct) throw std::invalid_argument("expected a CONSTRUCT query");
    run(query, emit, nullptr, nullptr, stop);
}

void Dataset::describe(const Query& query, const std::function<void(const Store::Row&)>& emit,
                       std::size_t workers, std::stop_token stop) const {
    if (uses_default_store(query)) return default_.describe(query, emit, workers, stop);
    check_workers(workers);
    if (query.form != Query::Form::Describe) throw std::invalid_argument("expected a DESCRIBE query");
    run(query, emit, nullptr, nullptr, stop);
}

bool Dataset::ask(const Query& query, std::size_t workers, std::stop_token stop) const {
    if (uses_default_store(query)) return default_.ask_parallel(query, workers, stop);
    check_workers(workers);
    if (query.form != Query::Form::Ask) throw std::invalid_argument("expected an ASK query");
    bool matched = false;
    run(query, [&](const auto&) { matched = true; }, nullptr, nullptr, stop);
    return matched;
}

QueryPlan Dataset::explain(const Query& query, std::size_t workers) const {
    if (uses_default_store(query)) return default_.explain(query, workers);
    check_workers(workers);
    QueryPlan plan;
    run(query, {}, &plan, nullptr, {});
    return plan;
}

QueryProfile Dataset::profile(const Query& query, const std::function<void(const Store::Row&)>& emit,
                              std::size_t workers, std::stop_token stop) const {
    return profile(query, emit, workers, stop, false);
}

QueryProfile Dataset::profile_runtime(const Query& query, const std::function<void(const Store::Row&)>& emit,
                                      std::size_t workers, std::stop_token stop) const {
    if (uses_default_store(query)) return default_.profile_runtime(query, emit, workers, stop);
    return profile(query, emit, workers, stop);
}

QueryProfile Dataset::profile(const Query& query, const std::function<void(const Store::Row&)>& emit,
                              std::size_t workers, std::stop_token stop, bool operator_details) const {
    // Keep the ordinary single-graph execution strategy. Opt in to operator
    // tracing in its algebra path via the same planner and worker pool.
    if (uses_default_store(query)) {
        return profile_graph(default_.graph_, query, emit, workers, stop, {}, operator_details);
    }
    check_workers(workers);
    QueryProfile profile;
    if (query.form == Query::Form::Ask) run(query, [](const auto&) {}, &profile.plan, &profile, stop, 0, operator_details);
    else run(query, emit, &profile.plan, &profile, stop, 0, operator_details);
    return profile;
}

}  // namespace triplebit
