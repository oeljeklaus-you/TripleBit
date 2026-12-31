#pragma once
// Test-only branch witness; not included without the isolated diagnostic macro.
#if !defined(TRIPLEBIT_B1_PHASE_DIAGNOSTIC) || TRIPLEBIT_B1_PHASE_DIAGNOSTIC != 1
#error "B1 phase diagnostic header requires the exact isolated flag"
#endif
#include <cstddef>
#include <cstdint>
namespace triplebit::detail::b1_phase_diagnostic {
struct Trace {
    std::uint64_t preflight{}, decline{}, preflight_code{};
    std::uint64_t so_attempt{}, so_accept{}, so_block{}, so_reason{};
    std::uint64_t os_attempt{}, os_accept{}, os_block{}, os_reason{};
    std::uint64_t plan{}, defer_delete{}, so_encoded{}, os_encoded{};
    std::uint64_t so_installed{}, os_installed{}, legacy{}, noop_return{};
    std::uint64_t changed_return{}, fusion_return{};
};
inline thread_local Trace* active=nullptr;
inline void tick(std::uint64_t Trace::* field) noexcept {
    if(active) ++(active->*field);
}
inline void preflight_reason(std::uint64_t code) noexcept {
    if(active) active->preflight_code=code;
}
inline void direction_reason(bool os,std::uint64_t code) noexcept {
    if(active) (os?active->os_reason:active->so_reason)=code;
}
inline void accepted(bool os,std::size_t index) noexcept {
    if(active) {
        ++(os?active->os_accept:active->so_accept);
        // Zero denotes no accepted proof; positive encodes block index + 1.
        (os?active->os_block:active->so_block)=index+1;
    }
}
}
