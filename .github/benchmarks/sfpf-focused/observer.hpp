#pragma once
#include <cstddef>
#include <cstdint>
#if !defined(TRIPLEBIT_DIAGNOSTIC_SFPF_FOCUSED) || TRIPLEBIT_DIAGNOSTIC_SFPF_FOCUSED != 1
#error "SFPF diagnostic-only header"
#endif
namespace sfpf_diag {
struct Trace {
    std::uint64_t fused=0,serial=0,requests=0,input=0,selected=0,staged=0,lexical=0;
};
inline thread_local Trace* active=nullptr;
struct Arm {
    Trace* prior;
    explicit Arm(Trace& t):prior(active){active=&t;}
    ~Arm(){active=prior;}
    Arm(const Arm&)=delete;
    Arm& operator=(const Arm&)=delete;
};
inline void route(bool fused){if(active){if(fused)++active->fused;else ++active->serial;}}
inline void batch(std::size_t returned){if(active){++active->requests;active->input+=returned;}}
inline void selected(std::size_t n){if(active)active->selected+=n;}
inline void staging(std::size_t n){if(active)active->staged+=n;}
inline void lexical(std::size_t n){if(active)active->lexical+=n;}
}
