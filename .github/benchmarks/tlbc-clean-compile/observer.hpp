#pragma once
#include <array>
#include <cstdint>
namespace tlbc_focus {
using Counts=std::array<std::uint64_t,9>;
// attempts, admission, reserve, inserted patterns, inserted columns,
// optimized callback, public generic fallback, all columns and live columns.
inline thread_local Counts* active=nullptr;
inline void hit(unsigned i) noexcept { if(active) ++(*active)[i]; }
inline void admitted(unsigned columns,unsigned live) noexcept {
    if(active){++(*active)[1];(*active)[7]+=columns;(*active)[8]+=live;}
}
struct Scope {
    Counts* previous;
    explicit Scope(Counts& counts) noexcept:previous(active){active=&counts;}
    ~Scope(){active=previous;}
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
};
inline std::array<Counts,14> matrix{};
} // namespace tlbc_focus
