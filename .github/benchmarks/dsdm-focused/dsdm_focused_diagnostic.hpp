#pragma once
// Validation-only witness. Never part of the clean DSDM product candidate.
#include <cstdint>
#include <new>
#include <stop_token>

namespace triplebit::detail::dsdm_focused {
enum class Damage { None, Minimum, Maximum, Restart, Role, RowCount, TrailingByte };
enum class Fault { None, AfterScratchRelease, AfterSOEncode };
struct Witness {
    std::uint64_t callbacks{}, private_callbacks{}, journal_callbacks{}, gate_callbacks{};
    std::uint64_t empty_groups{}, novel_callbacks{}, multiple_callbacks{}, existing_callbacks{}, noop_groups{};
    std::uint64_t attempts{}, admitted{}, declined{}, old_exact{}, new_exact{}, fallback_exact{};
    std::uint64_t scratch_released{}, so_encoded{}, both_encoded{}, damaged_copies{}, injected_faults{}, stop_requests{};
    Damage damage = Damage::None;
    Fault fault = Fault::None;
    std::stop_source* cancel_after_install = nullptr;
};
inline thread_local Witness* active = nullptr;
} // namespace triplebit::detail::dsdm_focused
