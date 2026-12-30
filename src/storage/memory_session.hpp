#pragma once

#include <triplebit.hpp>
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#error "APC strict Version bridge requires qualified Q3 reader reference"
#endif
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE)
#error "APC concurrent reader reference requires qualified serial reader"
#endif
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE) || !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
#error "APC reader reference requires qualified private owner and frozen dictionary"
#endif
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE) && !defined(TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE)
#error "APC owner test requires qualified immutable capsule reference"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE) && !defined(TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED)
#error "APC test reference requires corrected TIPF Prepared"
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
#ifndef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
#error "TIPF prepared factoring requires the reference"
#endif
#include "../sparql/syntax.hpp"
#endif

namespace triplebit::experimental {

// Internal CLI preview only: immutable eager generations, not a durable Store
// transaction. Caller serializes access and decides when to publish a stage.
class MemorySession {
public:
    struct Staged {
        Store store;
        Store::UpdateResult changes;
    };
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE
    // Internal correctness reference only: no owner, version or publication.
    // Both private images are built sequentially from current, then patch-forward.
    enum class PairFault { None, AfterFirst, BeforePatch, AfterBucket };
    struct PairStages { Staged first, second; };
    static PairStages pair_reference(const Store& current, std::string_view first,
                                     std::string_view second, std::stop_token stop,
                                     PairFault fault = PairFault::None);
    static std::string reference_payload(const Store& current);
    static bool reference_incoming_compressed(const Store& current, std::string_view term);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
    // Internal correctness probes only. No owner, version or publication.
    enum class PreparedFault { None, CancelAfterPrepare, BadAllocAfterPrepare };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE
    enum class ApcFault { None, CancelAfterPrepare, AfterPrepare, AfterRows, AfterBucket,
                         AfterFirstPosting, BeforeRoot, AfterFirstRoot };
    struct ApcEvidence {
        std::size_t capsules{}, replacement_rows{}, root_checks{}, cold_bucket_checks{},
                    cold_posting_checks{}, outgoing_checks{}, tombstone_checks{}, max_callback_frame_bytes{};
        std::array<std::size_t,2> retained_payload_capacity{}, row_scratch_capacity{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
        std::size_t owner_overlap{},owner_publications{},owner_first_actor{},owner_retained{},
                    owner_committed_input{},owner_published_logical_credit{},owner_refusals{},
                    owner_credit_checks{},owner_fault_checks{},owner_reclaimed_roots{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
        std::size_t read_roots{},read_masks{},read_scalar_rows{},read_batches{},read_batch_rows{},
                    read_metadata{},read_chunks{},read_queries{},read_refusals{},read_pins{},read_row_limit_checks{},read_accounting_checks{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        std::size_t q3_reader_overlap{},q3_distinct_threads{},q3_first_capture{},q3_publications{},
                    q3_old_rows{},q3_first_rows{},q3_final_rows{},q3_post_owner_pins{},q3_post_owner_asks{},q3_weak_expiry{},
                    q3_cancel_controls{};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
        std::size_t bv_overlap{},bv_published{},bv_stale{},bv_delayed{},bv_routes{},bv_caps{},
                    bv_conflicts{},bv_cancel{},bv_faults{},bv_old_rows{},bv_first_rows{},bv_final_rows{},
                    bv_post_owner{},bv_reclaimed{},bv_generation_reclaimed{},bv_changed_asks{},bv_read_controls{},bv_overflow{},bv_cleanup{},bv_success_cleanup{},bv_credit_refused{};
#endif
#endif
#endif
#endif
    };
    // Test-only: independent serial images are supplied by caller; no Store
    // escapes this immutable reference and no owner/version publication occurs.
    static ApcEvidence apc_reference(const Store& current, std::string_view first,
        std::string_view second, const Store& independent_first, const Store& independent_final,
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
        std::stop_token stop, ApcFault fault = ApcFault::None,
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
        bool owner_mode = false, bool reverse_actor = false, bool read_mode = false, bool q3_mode = false, bool bridge_mode = false);
#else
        bool owner_mode = false, bool reverse_actor = false, bool read_mode = false, bool q3_mode = false);
#endif
#else
        bool owner_mode = false, bool reverse_actor = false, bool read_mode = false);
#endif
#else
        bool owner_mode = false, bool reverse_actor = false);
#endif
#else
        std::stop_token stop, ApcFault fault = ApcFault::None);
#endif
#endif
    static Staged prepared_reference_probe(const Store& current, std::string_view request,
                                           const Store& different_base, std::stop_token stop,
                                           PreparedFault fault = PreparedFault::None);
#endif
private:
    struct Scope { Id subject, predicate, removed, inserted; };
    struct Draft {
        std::shared_ptr<detail::Graph> graph;
        Store::UpdateResult changes;
        std::optional<Scope> scope;
    };
    static Draft stage_draft(const Store& current, std::istream& request,
                             std::stop_token stop, bool pair, const Scope* peer);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
    // Value-owned parser vector; only a move transfers it to the stage. The
    // immutable base pin is the exact graph identity, not a new graph image.
    // No UpdateOperation or mutable Graph escapes MemorySession.
    class Prepared {
        friend class MemorySession;
        Prepared(std::shared_ptr<const detail::Graph> base,
                 std::vector<detail::UpdateOperation>&& ops, std::optional<Scope> scope)
            : base_(std::move(base)), operations_(std::move(ops)), scope_(scope) {}
        std::shared_ptr<const detail::Graph> base_;
        std::vector<detail::UpdateOperation> operations_;
        std::optional<Scope> scope_;
    public:
        Prepared(const Prepared&) = delete;
        Prepared& operator=(const Prepared&) = delete;
        Prepared(Prepared&&) noexcept = default;
        Prepared& operator=(Prepared&&) = delete;
        // Scope is a small copy only. Future owner registration occurs here.
        std::optional<Scope> scope() const noexcept { if (!base_) return {}; return scope_; }
    };
    static Prepared prepare_ops(const Store& current, std::istream& request,
                                std::stop_token stop, bool pair, const Scope* peer);
    static Draft stage_prepared(const Store& current, Prepared&& prepared, std::stop_token stop);
#endif
#endif
};

}  // namespace triplebit::experimental
