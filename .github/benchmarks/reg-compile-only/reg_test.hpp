#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <new>
#include <exception>
#include <stop_token>
namespace triplebit::detail::reg_test {
enum class Fault { None, Header, Homogeneous, MixedAfterAccepted, Flush, Complete, Allocation };
enum class Terminal { NotEntered, DeclineN, DeclineUpper, Blank, Budget, Complete };
struct Trace {
    Fault fault = Fault::None;
    std::stop_source* stop = nullptr;
    bool fired=false, claimed=false, planned=false, group_scope=false, cleared=false, destroyed=false;
    bool object_first=false;
    Terminal terminal=Terminal::NotEntered;
    std::uint64_t n=0, blocks=0, headers=0, header_rows=0, upper=0, homogeneous=0, mixed=0;
    std::uint64_t flushes=0, accepted=0, accepted_rows=0, scanned=0, emitted=0;
    std::uint64_t fallback_rows=0, fallback_arms=0, before_clear=0, clear_current=0, final_current=0;
    std::size_t capacity=0, peak=0;
    const void* child_budget=nullptr;
    std::uint64_t rejected_allocations=0,rejected_bytes=0,rejected_remaining=0;
    std::array<std::uint32_t, 512> run_key{};
    std::array<std::uint64_t, 512> run_count{};
};
inline thread_local Trace* armed=nullptr;
inline thread_local Trace* active=nullptr;
// Claim once in top-level algebra; nested/reentrant algebra never replaces a live claim.
// Release at public callback boundary in harness, not via global mutable graph state.
struct Claim {
    Trace* trace;
    Trace* previous;
    explicit Claim() noexcept : trace(armed), previous(active) { armed=nullptr; active=trace; if(trace) trace->claimed=true; }
    ~Claim() { active=previous; }
    Claim(const Claim&)=delete;
};
inline bool fault(Trace* t, Fault point) {
    if(!t || t->fired || t->fault!=point) return false;
    t->fired=true;
    if(point==Fault::Allocation) throw std::bad_alloc();
    t->stop->request_stop();
    return true;
}
}
