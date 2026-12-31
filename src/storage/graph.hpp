#pragma once

#include "dataset_blanks.hpp"
#include "wal_dictionary.hpp"
#include "wal_changes.hpp"
#include "overlay_estimates.hpp"

#include <triplebit.hpp>
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
#error prior private block view required
#endif
#include "apc_block_codec_reference.hpp"
#endif

#include <array>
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    bool apc_read_shell() const noexcept { return bool(apc_read_.root); }
    void reject_apc_read_mutation() const {
        if (apc_read_shell()) throw std::invalid_argument("APC read-only reference");
    }
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    friend struct ApcResidentBlockViewTestAccess;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    friend class experimental::MemoryGenerationOwner;
#endif
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
    friend struct ApcBlockViewTestAccess;
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
    friend struct ApcBlockCodecTestAccess;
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    // Internal, non-owning descriptor. Cursor requires live Graph; ScanChunk
    // special descriptors separately own the immutable root. No exposure.
    struct BlockAccess {
        const Block* concrete{};
        const apc_block_codec::Payload* typed{};
        std::size_t size{};
        Id min_key{},max_key{};
        explicit BlockAccess(const Block& b):concrete(&b),size(b.size),min_key(b.min_key),max_key(b.max_key){}
        explicit BlockAccess(const apc_block_codec::Payload& b):typed(&b),size(b.rows),min_key(b.min_key),max_key(b.max_key){}
        Pair decode(std::size_t& offset)const{
            return typed?apc_block_codec::decode(typed->bytes.view(),offset,typed->object_first):concrete->decode(offset);
        }
        std::size_t restart(std::size_t i)const{
            if(!typed)return concrete->restarts.at(i);
            if(i>=typed->restarts.used)throw std::out_of_range("APC typed resident restart");
            return typed->restarts.data[i];
        }
        Pair at(std::size_t row,QueryProfile::Scan* stats=nullptr)const{
            if(!typed)return concrete->at(row,stats);
            if(row>=size)throw std::out_of_range("APC typed resident row");
            const auto start=restart(row/8);std::size_t offset=start;
            for(std::size_t i=0;i<row%8;++i)(void)decode(offset);
            const auto pair=decode(offset);if(stats)stats->decoded_bytes+=offset-start;return pair;
        }
    };
#endif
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
        std::size_t size() const { return bits.empty() ? entries.size() : counts.size(); }
        Id degree(Id predicate) const;
    };
    using Postings = std::unordered_map<Id, Posting>;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    // Test-only typed borrowed payload pointers; root custody owns all pointers.
    // The erased strong owner is created only by the exact APC reference friend.
    struct ApcReadView {
        struct BucketEntry { Id id{}; const Bucket* bucket{}; };
        struct IncomingEntry { Id id{}; const Posting* posting{}; };
        std::shared_ptr<const void> root;
        const Graph* anchor{};
        std::array<BucketEntry,2> buckets{};
        std::array<IncomingEntry,4> incoming{};
        std::size_t count{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
        struct TypedEntry {
            Id predicate{};
            bool object_first{};
            std::size_t block{};
            std::shared_ptr<const apc_block_codec::Payload> payload;
        };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        std::array<TypedEntry,4> typed{};
#else
        std::array<TypedEntry,2> typed{};
#endif
        std::size_t typed_count{};
#endif
    } apc_read_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    bool typed_resident_shell()const noexcept{return apc_read_shell()&&apc_read_.typed_count!=0;}
    const apc_block_codec::Payload* resident_typed_block(Id p,bool os,std::size_t index,const Block& base)const{
        if(!typed_resident_shell())return nullptr;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        if((apc_read_.typed_count!=2&&apc_read_.typed_count!=4)||apc_read_.count)
            throw std::logic_error("APC typed resident exact scope");
        for(std::size_t i=0;i<apc_read_.typed_count;i+=2){
            const auto& a=apc_read_.typed[i];const auto& b=apc_read_.typed[i+1];
            if(!a.predicate||a.predicate!=b.predicate||a.object_first||!b.object_first||
               (i&&apc_read_.typed[i-2].predicate>=a.predicate))
                throw std::logic_error("APC typed resident exact ordered scopes");
        }
        for(std::size_t i=0;i<apc_read_.typed_count;++i){
            const auto& entry=apc_read_.typed[i];
#else
        if(apc_read_.typed_count!=2||apc_read_.count||
           !apc_read_.typed[0].predicate||apc_read_.typed[0].predicate!=apc_read_.typed[1].predicate||
           apc_read_.typed[0].object_first||!apc_read_.typed[1].object_first)
            throw std::logic_error("APC typed resident exact scope");
        for(const auto& entry:apc_read_.typed){
#endif
            if(!entry.payload||entry.payload.owner_before(apc_read_.root)||apc_read_.root.owner_before(entry.payload))
                throw std::logic_error("APC typed resident missing immutable rooted payload");
            if(entry.predicate!=p||entry.object_first!=os||entry.block!=index)continue;
            const auto& b=*entry.payload;
            if(b.rows!=base.size||b.min_key!=base.min_key||b.max_key!=base.max_key||b.object_first!=os||base.object_first!=os)
                throw std::logic_error("APC typed resident immutable topology mismatch");
            return &b;
        }
        return nullptr;
    }
#endif
    const Buckets& resident_buckets() const noexcept {
        return apc_read_shell() ? apc_read_.anchor->buckets_ : buckets_;
    }
    const Bucket* resident_bucket(Id p) const {
        if (apc_read_shell()) {
            for (std::size_t i=0;i<apc_read_.count;++i)
                if (apc_read_.buckets[i].id==p) return apc_read_.buckets[i].bucket;
        }
        const auto& source=resident_buckets();
        const auto found=source.find(p);
        return found==source.end()?nullptr:&found->second;
    }
#endif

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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    // Copy-only: even an rvalue retains its root and remains readable.
    ScanChunk(const ScanChunk&) = default;
    ScanChunk& operator=(const ScanChunk&) = default;
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    ScanChunk(Id predicate,const Block& block,const apc_block_codec::Payload* typed,std::shared_ptr<const void> root)
        :predicate_(predicate),block_(&block),typed_(typed),typed_root_(std::move(root)){}
#endif

    Id predicate_;
    const Block* block_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    const apc_block_codec::Payload* typed_{};
    std::shared_ptr<const void> typed_root_; // all special chunks, including anchors
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    void range(const BlockAccess& block);
    const apc_block_codec::Payload* typed_block_{};
    bool typed_rejected_{};
#endif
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
