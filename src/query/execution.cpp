#include "algebra.hpp"
#include "dataset_merge.hpp"
#include "profile_clock.hpp"
#include "rdf/rdf_value.hpp"
#include "query/parallel/parallel_scan.hpp"
#include "constant_lookup.hpp"
#include "storage/ordered_probe_test.hpp"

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

#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE) && TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE == 1
#if defined(__GNUC__) && !defined(__clang__) && __GNUC__ >= 9
#define TRIPLEBIT_FCR_NOINLINE __attribute__((noipa, noinline))
#elif defined(__GNUC__) || defined(__clang__)
#define TRIPLEBIT_FCR_NOINLINE __attribute__((noinline))
#elif defined(_MSC_VER)
#define TRIPLEBIT_FCR_NOINLINE __declspec(noinline)
#else
#define TRIPLEBIT_FCR_NOINLINE
#endif

// Root admission is a syntax/immutable-store filter only. The original
// planner still resolves the IDs and determines the actual strategy.
TRIPLEBIT_FCR_NOINLINE bool root_fcr_cycle_candidate(const Graph& storage, const Query& query) {
    if (query.form != Query::Form::Select || storage.on_disk() ||
        storage.has_statistics() || storage.has_dataset_blanks() ||
        query.patterns.size() != 4 || query.projection.size() != 4 ||
        query.group || query.has_dataset_clause() || query.distinct || query.limit ||
        query.offset || !query.order.empty() || !query.aggregates.empty() ||
        !query.group_by.empty() || !query.group_expressions.empty() ||
        !query.having.empty() || query.trailing_values || !query.select_expressions.empty() ||
        !query.construct_template.empty() || !query.describe_iris.empty()) return false;
    const auto& p = query.patterns;
    if (!std::all_of(p.begin(), p.end(), [](const auto& x) {
            return x.subject.variable && !x.predicate.variable && x.object.variable;
        })) return false;
    const std::array<std::string_view, 4> slots{
        p[0].subject.text, p[0].object.text, p[1].object.text, p[3].object.text};
    for (std::size_t i = 0; i < slots.size(); ++i) {
        if (slots[i].empty() || query.projection[i] != slots[i]) return false;
        for (std::size_t j = 0; j < i; ++j)
            if (slots[i] == slots[j]) return false;
    }
    return p[1].subject.text == slots[0] && p[2].subject.text == slots[1] &&
           p[2].object.text == slots[2] && p[3].subject.text == slots[0];
}

// Existing reduction domains are supersets of feasible shared-variable
// values. A value a can be removed only if an exhaustive exact triangle
// proof over those domains finds no (b,c). Retain the original DFS for all
// surviving values; no positive row is reordered or synthesized.
// True means continue original execution, false means exact empty domain.
TRIPLEBIT_FCR_NOINLINE bool prune_fcr_cycle_domains(
    const Graph& storage, const std::vector<Pattern>& patterns, std::size_t slots,
    const std::vector<std::size_t>& projection, Domains& domains, std::stop_token cancellation) {
    constexpr std::size_t cap = 4;
    if (storage.on_disk() || storage.has_statistics() || storage.has_dataset_blanks() ||
        patterns.size() != 4 || slots != 4 || projection.size() != 4 ||
        domains.size() != 3 || !domains.contains(0) || !domains.contains(1) ||
        !domains.contains(2)) return true;
    constexpr std::array<std::size_t, 8> topology{0,1,0,2,1,2,0,3};
    std::array<Id, 4> predicates{};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& p = patterns[i];
        if (projection[i] != i || !p[0].variable || p[1].variable ||
            !p[1].constant || !p[2].variable ||
            p[0].slot != topology[2*i] || p[2].slot != topology[2*i+1])
            return true;
        predicates[i] = p[1].constant;
        for (std::size_t j = 0; j < i; ++j)
            if (predicates[j] == predicates[i]) return true;
    }
    auto& as = domains.at(0);
    const auto& bs = domains.at(1);
    const auto& cs = domains.at(2);
    if (as.empty() || bs.empty() || cs.empty() || as.size() > cap ||
        bs.size() > cap || cs.size() > cap) return true;
    const auto per_a_bound = bs.size() + cs.size() + bs.size()*cs.size();
    const auto total_bound = as.size()*per_a_bound; // <= 96 exact point probes
    // Counts are an admission cost hint only, never a proof of absence.
    if (estimate(storage, Triple{0,predicates[3],0}) <= total_bound) return true;
    std::array<Id, cap> dead{};
    std::size_t dead_count = 0, probes = 0;
    Graph::Cursor cursor;
    const auto point = [&](Triple values) -> std::optional<bool> {
        check_cancelled(cancellation);
        if (!values[0] || !values[1] || !values[2] || probes >= total_bound) return {};
        ++probes;
        cursor.reset(storage, values, false);
        Triple observed{};
        if (!cursor.next(observed)) return false;
        if (observed != values) return {}; // uncertain physical witness => no pruning
        return true;
    };
    for (const Id a : as) {
        check_cancelled(cancellation);
        if (estimate(storage, Triple{a,predicates[3],0}) <= per_a_bound) continue;
        std::array<Id, cap> neighbors_b{}, neighbors_c{};
        std::size_t nb = 0, nc = 0;
        for (const Id b : bs) {
            const auto found = point(Triple{a,predicates[0],b});
            if (!found.has_value()) return true;
            if (*found) neighbors_b[nb++] = b;
        }
        for (const Id c : cs) {
            const auto found = point(Triple{a,predicates[1],c});
            if (!found.has_value()) return true;
            if (*found) neighbors_c[nc++] = c;
        }
        bool possible = false;
        for (std::size_t i = 0; i < nb && !possible; ++i) {
            for (std::size_t j = 0; j < nc; ++j) {
                const auto found = point(Triple{neighbors_b[i],predicates[2],neighbors_c[j]});
                if (!found.has_value()) return true;
                if (*found) { possible = true; break; }
            }
        }
        if (!possible) dead[dead_count++] = a;
    }
    check_cancelled(cancellation);
    // No domain was mutated before every attempted proof was resolved.
    // Existing JoinState references the same domain object and uses only
    // membership tests. Removing impossible keys preserves surviving order.
    for (std::size_t i = 0; i < dead_count; ++i) as.erase(dead[i]);
    return !as.empty();
}
#endif
void execute_query(const Graph& storage, const Query& query,
                   const detail::RowConsumer& emit, std::size_t workers = 1,
                   QueryPlan* plan = nullptr, QueryProfile* profile = nullptr,
                   std::stop_token cancellation = {}, std::optional<Store::JoinAlgorithm> algorithm = {},
                   bool operator_details = false) {
#include "execution_fcr_cycle_body.inc"
}
#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE) && TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE == 1
TRIPLEBIT_FCR_NOINLINE void execute_query_cycle_certificate(
    const Graph& storage, const Query& query, const detail::RowConsumer& emit,
    std::stop_token cancellation) {
    constexpr std::size_t workers = 1;
    QueryPlan* const plan = nullptr;
    QueryProfile* const profile = nullptr;
    const std::optional<Store::JoinAlgorithm> algorithm;
    constexpr bool operator_details = false;
#define TRIPLEBIT_FCR_CYCLE_SPECIALIZED_BODY
#include "execution_fcr_cycle_body.inc"
#undef TRIPLEBIT_FCR_CYCLE_SPECIALIZED_BODY
}
#undef TRIPLEBIT_FCR_NOINLINE
#endif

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
#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE) && TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE == 1
    if (query.patterns.size() == 4 && query.projection.size() == 4 &&
        root_fcr_cycle_candidate(*graph_, query)) {
        check_workers(1);
        const auto graph = graph_;
        const std::stop_token cancellation{};
        execute_query_cycle_certificate(*graph, query, [&](const Row& row) { emit(row); return false; },
                                        cancellation);
        check_cancelled(cancellation);
        return;
    }
#endif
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
    execute_query(*graph, query, [&](const Row& row) { emit(row); return false; },
                  workers, nullptr, nullptr, cancellation);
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
