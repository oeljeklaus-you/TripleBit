#pragma once

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <string_view>

namespace triplebit::detail {

// Private, advisory coarse wall accounting. No graph identities, terms,
// buffers or per-row clocks. The caller explicitly owns the fixed trace;
// ordinary checkpoints keep a null pointer. An interrupted phase includes
// exception unwinding until the caller records the final observation.
enum class CheckpointDiagnosticPhase : std::size_t {
    Prepare, CatalogPin, WriterWait, GraphOpenReplay, EncodeSetup, BaseChecksum,
    CollectChanges, SortSO, SortOS, PredicateCounts, Dictionary, MatrixMerge,
    TermIndex, LexicalIndex, BucketChunkIndexes, OutgoingSort, OutgoingMerge,
    IncomingSort, IncomingMerge, Footer, SnapshotSync, Revalidate, Install,
    BeforePublish, CatalogPublish, BetweenGraphs, Count
};

inline constexpr std::array<std::string_view,
    static_cast<std::size_t>(CheckpointDiagnosticPhase::Count)> checkpoint_phase_names = {
    "prepare", "catalog_pin", "writer_wait", "graph_open_replay", "encode_setup", "base_checksum",
    "collect_changes", "sort_so", "sort_os", "predicate_counts", "dictionary", "matrix_merge",
    "term_index", "lexical_index", "bucket_chunk_indexes", "outgoing_sort", "outgoing_merge",
    "incoming_sort", "incoming_merge", "footer", "snapshot_sync", "revalidate", "install",
    "before_publish", "catalog_publish", "between_graphs"
};

struct CheckpointDiagnostic {
    using Clock = std::chrono::steady_clock;
    using Phase = CheckpointDiagnosticPhase;
    Phase phase = Phase::Prepare;
    std::array<std::uint64_t, checkpoint_phase_names.size()> elapsed_ns{};
    std::uint64_t attempts = 0, staged_graphs = 0, replay_operations = 0,
                  examined_changes = 0, effective_changes = 0, spill_graphs = 0;
    // Internal proof counters (not part of the timeout JSON protocol).
    std::uint64_t spill_sorts_performed = 0, spill_sorts_skipped = 0, spill_reverse_reused = 0;
    std::uint64_t total_ns = 0;
    Clock::time_point started = Clock::now(), last = started;
    bool ended = false;

    void mark(Phase next) noexcept {
        if (ended) return;
        const auto now = Clock::now();
        elapsed_ns[static_cast<std::size_t>(phase)] +=
            std::chrono::duration_cast<std::chrono::nanoseconds>(now - last).count();
        phase = next;
        last = now;
    }

    void finish() noexcept {
        if (ended) return;
        mark(phase);
        total_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(last - started).count();
        ended = true;
    }
};

inline thread_local CheckpointDiagnostic* active_checkpoint_diagnostic = nullptr;

class CheckpointDiagnosticScope {
public:
    explicit CheckpointDiagnosticScope(CheckpointDiagnostic* trace) noexcept
        : previous_(active_checkpoint_diagnostic) { active_checkpoint_diagnostic = trace; }
    CheckpointDiagnosticScope(const CheckpointDiagnosticScope&) = delete;
    CheckpointDiagnosticScope& operator=(const CheckpointDiagnosticScope&) = delete;
    ~CheckpointDiagnosticScope() { active_checkpoint_diagnostic = previous_; }
private:
    CheckpointDiagnostic* previous_;
};

inline void checkpoint_phase(CheckpointDiagnosticPhase phase) noexcept {
    if (auto* trace = active_checkpoint_diagnostic) trace->mark(phase);
}

} // namespace triplebit::detail
