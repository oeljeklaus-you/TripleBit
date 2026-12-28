#pragma once

#include <triplebit.hpp>
#include <chrono>

namespace triplebit::experimental {

// Private diagnostic only. No allocation, I/O, or per-row instrumentation.
struct MemoryWritePhases {
    using Clock = std::chrono::steady_clock;
    std::uint64_t parse_validate_ns = 0, clone_ns = 0, apply_ns = 0, changes_ns = 0;
    std::uint64_t rebuild_ns = 0, stage_ns = 0, receipt_ns = 0, deadline_ns = 0;
    std::uint64_t publish_ns = 0, flush_ns = 0, change_calls = 0;
    static Clock::time_point start(const MemoryWritePhases* probe) noexcept {
        return probe ? Clock::now() : Clock::time_point{};
    }
    static void add(MemoryWritePhases* probe, std::uint64_t MemoryWritePhases::*field,
                    Clock::time_point began) noexcept {
        if (probe)
            probe->*field += static_cast<std::uint64_t>(
                std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - began).count());
    }
};

// Internal CLI preview only: immutable eager generations, not a durable Store
// transaction. Caller serializes access and decides when to publish a stage.
class MemorySession {
public:
    struct Staged {
        Store store;
        Store::UpdateResult changes;
    };
    static Staged stage(const Store& current, std::istream& request, std::stop_token stop,
                        MemoryWritePhases* probe = nullptr);
};

}  // namespace triplebit::experimental
