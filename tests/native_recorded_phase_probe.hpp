#pragma once

// Private synthetic diagnostic, included only by a generated CLI copy.
// Existing thread-local hooks are observed; the engine is not modified.
#include "../src/storage/managed_write_probe.hpp"
#include "../src/storage/recovery_test.hpp"
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <unistd.h>

namespace private_recorded_phase {
inline std::int64_t now() noexcept {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
struct Event { const char* label; std::int64_t ns; std::size_t wal; };
struct Trace;
inline thread_local Trace* active = nullptr;

struct Trace {
    std::array<Event, 64> events{};
    std::size_t used = 0;
    bool overflow = false;
    bool returned = false;

    void add(const char* label, std::size_t wal = 0) noexcept {
        add_at(label, now(), wal);
    }
    void add_at(const char* label, std::int64_t time, std::size_t wal = 0) noexcept {
        if (used == events.size()) { overflow = true; return; }
        events[used++] = {label, time, wal};
    }
    static void managed(triplebit::detail::ManagedWritePhase phase, std::size_t wal) noexcept {
        if (!active) return;
        using P = triplebit::detail::ManagedWritePhase;
        switch (phase) {
            case P::OpenGraph: active->add("open_graph", wal); break;
            case P::OpenedGraph: active->add("opened_graph"); break;
            case P::StageWal: active->add("stage_wal"); break;
            case P::StagedWal: active->add("staged_wal"); break;
            case P::AcquireLock: active->add("head_lock_acquire"); break;
            case P::AcquiredLock: active->add("head_lock_acquired"); break;
            case P::Validated: active->add("validated"); break;
            case P::Conflict: active->add("conflict"); break;
            case P::Published: active->add("published"); break;
            case P::Count: break;
        }
    }
    static void recovery(triplebit::detail::RecoveryStage phase) noexcept {
        if (!active) return;
        using P = triplebit::detail::RecoveryStage;
        switch (phase) {
            case P::DatasetReceiptLookup: active->add("receipt_lookup"); break;
            case P::DatasetReceiptLookupComplete: active->add("receipt_lookup_complete"); break;
            case P::DatasetRecordedReceiptStaged: active->add("receipt_staged"); break;
            case P::DatasetRecordedHeadStaged: active->add("head_staged"); break;
            case P::DatasetWriteComponentsSynced: active->add("components_synced"); break;
            default: break;
        }
    }
    Trace(std::int64_t worker, std::int64_t frame) noexcept {
        add_at("worker_entry", worker);
        add_at("frame_ready", frame);
        add("update_enter");
        // Diagnostic CLI is the only caller installing these hooks. No
        // callback allocates, blocks, throws, parses data or enters the store.
        active = this;
        triplebit::detail::managed_write_probe = managed;
        triplebit::detail::recovery_test_hook = recovery;
    }
    Trace(const Trace&) = delete;
    Trace& operator=(const Trace&) = delete;
    void complete() noexcept { returned = true; }
    ~Trace() noexcept {
        add("update_exit");
        triplebit::detail::managed_write_probe = nullptr;
        triplebit::detail::recovery_test_hook = nullptr;
        active = nullptr;
        // Single bounded line written after the update has returned or
        // unwound. No file names, request IDs, digests, versions or terms.
        char output[4096]{};
        int count = std::snprintf(output, sizeof(output),
            "TB_RECORDED_NATIVE %ld %d %d %zu", static_cast<long>(::getpid()),
            returned ? 1 : 0, overflow ? 1 : 0, used);
        if (count < 0 || static_cast<std::size_t>(count) >= sizeof(output)) return;
        std::size_t size = static_cast<std::size_t>(count);
        for (std::size_t i = 0; i < used; ++i) {
            const auto& e = events[i];
            count = std::snprintf(output + size, sizeof(output) - size, " %s %lld %zu",
                                  e.label, static_cast<long long>(e.ns), e.wal);
            if (count < 0 || static_cast<std::size_t>(count) >= sizeof(output) - size) return;
            size += static_cast<std::size_t>(count);
        }
        if (size >= sizeof(output) - 1) return;
        output[size++] = '\n';
        // Failure to emit telemetry is not a product error (the harness
        // instead rejects missing or truncated records).
        (void)::write(STDERR_FILENO, output, size);
    }
};
} // namespace private_recorded_phase
