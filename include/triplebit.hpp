#pragma once

#include <chrono>

#include <array>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <istream>
#include <map>
#include <memory>
#include <optional>
#include <stop_token>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace triplebit {

namespace detail { class Graph; }

#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
namespace detail { struct PreparedResidentBGP; }
#endif
using Id = std::uint32_t;
using Pair = std::pair<Id, Id>;

struct Query {
    enum class Form { Select, Ask, Construct, Describe };
    struct Term {
        bool variable = false;
        std::string text;
    };
    struct Pattern {
        Term subject, predicate, object;
    };
    struct Group;
    struct Expression {
        enum class Op { Term, Not, And, Or, Equal, NotEqual, Less, LessEqual, Greater, GreaterEqual,
                        Bound, IsIri, IsBlank, IsLiteral, IsNumeric, SameTerm, Lang, Datatype, Str, LangMatches,
                        In, NotIn, Add, Subtract, Multiply, Divide, Positive, Negative,
                        If, Coalesce, Concat, StrLen, StrStarts, StrEnds, Contains, StrBefore, StrAfter,
                        Exists, NotExists, LCase, UCase, Extension, StrDt, StrLang, Substr, EncodeForUri,
                        Abs, Ceil, Floor, Round, Digest, DatePart, Iri, Now, Rand, BNode, Uuid, StrUuid, Regex, Replace };
        Op op = Op::Term;
        Term term;
        std::vector<Expression> args;
        std::shared_ptr<const Group> pattern{};
    };
    struct Step {
        enum class Kind { Triple, Optional, Group, Graph, Union, Minus, Values, Bind, Subquery };
        Kind kind = Kind::Triple;
        Pattern pattern;
        std::shared_ptr<const Group> group;
        Term graph;
        struct PathEdge { std::string predicate; bool inverse = false; };
        std::vector<PathEdge> path;
        char path_repeat = 0;
        struct PathExpression {
            enum class Kind { Predicate, Inverse, Sequence, Alternative, Negated, Optional, Star, Plus };
            explicit PathExpression(Kind type) : kind(type) {}
            Kind kind;
            std::string predicate;
            std::vector<PathExpression> children;
            std::vector<PathEdge> excluded;
        };
        std::shared_ptr<const PathExpression> path_expression;
        std::vector<std::shared_ptr<const Group>> branches;
        struct InlineData {
            std::vector<std::string> columns;
            std::vector<std::vector<std::optional<std::string>>> rows;
        };
        std::shared_ptr<const InlineData> values;
        Expression assignment;
        std::string target;
        std::shared_ptr<const Query> subquery;
        bool has_path() const { return path_expression || !path.empty(); }
    };
    struct Group {
        std::vector<Step> steps;
        std::vector<Expression> filters;
        bool has_anonymous = false;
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
        bool hidden = false;  // Internal result used by a query-level expression.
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
    std::uint64_t offset = 0;
    std::vector<Expression> having;
    std::shared_ptr<const Step::InlineData> trailing_values;
    struct SelectExpression { Expression expression; std::string alias; };
    std::vector<SelectExpression> select_expressions;
    struct GroupExpression { Expression expression; std::string alias; };
    std::vector<GroupExpression> group_expressions;
    std::vector<Pattern> construct_template;
    std::vector<std::string> describe_iris;  // Explicit resources, independent of WHERE solutions.
    std::vector<std::string> from_graphs;
    std::vector<std::string> from_named;

    bool returns_graph() const { return form == Form::Construct || form == Form::Describe; }
    bool has_dataset_clause() const { return !from_graphs.empty() || !from_named.empty(); }
};

Query parse_query(std::istream& input);

struct QueryPlan {
    enum class Strategy { Empty, Identity, SerialScan, ParallelScan, IndexedJoin, SemiJoin, MergeJoin, ParallelJoin, Algebra };
    struct PatternPlan {
        std::uint64_t estimated_rows = 0;
        struct EndpointStats { Id distinct, peak; };
        std::uint64_t so_chunks = 0;
        std::uint64_t os_chunks = 0;
        std::optional<EndpointStats> subjects, objects;
    };
    Strategy strategy = Strategy::Empty;
    std::size_t workers = 0;  // Serial execution counts as one.
    std::optional<std::size_t> first_pattern;  // Zero-based input index for an indexed scan/join.
    struct JoinEstimate {
        std::size_t first, second;  // Input indices of the estimated two-pattern subjoin.
        std::uint64_t rows;
    };
    std::optional<JoinEstimate> estimated_join;
    std::vector<PatternPlan> patterns;
    std::vector<std::string> operators;
};

struct QueryProfile {
    enum class Phase : std::size_t {
        Other, Planning, Scan, Join, Reduction, Filter, Optional, Path, Graph,
        Union, Minus, Values, Bind, Group, Aggregate, Having, Distinct, Sort,
        Project, Output, Count
    };
    struct Timing {
        std::uint64_t elapsed_ns = 0;
        std::array<std::uint64_t, static_cast<std::size_t>(Phase::Count)> phase_ns{};

        std::uint64_t nanoseconds(Phase phase) const { return phase_ns.at(static_cast<std::size_t>(phase)); }
    };
    struct Scan {
        std::uint64_t opens = 0;
        std::uint64_t rows = 0;
        std::uint64_t chunks = 0;
        std::uint64_t disk_reads = 0;
        std::uint64_t disk_hits = 0;
        std::uint64_t decoded_bytes = 0;
    };
    struct PatternProfile {
        Scan reduction;
        Scan merge;
        Scan probe;
        Scan parallel;
        std::uint64_t intermediate_rows = 0;
        std::uint64_t parallel_decoded_rows = 0;
        std::uint64_t group_opens = 0;
        std::uint64_t group_rows = 0;
    };
    struct AlgebraProfile {
        struct Spill {
            std::size_t peak_rows = 0;
            std::uint64_t runs = 0;
            std::uint64_t bytes = 0;
            std::uint64_t merge_passes = 0;
        };
        Scan scans;  // Triple, BGP and property-path cursors.
        std::uint64_t filter_index_bindings = 0;
        std::uint64_t filter_evaluations = 0;
        std::uint64_t filter_passes = 0;
        std::uint64_t exists_checks = 0;
        std::uint64_t exists_matches = 0;  // Pattern matches before negating NOT EXISTS.
        std::uint64_t optional_matches = 0;  // Compatible right-hand rows passing OPTIONAL filters.
        std::uint64_t optional_fallbacks = 0;
        std::uint64_t path_rows = 0;
        std::uint64_t union_branches = 0;
        std::uint64_t union_rows = 0;
        std::uint64_t minus_excluded = 0;
        std::uint64_t values_rows = 0;
        std::uint64_t bind_rows = 0;
        std::uint64_t bind_errors = 0;
        std::uint64_t aggregate_input_rows = 0;
        std::uint64_t count_batches = 0;
        std::uint64_t numeric_batches = 0;
        std::uint64_t term_batches = 0;
        std::uint64_t integer_expression_rows = 0;
        std::size_t aggregate_groups = 0;
        std::size_t group_peak_rows = 0;
        std::uint64_t group_spill_runs = 0;
        std::uint64_t group_spill_bytes = 0;
        std::uint64_t group_merge_passes = 0;
        std::size_t aggregate_distinct_peak_rows = 0;
        std::uint64_t aggregate_distinct_spill_runs = 0;
        std::uint64_t aggregate_distinct_spill_bytes = 0;
        std::uint64_t aggregate_distinct_merge_passes = 0;
        std::size_t aggregate_replay_peak_rows = 0;
        std::uint64_t aggregate_replay_spill_runs = 0;
        std::uint64_t aggregate_replay_spill_bytes = 0;
        std::uint64_t aggregate_replay_merge_passes = 0;
        std::uint64_t having_passes = 0;
        std::uint64_t having_rejections = 0;
        std::uint64_t distinct_input_rows = 0;  // Candidates entering disk-backed projection deduplication.
        std::uint64_t distinct_unique_rows = 0;  // Unique projections passed to the next stage.
        std::uint64_t construct_candidates = 0;
        std::size_t construct_peak_triples = 0;
        std::uint64_t construct_spill_runs = 0;
        std::uint64_t construct_spill_bytes = 0;
        std::uint64_t construct_merge_passes = 0;
        std::uint64_t describe_resources = 0;
        std::uint64_t describe_candidates = 0;
        Spill describe_resource_sort;
        Spill describe_graph_sort;
        std::uint64_t sort_input_rows = 0;
        std::size_t sort_peak_rows = 0;
        std::uint64_t sort_spill_runs = 0;
        std::uint64_t sort_spill_bytes = 0;
        std::uint64_t sort_merge_passes = 0;
        std::size_t peak_workspace_bytes = 0;  // Allocations served by the algebra memory resource.
    };
    QueryPlan plan;
    QueryPlan::Strategy actual_strategy = QueryPlan::Strategy::Empty;
    std::size_t workers = 0;
    std::uint64_t solutions = 0;  // Complete bindings seen before projection deduplication.
    std::uint64_t output_rows = 0;  // ASK counts one row on true, zero on false.
    std::uint64_t offset_rows = 0;  // Rows skipped after projection deduplication.
    std::uint64_t merge_streamed_groups = 0;
    std::uint64_t merge_streamed_rows = 0;
    std::size_t merge_peak_buffer_rows = 0;
    std::uint64_t column_batches = 0;
    std::uint64_t column_input_rows = 0;
    std::uint64_t column_selected_rows = 0;
    std::uint64_t join_batches = 0;
    std::uint64_t join_seed_rows = 0;
    std::uint64_t join_produced_rows = 0;
    std::size_t join_active_workers = 0;
    std::uint64_t bgp_subplans = 0;
    std::uint64_t bgp_rows = 0;
    struct OperatorProfile {
        std::string_view access_path;  // Static operator label.
        std::size_t parent = 0;  // One-based diagnostic node ID; zero denotes the root.
        std::uint64_t input_rows = 0, output_rows = 0, elapsed_ns = 0;
        // Sum of the eager index candidate bounds for reached simple scans, before
        // repeated-variable equality, downstream algebra or early termination.
        std::optional<std::uint64_t> scan_candidate_upper_bound = std::nullopt;
    };
    AlgebraProfile algebra;
    std::vector<OperatorProfile> operators;
    std::vector<PatternProfile> patterns;
    Timing timing;
    std::uint64_t dataset_merge_ns = 0;
};

// Immutable after construction. The ordinary read API runs on the calling thread.
namespace experimental { class MemoryAdjacency; class MemorySession; }

class Store {
public:
    class Transaction;
    using Row = std::vector<std::string_view>;

    Store();

    static Store build(std::istream& triples);
    // Opt-in eager build with exact planner statistics on the new immutable graph.
    // max_predicates is a positive logical record cap (not a process-memory cap);
    // the stored statistics vector's capacity must also fit it. Ordinary build
    // does not collect statistics. Cancellation is checked before/after the
    // ordinary build and while collecting statistics; the initial build itself
    // is not interruptible. No Store is returned on error; input may be consumed.
    static Store build_analyzed(std::istream& triples, std::size_t max_predicates,
                                std::stop_token stop = {});
    // Explicit opt-in budgeted exact resident statistics. Both limits must be
    // positive. Select up to max_predicates buckets with at least min_predicate_rows
    // unique triples, largest bucket first and smallest internal predicate ID on ties.
    // Unselected predicates have no statistics; their planner uses ordinary fallback.
    // The cap bounds logical records and vector capacity, not process memory.
    // Cancellation/input behavior is identical to build_analyzed.
    static Store build_analyzed_budgeted(std::istream& triples, std::size_t max_predicates,
                                         std::uint64_t min_predicate_rows, std::stop_token stop = {});
    static std::uint64_t build_snapshot(std::istream& triples, const std::filesystem::path& path,
                                        std::size_t memory_budget = 0);
    static Store open(const std::filesystem::path& path);
    // Analyze the captured committed generation. Returns the number of predicates.
    static std::size_t analyze(const std::filesystem::path& path);
    static Store open_disk(const std::filesystem::path& path, std::size_t memory_budget);
    static Transaction begin(const std::filesystem::path& path);
    static Transaction begin_disk(const std::filesystem::path& path, std::size_t memory_budget);
    static void checkpoint(const std::filesystem::path& path, std::size_t memory_budget = 0);
    struct CheckpointTiming {
        bool wrote_snapshot = false;
        std::uint64_t wal_segments = 0, optimistic_retries = 0, exclusive_retries = 0;
        std::uint64_t lock_wait_ns = 0, journal_read_ns = 0, prepare_ns = 0, encode_ns = 0;
        std::uint64_t snapshot_sync_ns = 0, publish_ns = 0, wal_cleanup_ns = 0, total_ns = 0;
    };
    // Identical publication and durability semantics as checkpoint().
    static CheckpointTiming checkpoint_with_timing(const std::filesystem::path& path,
                                                   std::size_t memory_budget = 0);
    // PinnedInputs releases the initial shared lock after pinning immutable
    // inputs. It keeps the same validation and locked fallbacks.
    enum class CheckpointPreparation { Default, PinnedInputs };
    static CheckpointTiming checkpoint_with_timing(const std::filesystem::path& path,
                                                   std::size_t memory_budget, CheckpointPreparation preparation);
    static std::uint64_t verify(const std::filesystem::path& path);
    static void backup(const std::filesystem::path& source, const std::filesystem::path& destination);
    static void restore(const std::filesystem::path& source, const std::filesystem::path& destination);
    void save(const std::filesystem::path& path) const;
    enum class Edit { Insert, Delete };
    static std::uint64_t edit_snapshot(const std::filesystem::path& path,
                                       std::istream& triples, Edit edit, std::size_t memory_budget = 0);
    struct UpdateResult {
        std::uint64_t deleted = 0;
        std::uint64_t inserted = 0;
    };
    static UpdateResult update_snapshot(const std::filesystem::path& path,
                                        std::istream& deletions, std::istream& insertions,
                                        std::size_t memory_budget = 0);
    static UpdateResult sparql_update(const std::filesystem::path& path, std::istream& request,
                                      std::size_t memory_budget = 0);

    // The row container is reused. Algebra and disk results borrow views
    // only during the callback. Basic in-memory queries borrow graph terms.
    // An empty view represents an unbound variable.
    void select(const Query& query, const std::function<void(const Row&)>& emit) const;
    // CONSTRUCT emits distinct triples as subject, predicate and object.
    void construct(const Query& query, const std::function<void(const Row&)>& emit,
                   std::size_t workers = 1, std::stop_token stop = {}) const;
    void describe(const Query& query, const std::function<void(const Row&)>& emit,
                  std::size_t workers = 1, std::stop_token stop = {}) const;
    // Workers execute eligible scans and joins. The callback runs on the calling thread.
    static constexpr std::size_t max_query_workers = 64;
    void select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                         std::size_t workers, std::stop_token cancellation = {}) const;
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    // Experimental caller-owned immutable plan for a natural, single-worker
    // analyzed resident SELECT BGP. No cached graph owner or execution state.
    class PreparedSelect {
    public:
        PreparedSelect(const PreparedSelect&) = default;
        PreparedSelect(PreparedSelect&&) noexcept = default;
        PreparedSelect& operator=(const PreparedSelect&) = default;
        PreparedSelect& operator=(PreparedSelect&&) noexcept = default;
    private:
        explicit PreparedSelect(std::shared_ptr<const detail::PreparedResidentBGP> plan)
            : plan_(std::move(plan)) {}
        std::shared_ptr<const detail::PreparedResidentBGP> plan_;
        friend class Store;
    };
    PreparedSelect prepare_resident_select(const Query& query, std::stop_token stop = {}) const;
    // Reject a different graph generation, even with identical bytes or IDs.
    // The caller must prepare again for that generation; no silent stale reuse.
    void select_prepared(const PreparedSelect& prepared, const std::function<void(const Row&)>& emit,
                         std::stop_token stop = {}) const;
#endif
    bool ask(const Query& query) const;
    bool ask_parallel(const Query& query, std::size_t workers, std::stop_token cancellation = {}) const;
    QueryPlan explain(const Query& query, std::size_t workers = 1) const;
    // SELECT emits rows, graph queries emit triples, and ASK reports truth via output_rows.
    QueryProfile profile(const Query& query, const std::function<void(const Row&)>& emit,
                         std::size_t workers = 1, std::stop_token cancellation = {}) const;
    // Runtime metrics for stream transports. Basic disk queries do not construct
    // an unused explanatory plan; plan may be empty.
    QueryProfile profile_runtime(const Query& query, const std::function<void(const Row&)>& emit,
                                 std::size_t workers = 1, std::stop_token cancellation = {}) const;
    enum class JoinAlgorithm { Indexed, Merge, Candidate };
    QueryProfile profile_join(const Query& query, JoinAlgorithm algorithm,
                              const std::function<void(const Row&)>& emit, std::stop_token cancellation = {}) const;
    std::uint64_t size() const;

private:
    friend class DiskReader;
    friend class Dataset;
    friend class experimental::MemoryAdjacency;
    friend class experimental::MemorySession;
    friend class DatasetStore;
    explicit Store(std::shared_ptr<const detail::Graph> graph);

    std::shared_ptr<const detail::Graph> graph_;
};

// A single reader caches immutable views and can extend an unshared v5 overlay on WAL append.
class DiskReader {
public:
    DiskReader(std::filesystem::path path, std::size_t budget) : path_(std::move(path)), budget_(budget) {}
    Store view();
private:
    std::filesystem::path path_;
    std::size_t budget_;
    friend class Store;
    Store view_impl(bool retain_prefix);
    using SegmentFingerprint = std::array<std::uint64_t, 7>;
    std::string generation_, base_generation_;
    std::optional<Store> cached_;
    std::vector<SegmentFingerprint> prefix_;
    std::optional<SegmentFingerprint> cached_base_;
};

enum class EdgeDirection { Out, In, Both };

struct NeighborOptions {
    EdgeDirection direction = EdgeDirection::Out;
    // Empty string means the default graph; nullopt explicitly selects all graphs.
    std::optional<std::string> graph = std::string{};
    std::string predicate;  // Empty means all predicates.
    static constexpr std::size_t max_allowed_edges = 10000;
    std::size_t max_edges = 1000;
    // Optional exact subset, in canonical lexical order during each directional scan.
    // Use either predicate or predicates; if both are empty all predicates are eligible.
    static constexpr std::size_t max_allowed_predicates = 8;
    std::vector<std::string> predicates;
};

struct NeighborEdge {
    std::string graph, subject, predicate, object, neighbor;
    EdgeDirection direction;
};

struct NeighborResult {
    std::vector<NeighborEdge> edges;
    bool truncated = false;
};

struct NeighborhoodStep {
    NeighborEdge edge;
    std::size_t hop;
};

struct NeighborhoodResult {
    std::string root;
    std::size_t examined_edges = 0;
    bool truncated = false;
    std::vector<NeighborhoodStep> discoveries;
};

struct ShortestPathOptions {
    NeighborOptions traversal;
    static constexpr std::size_t max_allowed_hops = 64;
    std::size_t max_hops = 8;
};

struct ShortestPathResult {
    enum class Status { Found, Unreachable, EdgeLimit, HopLimit };
    Status status = Status::Unreachable;
    std::size_t examined_edges = 0;
    std::vector<NeighborEdge> edges;
};

// Bounded, directed personalized PageRank over one graph and an explicit
// predicate subset. This is a local H-hop expansion, not global PageRank.
struct PersonalizedRankOptions {
    std::string graph; // empty means default graph, never all graphs
    std::vector<std::string> predicates; // 1..8 distinct predicate IRIs
    static constexpr std::size_t max_allowed_hops = 8;
    static constexpr std::size_t max_allowed_nodes = 4096;
    static constexpr std::size_t max_allowed_edges = 10000;
    static constexpr std::size_t max_allowed_iterations = 64;
    static constexpr std::size_t max_allowed_top = 100;
    static constexpr std::size_t max_term_bytes = 4096;
    static constexpr std::size_t max_label_bytes = 1024 * 1024;
    static constexpr std::size_t rank_workspace_bytes = 2 * 1024 * 1024;
    static constexpr double damping = 0.85;
    std::size_t max_hops = 3, max_nodes = 512, max_edges = 1000;
    std::size_t iterations = 20, top_k = 20;
};

struct PersonalizedRankNode {
    std::string iri; // canonical RDF IRI token
    std::size_t hop;
    double score;
};

struct PersonalizedRankResult {
    enum class Status { Complete, UnknownSeed, NodeLimit, EdgeLimit, TermLimit, LabelLimit, WorkspaceLimit };
    Status status = Status::UnknownSeed;
    std::string seed, graph;
    std::vector<std::string> predicates;
    std::size_t max_hops = 0;
    std::size_t examined_edges = 0, transition_edges = 0, discovered_nodes = 0, expanded_nodes = 0;
    std::size_t iterations = 0;
    // Mass of all vertices before the returned top-k window (zero if incomplete).
    double total_mass = 0;
    std::vector<PersonalizedRankNode> ranks;
};

// A query dataset uses one default snapshot and zero or more named snapshots.
class Dataset {
public:
    explicit Dataset(Store default_graph) : default_(std::move(default_graph)) {}
    void construct(const Query& query, const std::function<void(const Store::Row&)>& emit,
                   std::size_t workers = 1, std::stop_token stop = {}) const;
    void describe(const Query& query, const std::function<void(const Store::Row&)>& emit,
                  std::size_t workers = 1, std::stop_token stop = {}) const;
    void add_graph(std::string name, Store graph);
    // Visit the default graph (empty name), then each named graph, including empty graphs.
    void visit_graphs(const std::function<void(std::string_view, const Store&)>& visit) const;
    // Indexed one-hop scan of this captured dataset. Return original RDF terms and graph names.
    NeighborResult neighbors(std::string_view node, const NeighborOptions& options = {}) const;
    // Bounded breadth-first discovery. Keep the first witness for each RDF term,
    // including literal leaves, with one shared scan budget across all hops.
    NeighborhoodResult neighborhood(std::string_view node, std::size_t max_hops,
                                    const NeighborOptions& options = {}) const;
    // Search resources in the same captured dataset. The traversal edge budget is global.
    ShortestPathResult shortest_path(std::string_view source, std::string_view target,
                                     const ShortestPathOptions& options = {}) const;
    // Scores are produced only for a complete requested expansion. Boundary
    // vertices at max_hops are dangling; literal/blank endpoints never rank.
    // Cancellation and integrity failures throw, with no partial result.
    PersonalizedRankResult personalized_rank(std::string_view seed, const PersonalizedRankOptions& options,
                                             std::stop_token stop = {}) const;
    void select(const Query& query, const std::function<void(const Store::Row&)>& emit,
                std::size_t workers = 1, std::stop_token stop = {}) const;
    bool ask(const Query& query, std::size_t workers = 1, std::stop_token stop = {}) const;
    QueryPlan explain(const Query& query, std::size_t workers = 1) const;
    QueryProfile profile(const Query& query, const std::function<void(const Store::Row&)>& emit,
                         std::size_t workers = 1, std::stop_token stop = {}) const;
    // Like Store::profile_runtime; retain output, workspace and spill statistics.
    QueryProfile profile_runtime(const Query& query, const std::function<void(const Store::Row&)>& emit,
                                 std::size_t workers = 1, std::stop_token stop = {}) const;
    // Detailed instrumentation is optional and covers eligible graph-pattern nodes.
    QueryProfile profile(const Query& query, const std::function<void(const Store::Row&)>& emit,
                         std::size_t workers, std::stop_token stop, bool operator_details) const;

private:
    friend class Store::Transaction;
    friend class DatasetStore;
    friend class experimental::MemoryAdjacency;
    NeighborResult neighbors_in_scope(std::string_view node, const NeighborOptions& options,
                                      const std::vector<std::string>& predicates) const;
    bool uses_default_store(const Query& query) const;
    void run(const Query& query, const std::function<void(const Store::Row&)>& emit,
             QueryPlan* plan, QueryProfile* profile, std::stop_token stop, std::size_t workspace = 0,
             bool operator_details = false) const;
    Store default_;
    std::map<std::string, Store> named_;
};

struct ShaclResult {
    enum class Kind {
        MinCount, MaxCount, Datatype, Class, NodeKind, In, HasValue, MinLength, MaxLength,
        LanguageIn, UniqueLang, Pattern, Closed, MinInclusive, MaxInclusive, MinExclusive, MaxExclusive,
        Equals, Disjoint, LessThan, LessThanOrEquals, Or, And, Xone, Not, QualifiedMinCount, QualifiedMaxCount, Node
    };
    std::string source_shape, focus_node, path;
    std::uint64_t count = 0, bound = 0;
    Kind kind = Kind::MinCount;
    // A hasValue result only carries the missing term in expected.
    // UniqueLang carries the duplicate tag in expected and its multiplicity in count.
    // LanguageIn carries the language-list node in expected.
    // Or, And and Xone carry the logical-list node in expected.
    // Not carries the referenced leaf node shape in expected.
    // Qualified cardinality carries the matching count/bound and leaf shape in expected.
    // Pattern carries the pattern literal in expected.
    // Closed carries the undeclared predicate in path and its object in value.
    // Inclusive/exclusive numeric limits carry the original limit literal in expected.
    // Property pair rules carry the comparison property IRI in expected.
    // Other value constraints also carry the offending term in value.
    std::string value, expected;
    // For MinLength/MaxLength, bound is the parameter and length is absent
    // for a blank node, which cannot satisfy either string length constraint.
    std::optional<std::uint64_t> length = std::nullopt;
    // An inverse path retains its shapes-graph blank term in path.
    std::string inverse_predicate{};
    // Ordering rules identify the other RDF value in each failing pair.
    std::string comparison_value{};
    // Explicit shape messages, as canonical RDF string/language literal terms.
    std::vector<std::string> messages{};
    // Explicit severity IRI; empty implies the SHACL 1.0 default sh:Violation.
    std::string severity{};
};

using CardinalityViolation = ShaclResult;

// Read-only validation of one captured graph. Empty data_graph selects the
// default; shapes_graph is a distinct named graph. Unsupported shapes throw.
std::vector<ShaclResult> validate_shacl(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph);
std::vector<ShaclResult> validate_shacl(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph, std::stop_token stop);
// Compatibility entry point: reject shapes outside the original cardinality subset.
std::vector<CardinalityViolation> validate_shacl_cardinality(
    const Dataset& dataset, std::string_view data_graph, std::string_view shapes_graph);

// A rejected checked commit consumes the transaction and publishes nothing.
class ShaclViolation final : public std::runtime_error {
public:
    explicit ShaclViolation(std::vector<ShaclResult> violations);
    const std::vector<ShaclResult>& violations() const noexcept { return violations_; }

private:
    std::vector<ShaclResult> violations_;
};

class Store::Transaction {
public:
    Transaction(Transaction&&) noexcept;
    Transaction& operator=(Transaction&&) noexcept;
    ~Transaction();

    std::uint64_t apply(std::istream& triples, Edit edit);
    UpdateResult apply_sparql(std::istream& request);
    UpdateResult apply_sparql(std::istream& request, const Dataset& sources);
    // Bind this transaction's snapshot to the single writable graph IRI.
    UpdateResult apply_sparql_to_graph(std::istream& request, std::string_view graph, const Dataset& sources);
    Store view() const;
    UpdateResult commit();
    void rollback() noexcept;

private:
    friend class Store;
    UpdateResult apply_sparql(std::istream& request, const Dataset* sources, std::string_view graph = {});
    struct State;
    explicit Transaction(std::unique_ptr<State> state);
    std::unique_ptr<State> state_;
};

// Managed datasets publish changes to all graphs through one durable head.
// A versioned read expected a catalog other than the one it could capture.
struct StaleDatasetVersion : std::runtime_error {
    explicit StaleDatasetVersion(const char* message = "dataset version changed; restart exploration")
        : std::runtime_error(message) {}
};

// An optional fresh recorded-write admission check refused before applying
// RDF changes. This says nothing about prior or later attempts with that ID.
struct RecordedStorageReserve : std::runtime_error {
    RecordedStorageReserve() : std::runtime_error("recorded write storage reserve reached") {}
};
struct RecordedStorageProbeUnavailable : std::runtime_error {
    RecordedStorageProbeUnavailable() : std::runtime_error("recorded write storage capacity unavailable") {}
};

// Recorded-write conflicts and capacity refusals are pre-publication
// outcomes for this attempt; neither describes an earlier lost response.
struct RecordedWriteIdConflict : std::invalid_argument {
    RecordedWriteIdConflict() : std::invalid_argument("write request ID is already bound to a different digest") {}
};
struct RecordedReceiptCapacity : std::length_error {
    RecordedReceiptCapacity() : std::length_error("managed write receipt capacity reached") {}
};
struct RecordedGroundAppendInvalid : std::invalid_argument {
    RecordedGroundAppendInvalid() : std::invalid_argument("expected bounded ground N-Triples without blank nodes") {}
};
struct RecordedAppendGraphUnavailable : std::invalid_argument {
    RecordedAppendGraphUnavailable() : std::invalid_argument("recorded ground append graph unavailable") {}
};

class DatasetStore {
public:
    class Transaction;
    struct RecordedWrite {
        std::string digest;
        std::string previous_version;
        std::string committed_version;
        Store::UpdateResult changes{};
    };
    // The absence of a receipt is not proof that a request still in flight failed.
    static std::optional<RecordedWrite> recorded_write(const std::filesystem::path& directory,
                                                       std::string_view request_id);
    static std::optional<RecordedWrite> recorded_write(const std::filesystem::path& directory,
                                                       std::string_view request_id, std::stop_token stop);
    // Replay an existing receipt or admit one coordinated SPARQL write. A positive
    // timeout covers both the first receipt lookup and acquisition of a write view.
    static RecordedWrite update_recorded(const std::filesystem::path& directory,
                                         std::istream& request, std::string_view request_id,
                                         std::string_view digest, std::chrono::milliseconds admission_timeout = {});
    // Prefer a bounded disk view only for the existing eligible ground DATA subset.
    static RecordedWrite update_recorded(const std::filesystem::path& directory,
                                         std::istream& request, std::string_view request_id,
                                         std::string_view digest, std::chrono::milliseconds admission_timeout,
                                         std::size_t prefer_disk_data);
    // Replays an existing receipt, or admits a first recorded write only
    // against the exact expected catalog. A historical restore uses a new
    // catalog version, so a missing receipt cannot authorize an old request.
    static RecordedWrite update_recorded_at(
        const std::filesystem::path& directory, std::istream& request,
        std::string_view request_id, std::string_view digest, std::string_view expected_version,
        std::chrono::milliseconds admission_timeout = {});
    static RecordedWrite update_recorded_at(
        const std::filesystem::path& directory, std::istream& request,
        std::string_view request_id, std::string_view digest, std::string_view expected_version,
        std::chrono::milliseconds admission_timeout, std::size_t prefer_disk_data);
    // Replays an existing receipt for the identical guarded request, or
    // validates the staged final graph and publishes it atomically with a
    // receipt at the exact reviewed catalog version. The digest binds the
    // operation, original version and both graph selectors. No LOAD resolver.
    // The request is at most 1 MiB; this is an eager, local API.
    static RecordedWrite update_recorded_validated_at(
        const std::filesystem::path& directory, std::string_view request,
        std::string_view request_id, std::string_view expected_version,
        std::string_view data_graph, std::string_view shapes_graph,
        std::chrono::milliseconds admission_timeout = {},
        std::uint64_t minimum_available_bytes = 0);
    // Append a bounded, ground N-Triples batch to one registered named graph,
    // fenced to the original catalog and atomically recorded. The trusted
    // local API derives its digest from the exact body, graph and version;
    // retries cannot create, replace or delete graphs or introduce blanks.
    static RecordedWrite append_ground_recorded_at(
        const std::filesystem::path& directory, std::string_view request,
        std::string_view graph, std::string_view request_id, std::string_view expected_version,
        std::size_t graph_workspace = 64 * 1024 * 1024,
        std::chrono::milliseconds admission_timeout = {},
        std::uint64_t minimum_available_bytes = 0);
    // Explicit opt-in: check free capacity only for a fresh coordinated
    // recorded write after receipt replay and fence checks. Zero disables
    // the check. An empty expected_version has unfenced semantics.
    static RecordedWrite update_recorded_with_reserve(
        const std::filesystem::path& directory, std::istream& request,
        std::string_view request_id, std::string_view digest, std::string_view expected_version,
        std::chrono::milliseconds admission_timeout, std::size_t prefer_disk_data,
        std::uint64_t minimum_available_bytes);
    struct WriteReceiptUsage {
        std::string version;
        std::size_t used;
        std::size_t limit;
    };
    // Capture receipt counts from one committed catalog, not service configuration.
    static WriteReceiptUsage write_receipt_usage(const std::filesystem::path& directory);
    static WriteReceiptUsage write_receipt_usage(const std::filesystem::path& directory, std::stop_token stop);
    struct ActiveReceiptEntry {
        std::string request_id;
        RecordedWrite receipt;
    };
    struct ActiveReceiptPage {
        WriteReceiptUsage usage;
        std::vector<ActiveReceiptEntry> entries;
        std::optional<std::string> next_after;
    };
    // Enumerate only the bounded active ledger, in ascending request-ID order.
    // The cursor is exclusive; continuation always compares the original
    // catalog version. Cold/archived receipts are deliberately not listed.
    static ActiveReceiptPage list_active_receipts(const std::filesystem::path& directory,
        std::size_t limit = 50, std::optional<std::string_view> after = {},
        std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    struct WriteReceiptPolicy {
        WriteReceiptUsage usage;
        bool require_fenced_receipts;
    };
    static WriteReceiptPolicy write_receipt_policy(const std::filesystem::path& directory);
    // One-way opt-in. Existing receipts survive; older binaries reject the new format.
    static WriteReceiptPolicy enable_fenced_receipts(
        const std::filesystem::path& directory, std::string_view expected_version);
    struct WriteReceiptRotationPreflight {
        WriteReceiptUsage usage;
        std::size_t verified_pages;
        std::size_t verified_inline;
        bool permanent_reader_lock;
    };
    // Verify all receipt rows at one exact, reader-pinned catalog. Read-only:
    // this neither authorizes retirement nor creates recoverable archive evidence.
    static WriteReceiptRotationPreflight preflight_write_receipt_rotation(
        const std::filesystem::path& directory, std::string_view expected_version, std::stop_token stop = {});
    // Read one receipt from the specified archive catalog, without restoring.
    // Missing means not observed in this archive, not that it never committed.
    static std::optional<RecordedWrite> backup_recorded_write(
        const std::filesystem::path& backup, std::string_view expected_archive_id,
        std::string_view request_id, std::stop_token stop = {});
    struct WriteReceiptArchivePreflight {
        WriteReceiptUsage usage;
        std::string archive_id;
        std::size_t archive_graphs;
        std::size_t matched_receipts;
    };
    // Verify archive graph components and exact receipt content against a
    // reader-pinned protected catalog. Does not establish RDF equivalence,
    // source version provenance, or authorization to retire receipts.
    static WriteReceiptArchivePreflight preflight_write_receipt_archive(
        const std::filesystem::path& directory, std::string_view expected_version,
        const std::filesystem::path& backup, std::string_view expected_archive_id,
        std::stop_token stop = {});
    struct WriteReceiptSegmentPreparation {
        WriteReceiptArchivePreflight preflight;
        std::string segment_id;
    };
    // Stage/verify an isolated candidate from exact protected catalogs.
    // Does not modify the managed HEAD, bind a segment, or reclaim receipts.
    static WriteReceiptSegmentPreparation stage_write_receipt_segment(
        const std::filesystem::path& directory, std::string_view expected_version,
        const std::filesystem::path& backup, std::string_view expected_archive_id,
        const std::filesystem::path& candidate, std::stop_token stop = {});
    static WriteReceiptSegmentPreparation verify_write_receipt_segment(
        const std::filesystem::path& directory, std::string_view expected_version,
        const std::filesystem::path& backup, std::string_view expected_archive_id,
        const std::filesystem::path& candidate, std::string_view expected_segment_id,
        std::stop_token stop = {});
    struct WriteReceiptRotation {
        std::string previous_version;
        WriteReceiptUsage usage;
        std::string segment_id;
        std::size_t rotated_receipts;
        std::size_t cold_segments;
    };
    // Publish exactly the validated active receipt set as a durable cold
    // binding. A stale catalog or mismatched candidate cannot retire rows.
    // Publication changes the catalog version and frees only active quota;
    // old page files remain until independently verified vacuum.
    static WriteReceiptRotation rotate_write_receipts(
        const std::filesystem::path& directory, std::string_view expected_version,
        const std::filesystem::path& backup, std::string_view expected_archive_id,
        const std::filesystem::path& candidate, std::string_view expected_segment_id,
        std::stop_token stop = {});
    struct WriteReceiptSegmentStatus {
        WriteReceiptUsage usage;
        std::vector<std::string> segment_ids;
        std::size_t segment_limit, archived_receipts, entries_per_segment_limit;
    };
    // Full receipt integrity check of a single reader-pinned catalog, usable
    // to find the binding after a lost rotation response.
    static WriteReceiptSegmentStatus write_receipt_segment_status(
        const std::filesystem::path& directory, std::stop_token stop = {});
    // Fail if the reader-pinned version differs from the reviewed version;
    // no partial counts or rotation authorization are returned.
    static WriteReceiptSegmentStatus write_receipt_segment_status_at(
        const std::filesystem::path& directory, std::string_view expected_version,
        std::stop_token stop = {});
    struct WriteReceiptSegmentCompaction {
        std::string previous_version;
        WriteReceiptUsage usage;
        std::size_t segments_before, segments_after, merged_receipts;
    };
    // Merge bounded immutable cold segments without removing or changing any
    // receipt. Exact version, durable replacement references, active quota
    // untouched; obsolete files remain available to pinned readers.
    static WriteReceiptSegmentCompaction compact_write_receipt_segments(
        const std::filesystem::path& directory, std::string_view expected_version,
        std::stop_token stop = {});
    // Publish one shared operator policy (1024 or 4096); lowering never evicts receipts.
    // Restore uses the default policy; a larger quota must be selected again explicitly.
    static WriteReceiptUsage set_write_receipt_limit(const std::filesystem::path& directory, std::size_t limit);
    // Opt-in operator compare-and-swap: compare the reviewed catalog under
    // the publication lock before changing the quota or accepting a no-op.
    static WriteReceiptUsage set_write_receipt_limit_at(const std::filesystem::path& directory, std::size_t limit,
                                                        std::string_view expected_version);

    struct ProtocolWriteResult {
        Store::UpdateResult changes;
        bool used_bounded_data = false;
    };
    // Commit one SPARQL Update. Prefer the bounded disk view only for DATA
    // batches without blank nodes, confined to at most eight already registered
    // graphs with sufficient workspace for equal per-graph shares.
    // Other requests use the ordinary transaction; no LOAD resolver is installed.
    static ProtocolWriteResult update_preferring_disk_data(const std::filesystem::path& directory,
                                                          std::istream& request, std::size_t workspace);
    // A positive timeout covers acquiring a pinned write view, not executing the update.
    static ProtocolWriteResult update_preferring_disk_data(const std::filesystem::path& directory,
                                                          std::istream& request, std::size_t workspace,
                                                          std::chrono::milliseconds admission_timeout);
    static ProtocolWriteResult update_preferring_disk_data(const std::filesystem::path& directory,
                                                          std::istream& request, std::size_t workspace,
                                                          std::chrono::milliseconds admission_timeout,
                                                          bool coordinate_writes);
    static void create(const std::filesystem::path& directory, const Dataset& initial);
    static Dataset open(const std::filesystem::path& directory);
    // Acquire an eager read view of exactly this catalog. Reject stale versions
    // before opening any graph component; no managed write admission is needed.
    static Dataset open_at(const std::filesystem::path& directory, std::string_view expected_version);
    // Cancellable reader-pin acquisition, snapshot decode and WAL batch boundaries.
    // Does not interrupt an in-progress filesystem call or every index operation.
    static Dataset open_eager(
        const std::filesystem::path& directory, std::optional<std::string_view> expected_version,
        std::stop_token stop);
    // Pin the committed catalog and open only this exact graph, with its WAL.
    // Use an empty name for the default or <iri> for a named graph.
    // A missing graph is an error, even when other graphs are empty.
    static Store open_graph(const std::filesystem::path& directory, std::string_view graph,
                            std::size_t graph_workspace = 0);
    // A version check and selected graph acquisition use the same reader pin.
    // Stale expectations fail before looking up or opening the requested graph.
    static Store open_graph(const std::filesystem::path& directory, std::string_view graph,
                            std::size_t graph_workspace, std::optional<std::string_view> expected_version,
                            std::stop_token stop = {});
    // Pin one catalog and open its graphs through their disk indexes.
    // The workspace is per graph; the catalog and OS cache are separate.
    static Dataset open_disk(const std::filesystem::path& directory, std::size_t graph_workspace);
    // Cooperatively cancels disk view acquisition, including a busy reader
    // pin and WAL replay. Does not interrupt an in-flight filesystem call.
    static Dataset open_disk(const std::filesystem::path& directory, std::size_t graph_workspace,
                             std::stop_token stop);
    // The token identifies exactly the committed catalog used for this view.
    // A stale expectation is rejected while pinned, before opening graph payloads.
    static std::pair<Dataset, std::string> open_versioned_disk(
        const std::filesystem::path& directory, std::size_t graph_workspace,
        std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    // Visit disk-backed graphs in catalog order under one shared reader pin.
    // Keep only one graph open at a time. The callback must not retain its
    // Store or perform maintenance that needs an exclusive catalog reader lock.
    static void visit_versioned_disk_graphs(
        const std::filesystem::path& directory, std::size_t graph_workspace,
        std::string_view expected_version,
        const std::function<void(std::string_view, const Store&)>& visit, std::stop_token stop = {});
    // Validate the whole catalog version while pinned, but open only the requested
    // graph's disk view. Pass empty for the default or <iri> for a named graph.
    static std::pair<Store, std::string> open_versioned_disk_graph(
        const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
        std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    // Query-only named scope: a registered graph is opened under the version
    // pin and other graphs are omitted. An absent name yields an empty dataset
    // (SPARQL GRAPH missing semantics), not a strict graph-resource error.
    static std::pair<Dataset, std::string> open_versioned_disk_named_scope(
        const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
        std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    // Query-only version-pinned scope for up to 16 constant graph names.
    // Duplicates share a view; absent named graphs are omitted. The ordinary
    // default view is only opened when explicitly required by the query.
    static std::pair<Dataset, std::string> open_versioned_disk_query_scope(
        const std::filesystem::path& directory, const std::vector<std::string_view>& named,
        bool include_default, std::size_t graph_workspace,
        std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    // Opt-in, single-worker cache for one disk graph (default or named). Every
    // call revalidates the catalog and WAL component bytes under a fresh
    // pin; the retained view owns no catalog reader lock.
    class DefaultReadCache {
    public:
        DefaultReadCache();
        ~DefaultReadCache();
        DefaultReadCache(const DefaultReadCache&) = delete;
        DefaultReadCache& operator=(const DefaultReadCache&) = delete;
        void reset();
    private:
        friend class DatasetStore;
        struct State;
        std::unique_ptr<State> state_;
    };
    static std::pair<Store, std::string> open_cached_default_disk(
        const std::filesystem::path& directory, std::size_t graph_workspace,
        DefaultReadCache& cache, std::optional<std::string_view> expected_version = {},
        std::stop_token stop = {});
    // Same bounded cache, for exactly one constant named GRAPH scope.
    // An absent name returns an empty Dataset; switching names cannot reuse old data.
    static std::pair<Dataset, std::string> open_cached_named_disk_scope(
        const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
        DefaultReadCache& cache, std::optional<std::string_view> expected_version = {}, std::stop_token stop = {});
    // Collect the named sources required by a protocol dataset from one pinned
    // catalog. The resulting Dataset's ordinary default graph is empty; the
    // query supplies the protocol's default-merge and named visibility clauses.
    // Names are exact local IRI tokens, never external sources.
    static Dataset open_protocol_sources(const std::filesystem::path& directory,
                                         const std::vector<std::string>& defaults,
                                         const std::vector<std::string>& named,
                                         std::size_t graph_workspace = 0, std::stop_token stop = {});
    struct GraphInfo {
        std::string name;  // Empty for the default graph.
        std::uint64_t triples = 0;
        std::size_t wal_segments = 0;
    };
    struct GraphValidation {
        std::string version;
        std::vector<ShaclResult> violations;
    };
    // Capture only the requested data and distinct named shapes graph from
    // one committed catalog. Empty data_graph selects the default graph.
    // Reject a stale version before resolving or opening either graph.
    static GraphValidation validate_graph(const std::filesystem::path& directory, std::string_view data_graph,
                                         std::string_view shapes_graph, std::size_t graph_workspace = 0,
                                         std::optional<std::string_view> expected_version = {});
    static GraphValidation validate_graph(const std::filesystem::path& directory, std::string_view data_graph,
        std::string_view shapes_graph, std::size_t graph_workspace,
        std::optional<std::string_view> expected_version, std::stop_token stop);
    // Return the committed catalog token without opening graph payloads.
    static std::string committed_version(const std::filesystem::path& directory);
    struct RetrievalChanges {
        std::string version, coverage;  // Opaque base + WAL prefix identity.
        std::vector<std::string> subjects;
    };
    // An empty prior coverage captures metadata only. Otherwise inspect the
    // verified append-only suffix, returning distinct affected IRI subjects.
    static RetrievalChanges retrieval_changes(const std::filesystem::path& directory, std::string_view graph,
                                               std::string_view predicate, std::string_view prior = {},
                                               std::optional<std::string_view> version = {});
    // Capture the committed HEAD. The default graph comes first, even when empty.
    // Listing reads only the catalog; it does not verify graph data.
    static std::vector<std::string> list_graphs(const std::filesystem::path& directory);
    static std::vector<std::string> list_graphs(const std::filesystem::path& directory, std::stop_token stop);
    struct GraphPage {
        std::string version;
        std::vector<std::string> names;  // RDF terms, or empty for the default graph.
        std::optional<std::size_t> next_offset;
    };
    static constexpr std::size_t max_graph_page = 100;
    // Limit results from one committed catalog without opening RDF graph payloads.
    // Subsequent pages must use the first page's version or fail as stale.
    static GraphPage list_graph_page(const std::filesystem::path& directory,
                                     std::size_t offset, std::size_t limit,
                                     std::optional<std::string_view> expected_version = {});
    static GraphPage list_graph_page(const std::filesystem::path& directory,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version,
        std::stop_token stop);
    struct GraphWalPage {
        GraphPage page;
        std::vector<std::size_t> wal_segments; // Same order as page.names.
    };
    // List committed WAL chain lengths without opening graph components.
    static GraphWalPage list_graph_wal_page(const std::filesystem::path& directory,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version = {});
    static GraphWalPage list_graph_wal_page(const std::filesystem::path& directory,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version,
        std::stop_token stop);
    struct GraphWalSizePage {
        GraphWalPage catalog;
        std::vector<std::uint64_t> wal_logical_bytes; // Active segments only, aligned to catalog.page.names.
    };
    // Stat active regular WAL files under the same reader pin; never read payloads.
    static GraphWalSizePage list_graph_wal_size_page(const std::filesystem::path& directory,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version = {});
    static GraphWalSizePage list_graph_wal_size_page(const std::filesystem::path& directory,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_version,
        std::stop_token stop);
    // Count committed triples after replay; opens one graph at a time.
    static std::vector<GraphInfo> info(const std::filesystem::path& directory);
    struct VersionedInfo {
        std::string version;
        std::vector<GraphInfo> graphs;
    };
    // Count committed triples after WAL replay, using one catalog pin.
    // A nonzero graph workspace opens one graph at a time through its disk index.
    static VersionedInfo info_versioned(const std::filesystem::path& directory,
        std::optional<std::string_view> expected_version = {}, std::size_t graph_workspace = 0);
    // Cancellation covers catalog admission and replay. No partial counts
    // are returned, and the captured catalog remains unchanged.
    static VersionedInfo info_versioned(const std::filesystem::path& directory,
        std::optional<std::string_view> expected_version, std::size_t graph_workspace, std::stop_token stop);
    struct ScopedGraphInfo {
        std::string version;
        GraphInfo graph;
    };
    // Count only the selected graph after replay, under the same pin used to
    // check the optional version. Empty name selects the default.
    static ScopedGraphInfo info_graph(const std::filesystem::path& directory, std::string_view graph,
        std::optional<std::string_view> expected_version = {}, std::size_t graph_workspace = 0);
    static ScopedGraphInfo info_graph(const std::filesystem::path& directory, std::string_view graph,
        std::optional<std::string_view> expected_version, std::size_t graph_workspace, std::stop_token stop);
    struct Health {
        std::size_t graphs = 0, named_graphs = 0, wal_segments = 0;
    };
    // Check one pinned catalog and its component metadata, without reading RDF payloads.
    static Health health(const std::filesystem::path& directory);
    struct VersionedHealth {
        std::string version;
        Health counts;
    };
    // Report the version verified by the metadata probe, rather than a later HEAD.
    // An already stale token fails before opening component metadata.
    static VersionedHealth health_versioned(const std::filesystem::path& directory,
                                             std::optional<std::string_view> expected_version = {});
    static VersionedHealth health_versioned(const std::filesystem::path& directory,
                                             std::optional<std::string_view> expected_version, std::stop_token stop);
    struct HealthReceiptUsage {
        VersionedHealth health;
        WriteReceiptUsage receipts;
    };
    // The receipt usage is catalog metadata, not verification of receipt leaf files.
    static HealthReceiptUsage health_with_receipt_usage(const std::filesystem::path& directory,
        std::optional<std::string_view> expected_version, std::stop_token stop);
    struct HealthReceiptHeadroom {
        HealthReceiptUsage active;
        std::size_t cold_segments_used, cold_segments_limit;
    };
    // Counts of cold segment references in the same catalog pin. This is
    // admission capacity metadata, not a verification of archived receipts
    // or proof that any rotation/compaction is authorized.
    static HealthReceiptHeadroom health_with_receipt_headroom(const std::filesystem::path& directory,
        std::optional<std::string_view> expected_version, std::stop_token stop);
    struct GraphHealth {
        std::string version, name;  // Empty name is the default graph.
        std::size_t wal_segments;
    };
    // Check the selected graph's component metadata under a single catalog pin.
    // Stale expected versions are rejected before opening the selected graph.
    static GraphHealth health_graph(const std::filesystem::path& directory, std::string_view graph,
                                    std::optional<std::string_view> expected_version = {});
    static GraphHealth health_graph(const std::filesystem::path& directory, std::string_view graph,
                                    std::optional<std::string_view> expected_version, std::stop_token stop);
    // Update optional planner statistics for each committed graph. Returns
    // the sum of per-graph predicate counts; does not publish a new catalog.
    static std::size_t analyze(const std::filesystem::path& directory);
    struct AnalyzeGraphResult {
        std::string version;
        std::size_t predicates;
    };
    // Refresh only one graph's statistics sidecar from one committed catalog.
    // Pass empty for default or <iri>. A stale catalog writes no sidecar.
    static AnalyzeGraphResult analyze_graph(const std::filesystem::path& directory, std::string_view graph,
                                            std::optional<std::string_view> expected_version = {});
    static AnalyzeGraphResult analyze_graph(const std::filesystem::path& directory, std::string_view graph,
                                            std::optional<std::string_view> expected_version, std::stop_token stop);
    // Prepare under a reader pin instead of holding the publication lock.
    // A busy publication lock defers without replacing the sidecar (nullopt);
    // a changed catalog rejects the staged statistics as stale.
    static std::optional<AnalyzeGraphResult> analyze_graph_yielding(
        const std::filesystem::path& directory, std::string_view graph,
        std::optional<std::string_view> expected_version = {});
    // Cancellation before publication preserves the previous sidecar. Once
    // the sidecar has been renamed, finish its sync rather than report that
    // an already-published result was cancelled.
    static std::optional<AnalyzeGraphResult> analyze_graph_yielding(
        const std::filesystem::path& directory, std::string_view graph,
        std::optional<std::string_view> expected_version, std::stop_token stop);
    // An explicit nonzero graph workspace streams disk indexes and merges
    // effective WAL changes using private spilling indexes; zero stays eager.
    static std::optional<AnalyzeGraphResult> analyze_graph_yielding(
        const std::filesystem::path& directory, std::string_view graph,
        std::optional<std::string_view> expected_version, std::size_t graph_workspace, std::stop_token stop);
    // Validate the catalog's committed snapshots, indexes and WAL without changing them.
    // Verifies one graph at a time; returns the number of graphs including the default.
    static std::size_t verify(const std::filesystem::path& directory);
    struct VerificationResult {
        std::string version;
        std::size_t graphs;
    };
    // Verify all live graphs under the same pin used to compare the optional
    // version. The receipt describes the verified catalog, not a later HEAD.
    static VerificationResult verify_versioned(const std::filesystem::path& directory,
                                               std::optional<std::string_view> expected_version = {});
    // Cancellation covers reader admission, catalog/receipt checks, snapshot
    // indexes and WAL replay. A cancelled check never returns a receipt.
    static VerificationResult verify_versioned(const std::filesystem::path& directory,
                                               std::optional<std::string_view> expected_version,
                                               std::stop_token stop);
    // Verify only the selected graph's committed snapshot, index and WAL; return
    // the catalog version that was checked. Use empty for default or <iri>.
    // A stale expected version is rejected before opening even the selected graph.
    static std::string verify_graph(const std::filesystem::path& directory, std::string_view graph,
                                    std::optional<std::string_view> expected_version = {});
    static std::string verify_graph(const std::filesystem::path& directory, std::string_view graph,
                                    std::optional<std::string_view> expected_version, std::stop_token stop);
    struct GraphVerification {
        std::string version;
        std::uint64_t triples;
    };
    // Exact post-WAL count from the same pinned verification, not a later read.
    static GraphVerification verify_graph_with_count(const std::filesystem::path& directory,
        std::string_view graph, std::optional<std::string_view> expected_version = {},
        std::stop_token stop = {});
    // Verify the live catalog, then remove obsolete component files. Busy readers cause EWOULDBLOCK.
    static std::size_t vacuum(const std::filesystem::path& directory);
    struct VacuumProgress {
        enum class Phase { WaitingForWriter, CheckingReaders, Verifying, GraphVerified, Reclaiming, FilesUnlinked, Complete, Prepared, Deferred, Previewing, PreviewComplete };
        Phase phase;
        std::size_t verified_graphs, total_graphs, removed_files;
        std::string_view graph; // Only for GraphVerified; empty means the default graph.
    };
    // Progress is synchronous and advisory. Never re-enter the operation
    // from the observer. The graph view is only valid during its call.
    static std::size_t vacuum(const std::filesystem::path& directory,
                              const std::function<void(const VacuumProgress&)>& observer);
    enum class VacuumPolicy { VerifyUnderExclusiveLocks, VerifyBeforeExclusiveLocks };
    struct VacuumResult {
        std::size_t removed_files = 0;
        bool deferred = false;
    };
    // The opt-in policy verifies the committed generation under a shared
    // reader pin. It never deletes files if the catalog/components or lock
    // availability change before the final, exclusive reclamation step.
    static VacuumResult vacuum_with_policy(const std::filesystem::path& directory, VacuumPolicy policy,
                                            const std::function<void(const VacuumProgress&)>& observer = {});
    // Verify and reclaim only for the selected catalog. An already stale
    // token throws StaleDatasetVersion; a prepared attempt can still defer
    // before reclamation if its catalog, components, or locks change.
    static VacuumResult vacuum_at(const std::filesystem::path& directory, std::string_view expected_version,
                                  VacuumPolicy policy, const std::function<void(const VacuumProgress&)>& observer = {});
    struct VacuumPreview {
        std::string version;
        std::size_t reclaimable_files = 0;
        std::uintmax_t reclaimable_logical_bytes = 0;
        bool would_remove_graph_owners = false;
        bool deferred = false;
        std::size_t reclaimable_cold_files = 0;
        std::uintmax_t reclaimable_cold_logical_bytes = 0;
        std::size_t unverified_cold_files = 0;
    };
    // Verify and count candidates under the same locks as a real vacuum.
    // Reports file lengths, not the number of disk blocks that would be freed.
    static VacuumPreview preview_vacuum(const std::filesystem::path& directory, VacuumPolicy policy,
                                        std::optional<std::string_view> expected_version = {},
                                        const std::function<void(const VacuumProgress&)>& observer = {});
    // Explicit opt-in for obsolete cold receipt object reclamation. Only
    // protected managed catalogs and an exact reviewed version are accepted.
    // Unverified orphan bytes are retained; live references are fully checked.
    static VacuumResult vacuum_cold_at(const std::filesystem::path& directory, std::string_view expected_version,
                                         VacuumPolicy policy, const std::function<void(const VacuumProgress&)>& observer = {});
    static VacuumPreview preview_vacuum_cold_at(const std::filesystem::path& directory, std::string_view expected_version,
                                         VacuumPolicy policy, const std::function<void(const VacuumProgress&)>& observer = {});
    struct DatasetCopyProgress {
        enum class Phase { Started, GraphCopied, Publishing, Complete };
        Phase phase;
        std::size_t copied_graphs, total_graphs;
    };
    // Progress is advisory; observer failures do not alter publication.
    using DatasetCopyObserver = std::function<void(const DatasetCopyProgress&)>;
    // Both operations publish to a new directory and verify graphs one at a time.
    static void backup(const std::filesystem::path& directory, const std::filesystem::path& destination);
    struct BackupResult {
        std::string source_version;
        std::size_t graphs;
    };
    // Compare the optional source token under the same reader pin as the backup.
    // The receipt describes the captured source, not the archive's own identity.
    static BackupResult backup_versioned(const std::filesystem::path& directory,
                                         const std::filesystem::path& destination,
                                         std::optional<std::string_view> expected_version = {});
    static void restore(const std::filesystem::path& backup, const std::filesystem::path& destination);
    // Validate the backup catalog and each referenced backup snapshot and index.
    // No destination or staging directory is created. Returns the number of graphs.
    static std::size_t verify_backup(const std::filesystem::path& backup);
    // Verify only the selected archive snapshot and index; not an archive-wide check.
    static std::string verify_backup_graph(const std::filesystem::path& backup, std::string_view graph,
        std::optional<std::string_view> expected_archive_id = {});
    static std::string verify_backup_graph(const std::filesystem::path& backup, std::string_view graph,
        std::optional<std::string_view> expected_archive_id, std::stop_token stop);
    struct BackupGraphVerification {
        std::string archive_id;
        std::uint64_t triples;
    };
    // Verify one graph and return its exact checked count without materializing
    // a query store. The archive identity and count describe the same check.
    static BackupGraphVerification verify_backup_graph_with_count(const std::filesystem::path& backup,
        std::string_view graph, std::optional<std::string_view> expected_archive_id = {},
        std::stop_token stop = {});
    // Materialize one integrity-checked archive graph without restoring a dataset.
    static Store open_backup_graph(const std::filesystem::path& backup, std::string_view graph,
        std::optional<std::string_view> expected_archive_id = {});
    static Store open_backup_graph(const std::filesystem::path& backup, std::string_view graph,
        std::optional<std::string_view> expected_archive_id, std::stop_token stop);
    struct BackupGraphPage {
        std::string archive_id;
        std::vector<std::string> names;
        std::optional<std::size_t> next_offset;
    };
    // Read only the backup catalog. Does not verify graph snapshot files.
    static BackupGraphPage list_backup_graph_page(const std::filesystem::path& backup,
        std::size_t offset, std::size_t limit, std::optional<std::string_view> expected_archive_id = {});
    struct BackupArchiveReceipt {
        std::string source_version;
        std::string archive_id;
        std::size_t graphs;
    };
    struct BackupArchiveVerification {
        std::string archive_id;
        std::size_t graphs;
    };
    // The archive ID is allocated when saving the backup. It identifies that
    // archive, not the source version or a content signature.
    static BackupArchiveReceipt backup_with_archive_id(
        const std::filesystem::path& directory, const std::filesystem::path& destination,
        std::optional<std::string_view> expected_source_version = {});
    static BackupArchiveReceipt backup_with_archive_id(
        const std::filesystem::path& directory, const std::filesystem::path& destination,
        std::optional<std::string_view> expected_source_version, const DatasetCopyObserver& observer);
    static BackupArchiveReceipt backup_with_archive_id(
        const std::filesystem::path& directory, const std::filesystem::path& destination,
        std::optional<std::string_view> expected_source_version, const DatasetCopyObserver& observer,
        std::stop_token stop);
    static BackupArchiveVerification verify_backup_archive(
        const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id = {});
    struct BackupArchiveReceiptUsage {
        BackupArchiveVerification archive;
        std::size_t used;
        std::size_t restore_limit;
    };
    struct BackupInventory {
        BackupArchiveReceiptUsage usage;
        std::vector<GraphInfo> graphs;
    };
    // Verify and count each archived graph from the same reviewed catalog.
    // An archive has no live WAL; per-graph wal_segments is always zero.
    static BackupInventory verify_backup_inventory(const std::filesystem::path& backup,
        std::optional<std::string_view> expected_archive_id = {}, std::optional<std::size_t> restore_limit = {});
    static BackupInventory verify_backup_inventory(const std::filesystem::path& backup,
        std::optional<std::string_view> expected_archive_id, std::optional<std::size_t> restore_limit,
        std::stop_token stop);
    // Verify the whole archive, then report retained receipts and the quota
    // a fresh restore would use. No data is restored or changed.
    static BackupArchiveReceiptUsage verify_backup_receipt_usage(
        const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id = {});
    static BackupArchiveReceiptUsage verify_backup_receipt_usage(
        const std::filesystem::path& backup, std::optional<std::string_view> expected_archive_id,
        std::stop_token stop);
    // Forecast an explicitly selected restore limit (1024 or 4096).
    static BackupArchiveReceiptUsage verify_backup_receipt_usage_for_limit(
        const std::filesystem::path& backup, std::size_t restore_limit,
        std::optional<std::string_view> expected_archive_id = {});
    static BackupArchiveReceiptUsage verify_backup_receipt_usage_for_limit(const std::filesystem::path& backup, std::size_t restore_limit,
        std::optional<std::string_view> expected_archive_id, std::stop_token stop);
    // Match the ID of the same catalog used to restore, before opening graphs.
    static void restore_with_archive_id(const std::filesystem::path& backup,
                                        const std::filesystem::path& destination,
                                        std::string_view expected_archive_id);
    struct RestoreReceipt {
        std::string archive_id;
        std::string restored_version;
        std::size_t graphs;
    };
    // Return the identifiers of this exact copy only after publication and
    // parent-directory sync. The new catalog version is not the source version.
    static RestoreReceipt restore_with_receipt(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::optional<std::string_view> expected_archive_id = {});
    // Require this many free write-receipt slots on the restored catalog.
    // The same archive catalog is used for the check and the copy. A failed
    // check does not publish a destination. Zero adds no requirement.
    static RestoreReceipt restore_with_receipt_headroom(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::size_t minimum_remaining, std::optional<std::string_view> expected_archive_id = {});
    // Apply an explicit destination limit in the same publication as the restore.
    static RestoreReceipt restore_with_receipt_policy(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
        std::optional<std::string_view> expected_archive_id = {});
    struct RestoreReceiptWithUsage {
        RestoreReceipt receipt;
        std::size_t used, limit;
    };
    // Report receipt usage from the exact catalog that was published, even if
    // a different process opens and writes to the destination immediately.
    static RestoreReceiptWithUsage restore_with_receipt_usage(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
        std::optional<std::string_view> expected_archive_id = {});
    static RestoreReceiptWithUsage restore_with_receipt_usage(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
        std::optional<std::string_view> expected_archive_id, const DatasetCopyObserver& observer);
    static RestoreReceiptWithUsage restore_with_receipt_usage(
        const std::filesystem::path& backup, const std::filesystem::path& destination,
        std::size_t minimum_remaining, std::optional<std::size_t> restore_limit,
        std::optional<std::string_view> expected_archive_id, const DatasetCopyObserver& observer,
        std::stop_token stop);
    // Compact changed graphs and publish one catalog. Returns the number compacted.
    // graph_workspace limits each graph's working memory. The catalog is held separately.
    static std::size_t checkpoint(const std::filesystem::path& directory, std::size_t graph_workspace = 0);
    struct CheckpointProgress {
        enum class Phase { WaitingForLock, Started, GraphStaged, Publishing, Complete, Retrying, WaitingToPublish, Restaging, Deferred };
        Phase phase;
        std::size_t staged_graphs, total_graphs;
        std::string_view graph; // Only for GraphStaged; empty means the default graph.
    };
    // Builds replacements under a reader pin, then takes the writer lock to
    // validate and publish. Over-limit append-only changes can trigger one
    // unlocked restage. A remaining conflict retries once under the writer
    // lock. Progress can repeat after Restaging or Retrying. Do not re-enter the
    // dataset from the observer. The graph view is valid only during its
    // call. If the observer throws, reporting stops without affecting compaction.
    static std::size_t checkpoint(const std::filesystem::path& directory, std::size_t graph_workspace,
                                  const std::function<void(const CheckpointProgress&)>& observer);
    struct CheckpointTiming {
        struct Attempt {
            bool locked_rebuild = false;
            std::size_t staged_graphs = 0;
            std::uint64_t writer_wait_ns = 0, writer_hold_ns = 0;
            std::uint64_t catalog_pin_ns = 0, graph_open_replay_ns = 0, encode_ns = 0;
            std::uint64_t snapshot_sync_ns = 0, revalidate_ns = 0;
            std::uint64_t install_ns = 0, catalog_publish_ns = 0;
        };
        std::size_t compacted_graphs = 0, attempt_count = 0;
        std::array<Attempt, 3> attempts{};
        std::uint64_t total_ns = 0;
    };
    // Reports each attempt separately, with no change to durability or locks.
    static CheckpointTiming checkpoint_with_timing(
        const std::filesystem::path& directory, std::size_t graph_workspace = 0,
        const std::function<void(const CheckpointProgress&)>& observer = {});
    // An opt-in deferred result keeps the committed catalog and WAL intact.
    // The normal publication lock can still wait; this only skips rebuilding
    // a snapshot under that lock. Retry later or run the default policy.
    // YieldToWrites also defers before publication when any coordinated
    // managed transaction owns a shared admission lease.
    enum class CheckpointPolicy { EnsureProgress, NoLockedRebuild, YieldToWrites };
    struct CheckpointResult {
        CheckpointTiming timing;
        bool deferred = false;
    };
    static CheckpointResult checkpoint_with_policy(
        const std::filesystem::path& directory, std::size_t graph_workspace, CheckpointPolicy policy,
        const std::function<void(const CheckpointProgress&)>& observer = {},
        std::optional<std::string_view> expected_version = {});
    // Only compact the expected managed catalog. Check before staging and
    // under the publication lock; do not rebase or retry on a stale catalog.
    static CheckpointTiming checkpoint_at(
        const std::filesystem::path& directory, std::string_view expected_version,
        std::size_t graph_workspace = 0, const std::function<void(const CheckpointProgress&)>& observer = {});
    // Rebuild only the selected graph's snapshot. Empty graph selects DEFAULT.
    static CheckpointResult checkpoint_graph(const std::filesystem::path& directory, std::string_view graph,
        std::size_t graph_workspace, CheckpointPolicy policy = CheckpointPolicy::EnsureProgress,
        std::optional<std::string_view> expected_version = {},
        const std::function<void(const CheckpointProgress&)>& observer = {});
    struct CheckpointPlan {
        std::string version;
        std::size_t min_wal_segments;
        std::vector<std::pair<std::string, std::size_t>> eligible; // Graph name and committed segment count.
        std::size_t skipped_graphs;
    };
    // Read one catalog only; do not open graph snapshots or WAL files.
    static CheckpointPlan checkpoint_plan(const std::filesystem::path& directory, std::size_t minimum_segments = 1,
        std::optional<std::string_view> expected_version = {}, std::optional<std::string_view> graph = {});
    // Rebuild only graphs at or above a positive WAL depth in the pinned catalog.
    // A graph below that floor keeps its existing snapshot and WAL.
    static CheckpointResult checkpoint_min_wal_segments(const std::filesystem::path& directory,
        std::size_t minimum_segments, std::size_t graph_workspace, CheckpointPolicy policy,
        std::optional<std::string_view> expected_version = {}, std::optional<std::string_view> graph = {},
        const std::function<void(const CheckpointProgress&)>& observer = {});
    // Cooperative preparation deadline; the actual outcome is authoritative
    // after the final catalog publication begins.
    static CheckpointResult checkpoint_interruptible(
        const std::filesystem::path& directory, std::size_t graph_workspace, CheckpointPolicy policy,
        std::optional<std::string_view> expected_version, std::optional<std::string_view> graph,
        std::optional<std::size_t> minimum_segments, const std::function<void(const CheckpointProgress&)>& observer,
        std::stop_token stop);
    // Atomically replace multi-segment managed WALs with their net edits.
    // Leaves bases intact; preserves bounded compatible concurrent appends.
    // Skips graphs that have fewer than two segments.
    static constexpr std::size_t max_wal_compaction_graphs = 32;
    static std::size_t compact_wal(const std::filesystem::path& directory, std::size_t graph_workspace);
    // Returns nullopt if the publication lock or managed write gate is busy.
    // Reads still proceed; a zero result means there was nothing to compact.
    static std::optional<std::size_t> try_compact_wal(const std::filesystem::path& directory,
                                                      std::size_t graph_workspace);
    // Never rebase a reviewed WAL compaction on a different catalog.
    // Yield mode returns nullopt rather than waiting for either publication gate.
    static std::optional<std::size_t> compact_wal_at(const std::filesystem::path& directory,
        std::string_view expected_version, std::size_t graph_workspace, bool yield_to_writes = false);
    // Compact only the selected graph's WAL. An empty graph name selects DEFAULT.
    // Other graphs' bases, WAL, and catalog entries are left alone.
    static std::optional<std::size_t> compact_graph_wal(const std::filesystem::path& directory,
        std::string_view graph, std::size_t graph_workspace, bool yield_to_writes = false,
        std::optional<std::string_view> expected_version = {});
    // Compact only WAL chains at or above the requested floor (at least two).
    static std::optional<std::size_t> compact_wal_min_segments(const std::filesystem::path& directory,
        std::size_t minimum_segments, std::size_t graph_workspace, bool yield_to_writes,
        std::optional<std::string_view> expected_version = {}, std::optional<std::string_view> graph = {});
    struct WalCompactionReceipt {
        std::string captured_version;
        std::optional<std::string> previous_version, committed_version;
        std::size_t compacted_graphs = 0;
        std::size_t preserved_tail_segments = 0;
    };
    // A no-op has no new publication. A busy yield returns nullopt.
    // When published, the previous version can include compatible concurrent writes.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version = {},
        std::optional<std::string_view> graph = {});
    // Cooperative cancellation before publication; once HEAD publication
    // begins, report its actual outcome rather than a late stop request.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version,
        std::optional<std::string_view> graph, std::stop_token stop);
    // Opt-in bounded publication retries retain staged WAL, never hold a lock while waiting.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version,
        std::optional<std::string_view> graph, std::stop_token stop, std::chrono::milliseconds publication_retry);
    // Select a bounded deepest-first subset of eligible graphs; remaining graphs stay unchanged.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version,
        std::optional<std::string_view> graph, std::stop_token stop, std::chrono::milliseconds publication_retry,
        std::optional<std::size_t> max_graphs_per_pass);
    // If supplied, report selected graphs skipped solely for exhausted net-WAL byte budget.
    // No other staging failure is skippable; default all-or-nothing semantics are unchanged.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version,
        std::optional<std::string_view> graph, std::stop_token stop, std::chrono::milliseconds publication_retry,
        std::optional<std::size_t> max_graphs_per_pass, std::size_t* budget_skipped_graphs);
    // Optional canonical catalog ordinal window, advanced only on a completed pass.
    // It is scheduling state, never a data/version precondition.
    static std::optional<WalCompactionReceipt> compact_wal_with_receipt(
        const std::filesystem::path& directory, std::size_t minimum_segments, std::size_t graph_workspace,
        bool yield_to_writes, std::optional<std::string_view> expected_version,
        std::optional<std::string_view> graph, std::stop_token stop, std::chrono::milliseconds publication_retry,
        std::optional<std::size_t> max_graphs_per_pass, std::size_t* budget_skipped_graphs,
        std::size_t* graph_window_offset);
    static Transaction begin(const std::filesystem::path& directory);
    // Normal SPARQL transaction with a local catalog precondition at begin
    // and under the publication lock, including a no-op commit.
    static Transaction begin_at(const std::filesystem::path& directory, std::string_view expected_version);
    static Transaction begin(const std::filesystem::path& directory, std::chrono::milliseconds admission_timeout);
    // Opt-in coordination among participating writers before opening HEAD.
    static Transaction begin(const std::filesystem::path& directory, std::chrono::milliseconds admission_timeout,
                             bool coordinate_writes);
    // Raw edits to existing graphs only: no view or SPARQL. Commit validates
    // every touched graph, including no-op edits, and preserves unrelated
    // commits. Each transaction belongs to one caller; allocate one per writer.
    // A nonzero workspace opens each edited graph through its disk index
    // under that per-graph workspace instead of loading the base into memory.
    static Transaction begin_graph_edits(const std::filesystem::path& directory, std::size_t graph_workspace = 0);
    // Strict local precondition: reject a different catalog before opening a
    // graph and recheck under the writer lock, even when no triples change.
    // Both checks throw StaleDatasetVersion; the token is not portable.
    static Transaction begin_graph_edits_at(const std::filesystem::path& directory, std::string_view expected_version,
                                            std::size_t graph_workspace = 0);

private:
    static std::pair<std::optional<Store>, std::string> open_cached_graph_disk(
        const std::filesystem::path& directory, std::string_view graph, std::size_t graph_workspace,
        DefaultReadCache& cache, std::optional<std::string_view> expected_version, std::stop_token stop);

    static GraphPage list_graph_page_impl(const std::filesystem::path& directory, std::size_t offset,
        std::size_t limit, std::optional<std::string_view> expected_version,
        std::vector<std::size_t>* wal_segments, std::vector<std::uint64_t>* wal_bytes,
        std::stop_token stop);
    static VacuumResult vacuum_impl(const std::filesystem::path& directory, VacuumPolicy policy,
                                    const std::function<void(const VacuumProgress&)>& observer,
                                    std::optional<std::string_view> expected_version,
                                    VacuumPreview* preview = nullptr, bool reclaim_cold = false);
    static std::size_t checkpoint_impl(const std::filesystem::path& directory, std::size_t graph_workspace,
                                       const std::function<void(const CheckpointProgress&)>& observer,
                                       CheckpointTiming* timing, bool* defer_on_conflict,
                                       std::optional<std::string_view> expected_version = {},
                                       std::optional<std::string_view> selected_graph = {},
                                       bool yield_to_writes = false,
                                       std::optional<std::size_t> minimum_segments = {}, std::stop_token stop = {});
    static std::optional<std::size_t> compact_wal_impl(const std::filesystem::path& directory,
                                                       std::size_t graph_workspace, bool yield_to_writes,
                                                       std::optional<std::string_view> expected_version = {},
                                                       std::optional<std::string_view> selected_graph = {},
                                                       std::size_t minimum_segments = 2,
                                                       WalCompactionReceipt* receipt = nullptr,
                                                       std::stop_token stop = {},
                                                       std::chrono::milliseconds publication_retry = {},
                                                       std::optional<std::size_t> max_graphs_per_pass = {},
                                                       std::size_t* budget_skipped_graphs = nullptr,
                                                       std::size_t* graph_window_offset = nullptr);
    static RecordedWrite update_recorded_impl(
        const std::filesystem::path& directory, std::istream& request,
        std::string_view request_id, std::string_view digest, std::string_view expected_version,
        std::chrono::milliseconds admission_timeout, std::size_t prefer_disk_data,
        std::uint64_t minimum_available_bytes = 0,
        std::optional<std::pair<std::string_view, std::string_view>> validation = {},
        std::string_view append_graph = {});
    static Transaction begin_with_mode(const std::filesystem::path& directory, bool graph_edits,
                                       std::size_t graph_workspace = 0,
                                       std::optional<std::string_view> expected_version = {},
                                       std::optional<std::chrono::steady_clock::time_point> deadline = {},
                                       bool coordinate_writes = false);
};

class DatasetStore::Transaction {
public:
    Transaction(Transaction&&) noexcept;
    Transaction& operator=(Transaction&&) noexcept;
    ~Transaction();

    // An empty graph name denotes the default graph. Named graphs must exist.
    std::uint64_t apply(std::string_view graph, std::istream& triples, Store::Edit edit);
    // The resolver receives the expanded source IRI in angle brackets.
    using LoadSource = std::function<Store(std::string_view)>;
    Store::UpdateResult apply_sparql(std::istream& request);
    Store::UpdateResult apply_sparql(std::istream& request, const LoadSource& load);
    // URI selectors supply the WHERE read dataset only. Each source
    // must be registered when WHERE runs (including earlier staged edits).
    // The request never receives a LOAD resolver.
    Store::UpdateResult apply_protocol_update(std::istream& request, const std::vector<std::string>& defaults,
                                             const std::vector<std::string>& named);
    Dataset view() const;
    // Sorted canonical names in the staged catalog, excluding DEFAULT.
    // Does not open any graph payload.
    std::vector<std::string> named_graphs() const;
    enum class NamedGraphMutation { Append, Replace, Delete };
    // The boolean reports existence in the same transaction that stages the
    // normalized Graph Store operation. A missing DELETE stages nothing.
    // Call commit() before returning any success to the client.
    bool apply_named_graph_store(std::string_view graph, NamedGraphMutation mode, std::istream& request);
    Store::UpdateResult commit();
    struct CommitReceipt {
        std::string previous_version;
        std::string committed_version;
        Store::UpdateResult changes{};
    };
    // Only for begin_graph_edits_at(). Both versions are captured under the
    // writer lock; an empty successful batch returns the same local version.
    // A receipt is returned after publication, not stored for later retries.
    CommitReceipt commit_with_receipt();
    // Caller supplies a dataset-scoped 128-bit lowercase hex ID and SHA-256
    // digest of the complete request. No expiry or silent reuse in this API.
    RecordedWrite commit_recorded(std::string_view request_id, std::string_view digest);
    // Validate one staged data graph against a separate, unchanged shapes
    // graph and publish only if the captured catalog is still current.
    // Empty data_graph denotes the default; only normal transactions apply.
    Store::UpdateResult commit_validated(std::string_view data_graph, std::string_view shapes_graph);
    // Apply the same validation to the staged view, without publishing or
    // closing the transaction. Throws ShaclViolation on nonconformance.
    void validate_staged(std::string_view data_graph, std::string_view shapes_graph) const;
    void rollback() noexcept;

private:
    friend class DatasetStore;
    Store::UpdateResult commit_impl(bool require_current_catalog, CommitReceipt* receipt = nullptr,
                                    std::string_view request_id = {}, RecordedWrite* recorded = nullptr);
    Store::UpdateResult apply_sparql_impl(std::istream& request, const LoadSource& load,
                                          const std::vector<std::string>& defaults,
                                          const std::vector<std::string>& named,
                                          std::size_t prefer_disk_data = 0,
                                          std::optional<std::pair<std::string_view, NamedGraphMutation>> graph_store = {});
    std::uint64_t apply_triples(std::string_view graph, std::istream& triples, Store::Edit edit, bool dataset_terms);
    Store graph_view(const std::string& name) const;
    struct State;
    explicit Transaction(std::unique_ptr<State> state);
    std::unique_ptr<State> state_;
};

}  // namespace triplebit
