#pragma once

#include "dataset_blanks.hpp"
#include "wal_dictionary.hpp"
#include "wal_changes.hpp"
#include "overlay_estimates.hpp"

#include <triplebit.hpp>

#include <array>
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
#include <algorithm>
#include <limits>
#include <stdexcept>
#endif
#include <map>
#include <memory_resource>
#include <unordered_map>

namespace triplebit::detail {

struct Snapshot;

class Graph {
public:
    class Cursor;
    class ScanChunk;

    static Graph build(std::istream& triples);
    std::uint64_t size() const { return triple_count_; }
    Id lookup(std::string_view term) const;
    bool has_dataset_blanks() const { return visible_blanks_.has_value(); }
    std::string_view term(Id id) const { return dictionary_view()[id]; }
    bool on_disk() const { return static_cast<bool>(disk_); }
    std::size_t memory_budget() const { return memory_budget_; }
    // Per-query, bounded read-ahead of term descriptors. Payload checksum
    // verification is still performed for every materialized term.
    struct TermPages {
        static constexpr std::size_t rows = 64;
        static constexpr std::size_t stride = 5 * 8 + 4;
        struct Page {
            const void* owner = nullptr;
            std::uint64_t first = 0;
            std::size_t count = 0;
            std::array<unsigned char, rows * stride> bytes{};
        };
        std::array<Page, 2> pages{};
    };
    static_assert(sizeof(TermPages) <= 8192);
    void read_term(Id id, std::pmr::string& term, TermPages* pages = nullptr) const;
    // The optional bound is the base snapshot's bucket count for this
    // predicate, not a WAL-adjusted estimate. Valid only for this graph view.
    std::uint64_t estimate(Id subject, Id predicate, Id object,
                           std::optional<std::uint64_t> base_predicate_rows = {}) const;
    // The base degree index belongs to a pinned immutable disk view.
    // A join can reuse exact endpoint/predicate probes across branches;
    // neither the WAL adjustment nor the final estimate is cached.
    struct DegreeCache {
        struct Entry {
            Id endpoint = 0, predicate = 0;
            std::uint64_t rows = 0;
        };
        // The first five decision levels of the exact binary search are
        // shared by all endpoint/predicate probes of one posting direction.
        // Keep checked records, not estimates. Each slot is a fixed tree
        // position determined only by the immutable table's row count.
        struct Prefix {
            static constexpr std::size_t nodes = 31;
            std::uint32_t valid = 0;
            // Preserve all 64-bit on-disk fields, including values too wide
            // to match a graph ID, so the comparison path never changes.
            std::array<std::array<std::uint64_t, 3>, nodes> records{};
        };
        const Graph* owner = nullptr;
        std::array<std::array<Entry, 64>, 2> direction{};
        std::array<Prefix, 2> prefix{};
    };
    static_assert(sizeof(DegreeCache) <= 4096);
    std::uint64_t estimate(Id subject, Id predicate, Id object,
                           std::optional<std::uint64_t> base_predicate_rows,
                           DegreeCache* degrees) const;
    // Exact only for immutable eager graphs and at most one fixed endpoint.
    // This is never an approximate disk/WAL planner estimate.
    std::uint64_t eager_count(Id subject, Id predicate, Id object) const;
    std::size_t eager_predicate_count_bound(Id subject, Id object) const;
    std::vector<std::pair<Id, std::uint64_t>> eager_predicate_counts(
        Id subject, Id object, std::size_t max_groups, std::stop_token stop) const;
    std::uint64_t disk_base_predicate_rows(Id predicate) const;
    struct EndpointStats {
        Id distinct = 0;
        Id mode = 0;
        Id peak = 0;
    };
    struct PredicateStats {
        Id predicate;
        std::uint64_t rows;
        EndpointStats subjects, objects;
    };
    bool has_statistics() const { return !statistics_.empty(); }
    bool has_exact_degrees() const { return !disk_ || disk_changes_.size() == 0; }
    const PredicateStats* statistics(Id predicate) const;
    std::size_t scan_chunk_count(Id predicate) const;
    std::vector<ScanChunk> scan_chunks(Id predicate) const;

private:
    friend struct Snapshot;
    friend struct SwarDecodeTestAccess;
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
    friend struct DprTestAccess;
#endif
    friend class triplebit::Store::Transaction;
    friend class triplebit::experimental::MemorySession;
    struct Disk;

    using BlankEncoder = std::function<std::string(std::string_view)>;
    std::vector<PredicateStats> collect_statistics(std::stop_token stop = {}) const;
    std::vector<PredicateStats> statistics_;
    std::optional<DatasetBlanks> visible_blanks_;
    void translate_blanks(const BlankEncoder& encode);
    std::uint64_t checked_disk_degree(bool incoming, Id endpoint, Id predicate,
                                      DegreeCache* degrees, bool cursor_probe = false) const;

    static constexpr std::size_t block_rows = 1024;
    struct Block {
        static constexpr std::size_t restart_interval = 8;
        Id min_key = 0, max_key = 0;
        std::size_t size = 0;
        bool object_first = false;
        std::vector<std::uint8_t> bytes;
        std::vector<std::uint16_t> restarts;

        // Internal regression oracle: identifies the linked decoder policy.
        static bool word_decoder_enabled() noexcept;
        Pair decode(std::size_t& offset) const;
        Pair at(std::size_t row, QueryProfile::Scan* stats = nullptr) const;
    };
    struct ChunkIndex {
        struct Segment {
            Id last_key = 0;
            std::size_t first = 0, end = 0;
            double origin = 0, slope = 0, intercept = 0;
            double min_error = 0, max_error = 0;

            double predict(double key) const;
        };
        static constexpr std::size_t segment_count = 4;
        std::array<Segment, segment_count> segments{};
        std::size_t count = 0;

        void build(const std::vector<Block>& blocks, bool max_key);
        std::size_t lower_bound(const std::vector<Block>& blocks, std::uint64_t key,
                                bool max_key) const;
    };

    struct Direction {
        std::vector<Block> blocks;
        // Small buckets use their chunk headers directly.
        std::vector<ChunkIndex> index;

        void build_index();
        std::pair<std::size_t, std::size_t> chunk_range(Id key) const;
    };

    struct Bucket {
        Direction so, os;
        std::uint64_t size;
    };
    using Buckets = std::map<Id, Bucket>;
    struct Posting {
        struct Iterator {
            Id next(const Posting& posting);
            std::size_t byte = 0, entry = 0;
            std::uint64_t group = 0, ones_end = 0;
            unsigned literal = 0;
        };

        std::uint64_t total = 0;
        std::vector<std::pair<Id, Id>> entries;
        std::uint64_t first_group = 0;
        std::vector<std::uint8_t> bits;
        std::vector<Id> counts;

        void seal();
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
        // Id is uint32; the high bit of this uint64 group is never a raw
        // or compact group index. No per-posting field or count relocation.
        static constexpr std::uint64_t rank_bit = std::uint64_t{1} << 63;
        bool ranked() const noexcept { return !bits.empty() && (first_group & rank_bit) != 0; }
        // Private build-only plan records exact stream length in first_group;
        // no additional per-Posting object, allocation or chosen list.
        std::size_t plan_rank(const std::vector<Id>& ranks);
        bool seal_ranked(const std::vector<Id>& ranks);
#endif
        std::size_t size() const { return bits.empty() ? entries.size() : counts.size(); }
        Id degree(Id predicate) const;
    };
    using Postings = std::unordered_map<Id, Posting>;
    Id posting_degree(const Posting& entry, Id predicate) const {
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
        if (entry.ranked()) {
            // A marked posting always belongs to this immutable graph map.
            if (!predicate_ranks_ || predicate_ranks_->empty() ||
                predicate_ranks_->size() > std::numeric_limits<Id>::max())
                throw std::logic_error("invalid predicate rank owner");
            if (!predicate) return 0;
            const auto& ranks = *predicate_ranks_;
            const auto it = std::lower_bound(ranks.begin(), ranks.end(), predicate);
            if (it == ranks.end() || *it != predicate) return 0;
            const auto rank = static_cast<std::uint64_t>(it - ranks.begin()) + 1;
            if (rank == 0 || rank > std::numeric_limits<Id>::max())
                throw std::logic_error("predicate rank overflow");
            return entry.degree(static_cast<Id>(rank));
        }
#endif
        return entry.degree(predicate);
    }
    Id posting_next(Posting::Iterator& iterator, const Posting& entry) const {
        const auto id = iterator.next(entry);
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
        if (entry.ranked()) {
            if (!predicate_ranks_ || predicate_ranks_->empty() ||
                predicate_ranks_->size() > std::numeric_limits<Id>::max())
                throw std::logic_error("invalid predicate rank owner");
            // Zero is the iterator's real end sentinel, never an encoded
            // predicate ordinal. The iterator validates the raw ordinal.
            if (!id) return 0;
            if (id > predicate_ranks_->size()) throw std::logic_error("predicate rank out of range");
            const Id raw = (*predicate_ranks_)[id - 1];
            if (!raw) throw std::logic_error("invalid zero predicate ID");
            return raw;
        }
#endif
        return id;
    }

    Id intern(const std::string& term);
    using TripleGroups = std::map<Id, std::vector<Pair>>;
    TripleGroups read_triples(std::istream& triples, Store::Edit edit, const BlankEncoder& encode = {});
    std::uint64_t apply_changes(std::istream& triples, Store::Edit edit, std::ostream* journal = nullptr,
                                const BlankEncoder& encode = {});
    void rebuild_postings();
    void normalize_terms();
    void add_bucket(Id predicate, std::vector<Pair> pairs, Direction primary, bool index = true);
    static Bucket make_bucket(std::vector<Pair>& pairs, Direction primary);
    void register_bucket(Id predicate, Bucket bucket);
    static Direction encode(const std::vector<Pair>& pairs, bool object_first);
    static void index_direction(Id predicate, const std::vector<Pair>& pairs, Postings& postings);
    void seal_indexes();
    const Posting* posting(const Postings& postings, Id key) const;

    // Preserve the exact ID order for queries and snapshot serialization.
    const std::vector<std::string>& dictionary_view() const noexcept {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
        if (frozen_dictionary_) return frozen_dictionary_->terms;
#endif
        return dictionary_;
    }
    std::vector<std::string> dictionary_{""};  // ID 0 represents an unbound term.
    struct TermHash {
        using is_transparent = void;
        std::size_t operator()(std::string_view term) const { return std::hash<std::string_view>{}(term); }
    };
    using TermIndex = std::unordered_map<std::string, Id, TermHash, std::equal_to<>>;
    TermIndex ids_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    // This owner becomes const before publication. Never mutate it even
    // if unique: copies/read pins may hold the same lexical storage.
    struct FrozenDictionary {
        std::vector<std::string> terms;
        TermIndex ids;
    };
    std::shared_ptr<const FrozenDictionary> frozen_dictionary_;
    // Only a successful changed volatile stage may freeze an inline
    // dictionary. The first novel lexical term or other mutator copies
    // both containers privately before changing either one.
    void freeze_inline_dictionary();
    void materialize_inline_dictionary();
#endif
    Buckets buckets_;
    Postings outgoing_, incoming_;
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
    // Shared only by exact graph copies; a private rebuild creates its own
    // map from the current sorted bucket IDs. Never serialize these ranks.
    std::shared_ptr<const std::vector<Id>> predicate_ranks_;
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    // Only published standalone volatile generations may own frozen
    // postings. The root never changes, even when uniquely referenced.
    struct FrozenEndpoints { Postings outgoing, incoming; };
    using IncomingOverride = std::pair<Id, std::shared_ptr<const Posting>>;
    static constexpr std::size_t endpoint_override_cap = 1024;
    std::shared_ptr<const FrozenEndpoints> frozen_endpoints_;
    std::vector<IncomingOverride> incoming_overrides_;
    void freeze_inline_endpoints();
    bool stage_endpoint_swap(const Graph& base, Id predicate, Id removed, Id inserted);
#endif
    std::uint64_t triple_count_ = 0;
    bool canonical_terms_ = true;
    std::shared_ptr<const Disk> disk_;
    std::size_t memory_budget_ = 0;
    WalDictionary wal_terms_;
    WalChanges disk_changes_;
    std::uint64_t disk_insertions_ = 0;
    std::shared_ptr<OverlayEstimates> overlay_estimates_;
};

class Graph::ScanChunk {
public:
    std::size_t append_to(std::vector<Triple>& rows) const;
    struct Match {
        bool subject_predicate = false, subject_object = false, predicate_object = false;
        Id subject = 0, object = 0;
    };
    std::uint64_t count_matches(const Match& equal, QueryProfile::Scan& scan, std::uint64_t& batches) const;
    Id predicate() const { return predicate_; }

private:
    friend class Graph;
    ScanChunk(Id predicate, const Block& block) : predicate_(predicate), block_(&block) {}

    Id predicate_;
    const Block* block_;
};

class Graph::Cursor {
public:
    // Reset before reading. Zero denotes an unbound position. The order
    // preference applies when neither endpoint is bound.
    void reset(const Graph& graph, Triple terms, bool prefer_object = false,
               QueryProfile::Scan* stats = nullptr, DegreeCache* degrees = nullptr);
    struct Batch {
        static constexpr std::size_t capacity = 64;
        std::array<std::array<Id, capacity>, 3> columns;
        std::uint64_t selected = 0;
        std::size_t size = 0;

        void equal_columns(std::size_t a, std::size_t b) {
            for (std::size_t row = 0; row < size; ++row)
                if (columns[a][row] != columns[b][row]) selected &= ~(std::uint64_t{1} << row);
        }
    };
    bool next_batch(Batch& batch, std::size_t limit);
    bool next(Triple& triple);
    // Ordered exact-key probes for one fixed predicate in an immutable
    // disk base. Caller resets with both endpoints unbound and selects the
    // desired S/O order. Each subsequent key must be strictly increasing;
    // drain next() for that key before seeking the next. No overlay is
    // supported by this access path.
    struct OrderedProbe {
        bool initialized = false;
        Id previous = 0;
        std::uint64_t first = 0, last = 0;
    };
    void seek_ordered_key(OrderedProbe& probe, Id key);
    QueryPlan::PatternPlan describe() &&;

private:
    void range(const Block& block);
    bool next_bucket();
    bool next_disk_bucket();
    bool next_overlay(Triple& triple);

    const Graph* graph_ = nullptr;
    QueryProfile::Scan* stats_ = nullptr;
    // Borrowed only from the join that owns this cursor. Exact base degrees
    // share the same immutable view and query lifetime as planner probes.
    DegreeCache* degrees_ = nullptr;
    Triple filter{};
    Buckets::const_iterator bucket, bucket_end;
    const Posting* subjects = nullptr;
    const Posting* objects = nullptr;
    const Posting* candidates = nullptr;
    const Posting* other = nullptr;
    Posting::Iterator posting_iterator;
    const Direction* direction = nullptr;
    std::size_t block_index = 0, block_end = 0;
    std::size_t row = 0, end = 0, offset = 0;
    Id predicate = 0, key_filter = 0, value_filter = 0;
    bool reversed = false, object_order = false;
    Block disk_block_;
    std::optional<std::uint64_t> cached_block_;
    // One constant-predicate descriptor, scoped like the existing chunk
    // cache to this cursor and its current immutable graph.
    Id cached_bucket_predicate_ = 0;
    std::array<std::uint64_t, 4> cached_bucket_record_{};
    bool fixed_bucket_pending_ = false;
    std::uint64_t disk_bucket_ = 0, disk_bucket_end_ = 0;
    std::uint64_t disk_post_ = 0, disk_post_end_ = 0;
    bool disk_posting_ = false, disk_incoming_ = false;
    bool disk_overlay_possible_ = true, disk_prune_subject_ = false, disk_prune_object_ = false;
    std::optional<WalChanges::Cursor> overlay_;
};

}  // namespace triplebit::detail
