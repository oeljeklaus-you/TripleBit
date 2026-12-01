#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <istream>
#include <map>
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
        bool variable = false;
        std::string text;
    };
    struct Pattern {
        Term subject, predicate, object;
    };
    struct Expression {
        enum class Op { Term, Not, And, Or, Equal, NotEqual, Less, LessEqual, Greater, GreaterEqual,
                        Bound, IsIri, IsBlank, IsLiteral, IsNumeric, SameTerm, Lang, Datatype, Str, LangMatches };
        Op op = Op::Term;
        Term term;
        std::vector<Expression> args;
    };
    struct Group;
    struct Step {
        enum class Kind { Triple, Optional, Group, Graph };
        Kind kind = Kind::Triple;
        Pattern pattern;
        std::shared_ptr<const Group> group;
        Term graph;
        struct PathEdge { std::string predicate; bool inverse = false; };
        std::vector<PathEdge> path;
        char path_repeat = 0;
    };
    struct Group {
        std::vector<Step> steps;
        std::vector<Expression> filters;
    };
    struct Order { Expression expression; bool descending = false; };
    struct Aggregate {
        enum class Kind { Count, Sum, Avg, Min, Max, Sample, GroupConcat };
        Kind kind;
        bool distinct = false;
        bool star = false;
        Expression expression;
        std::string alias;
        std::string separator = " ";
    };
    std::vector<Pattern> patterns;
    std::vector<std::string> projection;
    bool distinct = false;
    std::optional<std::uint64_t> limit;
    Form form = Form::Select;
    std::shared_ptr<const Group> group;
    std::vector<Order> order;
    std::vector<Aggregate> aggregates;
    std::vector<std::string> group_by;
};

Query parse_query(std::istream& input);

struct QueryPlan {
    enum class Strategy { Empty, Identity, SerialScan, ParallelScan, IndexedJoin, SemiJoin, MergeJoin, ParallelJoin, Algebra };
    struct PatternPlan {
        std::uint64_t estimated_rows = 0;
        std::uint64_t so_chunks = 0;
        std::uint64_t os_chunks = 0;
    };
    Strategy strategy = Strategy::Empty;
    std::size_t workers = 0;  // Serial execution counts as one.
    std::optional<std::size_t> first_pattern;  // Zero-based input index for an indexed scan/join.
    std::vector<PatternPlan> patterns;
    std::vector<std::string> operators;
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
    static UpdateResult sparql_update(const std::filesystem::path& path, std::istream& request);

    // The row container is reused. Algebra and disk results borrow views
    // only during the callback. Basic in-memory queries borrow graph terms.
    // An empty view represents an unbound variable.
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
    friend class Dataset;
    explicit Store(std::shared_ptr<const detail::Graph> graph);

    std::shared_ptr<const detail::Graph> graph_;
};

// A query dataset uses one default snapshot and zero or more named snapshots.
class Dataset {
public:
    explicit Dataset(Store default_graph) : default_(std::move(default_graph)) {}
    void add_graph(std::string name, Store graph);
    void select(const Query& query, const std::function<void(const Store::Row&)>& emit,
                std::size_t workers = 1, std::stop_token stop = {}) const;
    bool ask(const Query& query, std::size_t workers = 1, std::stop_token stop = {}) const;
    QueryPlan explain(const Query& query, std::size_t workers = 1) const;
    QueryProfile profile(const Query& query, const std::function<void(const Store::Row&)>& emit,
                         std::size_t workers = 1, std::stop_token stop = {}) const;

private:
    void run(const Query& query, const std::function<void(const Store::Row&)>& emit,
             QueryPlan* plan, QueryProfile* profile, std::stop_token stop) const;
    Store default_;
    std::map<std::string, Store> named_;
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
