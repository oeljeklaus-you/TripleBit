#pragma once
#include <array>
#include <cstdint>
#include <exception>
#include <string_view>
namespace cppr_diag {
enum Event { Admit, Attempt, Invalid, Seen, Capture, Stored, Ready, Hit, Replay, Overflow, Decline, Declined, Exception, Reset, Edge, Count };
enum Kind { RootEntry, RootExit, Seed, First, Second, BeginTraverse, EndTraverse,
    BeginCapture, TargetStored, EndCapture, Published, BeginReplay, TargetReplay,
    EndReplay, OverflowAt, DeclineAt, RepeatedDecline, InvalidAt, Error, Callback, BusyAt, Unexpected };
struct Record { Kind kind{}; std::uint64_t a=0,b=0; std::string_view lexical{}; };
struct Trace {
    std::array<std::uint64_t, Count> counters{};
    std::array<Record, 768> events{};
    std::size_t size=0;bool overflow=false,in_root=false;
    std::uint64_t execute_edges=0,dataset_edges=0,wrapper_calls=0,generic_calls=0,wrapper_flags=0,generic_flags=0;
    void push(Kind k,std::uint64_t a=0,std::uint64_t b=0,std::string_view lexical={}) noexcept {
        if(size==events.size()){overflow=true;return;}
        events[size++]={k,a,b,lexical};
    }
    auto begin() const noexcept{return counters.begin();}
    auto end() const noexcept{return counters.end();}
};
inline thread_local Trace* active = nullptr;
inline void abi_edge(bool dataset) noexcept { if (active) ++(dataset ? active->dataset_edges : active->execute_edges); }
inline void wrapper_entry(std::uint64_t flags) noexcept { if (active) { ++active->wrapper_calls; active->wrapper_flags=flags; } }
inline void generic_entry(std::uint64_t flags) noexcept { if (active) { ++active->generic_calls; active->generic_flags=flags; } }
inline void mark(Event e) noexcept { if(active) ++active->counters[e]; }
inline void event(Kind k,std::uint64_t a=0,std::uint64_t b=0,std::string_view lexical={}) noexcept {
    if(active)active->push(k,a,b,lexical);
}
inline void callback(std::uint64_t ordinal) noexcept {
    if(active&&active->in_root)active->push(Callback,ordinal);
}
struct RootArm {
    Trace* trace;
    int exceptions=std::uncaught_exceptions();
    explicit RootArm(const void* graph) noexcept:trace(active){
        if(trace){trace->in_root=true;trace->push(RootEntry,reinterpret_cast<std::uintptr_t>(graph));}
    }
    ~RootArm(){if(trace){trace->push(RootExit,std::uncaught_exceptions()>exceptions);trace->in_root=false;}}
    RootArm(const RootArm&)=delete;
    RootArm& operator=(const RootArm&)=delete;
};
struct Arm {
    Trace* previous;
    explicit Arm(Trace& trace) noexcept : previous(active) { active=&trace; }
    ~Arm(){active=previous;}
    Arm(const Arm&)=delete;
    Arm& operator=(const Arm&)=delete;
};
} // namespace cppr_diag
