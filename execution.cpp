#include "graph.hpp"
#include "parallel_scan.hpp"

#include <algorithm>
#include <array>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <unordered_set>

namespace triplebit {
namespace {

using detail::Graph;
using detail::Triple;

struct Operand {
    std::size_t slot;
    Id constant;
    bool variable;
};
using Pattern = std::array<Operand, 3>;

Triple constants(const Pattern& pattern) {
    return {pattern[0].constant, pattern[1].constant, pattern[2].constant};
}

std::uint64_t estimate(const Graph& storage, Triple values) {
    return storage.estimate(values[0], values[1], values[2]);
}

struct Candidate {
    std::size_t pattern;
    Triple values{};
};

Candidate choose_pattern(const Graph& storage, const std::vector<Pattern>& patterns,
                         const std::vector<bool>& chosen, const std::vector<Id>& bindings,
                         const std::vector<std::vector<Triple>>* groups) {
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
        const auto count = groups == nullptr ? estimate(storage, values) : (*groups)[i].size();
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
                    std::size_t slot_count, Domains& domains, QueryProfile* profile) {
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
                    if (matches_domains(adjacent, triple, slot)) return false;
                }
                return true;
            });
        }
        if (domain.empty()) return false;
    }
    return true;
}

void execute_query(const Graph& storage, const Query& query,
                   const std::function<void(const Store::Row&)>& emit, std::size_t workers = 1,
                   QueryPlan* plan = nullptr, QueryProfile* profile = nullptr) {
    QueryMemory memory(query_memory(storage, query));
    std::vector<Pattern> patterns;
    patterns.reserve(query.patterns.size());
    std::unordered_map<std::string_view, std::size_t> slots;
    bool missing_constant = false;
    for (const auto& source : query.patterns) {
        Pattern pattern{};
        const std::array terms{&source.subject, &source.predicate, &source.object};
        for (std::size_t i = 0; i < terms.size(); ++i) {
            const auto& term = *terms[i];
            if (term.variable) {
                const auto found = slots.try_emplace(term.text, slots.size()).first;
                pattern[i] = {found->second, 0, true};
            } else if (const auto found = storage.lookup(term.text); found != 0) {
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
            (!query.limit || *query.limit >= 1024)) {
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
        else strategy = largest / smallest >= 16 ? Strategy::IndexedJoin : Strategy::MergeJoin;
    } else if (!skipped) {
        strategy = storage.on_disk() ? Strategy::IndexedJoin : Strategy::SemiJoin;
    }

    std::vector<bool> chosen(patterns.size(), false);
    std::vector<Id> bindings(slots.size(), 0);
    const auto prefer_object = [&](const Pattern& pattern) {
        return strategy == Strategy::MergeJoin && (!pattern[0].variable || pattern[0].slot != *hub);
    };
    if (plan) {
        plan->strategy = strategy;
        plan->workers = selected_workers;
        plan->patterns.reserve(patterns.size());
        for (const auto& pattern : patterns) {
            const auto missing = std::any_of(pattern.begin(), pattern.end(), [](const Operand& operand) {
                return !operand.variable && operand.constant == 0;
            });
            QueryPlan::PatternPlan scan;
            if (!missing) {
                const auto values = constants(pattern);
                Graph::Cursor cursor;
                cursor.reset(storage, values, prefer_object(pattern));
                scan = std::move(cursor).describe();
                scan.estimated_rows = estimate(storage, values);
            }
            plan->patterns.push_back(scan);
        }
        if (strategy == Strategy::SerialScan || strategy == Strategy::ParallelScan ||
            strategy == Strategy::IndexedJoin || strategy == Strategy::SemiJoin) {
            const auto first = choose_pattern(storage, patterns, chosen, bindings, nullptr).pattern;
            if (first != patterns.size()) plan->first_pattern = first;
        }
        if (!profile) return;
        profile->workers = selected_workers;
        profile->patterns.resize(patterns.size());
    }
    if (strategy == Strategy::Empty) return;

    struct Frame {
        Graph::Cursor cursor;
        QueryProfile::PatternProfile* stats = nullptr;
        std::size_t pattern = 0;
        std::size_t next_row = 0;
        std::array<std::size_t, 3> introduced{};
        std::size_t introduced_count = 0;
    };
    std::vector<Frame> frames(patterns.size());
    using Groups = std::vector<std::vector<Triple>>;
    const auto start = [&](Frame& frame, const Groups* groups) {
        const auto [index, values] = choose_pattern(storage, patterns, chosen, bindings, groups);
        if (index == patterns.size()) return false;
        frame.pattern = index;
        frame.stats = profile ? &profile->patterns[index] : nullptr;
        if (groups == nullptr) {
            frame.cursor.reset(storage, values, false, frame.stats ? &frame.stats->probe : nullptr);
        } else if (frame.stats) {
            ++frame.stats->group_opens;
        }
        frame.next_row = 0;
        chosen[frame.pattern] = true;
        return true;
    };

    Store::Row row(projection.size());
    std::pmr::vector<Id> projected(projection.size(), &memory);
    std::pmr::unordered_set<std::pmr::vector<Id>, RowHash> seen(&memory);
    std::pmr::vector<std::pmr::string> lexical(&memory);
    if (storage.on_disk()) lexical.resize(projection.size());
    auto remaining = query.limit;
    const auto output = [&] {
        if (profile) ++profile->solutions;
        if (existence_only) {
            if (profile) ++profile->output_rows;
            emit(row);
            return true;
        }
        for (std::size_t i = 0; i < projection.size(); ++i) {
            projected[i] = bindings[projection[i]];
        }
        if (query.distinct && !seen.insert(projected).second) return false;
        if (profile) ++profile->output_rows;
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (storage.on_disk()) {
                storage.read_term(projected[i], lexical[i]);
                row[i] = lexical[i];
            } else {
                row[i] = storage.term(projected[i]);
            }
        }
        emit(row);
        return remaining && --*remaining == 0;
    };

    if (frames.empty()) {
        output();
        return;
    }
    if (strategy == Strategy::ParallelScan) {
        const auto& pattern = patterns.front();
        detail::scan_parallel(storage, pattern[1].constant, selected_workers, [&](const Triple& triple) {
            for (std::size_t i = 0; i < pattern.size(); ++i) {
                if (pattern[i].variable) bindings[pattern[i].slot] = triple[i];
            }
            return output();
        }, profile ? &profile->patterns.front() : nullptr);
        return;
    }
    Domains domains;
    const auto join = [&](const Groups* groups = nullptr) {
        std::size_t depth = 0;
        if (!start(frames.front(), groups)) return false;
        for (;;) {
            auto& frame = frames[depth];
            while (frame.introduced_count != 0) {
                bindings[frame.introduced[--frame.introduced_count]] = 0;
            }
            Triple triple{};
            bool has_row;
            if (groups == nullptr) {
                has_row = frame.cursor.next(triple);
            } else {
                const auto& rows = (*groups)[frame.pattern];
                has_row = frame.next_row < rows.size();
                if (has_row) {
                    triple = rows[frame.next_row++];
                    if (frame.stats) ++frame.stats->group_rows;
                }
            }
            if (!has_row) {
                chosen[frame.pattern] = false;
                if (depth == 0) return false;
                --depth;
                continue;
            }
            bool consistent = true;
            for (std::size_t i = 0; i < triple.size(); ++i) {
                const auto& term = patterns[frame.pattern][i];
                if (!term.variable) continue;
                auto& value = bindings[term.slot];
                if (value == 0) {
                    const auto domain = domains.find(term.slot);
                    if (domain != domains.end() && !domain->second.contains(triple[i])) {
                        consistent = false;
                        break;
                    }
                    value = triple[i];
                    frame.introduced[frame.introduced_count++] = term.slot;
                } else if (value != triple[i]) {
                    consistent = false;
                    break;
                }
            }
            if (!consistent) continue;
            if (depth + 1 == frames.size()) {
                if (output()) return true;
            } else if (start(frames[depth + 1], groups)) {
                ++depth;
            }
        }
    };

    struct MergeInput {
        Graph::Cursor cursor;
        std::size_t endpoint;
        Triple triple{};

        Id key() const { return triple[endpoint]; }
        void advance() {
            if (!cursor.next(triple)) triple[endpoint] = 0;
        }
    };
    if (strategy != Strategy::MergeJoin) {
        if (strategy != Strategy::SemiJoin || reduce_domains(storage, patterns, slots.size(), domains, profile)) {
            join();
        }
        return;
    }

    std::vector<MergeInput> scans;
    scans.reserve(patterns.size());
    for (std::size_t i = 0; i < patterns.size(); ++i) {
        const bool object_hub = prefer_object(patterns[i]);
        auto& scan = scans.emplace_back(MergeInput{Graph::Cursor{}, object_hub ? 2U : 0U});
        scan.cursor.reset(storage, constants(patterns[i]), object_hub,
                          profile ? &profile->patterns[i].merge : nullptr);
    }

    // Merge on hub ID. Preserve matching groups for the final join, with a
    // per-input cap so a high-degree hub cannot force materialization.
    constexpr std::size_t row_budget = 4096;
    const auto per_input = row_budget / scans.size();
    Groups groups(scans.size());
    for (auto& scan : scans) scan.advance();
    Id target = 1;
    for (;;) {
        bool converged = true;
        for (auto& scan : scans) {
            while (scan.key() != 0 && scan.key() < target) scan.advance();
            if (scan.key() == 0) return;
            if (scan.key() > target) {
                target = scan.key();
                converged = false;
            }
        }
        if (!converged) continue;

        bool buffered = true;
        for (std::size_t i = 0; i < scans.size() && buffered; ++i) {
            auto& group = groups[i];
            auto& scan = scans[i];
            group.clear();
            while (scan.key() == target && group.size() < per_input) {
                group.push_back(scan.triple);
                scan.advance();
            }
            buffered = scan.key() != target;
        }
        bindings[*hub] = target;
        if (join(buffered ? &groups : nullptr) || target == std::numeric_limits<Id>::max()) return;
        ++target;
    }
}

void check_workers(std::size_t workers) {
    if (workers == 0 || workers > Store::max_query_workers) {
        throw std::invalid_argument("thread count must be in 1..64");
    }
}

}  // namespace

void Store::select(const Query& query, const std::function<void(const Row&)>& emit) const {
    select_parallel(query, emit, 1);
}

void Store::select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                            std::size_t workers) const {
    if (query.form != Query::Form::Select) throw std::invalid_argument("expected a SELECT query");
    check_workers(workers);
    const auto graph = graph_;  // Keep the graph alive across callbacks.
    execute_query(*graph, query, emit, workers);
}

bool Store::ask(const Query& query) const {
    if (query.form != Query::Form::Ask) throw std::invalid_argument("expected an ASK query");
    bool matched = false;
    execute_query(*graph_, query, [&](const Row&) { matched = true; });
    return matched;
}

QueryPlan Store::explain(const Query& query, std::size_t workers) const {
    check_workers(workers);
    QueryPlan plan;
    execute_query(*graph_, query, {}, workers, &plan);
    return plan;
}

QueryProfile Store::profile(const Query& query, const std::function<void(const Row&)>& emit,
                            std::size_t workers) const {
    check_workers(workers);
    QueryProfile result;
    const auto graph = graph_;
    if (query.form == Query::Form::Ask) {
        execute_query(*graph, query, [](const Row&) {}, workers, &result.plan, &result);
    } else {
        execute_query(*graph, query, emit, workers, &result.plan, &result);
    }
    return result;
}

}  // namespace triplebit
