#pragma once
#include <array>
#include <cstdint>
namespace cppr_diag {
enum Event { Admit, Attempt, Invalid, Seen, Capture, Stored, Ready, Hit, Replay, Overflow, Decline, Declined, Exception, Reset, Edge, Count };
using Trace = std::array<std::uint64_t, Count>;
inline thread_local Trace* active = nullptr;
inline void mark(Event e) noexcept { if (active) ++(*active)[e]; }
struct Arm {
    Trace* previous;
    explicit Arm(Trace& trace) noexcept : previous(active) { active = &trace; }
    ~Arm() { active = previous; }
    Arm(const Arm&) = delete;
    Arm& operator=(const Arm&) = delete;
};
}
