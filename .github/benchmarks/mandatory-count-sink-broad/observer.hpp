#pragma once
#include <array>
#include <cstdint>
namespace mcs_iso_diag {
enum Field { Attempt, Admit, OptReserve, OptCopy, GenericEnter, GenericReserve, GenericCopy, Sink, Count };
using Trace=std::array<std::uint64_t,Count>;
inline thread_local Trace* active=nullptr;
inline void mark(Field f) noexcept {if(active)++(*active)[f];}
struct Arm {Trace* previous;explicit Arm(Trace& t):previous(active){active=&t;}~Arm(){active=previous;}Arm(const Arm&)=delete;Arm& operator=(const Arm&)=delete;};
enum SeamField { StoreEdge, DatasetEdge, Dispatch, Fallback, SeamCount };
using SeamTrace=std::array<std::uint64_t,SeamCount>;
inline thread_local SeamTrace* active_seam=nullptr;
inline void seam(SeamField f) noexcept {if(active_seam)++(*active_seam)[f];}
struct SeamArm {SeamTrace* previous;explicit SeamArm(SeamTrace& t):previous(active_seam){active_seam=&t;}~SeamArm(){active_seam=previous;}SeamArm(const SeamArm&)=delete;SeamArm& operator=(const SeamArm&)=delete;};
}
