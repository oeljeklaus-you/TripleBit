#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <istream>
#include <memory>
#include <optional>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace triplebit {

namespace detail { class Graph; }

using Id = std::uint32_t;
using Pair = std::pair<Id, Id>;

struct Query {
    enum class Form { Select, Ask };
    struct Term {
        bool variable;
        std::string text;
    };
    struct Pattern {
        Term subject, predicate, object;
    };
    std::vector<Pattern> patterns;
    std::vector<std::string> projection;
    bool distinct = false;
    std::optional<std::uint64_t> limit;
    Form form = Form::Select;
};

Query parse_query(std::istream& input);

struct QueryPlan {
    enum class Strategy { Empty, Identity, SerialScan, ParallelScan, IndexedJoin, SemiJoin, MergeJoin, ParallelJoin };
    struct PatternPlan {
        std::uint64_t estimated_rows = 0;
        std::uint64_t so_chunks = 0;
        std::uint64_t os_chunks = 0;
    };
    Strategy strategy = Strategy::Empty;
    std::size_t workers = 0;  // Serial execution counts as one.
    std::optional<std::size_t> first_pattern;  // Zero-based input index for an indexed scan/join.
    std::vector<PatternPlan> patterns;
};

struct QueryProfile {
    struct Scan {
        std::uint64_t opens = 0;
        std::uint64_t rows = 0;
        std::uint64_t chunks = 0;
        std::uint64_t disk_reads = 0;
        std::uint64_t disk_hits = 0;
    };
    struct PatternProfile {
        Scan reduction;
        Scan merge;
        Scan probe;
        Scan parallel;
        std::uint64_t parallel_decoded_rows = 0;
        std::uint64_t group_opens = 0;
        std::uint64_t group_rows = 0;
    };
    QueryPlan plan;
    QueryPlan::Strategy actual_strategy = QueryPlan::Strategy::Empty;
    std::size_t workers = 0;
    std::uint64_t solutions = 0;  // Complete bindings seen before projection deduplication.
    std::uint64_t output_rows = 0;  // ASK counts one row on true, zero on false.
    std::uint64_t join_batches = 0;
    std::uint64_t join_seed_rows = 0;
    std::uint64_t join_produced_rows = 0;
    std::size_t join_active_workers = 0;
    std::vector<PatternProfile> patterns;
};

// Immutable after construction. The ordinary read API runs on the calling thread.
class Store {
public:
    class Transaction;
    using Row = std::vector<std::string_view>;

    Store();

    static Store build(std::istream& triples);
    static Store open(const std::filesystem::path& path);
    static Store open_disk(const std::filesystem::path& path, std::size_t memory_budget);
    static Transaction begin(const std::filesystem::path& path);
    static void checkpoint(const std::filesystem::path& path);
    void save(const std::filesystem::path& path) const;
    enum class Edit { Insert, Delete };
    static std::uint64_t edit_snapshot(const std::filesystem::path& path,
                                       std::istream& triples, Edit edit);
    struct UpdateResult {
        std::uint64_t deleted = 0;
        std::uint64_t inserted = 0;
    };
    static UpdateResult update_snapshot(const std::filesystem::path& path,
                                        std::istream& deletions, std::istream& insertions);

    // The row container is reused. With open_disk, views are valid during the callback.
    // Other stores borrow views from the queried graph.
    void select(const Query& query, const std::function<void(const Row&)>& emit) const;
    // Workers execute eligible scans and joins. The callback runs on the calling thread.
    static constexpr std::size_t max_query_workers = 64;
    void select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                         std::size_t workers, std::stop_token cancellation = {}) const;
    bool ask(const Query& query) const;
    bool ask_parallel(const Query& query, std::size_t workers, std::stop_token cancellation = {}) const;
    QueryPlan explain(const Query& query, std::size_t workers = 1) const;
    // SELECT emits result rows. ASK is true when output_rows is one.
    QueryProfile profile(const Query& query, const std::function<void(const Row&)>& emit,
                         std::size_t workers = 1, std::stop_token cancellation = {}) const;
    std::uint64_t size() const;

private:
    explicit Store(std::shared_ptr<const detail::Graph> graph);

    std::shared_ptr<const detail::Graph> graph_;
};

class Store::Transaction {
public:
    Transaction(Transaction&&) noexcept;
    Transaction& operator=(Transaction&&) noexcept;
    ~Transaction();

    std::uint64_t apply(std::istream& triples, Edit edit);
    Store view() const;
    UpdateResult commit();
    void rollback() noexcept;

private:
    friend class Store;
    struct State;
    explicit Transaction(std::unique_ptr<State> state);
    std::unique_ptr<State> state_;
};

}  // namespace triplebit
