#pragma once
// Validation-only exact ECPP route witness. Never part of clean product.
#include <cstdint>
#include <stop_token>
namespace triplebit::detail::ecpp_focused {
enum class Fault : unsigned { None, DeclineAfterCopy, CancelAfterCopy };
struct Trace {
    std::uint64_t density_checked=0, density_admitted=0, candidate=0, witness=0;
    std::uint64_t patch_attempt=0, replacement=0, reseal=0, patch_applied=0;
    std::uint64_t rebuild=0, rebuild_decodes=0, noop=0, changed=0;
    std::uint64_t post_copy_decline=0, temp_live=0, temp_violation=0;
    bool base_frozen=false, next_frozen=false;
    const void* old_identity=nullptr;
    const void* new_identity=nullptr;
    Fault fault=Fault::None;
    std::stop_source* cancel=nullptr;
};
inline thread_local Trace* active=nullptr;
struct TemporaryScope {
    Trace* owner=active;
    explicit TemporaryScope() { if (owner) ++owner->temp_live; }
    ~TemporaryScope() { if (owner) --owner->temp_live; }
    TemporaryScope(const TemporaryScope&)=delete;
    TemporaryScope& operator=(const TemporaryScope&)=delete;
};
}
