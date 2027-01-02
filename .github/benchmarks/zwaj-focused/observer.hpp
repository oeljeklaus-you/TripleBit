#pragma once
#include <array>
#include <cstdint>
#include <string_view>
namespace zwaj_diag {
struct Trace {
    unsigned strategy=0, generic=0, attempt=0, admitted=0, ordinary=0, singleton=0,
        streamed=0, buffered=0, point=0, point_resets=0, distinct_checks=0,
        distinct_suppressed=0;
    std::array<std::string_view,4> hubs{};
    std::array<char,4> kinds{};
    bool overflow=false;
};
inline thread_local Trace* active=nullptr;
inline void mark(unsigned Trace::*member) noexcept { if(active) ++(active->*member); }
inline void group(std::string_view hub) noexcept {
    if(active){if(active->ordinary>=active->hubs.size()){active->overflow=true;return;}active->hubs[active->ordinary]=hub;}
}
inline void kind(char k) noexcept {
    if(active){if(!active->ordinary||active->ordinary>active->kinds.size()){active->overflow=true;return;}active->kinds[active->ordinary-1]=k;}
}
struct Capture {
    Trace* previous;
    explicit Capture(Trace& t) noexcept:previous(active){active=&t;}
    ~Capture(){active=previous;}
    Capture(const Capture&)=delete; Capture& operator=(const Capture&)=delete;
};
}
