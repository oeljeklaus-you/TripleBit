#pragma once

#include <cstddef>

namespace triplebit::detail {

// Private, in-process benchmark only. No clock calls or logging in the engine.
// The callback cannot throw, and must not block or re-enter the dataset.
enum class ManagedWritePhase {
    OpenGraph, OpenedGraph,
    StageWal, StagedWal,
    AcquireLock, AcquiredLock,
    Validated, Conflict, Published,
    Count,
};

using ManagedWriteProbe = void (*)(ManagedWritePhase, std::size_t wal_segments) noexcept;
inline thread_local ManagedWriteProbe managed_write_probe = nullptr;

} // namespace triplebit::detail
