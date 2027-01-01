#pragma once
#if !defined(TRIPLEBIT_B1_DUAL_POSTING_FOCUSED) || TRIPLEBIT_B1_DUAL_POSTING_FOCUSED != 1
#error "B1 dual posting witness is validation-only"
#endif
#include <cstdint>
#include <stop_token>
namespace triplebit::detail::b1_dual_posting_focused {
struct Witness {
    std::uint64_t fusion{}, prior_root{}, route{}, next_root{}, overrides{}, tombstones{}, same_root{};
    std::uint64_t guards{}, rebuild{}, cancelled{}, decline{}, freeze_decline{}, decline_format{};
    bool exercise_guards{};
    std::stop_source* stop_after_private = nullptr;
};
inline thread_local Witness* active = nullptr;
}
